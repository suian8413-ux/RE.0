# -*- coding: utf-8 -*-
"""网格骨证据测试：合成牙颌网格上的嵴顶分析（v1.1 形态判别）+ 流水线接线。

几何建模（v1.1）：连续牙龈带（窄 z 展布）+ 在位牙冠盒（全高展布）——
空窝/漏检/邻冠污染三种形态可分，与真实网格同构。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import trimesh  # noqa: E402

from src.missing.arch import SLOT_T  # noqa: E402
from src.missing.mesh_evidence import bone_evidence_for_gap, ridge_profile  # noqa: E402

_PASSED = 0
_FAILED = 0
SCALE = 100.0
GINGIVA_TOP = 6.0     # 牙龈/嵴顶水平
GINGIVA_THICK = 1.5   # 牙龈带厚（空窝展布典型口径）


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def curve_xy_for(spacing: float = SCALE) -> dict[str, tuple[float, float]]:
    return {f"{t:.4f}": (spacing * t, 0.0) for t in SLOT_T.values()}


def build_synthetic_jaw(gaps: set[int], occupied: set[int] = frozenset(),
                        spacing: float = SCALE) -> trimesh.Trimesh:
    """合成牙颌：连续牙龈带 + 在位牙冠盒（或被占据"漏检"位的牙冠盒）。

    spacing：槽位间距基数。SCALE=100 为宽间距（正比于槽位模板）；
    真实牙列密度（8mm 级均匀间距）传 uniform=True 语义——见 build_tight。
    所有体块 subdivide_to_size 细分（trimesh 盒仅 8 顶点，走廊统计需要
    密集顶点才能代表面分布——与真实网格同构）。
    在位牙位冠顶 20mm 渐变；缺牙位只有牙龈带；occupied 位放"漏检牙冠"。
    """
    parts = []
    # 连续牙龈带（沿整弓，厚 GINGIVA_THICK，顶在 GINGIVA_TOP）
    band = trimesh.creation.box(extents=[spacing * 2.4, 10.0, GINGIVA_THICK])
    band.apply_translation([0.0, 0.0, GINGIVA_TOP - GINGIVA_THICK / 2])
    parts.append(band)
    for fdi, t in SLOT_T.items():
        x = spacing * t
        if fdi not in gaps or fdi in occupied:
            h_top = 20.0 - abs(t) * 2.0
            b = trimesh.creation.box(extents=[7.0, 8.0, h_top - GINGIVA_TOP])
            b.apply_translation([x, 0.0, GINGIVA_TOP + (h_top - GINGIVA_TOP) / 2])
            parts.append(b)
    mesh = trimesh.util.concatenate(parts)
    verts, faces = trimesh.remesh.subdivide_to_size(mesh.vertices, mesh.faces,
                                                    max_edge=2.0, max_iter=8)
    return trimesh.Trimesh(vertices=verts, faces=faces)


def build_tight(gaps: set[int], occupied: set[int] = frozenset()) -> tuple:
    """真实牙列密度（8mm 均匀间距直线弓）的紧邻牙颌 + 对应 curve_xy。

    返回 (mesh, curve_xy)——ridge_profile 对曲线形状无假设，直线弓即可
    复现"邻冠紧邻缺隙"的污染形态（真实病例 01346914-36）。
    """
    parts = []
    band = trimesh.creation.box(extents=[8.0 * 14 + 20, 10.0, GINGIVA_THICK])
    band.apply_translation([0.0, 0.0, GINGIVA_TOP - GINGIVA_THICK / 2])
    parts.append(band)
    fdis = sorted(SLOT_T)
    curve_xy = {}
    for i, fdi in enumerate(fdis):
        x = (i - 6.5) * 8.0                      # 8mm 均匀间距，中线在 31/41 之间
        curve_xy[f"{SLOT_T[fdi]:.4f}"] = (x, 0.0)
        if fdi not in gaps or fdi in occupied:
            h_top = 20.0 - abs(SLOT_T[fdi]) * 2.0
            b = trimesh.creation.box(extents=[7.0, 8.0, h_top - GINGIVA_TOP])
            b.apply_translation([x, 0.0, GINGIVA_TOP + (h_top - GINGIVA_TOP) / 2])
            parts.append(b)
    mesh = trimesh.util.concatenate(parts)
    verts, faces = trimesh.remesh.subdivide_to_size(mesh.vertices, mesh.faces,
                                                    max_edge=2.0, max_iter=8)
    return trimesh.Trimesh(vertices=verts, faces=faces), curve_xy


def main() -> int:
    gaps = {36, 46}
    mesh = build_synthetic_jaw(gaps)
    ridge = ridge_profile(mesh, curve_xy_for(), half_width_mm=6.5)
    check("嵴顶测量覆盖 14 槽位（max/med/p10/p90 四元组）",
          len(ridge) == 14 and not any(
              any(np.isnan(v[k]) for k in ("max", "med", "p10", "p90"))
              for v in ridge.values()), str(ridge))

    present = [f for f in SLOT_T if f not in gaps]
    ev = bone_evidence_for_gap(36, ridge, present)
    check("36 拔牙窝（牙龈带，深 12mm+）→ 低证据值(支持缺牙)",
          ev is not None and ev[0] <= 0.2, str(ev))
    check("detail 含拔牙窝形态判定", ev is not None and "拔牙窝形态" in ev[1], str(ev))

    ev46 = bone_evidence_for_gap(46, ridge, present)
    check("46 同样支持缺牙", ev46 is not None and ev46[0] <= 0.2)

    # 反例说明(诚实边界,见验证报告 §E2 校准实验):「漏检牙冠 vs 空拔牙窝」
    # 在真实牙颌上无法用固定几何判据(展布/p90/pmax)可靠区分——
    # 邻冠残余污染与嵴斜坡天然展布都会破坏阈值。当前 E2 只给深度证据:
    # 深度>3mm → 拔牙窝形态(支持缺牙);1-3mm → 存疑(UNDETERMINED);
    # 漏检方向的残余风险由 R5 多条件门控 + 强制人工确认环兜底,
    # 端到端量化待 90 例 Layer B 评测(分割产物就绪后)。
    # 此处锁定的契约:紧邻污染下 med 深度口径仍正确给出拔牙窝判定。

    # 邻冠污染回归：真实牙列密度（8mm 均匀间距）下，邻冠点被邻位排除，
    # 空窝 med 回牙龈水平 → 拔牙窝成立（真实病例 01346914-36 失效形态）
    tight_mesh, tight_curve = build_tight({36})
    ridge_tight = ridge_profile(tight_mesh, tight_curve, half_width_mm=6.0)
    ev_tight = bone_evidence_for_gap(36, ridge_tight,
                                     [f for f in SLOT_T if f != 36])
    check("紧邻牙冠污染下邻位排除 + med 口径仍判拔牙窝（低证据值）",
          ev_tight is not None and ev_tight[0] <= 0.3, str(ev_tight))

    # ── P4 失焦吸附回归：远中磨牙曲线外推失真使槽位点偏离网格 5-12mm
    #    （90 例评测 82/93 个不确定缺位的根因）——走廊扑空时吸附最近顶点
    #    重测，med 回牙龈水平 → 拔牙窝判定恢复。──
    # 36 的槽位点故意偏出网格带(y+12mm:带缘 y=±5,走廊 5mm 扫不到)→ 扑空
    off_curve = {f"{t:.4f}": (SCALE * t, 12.0 if abs(t - SLOT_T[36]) < 1e-9 else 0.0)
                 for t in SLOT_T.values()}
    ridge_nosnap = ridge_profile(mesh, off_curve, half_width_mm=5.0, snap_to_mesh=False)
    check("关闭吸附:扑空槽位保持 nan(诚实不可用)",
          np.isnan(ridge_nosnap[f"{SLOT_T[36]:.4f}"]["med"]),
          str(ridge_nosnap[f"{SLOT_T[36]:.4f}"]))
    ridge_off = ridge_profile(mesh, off_curve, half_width_mm=5.0)
    check("失焦吸附:走廊扑空 → 吸附最近顶点重测非空",
          not np.isnan(ridge_off[f"{SLOT_T[36]:.4f}"]["med"]),
          str(ridge_off[f"{SLOT_T[36]:.4f}"]))
    ev_off = bone_evidence_for_gap(36, ridge_off, present)
    check("吸附后 36 仍判拔牙窝（med=牙龈水平，低证据值）",
          ev_off is not None and ev_off[0] <= 0.2, str(ev_off))

    # ── P4 回归(P0 级根因修复):bone_evidence_for_gap 曾内部硬引用下颌
    #    SLOT_T——上颌 FDI 直接 KeyError 且被管线兜底 except 静默吞掉,
    #    上颌全部缺位骨证据失效(90 例评测 76% 不确定缺位的根因)。
    #    上颌模板 |t| 与下颌镜像同值,ridge_tight 的 t 键可直接复用。──
    from src.missing.arch import UPPER_SLOT_T
    present_u = [f for f in UPPER_SLOT_T if f != 17]
    ev_u = bone_evidence_for_gap(17, ridge_tight, present_u, slots=UPPER_SLOT_T)
    check("上颌 FDI 17 骨证据不再 KeyError(颌位感知槽位表)",
          ev_u is not None and "深度" in ev_u[1], str(ev_u))

    # 信息不足 → None（诚实）
    check("嵴数据缺失返回 None（诚实兜底）",
          bone_evidence_for_gap(36, {}, present) is None)

    # ── 流水线接线：骨证据注入 → E8 对称性生效后的七态行为 ──
    from src.missing.pipeline import AnalysisInput, run_analysis
    from src.missing.states import ToothEvidence
    centroids = {f: [SCALE * SLOT_T[f], 0.0, 10.0] for f in SLOT_T
                 if f not in gaps}
    extra = {}
    for fdi in gaps:
        evv = bone_evidence_for_gap(fdi, ridge, present)
        if evv:
            extra[fdi] = [ToothEvidence(kind="bone", value=evv[0],
                                        source="mesh_ridge_v2", detail=evv[1])]
    report = run_analysis(AnalysisInput(
        sample_id="syn_mesh", jaw="lower", tooth_centroids=centroids,
        extra_evidence=extra))
    states = {f["fdi"]: f["state"] for f in report["findings"]}
    check("双侧同缺+拔牙窝 → 36/46 = SUSPECTED_MISSING（R7，置信≤0.6）",
          states.get(36) == "SUSPECTED_MISSING"
          and states.get(46) == "SUSPECTED_MISSING",
          str({k: v for k, v in states.items() if v != "PRESENT"}))
    conf36 = next(f["confidence"] for f in report["findings"] if f["fdi"] == 36)
    check("R7 置信上限 0.6", conf36 <= 0.6, str(conf36))

    # 单侧缺（仅 36，对侧 46 在位）→ R5 直接 MISSING
    gaps1 = {36}
    mesh1 = build_synthetic_jaw(gaps1)
    ridge1 = ridge_profile(mesh1, curve_xy_for(), half_width_mm=6.5)
    present1 = [f for f in SLOT_T if f not in gaps1]
    extra1 = {36: [ToothEvidence(kind="bone",
                                 value=bone_evidence_for_gap(36, ridge1, present1)[0],
                                 source="mesh_ridge_v2", detail="拔牙窝")]}
    centroids1 = {f: [SCALE * SLOT_T[f], 0.0, 10.0] for f in present1}
    report1 = run_analysis(AnalysisInput(
        sample_id="syn_mesh1", jaw="lower", tooth_centroids=centroids1,
        extra_evidence=extra1))
    states1 = {f["fdi"]: f["state"] for f in report1["findings"]}
    check("单侧缺+拔牙窝 → 36 = MISSING（R5，conf≥0.75）",
          states1.get(36) == "MISSING"
          and next(f["confidence"] for f in report1["findings"]
                   if f["fdi"] == 36) >= 0.75,
          str({k: v for k, v in states1.items() if v != "PRESENT"}))

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
