# -*- coding: utf-8 -*-
"""近远中可用跨度与邻牙倾斜角量化（07 设计书 §7.3 的 v2 几何入口）。

职责边界
--------
本模块**只测量、不下结论**：
  * 「可用跨度」= 缺位两侧邻牙质心距离（沿弓）与按该弓比例尺推算的
    期望跨度之比；
  * 「邻牙倾斜角」= 邻牙牙冠长轴与牙弓平面法线的夹角（需要单牙网格；
    只有质心时返回 ``None``，绝不臆造）。

为什么需要
----------
修复规划（种植/固定桥/活动义齿）依赖两个量化前提：缺牙间隙能否容纳
修复体、邻牙是否已倾斜侵占间隙。历史实现只有模板槽位 t（纯先验），
无法回答「这位实际还剩多少毫米」。

红线
----
* 只读输入（质心 / 网格顶点），不修改分割产物；
* 不把测量值直接当成诊断结论——决策仍由 ``engine.py`` 的证据规则做；
* 数据不足时返回 ``None`` / ``UNKNOWN``，调用方必须如实展示。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .arch import slot_table

__all__ = [
    "GapSpan", "estimate_arch_scale", "arch_plane_normal",
    "tooth_axis_tilt_deg", "measure_gap_spans",
]

# 跨度状态阈值（相对期望跨度；v1 经验值，后续用真实病例标定）
SPAN_COMPRESSED_RATIO = 0.80     # < 该值：邻牙漂移挤压
SPAN_WIDE_RATIO = 1.25           # > 该值：间隙过宽（邻牙缺失/漂移）
# 倾斜角分级（度）：> 该值提示邻牙倾斜，修复空间需按倾斜修正
TILT_WARN_DEG = 15.0
TILT_SEVERE_DEG = 25.0


@dataclass(frozen=True)
class GapSpan:
    """单个缺位的跨度量化结果（全部为观测量）。"""

    fdi: int
    state: str                       # NORMAL / COMPRESSED / WIDE / FREE_END / UNKNOWN
    mesial_fdi: int | None = None
    distal_fdi: int | None = None
    available_mm: float | None = None    # 两侧邻牙质心实测距离
    expected_mm: float | None = None     # 按弓比例尺推算的期望距离
    ratio: float | None = None           # available / expected
    neighbor_tilt_deg: float | None = None   # 近中邻牙长轴与弓平面法线夹角
    tilt_state: str = "UNKNOWN"          # NORMAL / WARN / SEVERE / UNKNOWN
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def estimate_arch_scale(centroids: dict[int, list[float]],
                        slots: dict[int, float] | None = None) -> float | None:
    """由已检出邻牙对估计「每单位弓参数 t 对应的毫米数」。

    取同象限内相邻已检出牙位（|Δt| ≥ 0.1）的实测距离 / |Δt| 的中位数，
    对个别离群（错位牙）稳健。样本 < 3 对返回 None（不猜）。
    """
    tbl = slots if slots is not None else slot_table("lower")
    fdis = sorted(f for f in centroids if f in tbl)
    ratios = []
    for a, b in zip(fdis, fdis[1:]):
        if (a // 10) != (b // 10):
            continue
        dt = abs(tbl[b] - tbl[a])
        if dt < 0.1:
            continue
        d = float(np.linalg.norm(np.asarray(centroids[b], dtype=float)
                                 - np.asarray(centroids[a], dtype=float)))
        if d > 1e-6:
            ratios.append(d / dt)
    if len(ratios) < 3:
        return None
    return float(np.median(ratios))


def arch_plane_normal(centroids: dict[int, list[float]]) -> np.ndarray | None:
    """牙弓平面法线（质心点云最小奇异向量）。点数 < 3 返回 None。"""
    pts = np.asarray(list(centroids.values()), dtype=float)
    if len(pts) < 3:
        return None
    centered = pts - pts.mean(axis=0)
    try:
        _u, _s, vt = np.linalg.svd(centered, full_matrices=False)
    except np.linalg.LinAlgError:
        return None
    normal = vt[-1]
    return normal / (np.linalg.norm(normal) + 1e-12)


def tooth_axis_tilt_deg(vertices, arch_normal: np.ndarray,
                        occlusal_sign: float = 1.0) -> float | None:
    """单牙牙冠长轴与牙弓平面法线的夹角（度）。

    vertices: (N,3) 该牙顶点坐标（已与质心同坐标系）。
    长轴取顶点云第一主成分（PCA）；按 occlusal_sign 统一朝向后再取夹角，
    因此结果 ∈ [0°, 90°]，0° = 完全直立。
    """
    v = np.asarray(vertices, dtype=float)
    if len(v) < 8:
        return None
    centered = v - v.mean(axis=0)
    try:
        _u, _s, vt = np.linalg.svd(centered, full_matrices=False)
    except np.linalg.LinAlgError:
        return None
    axis = vt[0]
    axis = axis / (np.linalg.norm(axis) + 1e-12)
    normal = np.asarray(arch_normal, dtype=float)
    normal = normal / (np.linalg.norm(normal) + 1e-12)
    cos = abs(float(np.dot(axis, normal)))
    cos = min(1.0, max(0.0, cos))
    return round(float(np.degrees(np.arccos(cos))), 2)


def _tilt_state(deg: float | None) -> str:
    if deg is None:
        return "UNKNOWN"
    if deg >= TILT_SEVERE_DEG:
        return "SEVERE"
    if deg >= TILT_WARN_DEG:
        return "WARN"
    return "NORMAL"


def measure_gap_spans(centroids: dict[int, list[float]],
                      gap_fdis: list[int],
                      matched_fdis=None,
                      jaw: str = "lower",
                      tooth_meshes: dict[int, object] | None = None,
                      ) -> dict[int, GapSpan]:
    """测量每个缺位的近远中可用跨度与近中邻牙倾斜角。

    centroids: fdi → [x,y,z]（已检出牙质心）
    gap_fdis: 需要量化的缺位（通常 = supported − matched）
    matched_fdis: 视为「在位」的 FDI；None = centroids 的键
    tooth_meshes: fdi → (N,3) 顶点（可选；有则算倾斜角）
    """
    tbl = slot_table(jaw)
    present = set(matched_fdis if matched_fdis is not None else centroids.keys())
    present &= set(tbl)
    scale = estimate_arch_scale({f: centroids[f] for f in present if f in centroids},
                                tbl)
    normal = arch_plane_normal({f: centroids[f] for f in present
                                if f in centroids})

    out: dict[int, GapSpan] = {}
    for fdi in sorted(gap_fdis):
        if fdi not in tbl:
            continue
        t = tbl[fdi]
        quadrant = fdi // 10
        # 同象限、已检出、位于该位近中/远中的最近邻
        same_q = [f for f in present if (f // 10) == quadrant and f != fdi]
        mesial_c = [f for f in same_q if abs(tbl[f]) < abs(t)]
        distal_c = [f for f in same_q if abs(tbl[f]) > abs(t)]
        mesial = max(mesial_c, key=lambda f: abs(tbl[f])) if mesial_c else None
        distal = min(distal_c, key=lambda f: abs(tbl[f])) if distal_c else None

        tilt = None
        if tooth_meshes and mesial in tooth_meshes and normal is not None:
            tilt = tooth_axis_tilt_deg(tooth_meshes[mesial], normal)

        if mesial is None and distal is None:
            out[fdi] = GapSpan(fdi=fdi, state="UNKNOWN",
                               neighbor_tilt_deg=tilt,
                               tilt_state=_tilt_state(tilt),
                               detail="两侧均无已检出邻牙，无法量化跨度")
            continue
        if mesial is None or distal is None:
            out[fdi] = GapSpan(fdi=fdi, state="FREE_END",
                               mesial_fdi=mesial, distal_fdi=distal,
                               neighbor_tilt_deg=tilt,
                               tilt_state=_tilt_state(tilt),
                               detail="游离去端：仅单侧有邻牙，近远中跨度不可测"
                                      "（需原始网格嵴顶延伸测量）")
            continue

        available = float(np.linalg.norm(
            np.asarray(centroids[distal], dtype=float)
            - np.asarray(centroids[mesial], dtype=float)))
        expected = (scale * abs(tbl[distal] - tbl[mesial])
                    if scale is not None else None)
        ratio = (available / expected) if expected and expected > 1e-6 else None
        if ratio is None:
            state = "UNKNOWN"
        elif ratio < SPAN_COMPRESSED_RATIO:
            state = "COMPRESSED"
        elif ratio > SPAN_WIDE_RATIO:
            state = "WIDE"
        else:
            state = "NORMAL"
        detail = {
            "NORMAL": "可用跨度与弓比例尺一致，间隙可容纳该位修复体",
            "COMPRESSED": "邻牙漂移/倾斜导致间隙变窄，修复前需评估正畸或调改",
            "WIDE": "间隙过宽，提示邻牙缺失或远中漂移，需复核缺牙数",
            "UNKNOWN": "弓比例尺样本不足，跨度仅作参考",
        }[state]
        out[fdi] = GapSpan(fdi=fdi, state=state, mesial_fdi=mesial,
                           distal_fdi=distal,
                           available_mm=round(available, 2),
                           expected_mm=(round(expected, 2)
                                        if expected is not None else None),
                           ratio=(round(ratio, 3) if ratio is not None else None),
                           neighbor_tilt_deg=tilt,
                           tilt_state=_tilt_state(tilt), detail=detail)
    return out
