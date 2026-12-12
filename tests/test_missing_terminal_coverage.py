# -*- coding: utf-8 -*-
"""游离端（末端磨牙）缺牙的扫描覆盖门控回归（r02 算法轮）。

背景：D4 历史规则把 37/47/17/27 末端位缺牙一律降级 UNDETERMINED，理由是
「无法排除扫描没拍到该区」。r02 引入 E6 实测覆盖（``in_scan_coverage``）：
只有在原始网格覆盖测量**证实**该位在扫描范围内时才允许 MISSING；
未测量（None）保持旧行为——没有原始网格的调用方不会得到任何新结论。

覆盖范围：
  1. R5T 触发条件（覆盖已证实 + 嵴低平 + 邻间隙正常 + 非连续 + 末端位）；
  2. 未测量 / 覆盖外 / 连续缺位 三种情况必须保持降级（不退化精度）；
  3. 非末端位不受 R5T 影响（规则边界）；
  4. pipeline 真实接线：raw_mesh → gap_cover_mm → in_scan_coverage → R5T。
"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)

from missing.engine import SlotContext, decide_fdi  # noqa: E402
from missing.pipeline import AnalysisInput, run_analysis  # noqa: E402
from missing.states import ToothEvidence  # noqa: E402


def _gap_evidence(bone: float = 0.10, seq: float = 0.90):
    return [ToothEvidence("instance", 0.0, "test"),
            ToothEvidence("bone", bone, "test"),
            ToothEvidence("arch_residual", seq, "test")]


def _ctx(fdi: int, **kw) -> SlotContext:
    base = dict(fdi=fdi, jaw="lower", arch_t=0.9286, symmetric_state="")
    base.update(kw)
    return SlotContext(**base)


def test_terminal_in_scan_is_missing():
    """覆盖已证实 → 末端位判 MISSING（R5T），置信度 ≥0.75。"""
    r = decide_fdi(_ctx(37, in_scan_coverage=True), _gap_evidence())
    assert r.rule == "R5T", r.rule
    assert r.finding.state.value == "MISSING", r.finding.state
    assert r.finding.confidence >= 0.75, r.finding.confidence
    r2 = decide_fdi(_ctx(47, in_scan_coverage=True,
                         symmetric_state="MISSING"), _gap_evidence())
    assert r2.rule == "R5T" and r2.finding.state.value == "MISSING", r2


def test_terminal_unmeasured_stays_undetermined():
    """未测量（无原始网格）→ 保持历史降级，绝不产生新结论。"""
    r = decide_fdi(_ctx(37), _gap_evidence())
    assert r.rule == "R6", r.rule
    assert r.finding.state.value == "UNDETERMINED", r.finding.state


def test_terminal_out_of_scan_stays_undetermined():
    """覆盖外 → 不得判缺牙（由 R1/R6 保守处理）。"""
    r = decide_fdi(_ctx(37, in_scan_coverage=False), _gap_evidence())
    assert r.finding.state.value == "UNDETERMINED", r.finding.state
    r1 = decide_fdi(_ctx(37, out_of_scan=True, in_scan_coverage=False),
                    _gap_evidence())
    assert r1.rule == "R1" and r1.finding.state.value == "OUT_OF_SCAN", r1


def test_continuous_gap_not_upgraded():
    """连续缺位（邻位也缺）→ 邻牙推断不可靠，R5T 不得触发。"""
    r = decide_fdi(_ctx(37, in_scan_coverage=True, neighbor_gaps=(36,)),
                   _gap_evidence())
    assert r.rule == "R6", r.rule
    assert r.finding.state.value == "UNDETERMINED", r.finding.state


def test_non_terminal_unaffected():
    """规则边界：36 非末端位即使覆盖已证实也不走 R5T。"""
    r = decide_fdi(_ctx(36, arch_t=0.7571, in_scan_coverage=True),
                   _gap_evidence())
    assert r.rule != "R5T", r.rule
    # 对侧在位 → 普通 R5 MISSING（既有逻辑，未被本轮改变）
    r5 = decide_fdi(_ctx(36, arch_t=0.7571, in_scan_coverage=True,
                         symmetric_state="PRESENT"), _gap_evidence())
    assert r5.rule == "R5", r5.rule


def test_no_bone_evidence_never_missing():
    """无骨证据（未测量）→ 即便覆盖已证实也不判缺牙。"""
    r = decide_fdi(_ctx(37, in_scan_coverage=True),
                   [ToothEvidence("instance", 0.0, "test"),
                    ToothEvidence("bone", 0.5, "test"),
                    ToothEvidence("arch_residual", 0.9, "test")])
    assert r.finding.state.value != "MISSING", r.finding.state
    assert r.rule == "R8", r.rule


def _write_coverage_mesh(path: str) -> None:
    """写一个覆盖牙弓区域的薄片网格（x∈[-12,12], y∈[0,10]），用于 E6 测量。"""
    verts, faces = [], []
    n = 12
    for j in range(n + 1):
        for i in range(n + 1):
            verts.append([-12.0 + 24.0 * i / n, 10.0 * j / n, 0.0])
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            b, c, d = a + 1, a + (n + 1), a + (n + 1) + 1
            faces.append([a, b, d])
            faces.append([a, d, c])
    with open(path, "w", encoding="utf-8") as fh:
        for v in verts:
            fh.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
        for f in faces:
            fh.write(f"f {f[0] + 1} {f[1] + 1} {f[2] + 1}\n")


def test_pipeline_wires_coverage_to_rule(tmp_path):
    """真实接线：raw_mesh 存在 → gap_cover 落在覆盖内 → 末端缺位判 MISSING。"""
    from missing.arch import slot_table
    slots = slot_table("lower")
    # 12 颗在位牙（31-36, 41-46），37/47 缺位
    centroids = {}
    for fdi, t in slots.items():
        if fdi in (37, 47):
            continue
        centroids[fdi] = [12.0 * t, 9.0 * (1.0 - t * t), 0.0]
    mesh_path = str(tmp_path / "coverage.obj")
    _write_coverage_mesh(mesh_path)

    extra = {37: [ToothEvidence("bone", 0.10, "test_injected")],
             47: [ToothEvidence("bone", 0.10, "test_injected")]}
    report = run_analysis(AnalysisInput(
        sample_id="pytest_terminal", jaw="lower",
        tooth_centroids=centroids, raw_mesh_path=mesh_path,
        extra_evidence=extra))
    by_fdi = {f["fdi"]: f for f in report["findings"]}
    for fdi in (37, 47):
        assert by_fdi[fdi]["rule"] == "R5T", (fdi, by_fdi[fdi]["rule"])
        assert by_fdi[fdi]["state"] == "MISSING", (fdi, by_fdi[fdi]["state"])


def test_pipeline_unmeasured_keeps_undetermined():
    """无 raw_mesh → in_scan_coverage=None → 末端位保持降级（R6）。"""
    from missing.arch import slot_table
    slots = slot_table("lower")
    # 只缺 37（47 在位）→ 对侧在位，排除 R7 对称分支，能干净验证 R6
    centroids = {fdi: [12.0 * t, 9.0 * (1.0 - t * t), 0.0]
                 for fdi, t in slots.items() if fdi != 37}
    extra = {37: [ToothEvidence("bone", 0.10, "test_injected")]}
    report = run_analysis(AnalysisInput(
        sample_id="pytest_unmeasured", jaw="lower",
        tooth_centroids=centroids, raw_mesh_path=None,
        extra_evidence=extra))
    by_fdi = {f["fdi"]: f for f in report["findings"]}
    assert by_fdi[37]["state"] == "UNDETERMINED", by_fdi[37]
    assert by_fdi[37]["rule"] == "R6", by_fdi[37]["rule"]
