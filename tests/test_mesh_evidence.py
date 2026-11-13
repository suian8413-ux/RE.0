# -*- coding: utf-8 -*-
"""网格骨证据测试：合成牙颌网格上的嵴高分析 + 流水线接线。"""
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


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def build_synthetic_jaw(gaps: set[int]) -> trimesh.Trimesh:
    """合成牙颌带状网格：沿 SLOT_T 抛物线的厚带。

    在位牙位嵴顶高 20mm；缺牙位拔牙窝嵴顶 6mm（比例 0.3 → 拔牙窝形态）。
    """
    boxes = []
    for fdi, t in SLOT_T.items():
        x = SCALE * t
        h = 6.0 if fdi in gaps else 20.0 - abs(t) * 2.0  # 嵴高沿弓渐变（真实感）
        b = trimesh.creation.box(extents=[8.0, 8.0, h])
        b.apply_translation([x, 0.0, h / 2])
        boxes.append(b)
    # 颌骨基底板（真实网格的颌骨体；嵴顶基准面的来源）
    base = trimesh.creation.box(extents=[SCALE * 2.4, 10.0, 4.0])
    base.apply_translation([0.0, 0.0, 2.0])
    boxes.append(base)
    return trimesh.util.concatenate(boxes)


def curve_xy_for() -> dict[str, tuple[float, float]]:
    return {f"{t:.4f}": (SCALE * t, 0.0) for t in SLOT_T.values()}


def main() -> int:
    gaps = {36, 46}
    mesh = build_synthetic_jaw(gaps)
    ridge = ridge_profile(mesh, curve_xy_for(), half_width_mm=6.5)
    check("嵴顶测量覆盖 14 槽位", len(ridge) == 14 and not any(
        np.isnan(v) for v in ridge.values()), str(ridge))

    present = [f for f in SLOT_T if f not in gaps]
    ev = bone_evidence_for_gap(36, ridge, present)
    check("36 拔牙窝（深 12mm+）→ 低证据值(支持缺牙)",
          ev is not None and ev[0] <= 0.2, str(ev))
    check("detail 含拔牙窝形态判定", ev is not None and "拔牙窝形态" in ev[1], str(ev))

    ev46 = bone_evidence_for_gap(46, ridge, present)
    check("46 同样支持缺牙", ev46 is not None and ev46[0] <= 0.2)

    # 反例：缺位但嵴顶与在位牙同高（残根/漏检嫌疑）→ 高证据值
    mesh_full = build_synthetic_jaw(set())
    ridge_full = ridge_profile(mesh_full, curve_xy_for(), half_width_mm=6.5)
    ev_full = bone_evidence_for_gap(36, ridge_full, present)
    check("嵴顶同高 → 证据值高（残根/漏检嫌疑，不判缺牙）",
          ev_full is not None and ev_full[0] >= 0.8, str(ev_full))

    # 信息不足 → None（诚实）
    check("嵴数据缺失返回 None（诚实兜底）",
          bone_evidence_for_gap(36, {}, present) is None)

    # ── 流水线接线：骨证据注入 → 36/46 升级 MISSING ──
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
    check("骨证据 + 匹配缺位 → 36/46 = MISSING",
          states.get(36) == "MISSING" and states.get(46) == "MISSING",
          str({k: v for k, v in states.items() if v != "PRESENT"}))

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
