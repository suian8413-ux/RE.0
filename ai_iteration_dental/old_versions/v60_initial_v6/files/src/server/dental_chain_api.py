# -*- coding: utf-8 -*-
"""全链路 API（``POST /api/dental/full-chain``）。

两种模式：
  * multipart（file + jaw_type）：真实分割 → 导出 → 缺牙 → 修复 → 碰撞；
  * JSON（sample_id + jaw）：复用已有分割产物，仍完整跑缺牙+修复+碰撞
    （不重复跑模型，用于复核与离线评测）。

错误码：INVALID_JAW / MISSING_INPUT / SAMPLE_NOT_FOUND / INPUT_NOT_FOUND /
NO_TEETH / NO_ANNOTATION / CROWN_CUT_FAILED / CHAIN_FAILED。
"""
from __future__ import annotations

import os
import shutil
import tempfile

from flask import Blueprint, jsonify, request

from .blueprints._bindings import app_attr

bp = Blueprint("dental_chain_api", __name__)


def _project_root() -> str:
    from utils.paths import ROOT_DIR
    return ROOT_DIR


def _data_root() -> str:
    """写入/产物根（RE0_DATA_ROOT 生效；与 utils.paths 同一口径）。"""
    from utils.paths import effective_data_root
    return effective_data_root(_project_root())


@bp.route("/api/dental/full-chain", methods=["POST"])
def api_full_chain():
    from services.dental_chain import run_full_chain

    uploaded = request.files.get("file")
    data = request.get_json(silent=True) or {}

    jaw = str(request.form.get("jaw_type") or data.get("jaw") or "lower").strip().lower()
    if jaw not in ("lower", "upper"):
        return jsonify({"ok": False, "error_code": "INVALID_JAW",
                        "error_message": "jaw 必须是 lower 或 upper"}), 400

    if uploaded is not None:
        if not uploaded.filename:
            return jsonify({"ok": False, "error_code": "MISSING_INPUT",
                            "error_message": "文件名为空"}), 400
        ext = os.path.splitext(uploaded.filename)[1].lower()
        if ext not in (".obj", ".stl", ".ply"):
            return jsonify({"ok": False, "error_code": "INVALID_FORMAT",
                            "error_message": f"不支持的文件格式: {ext}"}), 400
        tmp_dir = tempfile.mkdtemp(prefix="re0_chain_")
        tmp_path = os.path.join(tmp_dir, f"input{ext}")
        try:
            uploaded.save(tmp_path)
            report = run_full_chain(
                tmp_path, jaw_type=jaw,
                base_name=os.path.basename(uploaded.filename),
                model_provider=app_attr("get_model"))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    else:
        sample_id = str(data.get("sample_id") or "").strip()
        if not sample_id:
            return jsonify({"ok": False, "error_code": "MISSING_INPUT",
                            "error_message": "需要 file 或 sample_id"}), 400
        if "/" in sample_id or "\\" in sample_id or sample_id.startswith("."):
            return jsonify({"ok": False, "error_code": "INVALID_SAMPLE_ID",
                            "error_message": "sample_id 不合法"}), 400
        product_dir = os.path.join(_data_root(), "output", sample_id)
        if not os.path.isdir(product_dir):
            return jsonify({"ok": False, "error_code": "SAMPLE_NOT_FOUND",
                            "error_message": f"样本不存在: {sample_id}"}), 404
        raw = None
        manifest = os.path.join(product_dir, "manifest.json")
        if os.path.isfile(manifest):
            try:
                import json
                with open(manifest, encoding="utf-8") as fh:
                    raw = (json.load(fh).get("input") or {}).get("path")
                if raw and not os.path.isfile(raw):
                    raw = None
            except (OSError, ValueError):
                raw = None
        report = run_full_chain(None, jaw_type=jaw, product_dir=product_dir,
                                sample_id=sample_id, raw_mesh_path=raw)

    if report.get("ok"):
        return jsonify(report)
    code = report.get("error_code") or "CHAIN_FAILED"
    status = {"INPUT_NOT_FOUND": 400, "NO_TEETH": 422,
              "NO_ANNOTATION": 422, "CROWN_CUT_FAILED": 422}.get(code, 500)
    return jsonify(report), status


def register_dental_chain_blueprint(app) -> None:
    app.register_blueprint(bp)
