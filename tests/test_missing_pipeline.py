# -*- coding: utf-8 -*-
"""缺牙分析流水线测试：合成质心端到端 + STL 质心读取 + 报告 schema。

不依赖主 worktree 运行时数据。运行：python tests/test_missing_pipeline.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.missing.arch import SLOT_T  # noqa: E402
from src.missing.pipeline import (  # noqa: E402
    AnalysisInput,
    load_tooth_centroids,
    run_analysis,
    save_report,
)
from src.missing.states import SUPPORTED_FDI, WISDOM_FDI, ToothState  # noqa: E402

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def main() -> int:
    # ── 场景 A：真实形态合成（12 颗在位、36/46 缺失、无附加证据）──
    centroids = {f: [SLOT_T[f] * 40.0, 10.0, 0.0] for f in SLOT_T
                 if f not in (36, 46)}
    report = run_analysis(AnalysisInput(
        sample_id="synthetic_a", jaw="lower", tooth_centroids=centroids,
        product_manifest_sha="deadbeef" * 4))
    states = {}
    for f in report["findings"]:
        states.setdefault(f["state"], []).append(f["fdi"])
    check("12 颗检出牙 = PRESENT",
          len(states.get("PRESENT", [])) == 12,
          str(states.get("PRESENT")))
    check("36/46 = UNDETERMINED（v1 无骨证据，诚实兜底）",
          sorted(states.get("UNDETERMINED", [])) == [36, 46],
          str(states.get("UNDETERMINED")))
    check("智齿 4 位 = UNSUPPORTED",
          sorted(states.get("UNSUPPORTED", [])) == sorted(WISDOM_FDI))
    check("model_registry 登记 RE0_SELF_TRAINED",
          report["model_registry"][0]["source"] == "RE0_SELF_TRAINED")
    check("v1 警告如实声明证据缺口", any("v1" in w for w in report["warnings"]))
    f36 = next(f for f in report["findings"] if f["fdi"] == 36)
    check("缺位 finding 携带证据明细与定位估计",
          len(f36["evidence"]) >= 3 and f36["position_estimate"] is not None)
    check("schema_version", report["schema_version"] == "1.0")

    # ── 场景 B：附加骨证据注入（v2 接口）→ 36 应升级为 MISSING ──
    from src.missing.states import ToothEvidence
    report_b = run_analysis(AnalysisInput(
        sample_id="synthetic_b", jaw="lower", tooth_centroids=centroids,
        extra_evidence={
            36: [ToothEvidence(kind="bone", value=0.15,
                               source="test_bone", detail="嵴低平圆钝")],
        }))
    f36b = next(f for f in report_b["findings"] if f["fdi"] == 36)
    check("注入骨证据后 36 = MISSING（R5）",
          f36b["state"] == "MISSING" and f36b["confidence"] >= 0.75,
          f"{f36b['state']} conf={f36b['confidence']}")

    # ── 场景 C：全部缺位（14 槽位全空）→ 连续缺牙 → 全 UNDETERMINED ──
    report_c = run_analysis(AnalysisInput(
        sample_id="synthetic_c", jaw="lower", tooth_centroids={}))
    states_c = [f["state"] for f in report_c["findings"]
                if f["fdi"] in SUPPORTED_FDI]
    check("全空牙列：14 位全部 UNDETERMINED（不硬判 MISSING）",
          all(s == "UNDETERMINED" for s in states_c), str(states_c))

    # ── 场景 D：STL 质心读取（合成双牙 STL）──
    import numpy as np
    import trimesh
    with tempfile.TemporaryDirectory() as td:
        for fdi in (31, 36):
            m = trimesh.creation.icosphere(subdivisions=2, radius=2.0)
            m.apply_translation([10.0 * (1 if fdi == 31 else 5), 0, 3])
            m.export(str(Path(td) / f"tooth_{fdi}.stl"))
        (Path(td) / "tooth_bad.stl").write_text("not a mesh")
        cents = load_tooth_centroids(td)
        check("STL 质心读取 2 颗、坏文件跳过",
              sorted(cents) == [31, 36], str(sorted(cents)))
        check("质心坐标合理", abs(cents[31][0] - 10.0) < 1.0)

    # ── 报告落盘 ──
    with tempfile.TemporaryDirectory() as td:
        p = save_report(report, Path(td) / "missing" / "t1")
        check("报告 JSON 落盘", p.name == "missing_analysis.json" and p.exists())

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
