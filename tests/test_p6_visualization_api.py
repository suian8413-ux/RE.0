# -*- coding: utf-8 -*-
"""P6 可视化数据绑定 API 回归（pytest，隔离 tmp 数据根）。

重点验证：样例级复核写进正确病例、历史版本快照只读真实文件、
图形快照的 provenance SHA 与磁盘一致且能登记进现有结果包。
"""
from __future__ import annotations

import json

import pytest
from flask import Flask

from src.missing.states import ToothState
from src.restoration.states import NeedStatus, RestorationType
from src.server.dental_artifacts import dental_artifact_rows
from src.server.dental_visualization_api import register_dental_visualization_blueprint
from src.server.missing_api import register_missing_blueprint
from src.server.restoration_api import register_restoration_blueprint


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("RE0_DATA_ROOT", raising=False)
    for sample in ("CASE_A", "CASE_B"):
        base = tmp_path / "output" / sample
        base.mkdir(parents=True)
        (base / "manifest.json").write_text("{}", encoding="utf-8")
        missing = base / "missing"
        missing.mkdir()
        report = {
            "schema_version": "1.0", "sample_id": sample, "jaw": "lower",
            "generated_at": "2026-12-01 00:00:00",
            "findings": [{"fdi": 36, "state": ToothState.MISSING.value,
                          "confidence": 0.8, "evidence": [], "rationale": "fixture"}],
        }
        (missing / "missing_analysis.json").write_text(
            json.dumps(report, ensure_ascii=False), encoding="utf-8")
        task = missing / "task_fixture"
        task.mkdir()
        (task / "missing_analysis.json").write_text(
            json.dumps(report, ensure_ascii=False), encoding="utf-8")
        ann = missing / "annotations"
        ann.mkdir()
        (ann / "annotations_v1.json").write_text(json.dumps({
            "schema_version": "1.0", "version": 1,
            "written_at": "2026-12-01 00:00:00", "written_by": "auto",
            "records": {"36": {"fdi": 36, "state": "MISSING", "source": "auto",
                               "updated_at": "2026-12-01 00:00:00", "note": ""}},
        }, ensure_ascii=False), encoding="utf-8")

    resto = tmp_path / "output" / "CASE_A" / "restoration"
    resto.mkdir()
    for version, (rtype, need) in enumerate([
        (RestorationType.FILLING.value, NeedStatus.CONFIRMED_NEED.value),
        (RestorationType.CROWN.value, NeedStatus.TREATED.value),
    ], start=1):
        (resto / f"records_v{version}.json").write_text(json.dumps({
            "schema_version": "1.0", "version": version,
            "written_at": "2026-12-01 00:00:00", "written_by": "human",
            "records": {"36": {"fdi": 36, "restoration_type": rtype,
                               "need_status": need, "source": "human",
                               "updated_at": "2026-12-01 00:00:00",
                               "material": "composite", "surfaces": "MO", "note": ""}},
        }, ensure_ascii=False), encoding="utf-8")

    app = Flask(__name__)
    register_missing_blueprint(app, None, root_dir=str(tmp_path))
    register_restoration_blueprint(app, root_dir=str(tmp_path))
    register_dental_visualization_blueprint(app, root_dir=str(tmp_path))
    app.config["TESTING"] = True
    return app.test_client(), tmp_path


def test_sample_annotation_writes_only_to_target_case(client):
    api, tmp = client
    res = api.post("/api/missing/samples/CASE_A/annotations",
                   json={"fdi": 36, "state": "SUSPECTED_MISSING", "note": "复核"})
    assert res.status_code == 200
    assert res.get_json()["version"] == 2

    a = json.loads((tmp / "output/CASE_A/missing/annotations/annotations_v2.json")
                   .read_text(encoding="utf-8"))
    assert a["records"]["36"]["state"] == "SUSPECTED_MISSING"
    assert a["records"]["36"]["source"] == "human"
    b = json.loads((tmp / "output/CASE_B/missing/annotations/annotations_v1.json")
                   .read_text(encoding="utf-8"))
    assert b["records"]["36"]["state"] == "MISSING"   # 另一病例未被污染

    hist = api.get("/api/missing/samples/CASE_A/annotation-history").get_json()
    assert [h["version"] for h in hist["history"]] == [1, 2]
    assert hist["timeline"]["36"][-1]["source"] == "human"
    assert hist["task_id"] == "task_fixture"


@pytest.mark.parametrize("payload,status", [
    ({"fdi": 36, "state": "NOT_A_STATE"}, 400),
    ({"fdi": 99, "state": "MISSING"}, 400),
])
def test_sample_annotation_rejects_invalid_input(client, payload, status):
    api, _ = client
    assert api.post("/api/missing/samples/CASE_A/annotations",
                    json=payload).status_code == status


def test_restoration_version_snapshot_is_exact(client):
    api, _ = client
    v1 = api.get("/api/restoration/samples/CASE_A/records?version=1").get_json()
    assert v1["records"]["36"]["restoration_type"] == "FILLING"
    assert v1["latest_version"] == 2
    v2 = api.get("/api/restoration/samples/CASE_A/records?version=2").get_json()
    assert v2["records"]["36"]["restoration_type"] == "CROWN"
    assert api.get("/api/restoration/samples/CASE_A/records?version=3").status_code == 404


def test_visualization_snapshot_binds_real_data_and_registers(client):
    api, tmp = client
    live = api.get("/api/v5/samples/CASE_A/dental-visualization").get_json()
    assert live["ok"]
    snap = live["snapshot"]
    assert snap["missing"]["findings"][0]["state"] == "MISSING"
    assert snap["missing"]["annotation_version"] == 1
    assert snap["restoration"]["version"] == 2
    assert snap["restoration"]["records"]["36"]["surfaces"] == "MO"
    assert snap["bindings"]["cad_claim"].startswith("NONE")

    report_path = tmp / "output/CASE_A/missing/missing_analysis.json"
    assert any(p["path"].endswith("missing_analysis.json")
               and p["sha256"] == __import__("hashlib").sha256(
                   report_path.read_bytes()).hexdigest()
               for p in snap["provenance"])

    saved = api.post("/api/v5/samples/CASE_A/dental-visualization/snapshot").get_json()
    assert saved["ok"] and saved["version"] == 1
    assert (tmp / "output/CASE_A/dental_visualization/visualization_v1.json").is_file()
    kinds = {row.kind for row in dental_artifact_rows("CASE_A", str(tmp))}
    assert "dental_visualization" in kinds
