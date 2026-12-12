# -*- coding: utf-8 -*-
"""G-3A/G-3B 结果自检闭环测试：verify_sample_artifacts 工具 + 规划器接入。

工具语义（对真实分割产物目录核验，只读）：
- ok = FDI↔STL/GLB 成对完整 + 文件结构合法 + 登记库双向一致 + manifest.status=success
- 牙数异常只提示（tooth_count_note），不做医学断言
- 任何缺失/不一致 → ok=false 且 problems 列出真实原因
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent.tools.imaging_tools import (  # noqa: E402
    ImagingToolbox, VerifySampleArtifactsArgs)
from src.agent.tools.protocol import ToolExecutionError  # noqa: E402


def _bin_stl(ntri: int = 12) -> bytes:
    header = b"D" * 80
    tris = b"\0" * (50 * ntri)
    return header + struct.pack("<I", ntri) + tris


def _glb() -> bytes:
    return b"glTF" + b"\0" * 32


def _make_sample(tmp: Path, teeth=(31, 32, 33), *,
                 drop_stl: str | None = None,
                 drop_glb: str | None = None,
                 bad_stl: str | None = None,
                 bad_glb: str | None = None,
                 status: str = "success",
                 jaw: str = "lower",
                 register: bool = True) -> Path:
    """构造真实布局的样本目录（manifest + tooth_*.stl/glb + 登记库）。"""
    d = tmp / "output" / "CASETEST_v431_20261117_000000"
    d.mkdir(parents=True)
    fdi = list(teeth)
    manifest = {
        "schema_version": "1.0",
        "sample_id": d.name,
        "jaw": jaw, "mode": "cut", "status": status,
        "input": {"path": "x.obj", "sha256": "a" * 64},
        "model": {"source": "TEST", "path": "m.pth", "sha256": "b" * 64},
        "re0_git": "68ec5f0",
        "fdi_ids": fdi,
        "teeth": [{"fdi_id": int(t),
                   "stl_path": str(d / f"tooth_{t}.stl"),
                   "glb_path": str(d / f"tooth_{t}.glb")} for t in fdi],
        "warnings": [], "detected": None,
    }
    (d / "manifest.json").write_text(json.dumps(manifest),
                                     encoding="utf-8")
    for t in fdi:
        if t != drop_stl:
            (d / f"tooth_{t}.stl").write_bytes(
                b"junk" if t == bad_stl else _bin_stl())
        if t != drop_glb:
            (d / f"tooth_{t}.glb").write_bytes(
                b"NOPE" if t == bad_glb else _glb())
    if register:
        # 生产链路 verify 前必经 collect（登记）；这里等价模拟 collect 的登记
        from src.imaging.artifacts import ArtifactStore, scan_sample
        store = ArtifactStore(tmp / "artifacts" / "artifact_registry.sqlite3")
        store.register(scan_sample(d, tmp))
    return d


def _toolbox(tmp: Path) -> ImagingToolbox:
    return ImagingToolbox(root_dir=str(tmp))


# ── 全部完整 → ok ──────────────────────────────────────────────────

def test_verify_ok_on_complete_sample(tmp):
    d = _make_sample(tmp)
    tb = _toolbox(tmp)
    out = tb._verify_sample_artifacts(VerifySampleArtifactsArgs(
        sample_id=d.name))
    assert out["ok"] is True
    assert out["teeth_in_manifest"] == 3
    assert out["pairs_complete"] is True
    assert out["problems"] == []
    assert out["tooth_count_note"]  # 有牙数说明


# ── 缺失产物 → ok=false 且指名缺失 ────────────────────────────────

def test_verify_fails_when_stl_missing(tmp):
    d = _make_sample(tmp, drop_stl=32)
    out = _toolbox(tmp)._verify_sample_artifacts(
        VerifySampleArtifactsArgs(sample_id=d.name))
    assert out["ok"] is False
    assert "tooth_32.stl" in out["stl_missing"]
    assert any("缺失" in p for p in out["problems"])


def test_verify_fails_when_glb_missing(tmp):
    d = _make_sample(tmp, drop_glb=33)
    out = _toolbox(tmp)._verify_sample_artifacts(
        VerifySampleArtifactsArgs(sample_id=d.name))
    assert out["ok"] is False
    assert "tooth_33.glb" in out["glb_missing"]


# ── 结构损坏 → ok=false ───────────────────────────────────────────

def test_verify_fails_on_corrupt_stl(tmp):
    d = _make_sample(tmp, bad_stl=31)
    out = _toolbox(tmp)._verify_sample_artifacts(
        VerifySampleArtifactsArgs(sample_id=d.name))
    assert out["ok"] is False
    assert "tooth_31.stl" in out["stl_invalid"]


def test_verify_fails_on_corrupt_glb(tmp):
    d = _make_sample(tmp, bad_glb=31)
    out = _toolbox(tmp)._verify_sample_artifacts(
        VerifySampleArtifactsArgs(sample_id=d.name))
    assert out["ok"] is False
    assert "tooth_31.glb" in out["glb_invalid"]


# ── manifest 异常 → ok=false ──────────────────────────────────────

def test_verify_fails_when_manifest_status_not_success(tmp):
    d = _make_sample(tmp, status="partial")
    out = _toolbox(tmp)._verify_sample_artifacts(
        VerifySampleArtifactsArgs(sample_id=d.name))
    assert out["ok"] is False
    assert any("status" in p for p in out["problems"])


def test_verify_raises_when_no_manifest(tmp):
    d = tmp / "output" / "EMPTY_v431_20261117_000000"
    d.mkdir(parents=True)
    with pytest.raises(ToolExecutionError) as ei:
        _toolbox(tmp)._verify_sample_artifacts(
            VerifySampleArtifactsArgs(sample_id=d.name))
    assert ei.value.code == "manifest_missing"


# ── 牙数提示：只提示不失败（医学判断保留给人） ─────────────────────

def test_tooth_count_note_warns_but_does_not_fail(tmp):
    d = _make_sample(tmp, teeth=tuple(range(11, 17)))  # 6 颗，低于常见范围
    out = _toolbox(tmp)._verify_sample_artifacts(
        VerifySampleArtifactsArgs(sample_id=d.name))
    assert out["ok"] is True          # 产物本身完整 → ok
    assert "常见范围之外" in (out["tooth_count_note"] or "")


# ── 规划器接入：分割计划含 verify 步骤 ────────────────────────────

def test_planner_appends_verify_step_to_segmentation_chain(tmp):
    from src.agent.v5.capability_resolver import CapabilityResolver
    from src.agent.v5.intent import classify
    from src.agent.v5.planner_v5 import V5Planner
    from src.agent.tools.v5_registry import build_v5_registry

    reg = build_v5_registry(ROOT)
    planner = V5Planner(resolver=CapabilityResolver(reg))
    intent = classify(
        "请对文件 D:\\RE.0\\data\\raw\\train\\lower\\01346914_lower.obj "
        "做牙齿分割", str(ROOT))
    ctx = type("C", (), {"root_dir": str(ROOT), "sample_id": None,
                         "files": []})()
    plan = planner.build_plan(intent, ctx)
    actions = [s.action for s in plan.steps]
    assert "run_segmentation" in actions
    assert "verify_sample_artifacts" in actions
    # verify 依赖 collect（若存在）或 segment，且不排在其依赖之后
    vstep = next(s for s in plan.steps
                 if s.action == "verify_sample_artifacts")
    assert vstep.depends_on, "verify 必须声明依赖"
    # verify 不需要确认（只读）
    assert vstep.status == "pending"


# ── executor 评估：自检失败 → 步骤失败（不谎报成功） ───────────────

def test_executor_evaluates_verify_failure(tmp):
    from src.agent.v5.executor_v5 import V5Executor
    ex = V5Executor.__new__(V5Executor)   # 只用 _evaluate 静态逻辑
    step = type("S", (), {"action": "verify_sample_artifacts"})()
    verdict = ex._evaluate(step, type("R", (), {
        "ok": True,
        "data": {"ok": False, "problems": ["产物文件缺失：STL×1"],
                 "sample_id": "x"},
    })())
    assert verdict["ok"] is False
    assert "结果自检未通过" in verdict["reason"]


def test_executor_evaluates_verify_success(tmp):
    from src.agent.v5.executor_v5 import V5Executor
    ex = V5Executor.__new__(V5Executor)
    step = type("S", (), {"action": "verify_sample_artifacts"})()
    verdict = ex._evaluate(step, type("R", (), {
        "ok": True,
        "data": {"ok": True, "sample_id": "x", "teeth_in_manifest": 14,
                 "fdi_ids": [31, 41], "jaw": "lower",
                 "consistency_ok": True, "tooth_count_note": "14 颗"},
    })())
    assert verdict["ok"] is True
    assert verdict["summary"]["teeth_in_manifest"] == 14
