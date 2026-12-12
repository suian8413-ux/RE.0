# -*- coding: utf-8 -*-
"""P7 三维资产受控读取与快照溯源回归（Flask 内存 test client，不启动服务）。"""
from __future__ import annotations

import json

import pytest
from flask import Flask

from src.server.dental_3d_api import register_dental_3d_blueprint
from src.server.dental_visualization_api import (
    build_visualization_snapshot,
    register_dental_visualization_blueprint,
)


@pytest.fixture()
def three_d_client(tmp_path, monkeypatch):
    monkeypatch.delenv("RE0_DATA_ROOT", raising=False)
    raw = tmp_path / "data" / "raw" / "CASE3D_lower.obj"
    raw.parent.mkdir(parents=True)
    raw.write_text("v 0 0 0\n", encoding="utf-8")
    sample = tmp_path / "output" / "CASE3D"
    sample.mkdir(parents=True)
    (sample / "manifest.json").write_text(json.dumps({
        "schema_version": "1.0", "sample_id": "CASE3D", "jaw": "lower",
        "input": {"path": str(raw), "sha256": "demo"},
        "fdi_ids": [31, 36],
    }, ensure_ascii=False), encoding="utf-8")
    (sample / "tooth_31.stl").write_bytes(b"solid demo\nendsolid demo\n")
    (sample / "tooth_36.glb").write_bytes(b"glTF")
    app = Flask(__name__)
    register_dental_3d_blueprint(app, root_dir=str(tmp_path))
    register_dental_visualization_blueprint(app, root_dir=str(tmp_path))
    return app.test_client(), tmp_path, raw


def test_raw_and_tooth_model_endpoints(three_d_client):
    client, tmp, raw = three_d_client
    info = client.get("/api/v5/samples/CASE3D/raw-model-info").get_json()
    assert info["ok"] and info["format"] == "obj"
    assert info["sha256"] and info["size_bytes"] == raw.stat().st_size
    assert client.get(info["url"]).data == raw.read_bytes()

    models = client.get("/api/v5/samples/CASE3D/tooth-model-info?fdis=31,36,99").get_json()
    assert set(models["models"]) == {"31", "36"}
    assert models["models"]["31"]["format"] == "stl"
    assert models["models"]["36"]["format"] == "glb"
    assert client.get(models["models"]["31"]["url"]).status_code == 200


def test_traversal_and_invalid_fdi_rejected(three_d_client):
    client, tmp, raw = three_d_client
    (tmp / "output" / "CASE3D" / "manifest.json").write_text(json.dumps({
        "input": {"path": str(tmp.parent / "outside.obj")}}), encoding="utf-8")
    (tmp.parent / "outside.obj").write_text("secret", encoding="utf-8")
    res = client.get("/api/v5/samples/CASE3D/raw-model-info")
    assert res.status_code == 404 and res.get_json()["ok"] is False
    assert client.get("/api/v5/samples/CASE3D/tooth-model?fdi=99").status_code == 404


def test_snapshot_records_real_3d_sources_without_cad_claim(three_d_client):
    _, tmp, raw = three_d_client
    snap = build_visualization_snapshot("CASE3D", str(tmp))
    assert snap["three_d"]["raw_model"]["sha256"]
    assert {m["fdi"] for m in snap["three_d"]["tooth_models"]} == {31, 36}
    assert snap["three_d"]["preview_level"] == "L1"
    assert snap["three_d"]["geometry_generated"] is False
    assert snap["three_d"]["cad_claim"].startswith("NONE")
    assert any(p["path"].endswith("CASE3D_lower.obj") for p in snap["provenance"])
