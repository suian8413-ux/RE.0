# -*- coding: utf-8 -*-
"""RE0-SYSTEM-WIDE-AUDIT-001 P3 —— ASR Flask 代理路由。

职责边界：
  - 仅把 /api/v5/asr/* 代理到本机 ASR 服务（默认 127.0.0.1:8021，src/asr/service.py）；
  - 主服务不 import sherpa-onnx（重依赖隔离在 RE0_asr venv）；
  - ASR 服务不可用时如实 503（浏览器侧给出明确提示），绝不伪造识别结果；
  - 不落盘音频：请求体直接内存转发。
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from flask import Blueprint, Response, request

_ASR_BASE = os.environ.get("RE0_ASR_URL", "http://127.0.0.1:8021")
# 本机服务探活必须绕开系统代理（与 run.py _VLM_OPENER 同纪律）。
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

bp = Blueprint("asr", __name__, url_prefix="/api/v5/asr")


@bp.get("/health")
def asr_health():
    try:
        with _OPENER.open(_ASR_BASE + "/health", timeout=3) as r:
            return Response(r.read(), status=r.status,
                            content_type="application/json; charset=utf-8")
    except Exception as e:  # noqa: BLE001
        return Response(json.dumps({"ok": False, "error": str(e)[:160]},
                                   ensure_ascii=False),
                        status=503, content_type="application/json; charset=utf-8")


@bp.post("/transcribe")
def asr_transcribe():
    body = request.get_data(cache=False)  # 内存直传，不落盘
    if not body:
        return Response(json.dumps({"ok": False, "error": "empty-body"},
                                   ensure_ascii=False),
                        status=400, content_type="application/json; charset=utf-8")
    req = urllib.request.Request(
        _ASR_BASE + "/transcribe", data=body,
        headers={"Content-Type": "audio/wav"}, method="POST")
    try:
        with _OPENER.open(req, timeout=60) as r:
            return Response(r.read(), status=r.status,
                            content_type="application/json; charset=utf-8")
    except urllib.error.HTTPError as e:
        return Response(e.read() or b'{"ok":false,"error":"asr-upstream"}',
                        status=e.code,
                        content_type="application/json; charset=utf-8")
    except Exception as e:  # noqa: BLE001 —— 服务不可用如实上报
        return Response(json.dumps(
            {"ok": False, "error": f"asr-unavailable: {str(e)[:120]}",
             "hint": "ASR 服务未启动：D:/RE.0_asr/.venv/Scripts/python.exe src/asr/service.py"},
            ensure_ascii=False),
            status=503, content_type="application/json; charset=utf-8")


def register_asr_api(app) -> None:
    """组合根入口（app.py 两行挂载惯例）。"""
    app.register_blueprint(bp)
