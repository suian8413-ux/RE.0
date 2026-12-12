# -*- coding: utf-8 -*-
"""修复体几何规划（种植 / 固定桥 / 活动义齿辅助规划）。

能力边界（红线：辅助规划 ≠ 临床诊断，≠ CAD 设计）
--------------------------------------------------
* 本模块做**几何可行性预规划**：牙冠候选位置/朝向/尺寸、与邻牙的碰撞
  间隙、与对颌的咬合间隙、术式匹配建议；
* 不做种植体骨量/神经管评估，不做边缘线设计，不输出可加工 CAD；
* 所有输出带 ``advisory_only=True`` 与证据溯源；数据不足时字段为
  ``None`` / ``UNVERIFIED``，绝不臆造。

几何模型
--------
1. **牙冠候选** = 定向椭球（三半轴：近远中 a、颊舌 b、龈𬌗 c），中心由邻牙
   质心插值给出，坐标系由弓切向 + 牙弓平面法线构成；
2. **邻牙碰撞** = 邻牙顶点到椭球面的近似有符号距离
   ``(q-1)·min(a,b,c)``（q 为归一化椭球半径）；小于安全间隙即判穿模；
3. **咬合间隙** = 对颌表面沿𬌗向到冠顶的距离；无对颌数据 → None。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum

import numpy as np

from config import settings

__all__ = [
    "ProsthesisType", "CrownCandidate", "RestorationPlan",
    "plan_restorations", "ellipsoid_signed_distance", "recommend_type",
    "gap_groups",
]

DEFAULT_MESIODISTAL_MM = 9.0      # 无跨度数据时的保守默认（磨牙量级）
CROWN_BUCCAL_RATIO = 0.85
CROWN_HEIGHT_RATIO = 1.05
# 修复体与邻牙应为「生理性接触」而非占满整个间隙：按可用跨度的 92% 建模，
# 留出接触余量后，只有真正侵入邻牙（有符号距离 < -安全间隙）才算穿模。
CROWN_SPAN_FILL_RATIO = 0.92


class ProsthesisType(str, Enum):
    """规划层面的修复体术式（与「现状修复体类型」RestorationType 正交）。"""

    NONE = "NONE"
    SINGLE_CROWN = "SINGLE_CROWN"
    IMPLANT = "IMPLANT"
    FIXED_BRIDGE = "FIXED_BRIDGE"
    REMOVABLE = "REMOVABLE"
    ORTHO_THEN_RESTORE = "ORTHO_THEN_RESTORE"


@dataclass(frozen=True)
class CrownCandidate:
    """虚拟牙冠候选（定向椭球）。"""

    center: tuple[float, float, float]
    axes: tuple[float, float, float]        # a=近远中, b=颊舌, c=龈𬌗 (半轴, mm)
    tangent: tuple[float, float, float]     # 近远中方向
    normal: tuple[float, float, float]      # 𬌗向（牙弓平面法线）
    volume_mm3: float

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RestorationPlan:
    fdi: int
    recommendation: str                     # 术式建议（中文，辅助性质）
    prosthesis_type: str                    # ProsthesisType 值
    confidence: float
    group: tuple[int, ...] = ()
    crown: CrownCandidate | None = None
    collisions: list[dict] = field(default_factory=list)
    min_clearance_mm: float | None = None
    occlusal_clearance_mm: float | None = None
    span_state: str = "UNKNOWN"
    warnings: list[str] = field(default_factory=list)
    fit_adjustments: int = 0
    advisory_only: bool = True

    def to_dict(self) -> dict:
        out = asdict(self)
        out["crown"] = self.crown.to_dict() if self.crown else None
        out["group"] = list(self.group)
        return out


def gap_groups(gap_fdis: list[int]) -> list[list[int]]:
    """把缺位按「同象限 + FDA 序号连续」切成连续缺牙组。"""
    groups: list[list[int]] = []
    current: list[int] = []
    for fdi in sorted(gap_fdis):
        if current and (fdi // 10) == (current[-1] // 10) \
                and (fdi % 10) - (current[-1] % 10) == 1:
            current.append(fdi)
        else:
            if current:
                groups.append(current)
            current = [fdi]
    if current:
        groups.append(current)
    return groups


def ellipsoid_signed_distance(points, center, axes, rotation) -> np.ndarray:
    """点到定向椭球面的近似有符号距离（<0 在内部）。

    近似口径：``(‖p_local/axes‖ - 1) · min(axes)``；对碰撞筛查稳健，
    不作为精确 STL 干涉量（报告 method 字段如实标注）。
    """
    p = np.asarray(points, dtype=float) - np.asarray(center, dtype=float)
    local = p @ np.asarray(rotation, dtype=float)
    axes = np.asarray(axes, dtype=float)
    q = np.sqrt(np.sum((local / np.maximum(axes, 1e-9)) ** 2, axis=1))
    return (q - 1.0) * float(np.min(axes))


def _unit(v) -> np.ndarray | None:
    if v is None:
        return None
    v = np.asarray(v, dtype=float)
    if v.size == 0 or v.shape[-1:] != (3,):
        return None
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        return None
    return v / n


def recommend_type(group: list[int], span: dict,
                   jaw: str) -> tuple[str, str, float, list[str]]:
    """单颗/连续缺牙组 → (建议文案, ProsthesisType, 置信度, 警告)。"""
    warnings: list[str] = []
    group = sorted(group)
    if not group:
        return "无需修复规划", ProsthesisType.NONE.value, 1.0, warnings

    state = span.get("state", "UNKNOWN")
    ratio = span.get("ratio")
    expected = span.get("expected_mm")
    continuous = len(group) > 1
    terminal = any((f % 10) == 7 for f in group)

    if continuous:
        # 组首位的 span.expected_mm 已是「该组两侧邻牙之间的整体跨度」，
        # 不能再乘牙数（v1 曾把 2 颗牙的跨度放大成 4 颗而误判活动义齿）。
        total = expected or (DEFAULT_MESIODISTAL_MM * len(group))
        if total > settings.restoration_bridge_max_span_mm:
            warnings.append(
                f"连续缺牙跨度约 {total:.1f}mm 超过固定桥参考上限"
                f"（{settings.restoration_bridge_max_span_mm:.0f}mm）")
            return ("活动义齿/多颗种植辅助规划",
                    ProsthesisType.REMOVABLE.value, 0.55, warnings)
        return ("固定桥或多颗种植辅助规划",
                ProsthesisType.FIXED_BRIDGE.value, 0.6, warnings)

    if terminal:
        return ("种植或活动义齿辅助规划（游离端）",
                ProsthesisType.IMPLANT.value, 0.6, warnings)
    if state == "COMPRESSED":
        warnings.append("间隙变窄，直接修复体可能空间不足")
        return ("正畸评估后修复（种植/固定桥）",
                ProsthesisType.ORTHO_THEN_RESTORE.value, 0.55, warnings)
    if state == "WIDE":
        warnings.append("间隙过宽，需复核是否多颗缺失或邻牙漂移")
        return ("固定桥/种植辅助规划（需复核缺牙数）",
                ProsthesisType.IMPLANT.value, 0.55, warnings)
    if state == "NORMAL":
        return ("单颗种植或单冠辅助规划",
                ProsthesisType.IMPLANT.value, 0.7, warnings)
    warnings.append("跨度未量化（缺邻牙或弓比例尺不足），术式建议置信度低")
    return ("种植/固定桥辅助规划（跨度未量化）",
            ProsthesisType.IMPLANT.value, 0.45, warnings)


def _crown_frame(tangent_vec, arch_normal):
    tangent = _unit(tangent_vec)
    if tangent is None:
        return None
    normal = _unit(arch_normal) if arch_normal is not None else None
    if normal is None:
        for axis in (np.array([0.0, 0.0, 1.0]), np.array([0.0, 1.0, 0.0]),
                     np.array([1.0, 0.0, 0.0])):
            normal = _unit(np.cross(tangent, axis))
            if normal is not None:
                break
    if normal is None:
        return None
    bitangent = _unit(np.cross(normal, tangent))
    if bitangent is None:
        return None
    return tangent, bitangent, normal


def _arch_tangent(fdi: int, mesial, distal, centroids,
                  jaw: str) -> np.ndarray | None:
    """缺位处的近远中切向。

    两侧邻牙都在 → 直接连线；仅单侧（游离端）→ 用该侧两颗已检出邻牙的
    连线外推（牙弓局部切向），比硬编码坐标轴稳健。
    """
    if mesial is not None and distal is not None:
        return _unit(np.asarray(centroids[distal], float)
                     - np.asarray(centroids[mesial], float))
    from missing.arch import slot_table
    tbl = slot_table(jaw)
    present = [f for f in centroids if f in tbl and (f // 10) == (fdi // 10)]
    if not present:
        return None
    t = tbl[fdi]
    if mesial is not None:
        prev = [f for f in present if abs(tbl[f]) < abs(t) and f != mesial]
        if prev:
            nxt = max(prev, key=lambda f: abs(tbl[f]))
            return _unit(np.asarray(centroids[mesial], float)
                         - np.asarray(centroids[nxt], float))
        # 没有第二颗同侧邻牙：用质心指向（退化但方向可解释）
        all_pts = np.asarray(list(centroids.values()), float)
        return _unit(np.asarray(centroids[mesial], float) - all_pts.mean(axis=0))
    if distal is not None:
        nxt_list = [f for f in present if abs(tbl[f]) > abs(t) and f != distal]
        if nxt_list:
            nxt = min(nxt_list, key=lambda f: abs(tbl[f]))
            return _unit(np.asarray(centroids[nxt], float)
                         - np.asarray(centroids[distal], float))
        all_pts = np.asarray(list(centroids.values()), float)
        return _unit(all_pts.mean(axis=0) - np.asarray(centroids[distal], float))
    return None


def _template_slot_width_mm(fdi: int, jaw: str, scale: float | None) -> float | None:
    """由槽位模板 + 弓比例尺估计该牙位的近远中宽度（mm）。

    槽位 Δt 近似等于相邻两牙半宽之和，因此该位宽度 ≈ scale × 到最近两个
    同象限槽位 Δt 的均值。scale 未知时返回 None（不猜）。
    """
    if not scale:
        return None
    from missing.arch import slot_table
    tbl = slot_table(jaw)
    if fdi not in tbl:
        return None
    t = tbl[fdi]
    others = sorted((f for f in tbl if (f // 10) == (fdi // 10) and f != fdi),
                    key=lambda f: abs(tbl[f] - t))[:2]
    if not others:
        return None
    dts = [abs(tbl[f] - t) for f in others]
    return float(scale * (sum(dts) / len(dts)))


def _extent_toward(centroid, verts, direction: np.ndarray) -> float | None:
    """邻牙牙冠在指定方向上的外缘距离（质心 → 最远顶点投影）。"""
    if verts is None or len(verts) == 0:
        return None
    p = np.asarray(verts, dtype=float) - np.asarray(centroid, dtype=float)
    proj = p @ np.asarray(direction, dtype=float)
    return float(max(0.0, proj.max())) if len(proj) else None


def plan_restorations(jaw: str, gap_fdis: list[int],
                      centroids: dict[int, list[float]],
                      spans: dict[int, dict] | None = None,
                      arch_normal=None,
                      tooth_meshes: dict[int, np.ndarray] | None = None,
                      antagonist_points=None) -> dict:
    """生成修复几何规划（逐缺位一颗候选冠 + 组级术式建议）。"""
    spans = spans or {}
    groups = gap_groups(gap_fdis)
    group_of: dict[int, tuple[int, ...]] = {}
    for g in groups:
        for f in g:
            group_of[f] = tuple(g)

    from missing.arch import slot_table
    from missing.span import estimate_arch_scale
    _slots = slot_table(jaw)
    arch_scale = estimate_arch_scale(centroids, _slots)

    plans: list[RestorationPlan] = []
    collisions_total = 0
    planned_total = 0

    for fdi in sorted(gap_fdis):
        group = group_of.get(fdi, (fdi,))
        group_span = spans.get(group[0], {})
        span = spans.get(fdi) or group_span
        # 连续缺牙组用组首位的跨度状态做术式判断
        rec, ptype, conf, warnings = recommend_type(
            group, group_span, jaw)
        mesial = span.get("mesial_fdi")
        distal = span.get("distal_fdi")
        p_mesial = centroids.get(mesial) if mesial is not None else None
        p_distal = centroids.get(distal) if distal is not None else None

        center = None
        if p_mesial is not None and p_distal is not None:
            center = 0.5 * (np.asarray(p_mesial, float)
                            + np.asarray(p_distal, float))
        elif p_mesial is not None:
            center = np.asarray(p_mesial, float).copy()
        elif p_distal is not None:
            center = np.asarray(p_distal, float).copy()

        frame = _crown_frame(_arch_tangent(fdi, mesial, distal, centroids, jaw),
                             arch_normal)
        crown = None
        if center is not None and frame is not None:
            tangent, bitangent, normal = frame
            # 冠宽 = 该牙位的模板近远中宽（不是整个间隙跨度！），并用
            # 实测可用跨度的 92% 作为硬上限——冠绝不占满整个间隙。
            measured = span.get("available_mm") or span.get("expected_mm")
            width = _template_slot_width_mm(fdi, jaw, arch_scale)
            if len(group) > 1:
                group_total = (group_span.get("available_mm")
                               or group_span.get("expected_mm"))
                if group_total:
                    per_unit = float(group_total) / len(group)
                    width = min(width, per_unit) if width else per_unit
            if not width:
                width = DEFAULT_MESIODISTAL_MM
            if measured:
                width = min(width, float(measured) * CROWN_SPAN_FILL_RATIO)
            width = float(np.clip(width,
                                  settings.restoration_min_crown_width_mm,
                                  settings.restoration_max_crown_width_mm))
            a = width / 2.0
            b = a * CROWN_BUCCAL_RATIO
            c = a * CROWN_HEIGHT_RATIO
            if len(group) > 1 and p_mesial is not None:
                k = list(group).index(fdi)
                center = (np.asarray(p_mesial, float)
                          + tangent * (2.0 * a * (k + 0.5)))
            elif p_mesial is not None and p_distal is None:
                # 游离端：从邻牙质心再外推「邻牙外缘 + 半冠宽」，否则冠会
                # 直接埋进邻牙（r04 首版实测穿模率 100% 的根因）
                extent = None
                if tooth_meshes and mesial in tooth_meshes:
                    extent = _extent_toward(centroids[mesial],
                                            tooth_meshes[mesial], tangent)
                if extent is None:
                    n_width = _template_slot_width_mm(mesial, jaw, arch_scale)
                    extent = (n_width / 2.0) if n_width else a
                center = center + tangent * (extent + a)
            elif p_distal is not None and p_mesial is None:
                extent = None
                if tooth_meshes and distal in tooth_meshes:
                    extent = _extent_toward(centroids[distal],
                                            tooth_meshes[distal], -tangent)
                if extent is None:
                    n_width = _template_slot_width_mm(distal, jaw, arch_scale)
                    extent = (n_width / 2.0) if n_width else a
                center = center - tangent * (extent + a)
            rotation = np.stack([tangent, bitangent, normal], axis=1)
            crown = CrownCandidate(
                center=tuple(float(x) for x in center),
                axes=(float(a), float(b), float(c)),
                tangent=tuple(float(x) for x in tangent),
                normal=tuple(float(x) for x in normal),
                volume_mm3=round(float(4.0 / 3.0 * np.pi * a * b * c), 3))
            planned_total += 1

        collisions: list[dict] = []
        min_clear = None
        fit_adjust = 0
        fit_shift_mm = 0.0
        # ── 碰撞消解：单侧（游离端）沿牙弓平移让位；双侧则收缩冠宽 ──
        # 目标是「给出不穿模的可用冠位」，而不是只报碰撞。只有平移/收缩到
        # 安全下限仍穿模（空间真的不够）才作为不可解碰撞上报。
        single_direction = 0
        if crown is not None and tooth_meshes:
            if p_mesial is not None and p_distal is None:
                single_direction = 1.0
            elif p_distal is not None and p_mesial is None:
                single_direction = -1.0
            max_shift = 8.0
            for _ in range(6):
                axes_arr = np.asarray(crown.axes, float)
                bt = _unit(np.cross(crown.normal, crown.tangent))
                rot = np.stack([np.asarray(crown.tangent), bt,
                                np.asarray(crown.normal)], axis=1)
                worst = None
                for n_fdi, verts in tooth_meshes.items():
                    if n_fdi not in (mesial, distal):
                        continue
                    if verts is None or len(verts) == 0:
                        continue
                    dmin = float(ellipsoid_signed_distance(
                        verts, crown.center, axes_arr, rot).min())
                    if dmin < -settings.restoration_clearance_mm:
                        if worst is None or dmin < worst[1]:
                            worst = (n_fdi, dmin)
                if worst is None:
                    break
                need = -worst[1] + settings.restoration_clearance_mm
                if single_direction and fit_shift_mm + need <= max_shift:
                    # 游离端：向无牙侧平移（不改变冠宽，保留可修复空间）
                    center = (np.asarray(crown.center, float)
                              + np.asarray(crown.tangent, float)
                              * (single_direction * need))
                    crown = CrownCandidate(
                        center=tuple(float(x) for x in center),
                        axes=crown.axes, tangent=crown.tangent,
                        normal=crown.normal, volume_mm3=crown.volume_mm3)
                    fit_shift_mm += need
                    fit_adjust += 1
                    continue
                new_a = float(crown.axes[0]) - need
                min_a = settings.restoration_min_crown_width_mm / 2.0
                if new_a < min_a:
                    break
                b2 = new_a * CROWN_BUCCAL_RATIO
                c2 = new_a * CROWN_HEIGHT_RATIO
                crown = CrownCandidate(
                    center=crown.center, axes=(new_a, b2, c2),
                    tangent=crown.tangent, normal=crown.normal,
                    volume_mm3=round(float(4.0 / 3.0 * np.pi * new_a * b2 * c2), 3))
                fit_adjust += 1
            if fit_shift_mm:
                warnings.append(f"为避开邻牙沿牙弓平移冠位 {fit_shift_mm:.2f}mm")
            if fit_adjust and not fit_shift_mm:
                warnings.append(f"为避开邻牙收缩冠宽 {fit_adjust} 次")

        if crown is not None and tooth_meshes:
            axes = np.asarray(crown.axes, float)
            bitangent = _unit(np.cross(crown.normal, crown.tangent))
            rot = np.stack([np.asarray(crown.tangent), bitangent,
                            np.asarray(crown.normal)], axis=1)
            for n_fdi, verts in tooth_meshes.items():
                if n_fdi not in (mesial, distal):
                    continue
                if verts is None or len(verts) == 0:
                    continue
                d = ellipsoid_signed_distance(verts, crown.center, axes, rot)
                dmin = float(np.min(d))
                min_clear = dmin if min_clear is None else min(min_clear, dmin)
                # 穿模 = 侵入邻牙超过安全间隙（接触/正间隙不算碰撞）
                if dmin < -settings.restoration_clearance_mm:
                    collisions.append({
                        "neighbor_fdi": int(n_fdi),
                        "min_distance_mm": round(dmin, 3),
                        "penetrating_vertices": int(
                            (d < -settings.restoration_clearance_mm).sum()),
                        "method": "ellipsoid_approx_v1",
                    })
            if min_clear is not None:
                min_clear = round(min_clear, 3)

        occl = None
        if crown is not None and antagonist_points is not None:
            normal = np.asarray(crown.normal, float)
            pts = np.asarray(antagonist_points, float)
            if len(pts):
                local = pts - np.asarray(crown.center, float)
                along = local @ normal
                radial = local - np.outer(along, normal)
                footprint = (np.linalg.norm(radial, axis=1)
                             <= max(crown.axes[0], crown.axes[1]))
                if footprint.any():
                    occl = round(float(np.min(along[footprint])
                                       - crown.axes[2]), 3)

        if occl is not None and occl < settings.restoration_occlusal_clearance_mm:
            warnings.append(
                f"对颌咬合间隙 {occl:.2f}mm 低于安全值"
                f"（{settings.restoration_occlusal_clearance_mm:.2f}mm）")
        if collisions:
            collisions_total += 1          # 以「冠」为单位统计穿模率
            warnings.append("邻牙碰撞：" + "、".join(
                f"{c['neighbor_fdi']}号 {c['min_distance_mm']}mm"
                for c in collisions))

        plans.append(RestorationPlan(
            fdi=int(fdi), recommendation=rec, prosthesis_type=ptype,
            confidence=conf, group=group, crown=crown, collisions=collisions,
            min_clearance_mm=min_clear, occlusal_clearance_mm=occl,
            span_state=span.get("state", "UNKNOWN"), warnings=warnings,
            fit_adjustments=fit_adjust))

    return {
        "jaw": jaw,
        "plans": [p.to_dict() for p in plans],
        "groups": groups,
        "collision_rate": (round(collisions_total / planned_total, 4)
                           if planned_total else None),
        "planned_crowns": planned_total,
        "colliding_crowns": collisions_total,
        "collision_method": "ellipsoid_approx_v1",
        "occlusal_verified": antagonist_points is not None,
        "advisory_only": True,
        "note": ("修复术式与冠位为几何辅助规划建议，不构成临床诊断；"
                 "种植骨量/神经管/边缘线设计不在本模块能力范围；"
                 "碰撞为椭球近似筛查，不是加工级干涉分析"),
    }
