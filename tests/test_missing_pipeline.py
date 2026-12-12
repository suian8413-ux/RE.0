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
    check("下颌智齿 38/48 = UNSUPPORTED（18/28 属上颌报告，不混入）",
          sorted(states.get("UNSUPPORTED", [])) == [38, 48],
          str(states.get("UNSUPPORTED")))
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

    # ── 场景 E：E5 阻生偏移——检出牙法向弓外（颊侧移位形态）→ R2 IMPACTED ──
    from src.missing.states import ToothEvidence  # noqa: F401（场景 B 已导入，保持显式）
    cents_e = {f: [SLOT_T[f] * 40.0, 10.0, 0.0] for f in SLOT_T if f != 36}
    cents_e[33] = [SLOT_T[33] * 40.0 + 2.0, 22.0, 6.0]   # 33 法向弓外（颊侧 12mm）
    report_e = run_analysis(AnalysisInput(
        sample_id="synthetic_e", jaw="lower", tooth_centroids=cents_e))
    f33 = next(f for f in report_e["findings"] if f["fdi"] == 33)
    check("弓外检出牙 33 = IMPACTED_OR_UNERUPTED（R2+E5）",
          f33["state"] == "IMPACTED_OR_UNERUPTED", f33["state"])
    check("E5 证据可追溯（kind/source/法向偏移入 detail）",
          any(e["kind"] == "impacted" and e["source"] == "arch_offset_loo_v1"
              and "mm" in e["detail"] for e in f33["evidence"]),
          str(f33["evidence"]))
    others = [f for f in report_e["findings"]
              if f["fdi"] in (32, 34, 35, 41, 42)]
    check("在位邻牙不受 E5 误伤（仍 PRESENT）",
          all(f["state"] == "PRESENT" for f in others),
          str([(f["fdi"], f["state"]) for f in others]))

    # ── 场景 E2：切向主导位移（邻位缺失后漂移形态）→ 保持 PRESENT ──
    cents_e2 = {f: [SLOT_T[f] * 40.0, 10.0, 0.0] for f in SLOT_T if f != 36}
    cents_e2[37] = [SLOT_T[37] * 40.0 - 20.0, 10.0, 0.0]  # 37 近中漂移入 36 缺隙
    report_e2 = run_analysis(AnalysisInput(
        sample_id="synthetic_e2", jaw="lower", tooth_centroids=cents_e2))
    f37 = next(f for f in report_e2["findings"] if f["fdi"] == 37)
    check("切向漂移牙 37 保持 PRESENT（不误判阻生）",
          f37["state"] == "PRESENT", f37["state"])
    check("漂移信息进证据链（impacted<0.6，detail 注明切向主导）",
          any(e["kind"] == "impacted" and e["value"] < 0.6
              and "切向" in e["detail"] for e in f37["evidence"]),
          str(f37["evidence"]))

    # ── 场景 F：E8 对称性——34/44 对侧同缺 + 嵴低平 → R7 SUSPECTED_MISSING ──
    cents_f = {f: [SLOT_T[f] * 40.0, 10.0, 0.0] for f in SLOT_T
               if f not in (34, 44)}
    bone_both = {fd: [ToothEvidence(kind="bone", value=0.15,
                                    source="test_bone", detail="嵴低平圆钝")]
                 for fd in (34, 44)}
    report_f = run_analysis(AnalysisInput(
        sample_id="synthetic_f", jaw="lower", tooth_centroids=cents_f,
        extra_evidence=bone_both))
    f34 = next(f for f in report_f["findings"] if f["fdi"] == 34)
    check("对侧同缺+嵴低平 → 34 = SUSPECTED_MISSING（R7）",
          f34["state"] == "SUSPECTED_MISSING", f34["state"])
    check("R7 置信度强制上限 0.6",
          f34["confidence"] <= 0.6, str(f34["confidence"]))

    # ── 场景 F2：仅 34 缺 + 对侧 44 在位 → R5 直接 MISSING ──
    report_f2 = run_analysis(AnalysisInput(
        sample_id="synthetic_f2", jaw="lower", tooth_centroids=cents_f,
        extra_evidence={34: [ToothEvidence(kind="bone", value=0.15,
                                           source="test_bone", detail="嵴低平")]},
    ))
    f34b = next(f for f in report_f2["findings"] if f["fdi"] == 34)
    check("单侧缺+对侧在位 → 34 = MISSING（R5，conf≥0.75）",
          f34b["state"] == "MISSING" and f34b["confidence"] >= 0.75,
          f"{f34b['state']} conf={f34b['confidence']}")

    # ── 场景 G：E6 扫描覆盖——原始网格只盖左远中段 → 全部右侧缺位 = OUT_OF_SCAN ──
    import trimesh
    with tempfile.TemporaryDirectory() as td:
        cents_g = {f: [SLOT_T[f] * 40.0, 10.0, 0.0]
                   for f in (31, 32, 33, 34, 35, 36, 37)}
        molars = np.array([cents_g[f] for f in (35, 36, 37)])
        box = trimesh.creation.box(extents=[25.0, 25.0, 12.0])
        box.apply_translation(molars.mean(axis=0).tolist())   # 只盖 35-37 邻域
        mesh_path = Path(td) / "raw.stl"
        box.export(str(mesh_path))
        report_g = run_analysis(AnalysisInput(
            sample_id="synthetic_g", jaw="lower", tooth_centroids=cents_g,
            raw_mesh_path=str(mesh_path)))
        states_g = {f["fdi"]: f["state"] for f in report_g["findings"]}
        check("扫描未覆盖的缺位（41-47）= OUT_OF_SCAN（R1+E6，不判缺失）",
              all(states_g.get(f) == "OUT_OF_SCAN" for f in (41, 42, 43, 44, 45, 46, 47)),
              str({k: v for k, v in states_g.items() if k >= 40}))
        check("覆盖内在位牙不受 FOV 误伤（31-37 PRESENT）",
              all(states_g.get(f) == "PRESENT" for f in (31, 32, 33, 34, 35, 36, 37)),
              str({k: v for k, v in states_g.items() if k < 40}))

    # ── 场景 H：上颌 v1.1——镜像场景 A（25/26 缺失），上颌 FDI 11-27 ──
    from src.missing.arch import UPPER_SLOT_T
    cents_h = {f: [UPPER_SLOT_T[f] * 40.0, 10.0, 0.0] for f in UPPER_SLOT_T
               if f not in (25, 26)}
    report_h = run_analysis(AnalysisInput(
        sample_id="synthetic_h", jaw="upper", tooth_centroids=cents_h,
        product_manifest_sha="deadbeef" * 4))
    states_h = {}
    for f in report_h["findings"]:
        states_h.setdefault(f["state"], []).append(f["fdi"])
    check("上颌 12 颗检出牙 = PRESENT",
          len(states_h.get("PRESENT", [])) == 12,
          str(states_h.get("PRESENT")))
    check("上颌 25/26 = UNDETERMINED（诚实兜底）",
          sorted(states_h.get("UNDETERMINED", [])) == [25, 26],
          str(states_h.get("UNDETERMINED")))
    check("上颌智齿 18/28 = UNSUPPORTED（38/48 不属于上颌体系）",
          sorted(states_h.get("UNSUPPORTED", [])) == [18, 28],
          str(states_h.get("UNSUPPORTED")))

    # ── 场景 I：curve_point 正确性（v1.1 回归锁定）——
    #    coef 布局 = 行[基函数 t²/t/1] × 列[坐标]，zip 三行求值须逐坐标正确 ──
    from src.missing.pipeline import curve_point, fit_arch_curve_3d
    truth = {f: [SLOT_T[f],                       # x = t
                 SLOT_T[f] ** 2,                   # y = t²
                 2.0 * SLOT_T[f] + 1.0]            # z = 2t+1
             for f in SLOT_T}
    tmap_i = {f: SLOT_T[f] for f in SLOT_T}
    cv = fit_arch_curve_3d(truth, tmap_i)
    err = 0.0
    for f in SLOT_T:
        pt = curve_point(cv, SLOT_T[f])
        err = max(err, max(abs(a - b) for a, b in zip(pt, truth[f])))
    check("curve_point 逐坐标求值正确（误差<0.01mm）", cv is not None and err < 0.01,
          f"max_err={err:.4f}")

    # ── 报告落盘 ──
    with tempfile.TemporaryDirectory() as td:
        p = save_report(report, Path(td) / "missing" / "t1")
        check("报告 JSON 落盘", p.name == "missing_analysis.json" and p.exists())

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
