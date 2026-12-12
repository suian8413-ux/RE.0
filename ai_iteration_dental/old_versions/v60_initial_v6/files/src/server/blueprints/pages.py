# -*- coding: utf-8 -*-
"""页面 / 健康检查蓝图（``/``、``/health``、``/viewer``、``/v4``）。"""
from __future__ import annotations

import os

from flask import Blueprint, jsonify, redirect, send_file

from utils.paths import SRC_DIR

from ._bindings import app_attr

bp = Blueprint("pages", __name__)


@bp.route("/")
def index():
    """默认入口：V5 结果包；RE0_DEFAULT_UI=v4 时回退 V4。"""
    if app_attr("default_ui")() == "v4":
        return redirect("/v4")
    return redirect("/v5/pages/results.html")


@bp.route("/health")
def health():
    """保留原 `/` 的 JSON 健康信息，并附加当前 UI 版本与回退入口。"""
    return jsonify({
        "status": "ok",
        "message": "Teeth Segmentation Server",
        "ui": app_attr("ui_info")(),
    })


def _serve_v4_viewer():
    """V4 查看器页面（legacy）；V5 默认接管后作为显式回退入口。"""
    html_path = os.path.join(SRC_DIR, "ui", "teeth_viewer_web.html")
    if not os.path.exists(html_path):
        return "HTML 文件不存在", 404
    return send_file(html_path, mimetype="text/html")


@bp.route("/viewer")
def viewer():
    """返回 3D 查看器页面（V4 legacy，保留兼容）。"""
    return _serve_v4_viewer()


@bp.route("/v4")
def viewer_v4():
    """显式 V4 回退入口。"""
    return _serve_v4_viewer()
