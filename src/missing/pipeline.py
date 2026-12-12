# -*- coding: utf-8 -*-
"""缺牙分析流水线（07 设计书 §3 步 1-11 的 v1 网格入口实现）。

数据来源与独立性声明（计划书 §6.1 + RE0-MODEL-PRIORITY-001）：
  - 候选来源 v1：分割产物逐牙 STL 质心（**只读引用**，作为证据 E1；
    分割失败/缺失产物时该证据记 0 并如实标注，不阻断其它证据路）；
  - 原始网格（manifest.input.path，只读）进入本模块的几何证据：
    E2 牙槽嵴（mesh_evidence v2）/ E6 扫描覆盖（R1 视野外）；
  - E5 阻生线索：检出牙质心对弓曲线的留一（LOO）偏移，纯几何近似，
    口扫无法确认骨内埋伏，只作 R2 线索并建议人工/影像复核；
  - E8 对称性：二段决策——先出各位证据，再以对侧同名位证据状态
    回填 SlotContext.symmetric_state（R5/R7 生效的前提）；
  - 所有证据带 source 字段，报告含 model_registry（可追溯）。

输出：analysis dict（07 §6 schema），可直接序列化为
output/<sample>/missing/<task_id>/missing_analysis.json。
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .arch import SLOT_T, ToothCandidate, match_slots, slot_table
from .engine import SlotContext, decide_fdi
from .span import measure_gap_spans
from .states import (
    ANALYSIS_SCHEMA_VERSION,
    get_supported_fdi,
    get_wisdom_fdi,
    ToothEvidence,
    ToothFinding,
    ToothState,
)

__all__ = ["AnalysisInput", "PhaseEmit", "run_analysis", "load_tooth_centroids"]

# P7：可选阶段事件发射器。只在已经真实发生的阶段边界调用，
# 不改变任何医学计算、阈值或结论；emit 为 None 时行为与历史版本完全一致。
PhaseEmit = Callable[[str, str, str], None]   # (event_type, step_id, detail)

# 槽位间距容差：邻间隙/标准间距低于该值视为"无间隙"（邻牙漂移）
NO_GAP_RATIO = 0.55

# E5 阻生偏移阈值（mm）：检出牙质心对弓曲线（留一拟合）的偏离。
# ≥ IMPACT_OFFSET_MM 产生 impacted 证据（0.6 起，R2 激活线），
# ≥ IMPACT_STRONG_MM 达 0.85。口扫无骨信息，只作线索不作确认。
IMPACT_OFFSET_MM = 4.0
IMPACT_STRONG_MM = 8.0

# E6 扫描覆盖阈值（mm）：缺位槽位点距原始网格最近顶点超过该值，
# 视为该位不在扫描覆盖内（R1 OUT_OF_SCAN），不判缺失。
GAP_COVER_MM = 12.0

_MAX_KDTREE_POINTS = 30000  # 原始网格顶点子采样上限（覆盖测量用）


@dataclass(frozen=True)
class AnalysisInput:
    """一次缺牙分析的输入快照。"""

    sample_id: str
    jaw: str                                # lower / upper
    tooth_centroids: dict[int, list[float]]  # fdi → [x,y,z]（来自逐牙 STL，可空）
    product_dir: str | None = None          # 分割产物目录（只读 E1 引用）
    product_manifest_sha: str | None = None
    raw_mesh_path: str | None = None        # 原始网格（E2 骨证据 / E6 覆盖测量对象）
    scan_z_range: tuple[float, float] | None = None  # 原始数据包围盒 z（视野推断 v2）
    extra_evidence: dict[int, list[ToothEvidence]] | None = None  # 体/骨证据（v2）


def load_tooth_centroids(product_dir: str | Path) -> dict[int, list[float]]:
    """从分割产物读逐牙 STL 质心（只读；STL 缺失/损坏时跳过该牙位）。"""
    import trimesh

    pdir = Path(product_dir)
    out: dict[int, list[float]] = {}
    for stl in sorted(pdir.glob("tooth_*.stl")):
        try:
            fdi = int(stl.stem.split("_")[1])
        except (IndexError, ValueError):
            continue
        try:
            mesh = trimesh.load(str(stl), process=False)
        except Exception:                  # noqa: BLE001 — 单牙损坏不阻断分析
            continue
        if mesh is None or len(mesh.vertices) == 0:
            continue
        center = mesh.bounding_box.centroid
        out[fdi] = [float(center[0]), float(center[1]), float(center[2])]
    return out


def load_tooth_meshes(product_dir: str | Path) -> dict[int, np.ndarray]:
    """从分割产物读逐牙顶点（只读；用于邻牙倾斜角量化，失败跳过该牙）。"""
    import trimesh

    pdir = Path(product_dir)
    out: dict[int, np.ndarray] = {}
    for stl in sorted(pdir.glob("tooth_*.stl")):
        try:
            fdi = int(stl.stem.split("_")[1])
        except (IndexError, ValueError):
            continue
        try:
            mesh = trimesh.load(str(stl), process=False)
            verts = np.asarray(mesh.vertices, dtype=float)
        except Exception:                  # noqa: BLE001
            continue
        if len(verts):
            out[fdi] = verts
    return out


def _fit_arch_t(centroids: dict[int, list[float]],
                slots: dict[int, float]) -> dict[int, float]:
    """用检出牙位自身标定弓参数：对每颗检出牙，以其 FDI 模板 t 作为该
    质心的 t（v1 自洽标定；v2 改为从网格点云 RANSAC 拟合弓曲线后投影）。"""
    return {fdi: slots[fdi] for fdi in centroids if fdi in slots}


def fit_arch_curve_3d(centroids: dict[int, list[float]],
                      t_map: dict[int, float],
                      exclude: int | None = None,
                      ) -> dict | None:
    """§7.2 缺牙位置估计基座：由检出牙质心 ↔ 槽位 t 最小二乘拟合
    三维弓曲线（每坐标二次多项式）。

    exclude：留一模式——拟合时剔除该 FDI（E5 偏移测量用，避免离群点
    把曲线拉向自己而掩盖真实偏移）。
    返回 {coef: {x:[a,b,c],y:...,z:...}, residual_mm, n_points}
    点数 < 4 或拟合失败时返回 None（调用方不得强行投影——§7.4）。
    """
    fdias = [f for f in sorted(centroids) if f != exclude and f in t_map]
    if len(fdias) < 4:
        return None
    ts = np.array([t_map[f] for f in fdias], dtype=float)
    pts = np.array([centroids[f] for f in fdias], dtype=float)
    A = np.stack([ts ** 2, ts, np.ones_like(ts)], axis=1)
    coef, *_ = np.linalg.lstsq(A, pts, rcond=None)   # (3 坐标 × 3 系数)
    resid = float(np.sqrt(np.mean(np.sum((A @ coef - pts) ** 2, axis=1))))
    return {
        "coef": {"x": coef[0].tolist(), "y": coef[1].tolist(),
                 "z": coef[2].tolist()},
        "residual_mm": round(resid, 3),
        "n_points": int(len(fdias)),
    }


def curve_point(curve: dict, t: float) -> list[float] | None:
    """弓曲线上取点（缺牙位空间估计）。

    coef 布局（np.linalg.lstsq 输出原样）：行=基函数 [t², t, 1] 系数、
    列=坐标 (x,y,z)，即 coef[i][k] = 基 i 对坐标 k 的系数。
    zip 三行恰好把布局转置回 (坐标 k 的 [a,b,c]) ——逐坐标求值，
    结果为 [x(t), y(t), z(t)]。该求值方式经 test_curve_point_correctness
    回归锁定（v1.1 审计曾误判此处有 bug，人工验证系误诊后回滚）。
    """
    if not curve:
        return None
    c = curve["coef"]
    return [round(a * t * t + b * t + c_, 3)
            for a, b, c_ in zip(c["x"], c["y"], c["z"])]


def _neighbor_gap_ratio(fdi: int, matched: dict[int, ToothCandidate],
                        slots: dict[int, float]) -> float:
    """该位两侧最近已配槽位的间距 / 模板标准间距（E3 原始量）。

    返回 1.0 表示间隙正常；< NO_GAP_RATIO 表示邻牙漂移挤压（先天缺失倾向）。
    """
    t = slots[fdi]
    side = [f for f in slots if (f // 10) == (fdi // 10)]
    same_side = sorted((f for f in side if f != fdi), key=lambda f: abs(slots[f] - t))
    inner = next((f for f in same_side
                  if (slots[f] - t) * (-1 if t < 0 else 1) < 0
                  or abs(slots[f]) < abs(t)), None)
    near = [f for f in same_side if f in matched]
    if not near:
        return 1.0
    # 取近中侧（朝中线）已配邻位：先天缺牙时近中邻牙近中漂移
    center_side = [f for f in near if abs(slots[f]) < abs(t)]
    ref = center_side[0] if center_side else near[0]
    actual = abs(slots[ref] - t)
    # 模板标准间距：该位到最近邻模板位的距离
    others = [f for f in side if f != fdi]
    standard = min(abs(slots[f] - t) for f in others)
    return actual / standard if standard > 1e-6 else 1.0


def _contralateral(fdi: int) -> int | None:
    """对侧同名位（1↔2 / 3↔4 象限互换；智齿不在体系内返回 None）。"""
    q, rest = divmod(fdi, 10)
    pair_q = {1: 2, 2: 1, 3: 4, 4: 3}.get(q)
    return pair_q * 10 + rest if pair_q else None


def _measure_gap_coverage(raw_mesh_path: str, curve: dict,
                          gap_slots: list[int],
                          slots: dict[int, float]) -> dict[int, float]:
    """E6：缺位槽位曲线点到原始网格最近顶点的距离（mm）。

    只读原始网格；顶点 > 上限时均匀子采样。失败返回 {}（不伪造覆盖结论）。
    """
    try:
        import trimesh
        from scipy.spatial import cKDTree
        raw = trimesh.load(raw_mesh_path, process=False)
        verts = np.asarray(raw.vertices)
        if len(verts) == 0:
            return {}
        if len(verts) > _MAX_KDTREE_POINTS:
            idx = np.linspace(0, len(verts) - 1, _MAX_KDTREE_POINTS).astype(int)
            verts = verts[idx]
        tree = cKDTree(verts)
        out: dict[int, float] = {}
        for fdi in gap_slots:
            pt = curve_point(curve, slots[fdi])
            if pt is None:
                continue
            dist, _ = tree.query(np.asarray(pt, dtype=float))
            out[fdi] = float(dist)
        return out
    except Exception:                       # noqa: BLE001 — 覆盖测量失败不阻断
        return {}


def _impacted_offsets(centroids: dict[int, list[float]],
                      t_map: dict[int, float]) -> dict[int, ToothEvidence]:
    """E5：检出牙质心偏离弓曲线（逐牙留一拟合）的几何线索。

    口扫无法确认骨内埋伏——只有**法向主导**（弓外移位）的强离群才给
    R2 级证据（≥0.6，可触发 IMPACTED_OR_UNERUPTED）；切向主导的位移
    是**邻位缺失后漂移/拥挤**的典型形态（真实病例 01346914 的 37 号
    实测切向 26.7mm/法向 10.0mm），降级为信息性证据（<0.6，不改变
    PRESENT 结论），提示人工复核。

    判定口径（v1.1 真实数据校准）：真实牙弓不是二次曲线，绝对阈值会
    大面积误报，因此用本弓残差分布的稳健分位（median+3×1.4826×MAD）
    定阈值，检出牙 < 6 颗时退回绝对下限。
    """
    if len(centroids) < 5:
        return {}
    meas: dict[int, tuple[float, float, float]] = {}   # fdi → (offset, tangent, normal)
    for fdi in centroids:
        if fdi not in t_map:
            continue
        loo_curve = fit_arch_curve_3d(centroids, t_map, exclude=fdi)
        if loo_curve is None:
            continue
        t0 = t_map[fdi]
        p0 = np.asarray(curve_point(loo_curve, t0), dtype=float)
        c = np.asarray(centroids[fdi], dtype=float)
        # 曲线网格投影：模板位→最近点（切向漂移）与到曲线距离（法向弓外）
        ts = np.linspace(-1.2, 1.2, 240)
        pts = np.array([curve_point(loo_curve, t) for t in ts], dtype=float)
        j = int(np.argmin(np.linalg.norm(pts - c, axis=1)))
        tangential = float(np.linalg.norm(pts[j] - p0))
        normal = float(np.linalg.norm(c - pts[j]))
        meas[fdi] = (float(np.linalg.norm(c - p0)), tangential, normal)
    if len(meas) < 5:
        return {}
    normals = np.array(sorted(m[2] for m in meas.values()))
    med = float(np.median(normals))
    mad = float(np.median(np.abs(normals - med)))
    rel_thr = med + 3.0 * 1.4826 * mad
    thr = max(IMPACT_OFFSET_MM, rel_thr) if len(meas) >= 6 else IMPACT_OFFSET_MM
    strong_thr = max(IMPACT_STRONG_MM, med + 6.0 * 1.4826 * mad)
    out: dict[int, ToothEvidence] = {}
    for fdi, (off, tangential, normal) in meas.items():
        if off < thr:
            continue
        if normal >= thr and normal > tangential:
            # 法向主导：弓外移位 → R2 级阻生线索
            span = max(strong_thr - thr, 1e-6)
            value = 0.6 + 0.25 * min((normal - thr) / span, 1.0)
            out[fdi] = ToothEvidence(
                kind="impacted", value=round(value, 3),
                source="arch_offset_loo_v1",
                detail=f"检出牙偏离弓曲线（法向 {normal:.1f}mm/切向 {tangential:.1f}mm，"
                       f"法向主导）——弓外牙/阻生几何线索，口扫无法确认骨内，"
                       f"建议影像/人工复核")
        else:
            # 切向主导：邻位缺失后漂移/拥挤形态，不改存在性结论
            out[fdi] = ToothEvidence(
                kind="impacted", value=0.45,
                source="arch_offset_loo_v1",
                detail=f"检出牙沿弓线位移（切向 {tangential:.1f}mm/法向 {normal:.1f}mm，"
                       f"切向主导）——邻位缺失后漂移或拥挤形态，非阻生线索；"
                       f"存在性不受影响，建议人工确认牙位")
    return out


def run_analysis(inp: AnalysisInput, emit: PhaseEmit | None = None) -> dict:
    """执行完整分析 → 报告 dict。

    ``emit`` 只播报真实阶段边界（见 P7 审计），算法仍是批量输出，
    绝不伪造逐牙位进度。
    """
    def _phase(step_id: str, detail: str) -> None:
        if emit:
            emit("step_started", step_id, detail)

    def _done(step_id: str, detail: str) -> None:
        if emit:
            emit("step_succeeded", step_id, detail)

    # 颌位感知槽位表（v1.1 上颌 11-27；下颌契约不变）
    _phase("prepare_slots", f"{inp.jaw} 槽位表准备中")
    slots = slot_table(inp.jaw)
    supported = get_supported_fdi(inp.jaw)
    wisdom = get_wisdom_fdi(inp.jaw)
    # 步 4 候选（v1 = 分割产物质心，E1 只读引用）
    centroids = inp.tooth_centroids or {}
    arch_t_map = _fit_arch_t(centroids, slots)
    candidates = [
        ToothCandidate(arch_t=arch_t_map[fdi], size=1.0,
                       source=f"seg_products_e1:{inp.sample_id}",
                       segmentation_ref=f"tooth_{fdi}")
        for fdi in sorted(arch_t_map)
    ]
    _done("prepare_slots", f"槽位 {len(slots)} 个，分割候选 {len(candidates)} 个")

    # 步 7 匹配
    _phase("slot_matching", "分割候选与 FDI 槽位匹配中")
    matched, unmatched = match_slots(candidates, slots=slots)
    _done("slot_matching", f"匹配 {len(matched)} 位，未匹配 {len(unmatched)} 位")

    # §7.2 三维弓曲线拟合（缺位空间估计基座；点数不足时 None→不投影）
    _phase("arch_curve", "三维弓曲线拟合中")
    curve = fit_arch_curve_3d(centroids, arch_t_map)
    _done("arch_curve", "弓曲线拟合完成" if curve is not None else "点数不足，跳过弓曲线")

    # 步 8 连续缺位集合
    gap_slots = sorted(set(supported) - set(matched))
    gaps_by_dist = {f: [g for g in gap_slots
                        if g != f and abs(slots[g] - slots[f]) < 0.25]
                    for f in gap_slots}

    # §10-E2 骨证据：原始网格在位时测量缺位嵴顶深度（与分割完全独立——
    # 只读 manifest.input.path 指向的原始上传网格）
    mesh_evidence: dict[int, list[ToothEvidence]] = {}
    mesh_evidence_errors: list[str] = []
    _phase("bone_evidence", f"原始网格嵴顶证据测量中（{len(gap_slots)} 个缺位槽位）")
    if inp.raw_mesh_path and gap_slots and centroids and curve:
        try:
            from .mesh_evidence import bone_evidence_for_gap, ridge_profile
            import trimesh
            raw = trimesh.load(inp.raw_mesh_path, process=False)
            curve_xy = {f"{t:.4f}": tuple(curve_point(curve, t)[:2])
                        for t in slots.values()}
            ridge = ridge_profile(raw, curve_xy, half_width_mm=5.0)
            for fdi in gap_slots:
                ev = bone_evidence_for_gap(fdi, ridge, list(matched), slots=slots)
                if ev:
                    mesh_evidence[fdi] = [ToothEvidence(
                        kind="bone", value=ev[0],
                        source="mesh_ridge_v2:raw_mesh", detail=ev[1])]
        except Exception as exc:            # noqa: BLE001 — 骨证据失败不阻断
            # 但必须留痕(P4 教训:裸 except 曾把上颌 KeyError 静默吞掉两轮)
            mesh_evidence = {}
            mesh_evidence_errors.append(f"{type(exc).__name__}: {exc}")

    _done("bone_evidence",
          f"{len(mesh_evidence)} 个缺位取得嵴顶证据" + (
              f"；异常：{mesh_evidence_errors[0]}" if mesh_evidence_errors else ""))
    if mesh_evidence_errors:
        e2_error_note = f"E2 骨证据测量异常(已兜底为不可用): {mesh_evidence_errors[0]}"
    else:
        e2_error_note = None

    # E6 扫描覆盖：缺位槽位距原始网格的距离（覆盖外 → R1 OUT_OF_SCAN）
    gap_cover_mm: dict[int, float] = {}
    _phase("scan_coverage", "原始网格扫描覆盖测量中")
    if inp.raw_mesh_path and gap_slots and curve:
        gap_cover_mm = _measure_gap_coverage(inp.raw_mesh_path, curve,
                                             gap_slots, slots)
    _done("scan_coverage", f"{len(gap_cover_mm)} 个缺位槽位完成覆盖测量")

    # E5 阻生偏移：全弓留一拟合逐牙测偏移（稳健离群口径，一次算全弓）
    _phase("impacted_offset", "检出牙弓线偏移计算中")
    impacted_map = _impacted_offsets(centroids, arch_t_map)
    _done("impacted_offset", f"{len(impacted_map)} 颗检出牙完成偏移计算")

    # ── 第一段：逐位构造证据（不含对称性；对称性需全位证据先行）──
    _phase("evidence_fusion", "逐牙位证据构造中（仍为批量计算，无逐牙进度）")
    evidence_map: dict[int, list[ToothEvidence]] = {}
    for fdi in sorted(set(supported) | set(wisdom)):
        evidence: list[ToothEvidence] = []
        if fdi in wisdom:
            evidence_map[fdi] = evidence    # R0 处理；阻生命中走 R2
            continue
        if fdi in matched:
            evidence.append(ToothEvidence(
                kind="instance", value=0.95, source="seg_products_e1",
                detail=f"分割产物 tooth_{fdi} 质心匹配槽位（辅助证据，"
                       f"分割来源 sha={ (inp.product_manifest_sha or 'n/a')[:12] }）"))
            evidence.append(ToothEvidence(kind="bone", value=1.0,
                                          source="inferred_from_instance",
                                          detail="存在牙实例 → 骨证据间接成立"))
            imp = impacted_map.get(fdi)
            if imp is not None:
                evidence.append(imp)
        else:
            # 未匹配：E1 记 0（注意语义：分割未检出 ≠ 缺牙，仅是证据之一）
            evidence.append(ToothEvidence(
                kind="instance", value=0.0, source="seg_products_e1",
                detail="分割产物无该牙位实例（可能为缺牙/漏检/阻生/视野外）"))
            # E3 弓残差 v1：邻间隙比（需要两侧有已配邻位才可信）
            ratio = _neighbor_gap_ratio(fdi, matched, slots)
            evidence.append(ToothEvidence(
                kind="arch_residual",
                value=1.0 if ratio >= 1.0 else round(max(0.0, ratio), 3),
                source="slot_geometry_v1",
                detail=f"邻间隙/标准间距 = {ratio:.2f}"
                       + ("（近中漂移：先天缺牙倾向线索）" if ratio < NO_GAP_RATIO else "")))
            # 骨证据 v2 可用则覆盖，否则占位（R8 兜底）
            evidence.append(ToothEvidence(
                kind="bone", value=0.5, source="unavailable_v1",
                detail="网格骨形态证据 v2 接入；当前不可用，按 UNDETERMINED 兜底"))
            if fdi in gap_cover_mm and gap_cover_mm[fdi] > GAP_COVER_MM:
                evidence.append(ToothEvidence(
                    kind="fov", value=0.5, source="raw_mesh_coverage_v1",
                    detail=f"缺位槽位距原始网格最近顶点 {gap_cover_mm[fdi]:.1f}mm"
                           f"（>{GAP_COVER_MM:.0f}mm）——该位不在扫描覆盖内"))
        overrides = {**(mesh_evidence or {}), **(inp.extra_evidence or {})}
        if fdi in overrides:
            extra = list(overrides[fdi])
            extra_kinds = {e.kind for e in extra}
            # v2 证据按 kind 覆盖 v1 占位/推导项（后到者权威）
            evidence = [e for e in evidence if e.kind not in extra_kinds]
            evidence.extend(extra)
        evidence_map[fdi] = evidence

    def _bone_missing(f: int) -> bool:
        return any(e.kind == "bone" and e.value <= 0.35 for e in evidence_map.get(f, ()))

    def _sym_state(f: int) -> str:
        """对侧同名位状态词（R5/R7 门控）：PRESENT / MISSING / ""(未知)。"""
        contra = _contralateral(f)
        if contra is None or contra not in evidence_map:
            return ""
        if contra in matched:
            return "PRESENT"
        if contra in gap_slots and _bone_missing(contra):
            return "MISSING"
        return ""

    _done("evidence_fusion", f"{len(evidence_map)} 个牙位证据已构造")

    # ── 第二段：带对称性上下文出决策 ──
    _phase("decision_report", "对称性决策与报告组装中")
    results = []
    for fdi in sorted(set(supported) | set(wisdom)):
        coverage_mm = gap_cover_mm.get(fdi)
        in_scan_coverage = (None if coverage_mm is None
                            else bool(coverage_mm <= GAP_COVER_MM))
        ctx = SlotContext(fdi=fdi, jaw=inp.jaw,
                          matched_candidate=matched.get(fdi),
                          neighbor_gaps=tuple(gaps_by_dist.get(fdi, ())),
                          arch_t=slots.get(fdi),
                          symmetric_state=_sym_state(fdi),
                          out_of_scan=bool(gap_cover_mm.get(fdi, 0) > GAP_COVER_MM),
                          in_scan_coverage=in_scan_coverage)
        results.append(decide_fdi(ctx, evidence_map[fdi]))

    finding_dicts = [f.finding.to_dict() for f in results]
    for d, r in zip(finding_dicts, results):
        d["rule"] = r.rule                 # 决策规则号进报告（评测/追溯用）
    # §7.2：缺位估计补三维坐标（弓曲线插值 ≠ 真实缺牙中心，注明方法）
    if curve is not None:
        for d in finding_dicts:
            pe = d.get("position_estimate")
            if pe and pe.get("arch_t") is not None:
                pe["center_mm"] = curve_point(curve, pe["arch_t"])

    # §7.3：近远中可用跨度 + 邻牙倾斜角（观测量；单牙网格可选）
    _phase("span_measurement", "缺位跨度与邻牙倾斜角量化中")
    tooth_meshes = load_tooth_meshes(inp.product_dir) if inp.product_dir else None
    spans = measure_gap_spans(centroids, gap_slots,
                              matched_fdis=list(matched), jaw=inp.jaw,
                              tooth_meshes=tooth_meshes)
    span_dicts = {fdi: s.to_dict() for fdi, s in spans.items()}
    for d in finding_dicts:
        span = span_dicts.get(d["fdi"])
        if span is not None:
            d["span"] = span
    _done("span_measurement",
          f"{len(span_dicts)} 个缺位完成跨度量化"
          + ("（含邻牙倾斜角）" if tooth_meshes else "（无单牙网格，倾斜角 UNVERIFIED）"))

    arch_samples = ([{"t": round(t, 4), "p": curve_point(curve, t)}
                     for t in np.linspace(-1, 1, 21)] if curve else [])
    summary_states = {}
    for f in results:
        key = f.finding.state.value
        summary_states[key] = summary_states.get(key, 0) + 1
    _done("decision_report", f"{len(results)} 个牙位结论已生成（批量完成）")
    return {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "sample_id": inp.sample_id,
        "jaw": inp.jaw,
        "model_registry": [{
            "name": "RE.0 14类 U-Net（自研）",
            "source": "RE0_SELF_TRAINED",
            "version": (inp.product_manifest_sha or "")[:16] or "unrecorded",
            "evidence_roles": ["E1_instance", "E2_bone_ridge", "E3_arch_residual",
                               "E5_impact_offset", "E6_fov_coverage", "E8_symmetry"],
        }],
        "findings": finding_dicts,
        "arch_curve": {"fit": curve,
                       "samples": arch_samples,
                       "note": "最小二乘二次拟合（检出牙质心↔槽位t）；"
                               "缺牙位 center_mm 为插值估计，非真实缺牙中心"},
        "spans": {str(fdi): d for fdi, d in sorted(span_dicts.items())},
        "span_summary": {
            state: sum(1 for s in spans.values() if s.state == state)
            for state in sorted({s.state for s in spans.values()})
        },
        "scan_coverage": {"z_range": list(inp.scan_z_range) if inp.scan_z_range else None,
                          "gap_cover_mm": {str(k): round(v, 1)
                                           for k, v in gap_cover_mm.items()},
                          "threshold_mm": GAP_COVER_MM,
                          "method": "raw_mesh_nearest_vertex_v1"},
        "summary": {"state_counts": summary_states,
                    "unmatched_candidates": [
                        {"arch_t": round(c.arch_t, 4), "source": c.source}
                        for c in unmatched]},
        "warnings": (["证据链限制（v1）：修复体检测器未接入；骨/阻生/视野证据为几何近似"
                      "（口扫无骨内信息）——缺牙类结论受限，UNDETERMINED 预期偏高（诚实优先）"]
                     if gap_slots else [])
                    + (["跨度/倾斜角为几何测量值，不构成临床诊断依据"]
                       if span_dicts else [])
                    + ([e2_error_note] if e2_error_note else []),
    }


def save_report(report: dict, out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "missing_analysis.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path
