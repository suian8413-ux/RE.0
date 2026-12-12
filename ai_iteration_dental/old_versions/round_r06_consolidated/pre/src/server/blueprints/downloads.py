# -*- coding: utf-8 -*-
"""受控产物下载蓝图（M3-A 安全下载：只认服务端登记的 artifact_id）。"""
from __future__ import annotations

import os
import platform

from flask import Blueprint, jsonify, request, send_file

from ._bindings import app_attr

bp = Blueprint("downloads", __name__)


def _project_root() -> str:
    from utils.paths import ROOT_DIR
    return ROOT_DIR


def _get_desktop_path():
    """跨平台获取桌面路径（历史助手，保留以兼容旧调用方）。"""
    if platform.system() in ("Windows", "Darwin"):
        return os.path.join(os.path.expanduser("~"), "Desktop")
    return os.path.join(os.path.expanduser("~"), "桌面")


def _get_artifact_store():
    """M3-A：受控产物登记库（独立业务库，不是生产 agent_context.db）。"""
    from src.imaging.artifacts import ArtifactStore
    db = os.path.join(_project_root(), "artifacts", "artifact_registry.sqlite3")
    os.makedirs(os.path.dirname(db), exist_ok=True)
    return ArtifactStore(db)


@bp.route("/api/download-to-desktop", methods=["POST"])
def download_to_desktop():
    """M3-A 安全下载（P0-08）：只认服务端登记的 artifact_id。

    不再接受客户端 sample_name / tooth_name，不再写服务器桌面，
    路径由服务端解析并做根约束与 SHA-256 校验。
    """
    data = request.get_json(silent=True) or {}
    aid = str(data.get("artifact_id")
              or request.form.get("artifact_id") or "")
    from src.imaging.security.artifact_access import (ArtifactAccessError,
                                                      resolve_artifact)
    try:
        path = resolve_artifact(aid, store=_get_artifact_store(),
                                root=_project_root())
    except ArtifactAccessError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 403
    return send_file(str(path), as_attachment=True,
                     download_name=path.name)


@bp.route("/api/download-all-to-desktop", methods=["POST"])
def download_all_to_desktop():
    """M3-A 安全批量导出（P0-01）：只认已登记的 artifact_id 列表，内存 zip。

    不枚举客户端给定目录、不创建客户端指定目标目录、不写服务器桌面。
    """
    data = request.get_json(silent=True) or {}
    ids = data.get("artifact_ids") or []
    if not isinstance(ids, list) or not ids:
        return jsonify({"code": 1, "msg": "缺少 artifact_ids"}), 400
    from src.imaging.security.artifact_access import (ArtifactAccessError,
                                                      build_artifact_zip)
    try:
        buf, _names = build_artifact_zip(
            [str(x) for x in ids], store=_get_artifact_store(),
            root=_project_root())
    except ArtifactAccessError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 403
    return send_file(buf, as_attachment=True,
                     download_name="re0_artifacts.zip",
                     mimetype="application/zip")


_ = app_attr  # 保持导入：下载蓝图不依赖 app 模块符号，显式标注意图
