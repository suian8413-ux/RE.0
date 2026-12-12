# -*- coding: utf-8 -*-
"""修复几何规划 API（``POST /api/restoration/geometric-plan``）。

职责：HTTP 适配 + 输入校验；几何计算全部在 ``src/restoration/geometry.py``。
响应契约（新增端点，不改动既有 ``/api/restoration/*`` 路由）：

    {ok, jaw, plans[], groups, collision_rate, planned_crowns,
     colliding_crowns, collision_method, occlusal_verified,
     advisory_only, note, elapsed_ms}

错误：400 参数不合法（含可理解中文提示）；500 计算失败（error_code）。
"""
from __future__ import annotations

import os
import time

from flask import Blueprint, jsonify, request

bp = Blueprint("restoration_plan_api", __name__)


def _project_root() -> str:
    from utils.paths import ROOT_DIR
    return ROOT_DIR


def _data_root() -> str:
    from utils.paths import effective_data_root
    return effective_data_root(_project_root())


def _parse_points(raw) -> list[list[float]] | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        raw = list(raw.values())
    if not isinstance(raw, (list, tuple)):
        raise ValueError("antagonist 必须是 [[x,y,z], ...] 或 {fdi: [x,y,z]}")
    pts = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            raise ValueError("antagonist 每个点必须是 [x,y,z]")
        pts.append([float(item[0]), float(item[1]), float(item[2])])
    return pts


@bp.route("/api/restoration/geometric-plan", methods=["POST"])
def api_geometric_plan():
    from restoration.service import plan_case, plan_from_analysis

    t0 = time.perf_counter()
    data = request.get_json(silent=True) or {}
    jaw = str(data.get("jaw") or "lower").strip().lower()
    if jaw not in ("lower", "upper"):
        return jsonify({"ok": False, "error_code": "INVALID_JAW",
                        "error_message": "jaw 必须是 lower 或 upper"}), 400
    try:
        antagonist = _parse_points(data.get("antagonist_points"))
        sample_id = str(data.get("sample_id") or "").strip()
        centroids_raw = data.get("centroids")
        spans_raw = data.get("spans")
        gap_raw = data.get("gap_fdis")

        product_dir = None
        if sample_id:
            if "/" in sample_id or "\\" in sample_id or sample_id.startswith("."):
                return jsonify({"ok": False, "error_code": "INVALID_SAMPLE_ID",
                                "error_message": "sample_id 不合法"}), 400
            product_dir = os.path.join(_data_root(), "output", sample_id)
            if not os.path.isdir(product_dir):
                return jsonify({"ok": False, "error_code": "SAMPLE_NOT_FOUND",
                                "error_message": f"样本不存在: {sample_id}"}), 404

        if centroids_raw is not None:
            if not isinstance(centroids_raw, dict) or not centroids_raw:
                return jsonify({"ok": False, "error_code": "INVALID_CENTROIDS",
                                "error_message": "centroids 必须是非空 {fdi: [x,y,z]}"}), 400
            centroids = {}
            for k, v in centroids_raw.items():
                try:
                    fdi = int(k)
                except (TypeError, ValueError):
                    return jsonify({"ok": False, "error_code": "INVALID_FDI",
                                    "error_message": f"非法 FDI: {k!r}"}), 400
                if (not isinstance(v, (list, tuple))) or len(v) != 3:
                    return jsonify({"ok": False, "error_code": "INVALID_CENTROIDS",
                                    "error_message": f"FDI {fdi} 质心必须是 [x,y,z]"}), 400
                centroids[fdi] = [float(v[0]), float(v[1]), float(v[2])]
        elif product_dir:
            from missing.pipeline import load_tooth_centroids
            centroids = load_tooth_centroids(product_dir)
        else:
            return jsonify({"ok": False, "error_code": "MISSING_INPUT",
                            "error_message": "需要 sample_id 或 centroids"}), 400

        if spans_raw is not None:
            if not isinstance(spans_raw, dict):
                return jsonify({"ok": False, "error_code": "INVALID_SPANS",
                                "error_message": "spans 必须是 {fdi: {...}}"}), 400
            spans = {int(k): dict(v) for k, v in spans_raw.items()}
            gap_fdis = ([int(x) for x in gap_raw] if gap_raw
                        else sorted(spans))
            result = plan_case(jaw, centroids, spans=spans,
                               gap_fdis=gap_fdis, product_dir=product_dir,
                               antagonist_points=antagonist)
        else:
            gap_fdis = [int(x) for x in gap_raw] if gap_raw else None
            result = plan_case(jaw, centroids, gap_fdis=gap_fdis,
                               product_dir=product_dir,
                               antagonist_points=antagonist)

        if not centroids:
            result["warnings"] = ["无可用牙质心：仅给出术式建议，冠位不可得"]
        result.update(ok=True, elapsed_ms=round(
            (time.perf_counter() - t0) * 1000, 2))
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"ok": False, "error_code": "INVALID_INPUT",
                        "error_message": str(exc)}), 400
    except Exception as exc:  # noqa: BLE001 — 主服务不得因规划失败崩溃
        import traceback
        traceback.print_exc()
        return jsonify({"ok": False, "error_code": "PLAN_FAILED",
                        "error_message": f"{type(exc).__name__}: {exc}"}), 500


def register_restoration_plan_blueprint(app) -> None:
    app.register_blueprint(bp)
