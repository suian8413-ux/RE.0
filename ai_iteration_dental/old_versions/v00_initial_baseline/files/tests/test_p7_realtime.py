# -*- coding: utf-8 -*-
"""P7 缺牙实时化回归：真实阶段事件 + 异步任务立即返回 task_id。"""
from __future__ import annotations

import json
import time

import pytest
import trimesh
from flask import Flask

from src.agent.runtime.service import TaskService
from src.missing.arch import SLOT_T
from src.missing.pipeline import AnalysisInput, load_tooth_centroids, run_analysis
from src.server.missing_api import register_missing_blueprint


@pytest.fixture()
def sample_root(tmp_path, monkeypatch):
    monkeypatch.delenv("RE0_DATA_ROOT", raising=False)
    pdir = tmp_path / "output" / "rt_demo"
    pdir.mkdir(parents=True)
    for fdi in (31, 32, 33, 34, 35, 41, 42, 43, 44, 45, 46, 47):
        m = trimesh.creation.icosphere(subdivisions=1, radius=1.5)
        m.apply_translation([SLOT_T[fdi] * 40.0, 10.0, 2.0])
        m.export(str(pdir / f"tooth_{fdi}.stl"))
    (pdir / "manifest.json").write_text(json.dumps({
        "schema_version": "1.0", "sample_id": "rt_demo", "jaw": "lower",
        "status": "success",
        "model": {"source": "RE0_SELF_TRAINED", "path": "x.pth", "sha256": "abc"},
    }, ensure_ascii=False), encoding="utf-8")
    return tmp_path, pdir


def test_pipeline_emits_only_real_phase_boundaries(sample_root):
    root, pdir = sample_root
    seen = []
    report = run_analysis(AnalysisInput(
        sample_id="rt_demo", jaw="lower",
        tooth_centroids=load_tooth_centroids(pdir),
        product_dir=str(pdir)), emit=lambda *args: seen.append(args))
    phases = {step for _, step, _ in seen}
    expected = {"prepare_slots", "slot_matching", "arch_curve", "bone_evidence",
                "scan_coverage", "impacted_offset", "evidence_fusion", "decision_report"}
    assert expected <= phases
    # 批量算法：绝不允许出现逐牙位伪进度事件
    assert not any(str(fdi) in step for _, step, _ in seen for fdi in (31, 36, 46))
    assert len(report["findings"]) == 16


def test_async_endpoint_returns_task_before_report_and_streams_events(sample_root):
    root, pdir = sample_root
    service = TaskService(root_dir=str(root), registry=None)
    app = Flask(__name__)
    register_missing_blueprint(app, lambda: service, root_dir=str(root))
    client = app.test_client()

    resp = client.post("/api/missing/analyze-async",
                       json={"sample_id": "rt_demo", "jaw": "lower"})
    assert resp.status_code == 202
    body = resp.get_json()
    assert body["ok"] and body["mode"] == "async"
    task_id = body["task_id"]
    # 立即返回时任务还不是终态；报告可能尚未落盘。
    assert service.payload(task_id)["status"] in ("CREATED", "RUNNING")

    deadline = time.time() + 20
    while time.time() < deadline:
        status = service.payload(task_id)["status"]
        if status in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.05)
    assert status == "COMPLETED", service.payload(task_id).get("error")
    assert (pdir / "missing" / task_id / "missing_analysis.json").is_file()

    events = service.tasks.events(task_id)
    event_ids = [e["event_id"] for e in events]
    assert event_ids == sorted(event_ids)            # SSE 水位单调递增
    kinds = {e["event_type"] for e in events}
    assert {"task_created", "task_started", "step_started",
            "step_succeeded", "task_finished"} <= kinds
    steps = {e["step_id"] for e in events}
    assert {"load_inputs", "analysis", "result_package"} <= steps
