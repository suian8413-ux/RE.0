# -*- coding: utf-8 -*-
"""全链路编排 + 修复规划 API 回归（r05）。

覆盖：
  1. reuse 模式：已有单牙产物 → 缺牙 → 修复 → 碰撞，全程无异常；
  2. 真实 HTTP：/api/dental/full-chain 与 /api/restoration/geometric-plan；
  3. 异常输入：不存在的产物目录 / 非法 jaw / 不存在的样本 → 明确错误码；
  4. 计时字段齐全（每阶段都有，不允许把耗时藏起来）。
"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)


def _make_product_dir(base: str, teeth=(31, 32, 33, 34, 35, 37), scale=20.0):
    """在 <base>/output/sample_x 下写单牙 STL（按牙弓槽位 t 排布，36 位留空）。"""
    import trimesh
    from missing.arch import slot_table

    slots = slot_table("lower")
    out = os.path.join(base, "output", "sample_x")
    os.makedirs(out, exist_ok=True)
    for fdi in teeth:
        box = trimesh.creation.box(extents=[3.6, 6.0, 6.0])
        box.apply_translation([float(scale * slots[fdi]), 0.0, 0.0])
        box.export(os.path.join(out, f"tooth_{fdi}.stl"))
    return out


def test_chain_reuse_mode_runs_all_stages(tmp_path, monkeypatch):
    base = tmp_path / "data_root"
    base.mkdir()
    product_dir = _make_product_dir(str(base))
    monkeypatch.setenv("RE0_DATA_ROOT", str(base))

    from services.dental_chain import run_full_chain
    report = run_full_chain(None, jaw_type="lower", product_dir=product_dir,
                            sample_id="sample_x")
    assert report["ok"] is True, report
    assert report["sample_id"] == "sample_x"
    assert report["teeth"], report["teeth"]
    assert report["missing"]["findings"], report["missing"]
    # 36 缺位应被量化出跨度（两侧 35/37 都在）
    assert "36" in report["missing"].get("spans", {}), report["missing"].get("spans")
    assert report["restoration"]["planned_crowns"] >= 1, report["restoration"]
    assert report["restoration"]["advisory_only"] is True
    assert report["restoration"]["collision_rate"] in (0, 0.0, None)
    timings = report["timings"]
    for key in ("model_load_ms", "segmentation_ms", "missing_ms",
                "restoration_ms", "total_ms"):
        assert key in timings, (key, timings)
    assert timings["total_ms"] > 0


def test_chain_rejects_missing_product_dir():
    from services.dental_chain import run_full_chain
    report = run_full_chain(None, product_dir=os.path.join(ROOT, "no_such_dir"))
    assert report["ok"] is False
    assert report["error_code"] == "INPUT_NOT_FOUND", report


def test_chain_rejects_missing_mesh_file():
    from services.dental_chain import run_full_chain
    report = run_full_chain(os.path.join(ROOT, "no_such.obj"), jaw_type="lower")
    assert report["ok"] is False
    assert report["error_code"] == "INPUT_NOT_FOUND", report


def test_full_chain_api_reuse(tmp_path, monkeypatch):
    base = tmp_path / "data_root"
    base.mkdir()
    _make_product_dir(str(base))
    monkeypatch.setenv("RE0_DATA_ROOT", str(base))

    from src.server.app import app
    app.config["TESTING"] = True
    client = app.test_client()
    resp = client.post("/api/dental/full-chain",
                       json={"sample_id": "sample_x", "jaw": "lower"})
    body = resp.get_json()
    assert resp.status_code == 200, (resp.status_code, body)
    assert body["ok"] is True, body
    assert body["mode"] == "reuse"
    assert body["restoration"]["plans"], body["restoration"]


def test_full_chain_api_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("RE0_DATA_ROOT", str(tmp_path / "empty"))
    from src.server.app import app
    app.config["TESTING"] = True
    client = app.test_client()

    r1 = client.post("/api/dental/full-chain", json={"jaw": "middle"})
    assert r1.status_code == 400 and r1.get_json()["error_code"] == "INVALID_JAW"

    r2 = client.post("/api/dental/full-chain", json={})
    assert r2.status_code == 400 and r2.get_json()["error_code"] == "MISSING_INPUT"

    r3 = client.post("/api/dental/full-chain",
                     json={"sample_id": "nope", "jaw": "lower"})
    assert r3.status_code == 404 and r3.get_json()["error_code"] == "SAMPLE_NOT_FOUND"


def test_geometric_plan_api_with_centroids():
    from src.server.app import app
    app.config["TESTING"] = True
    client = app.test_client()
    centroids = {"35": [-6.0, 0.0, 0.0], "37": [6.0, 0.0, 0.0],
                 "34": [-12.0, 0.0, 0.0], "38": [12.0, 0.0, 0.0]}
    resp = client.post("/api/restoration/geometric-plan",
                       json={"jaw": "lower", "centroids": centroids,
                             "gap_fdis": [36]})
    body = resp.get_json()
    assert resp.status_code == 200, body
    assert body["ok"] is True and body["planned_crowns"] == 1, body
    assert body["plans"][0]["crown"] is not None
    assert body["advisory_only"] is True


def test_geometric_plan_api_validation():
    from src.server.app import app
    app.config["TESTING"] = True
    client = app.test_client()
    r1 = client.post("/api/restoration/geometric-plan", json={"jaw": "x"})
    assert r1.status_code == 400 and r1.get_json()["error_code"] == "INVALID_JAW"
    r2 = client.post("/api/restoration/geometric-plan", json={"jaw": "lower"})
    assert r2.status_code == 400 and r2.get_json()["error_code"] == "MISSING_INPUT"
    r3 = client.post("/api/restoration/geometric-plan",
                     json={"jaw": "lower", "centroids": {"bad": [0, 0, 0]}})
    assert r3.status_code == 400 and r3.get_json()["error_code"] == "INVALID_FDI"


def test_restoration_api_with_real_cached_products():
    """真实缓存产物：上颌 14 颗牙，修复规划必须给出术式且碰撞率可计算。"""
    cache = os.path.join(ROOT, "ai_iteration_dental", "fixtures", "cache",
                         "upper_00OMSZGW")
    if not os.path.isdir(cache):
        import pytest
        pytest.skip("离线缓存产物不存在")
    from restoration.service import plan_case
    from missing.pipeline import load_tooth_centroids
    centroids = load_tooth_centroids(cache)
    assert len(centroids) >= 10, len(centroids)
    out = plan_case("upper", centroids, product_dir=cache)
    assert out["plans"], out
    # 碰撞率必须是可计算的真实值（0 或 None 均合法；不允许编造）
    assert out["collision_rate"] is None or 0.0 <= out["collision_rate"] <= 1.0
    assert "collision_method" in out and out["advisory_only"] is True


def test_no_annotation_error_maps_to_422(monkeypatch):
    """无同名标注 + 空网格 → 422 且错误码明确（优雅降级，不 500）。"""
    import io

    import src.server.app as app_mod
    from src.server.app import app

    monkeypatch.setattr(app_mod, "get_model", lambda jaw: (object(), "cpu"))
    app.config["TESTING"] = True
    client = app.test_client()
    resp = client.post("/api/dental/full-chain", data={
        "jaw_type": "lower",
        "file": (io.BytesIO(b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"), "x.obj"),
    }, content_type="multipart/form-data")
    body = resp.get_json()
    assert resp.status_code == 422, (resp.status_code, body)
    assert body["error_code"] in ("NO_TEETH", "NO_ANNOTATION"), body
    assert body["ok"] is False


def test_chain_maps_missing_anchor_error(tmp_path):
    """predict_single 抛 MissingCrownAnchorError → 映射 NO_ANNOTATION。"""
    from inference.predictor import MissingCrownAnchorError
    from services.dental_chain import run_full_chain

    mesh = tmp_path / "x.obj"
    mesh.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")

    def _boom(**kw):
        raise MissingCrownAnchorError("no annotation")

    report = run_full_chain(str(mesh), jaw_type="lower",
                            model_provider=lambda jaw: (object(), "cpu"),
                            predict_fn=_boom)
    assert report["ok"] is False
    assert report["error_code"] == "NO_ANNOTATION", report
