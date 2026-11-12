# -*- coding: utf-8 -*-
"""缺牙分析流水线（07 设计书 §3 步 1-11 的 v1 网格入口实现）。

数据来源与独立性声明（计划书 §6.1 + RE0-MODEL-PRIORITY-001）：
  - 候选来源 v1：分割产物逐牙 STL 质心（**只读引用**，作为证据 E1；
    分割失败/缺失产物时该证据记 0 并如实标注，不阻断其它证据路）；
  - 原始网格（data/raw OBJ）进入本模块的几何证据（弓曲线、牙槽嵴）
    在 v2 接入——当前版本证据缺失时输出 UNDETERMINED，不伪造；
  - 所有证据带 source 字段，报告含 model_registry（可追溯）。

输出：analysis dict（07 §6 schema），可直接序列化为
output/<sample>/missing/<task_id>/missing_analysis.json。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .arch import SLOT_T, ToothCandidate, match_slots
from .engine import SlotContext, decide_fdi
from .states import (
    ANALYSIS_SCHEMA_VERSION,
    SUPPORTED_FDI,
    WISDOM_FDI,
    ToothEvidence,
    ToothFinding,
    ToothState,
)

__all__ = ["AnalysisInput", "run_analysis", "load_tooth_centroids"]

# 槽位间距容差：邻间隙/标准间距低于该值视为"无间隙"（邻牙漂移）
NO_GAP_RATIO = 0.55


@dataclass(frozen=True)
class AnalysisInput:
    """一次缺牙分析的输入快照。"""

    sample_id: str
    jaw: str                                # lower / upper
    tooth_centroids: dict[int, list[float]]  # fdi → [x,y,z]（来自逐牙 STL，可空）
    product_dir: str | None = None          # 分割产物目录（只读 E1 引用）
    product_manifest_sha: str | None = None
    raw_mesh_path: str | None = None        # 原始网格（骨证据 E2 测量对象）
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


def _fit_arch_t(centroids: dict[int, list[float]]) -> dict[int, float]:
    """用检出牙位自身标定弓参数：对每颗检出牙，以其 FDI 模板 t 作为该
    质心的 t（v1 自洽标定；v2 改为从网格点云 RANSAC 拟合弓曲线后投影）。"""
    return {fdi: SLOT_T[fdi] for fdi in centroids if fdi in SLOT_T}


def fit_arch_curve_3d(centroids: dict[int, list[float]],
                      t_map: dict[int, float],
                      ) -> dict | None:
    """§7.2 缺牙位置估计基座：由检出牙质心 ↔ 槽位 t 最小二乘拟合
    三维弓曲线（每坐标二次多项式）。

    返回 {coef: {x:[a,b,c],y:...,z:...}, residual_mm, n_points}
    点数 < 4 或拟合失败时返回 None（调用方不得强行投影——§7.4）。
    """
    if len(centroids) < 4:
        return None
    ts = np.array([t_map[f] for f in sorted(centroids)], dtype=float)
    pts = np.array([centroids[f] for f in sorted(centroids)], dtype=float)
    A = np.stack([ts ** 2, ts, np.ones_like(ts)], axis=1)
    coef, *_ = np.linalg.lstsq(A, pts, rcond=None)   # (3 坐标 × 3 系数)
    resid = float(np.sqrt(np.mean(np.sum((A @ coef - pts) ** 2, axis=1))))
    return {
        "coef": {"x": coef[0].tolist(), "y": coef[1].tolist(),
                 "z": coef[2].tolist()},
        "residual_mm": round(resid, 3),
        "n_points": int(len(centroids)),
    }


def curve_point(curve: dict, t: float) -> list[float] | None:
    """弓曲线上取点（缺牙位空间估计）。"""
    if not curve:
        return None
    c = curve["coef"]
    return [round(a * t * t + b * t + c_, 3)
            for a, b, c_ in zip(c["x"], c["y"], c["z"])]


def _neighbor_gap_ratio(fdi: int, matched: dict[int, ToothCandidate]) -> float:
    """该位两侧最近已配槽位的间距 / 模板标准间距（E3 原始量）。

    返回 1.0 表示间隙正常；< NO_GAP_RATIO 表示邻牙漂移挤压（先天缺失倾向）。
    """
    t = SLOT_T[fdi]
    side = [f for f in SLOT_T if (f // 10) == (fdi // 10)]
    same_side = sorted((f for f in side if f != fdi), key=lambda f: abs(SLOT_T[f] - t))
    inner = next((f for f in same_side
                  if (SLOT_T[f] - t) * (-1 if t < 0 else 1) < 0
                  or abs(SLOT_T[f]) < abs(t)), None)
    near = [f for f in same_side if f in matched]
    if not near:
        return 1.0
    # 取近中侧（朝中线）已配邻位：先天缺牙时近中邻牙近中漂移
    center_side = [f for f in near if abs(SLOT_T[f]) < abs(t)]
    ref = center_side[0] if center_side else near[0]
    actual = abs(SLOT_T[ref] - t)
    # 模板标准间距：该位到最近邻模板位的距离
    others = [f for f in side if f != fdi]
    standard = min(abs(SLOT_T[f] - t) for f in others)
    return actual / standard if standard > 1e-6 else 1.0


def run_analysis(inp: AnalysisInput) -> dict:
    """执行完整分析 → 报告 dict。"""
    # 步 4 候选（v1 = 分割产物质心，E1 只读引用）
    centroids = inp.tooth_centroids or {}
    arch_t_map = _fit_arch_t(centroids)
    candidates = [
        ToothCandidate(arch_t=arch_t_map[fdi], size=1.0,
                       source=f"seg_products_e1:{inp.sample_id}",
                       segmentation_ref=f"tooth_{fdi}")
        for fdi in sorted(arch_t_map)
    ]
    # 步 7 匹配
    matched, unmatched = match_slots(candidates)

    # §7.2 三维弓曲线拟合（缺位空间估计基座；点数不足时 None→不投影）
    curve = fit_arch_curve_3d(centroids, arch_t_map)

    # 步 8 连续缺位集合
    gap_slots = sorted(set(SUPPORTED_FDI) - set(matched))
    gaps_by_dist = {f: [g for g in gap_slots
                        if g != f and abs(SLOT_T[g] - SLOT_T[f]) < 0.25]
                    for f in gap_slots}

    # §10-E2 骨证据：原始网格在位时测量缺位嵴顶深度（与分割完全独立——
    # 只读 manifest.input.path 指向的原始上传网格）
    mesh_evidence: dict[int, list[ToothEvidence]] = {}
    if inp.raw_mesh_path and gap_slots and centroids and curve:
        try:
            import trimesh
            from .mesh_evidence import bone_evidence_for_gap, ridge_profile
            raw = trimesh.load(inp.raw_mesh_path, process=False)
            curve_xy = {f"{t:.4f}": tuple(curve_point(curve, t)[:2])
                        for t in SLOT_T.values()}
            ridge = ridge_profile(raw, curve_xy, half_width_mm=5.0)
            for fdi in gap_slots:
                ev = bone_evidence_for_gap(fdi, ridge, list(matched))
                if ev:
                    mesh_evidence[fdi] = [ToothEvidence(
                        kind="bone", value=ev[0],
                        source="mesh_ridge_v2:raw_mesh", detail=ev[1])]
        except Exception:                   # noqa: BLE001 — 骨证据失败不阻断
            mesh_evidence = {}

    findings: list[ToothFinding] = []
    for fdi in sorted(set(SUPPORTED_FDI) | set(WISDOM_FDI)):
        evidence: list[ToothEvidence] = []
        ctx = SlotContext(fdi=fdi, jaw=inp.jaw,
                          matched_candidate=matched.get(fdi),
                          neighbor_gaps=tuple(gaps_by_dist.get(fdi, ())),
                          arch_t=SLOT_T.get(fdi))
        if fdi in WISDOM_FDI:
            pass                                    # R0 处理；v2 阻生分支
        elif fdi in matched:
            evidence.append(ToothEvidence(
                kind="instance", value=0.95, source="seg_products_e1",
                detail=f"分割产物 tooth_{fdi} 质心匹配槽位（辅助证据，"
                       f"分割来源 sha={ (inp.product_manifest_sha or 'n/a')[:12] }）"))
            evidence.append(ToothEvidence(kind="bone", value=1.0,
                                          source="inferred_from_instance",
                                          detail="存在牙实例 → 骨证据间接成立"))
        else:
            # 未匹配：E1 记 0（注意语义：分割未检出 ≠ 缺牙，仅是证据之一）
            evidence.append(ToothEvidence(
                kind="instance", value=0.0, source="seg_products_e1",
                detail="分割产物无该牙位实例（可能为缺牙/漏检/阻生/视野外）"))
            # E3 弓残差 v1：邻间隙比（需要两侧有已配邻位才可信）
            ratio = _neighbor_gap_ratio(fdi, matched)
            evidence.append(ToothEvidence(
                kind="arch_residual",
                value=1.0 if ratio >= 1.0 else round(max(0.0, ratio), 3),
                source="slot_geometry_v1",
                detail=f"邻间隙/标准间距 = {ratio:.2f}"
                       + ("（近中漂移：先天缺牙倾向线索）" if ratio < NO_GAP_RATIO else "")))
            # 骨/修复体/阻生证据 v1 不可用 → 如实标注（R8 兜底）
            evidence.append(ToothEvidence(
                kind="bone", value=0.5, source="unavailable_v1",
                detail="网格骨形态证据 v2 接入；当前不可用，按 UNDETERMINED 兜底"))
        overrides = {**(mesh_evidence or {}), **(inp.extra_evidence or {})}
        if fdi in overrides:
            extra = list(overrides[fdi])
            extra_kinds = {e.kind for e in extra}
            # v2 证据按 kind 覆盖 v1 占位/推导项（后到者权威）
            evidence = [e for e in evidence if e.kind not in extra_kinds]
            evidence.extend(extra)

        result = decide_fdi(ctx, evidence)
        findings.append(result.finding)

    finding_dicts = [f.to_dict() for f in findings]
    # §7.2：缺位估计补三维坐标（弓曲线插值 ≠ 真实缺牙中心，注明方法）
    if curve is not None:
        for d, ctx_fdi in zip(finding_dicts,
                              [f.fdi for f in findings]):
            pe = d.get("position_estimate")
            if pe and pe.get("arch_t") is not None:
                pe["center_mm"] = curve_point(curve, pe["arch_t"])

    arch_samples = ([{"t": round(t, 4), "p": curve_point(curve, t)}
                     for t in np.linspace(-1, 1, 21)] if curve else [])
    summary_states = {}
    for f in findings:
        summary_states[f.state.value] = summary_states.get(f.state.value, 0) + 1
    return {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "sample_id": inp.sample_id,
        "jaw": inp.jaw,
        "model_registry": [{
            "name": "RE.0 14类 U-Net（自研）",
            "source": "RE0_SELF_TRAINED",
            "version": (inp.product_manifest_sha or "")[:16] or "unrecorded",
            "evidence_roles": ["E1_instance"],
        }],
        "findings": finding_dicts,
        "arch_curve": {"fit": curve,
                       "samples": arch_samples,
                       "note": "最小二乘二次拟合（检出牙质心↔槽位t）；"
                               "缺牙位 center_mm 为插值估计，非真实缺牙中心"},
        "scan_coverage": {"z_range": list(inp.scan_z_range) if inp.scan_z_range else None,
                          "method": "v2_pending"},
        "summary": {"state_counts": summary_states,
                    "unmatched_candidates": [
                        {"arch_t": round(c.arch_t, 4), "source": c.source}
                        for c in unmatched]},
        "warnings": [
            "v1 证据链：骨形态/修复体/阻生证据未接入——缺牙类结论受限，"
            "UNDETERMINED 占比预期偏高（诚实优先）"
        ] if gap_slots else [],
    }


def save_report(report: dict, out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "missing_analysis.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path
