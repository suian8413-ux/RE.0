# -*- coding: utf-8 -*-
"""Agent / 助手对话 / 文件上下文蓝图。

覆盖：``/agent/chat``、``/agent/v3/chat``、``/agent/vlm/status``、
``/api/identity``、``/api/files``、``/api/files/<file_id>``。

迁移自 ``src/server/app.py``；请求字段、响应结构、错误码保持不变。
"""
from __future__ import annotations

import os
import sys
import uuid

from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename

from config import settings
from utils.paths import OUTPUT_DIR, effective_data_root

from .. import runtime as _runtime
from ..runtime import get_chat_agent, get_chat_session_lock
from ..runtime import get_file_store, get_v3_pipeline
from ._bindings import app_attr

bp = Blueprint("agent_chat", __name__)

_ACTION_MESSAGES = {
    "segment": "分割这个文件",
    "segment_and_check": "先检查这个文件的完整性，再分割并检查质量",
    "check": "检查这个文件的网格完整性",
}

_FILE_REFERENCE_WORDS = (
    "这个文件", "该文件", "上传的", "刚传", "这个模型", "这份模型",
    "这个网格", "该网格", "这个牙模", "这份牙模",
)


def _project_root() -> str:
    from utils.paths import ROOT_DIR
    return ROOT_DIR


def _refers_to_file(text: str) -> bool:
    return any(word in (text or "") for word in _FILE_REFERENCE_WORDS)


def _file_response(record) -> dict:
    from src.agent.features.registry import file_card
    return file_card(record, _project_root())


def _file_only_reply(record, card: dict) -> str:
    mesh = card.get("mesh") or {}
    size_mb = (card.get("file_size") or 0) / (1024 * 1024)
    vertices = mesh.get("vertices")
    faces = mesh.get("faces")
    detail = ""
    if vertices and faces:
        detail = f"，{vertices:,} 顶点 / {faces:,} 面片"
    actions = "、".join(item["label"] for item in
                        card.get("available_actions") or [])
    tail = (f"可以点下面的「{actions}」，或直接告诉我怎么处理。"
            if actions else "当前没有可执行操作，请查看下方原因。")
    return (f"已接收 {card['original_filename']}"
            f"（{size_mb:.2f} MB，网格校验通过{detail}）。"
            f"{tail}我不会自动开始分割。")


def _output_url(path: str | None) -> str | None:
    """把 OUTPUT_DIR 下的本地文件转成 /output/... 静态 URL。"""
    if not path:
        return None
    try:
        relative = os.path.relpath(os.path.abspath(path), OUTPUT_DIR)
    except (OSError, ValueError):
        return None
    if relative.startswith(".."):
        return None
    return "/output/" + relative.replace(os.sep, "/")


@bp.route("/agent/chat", methods=["POST"])
def agent_chat():
    """UI 聊天：文本或 multipart 文件 + 文本；规则/VLM 路由可切换。"""
    file_path = None
    file_name = None
    uploaded = request.files.get("file")

    if uploaded is not None:
        if not uploaded.filename:
            return jsonify({"code": 1, "msg": "文件名为空"}), 400
        extension = os.path.splitext(uploaded.filename)[1].lower()
        if extension not in (".obj", ".stl", ".ply"):
            return jsonify({"code": 1, "msg": f"不支持的文件格式: {extension}"}), 400
        message = request.form.get("message", "").strip()
        session_id = str(request.form.get("session_id") or uuid.uuid4())
        agent_mode = request.form.get("agent_mode", "rule")
        safe_name = secure_filename(uploaded.filename)
        if not safe_name or not safe_name.lower().endswith(extension):
            safe_name = f"upload_{uuid.uuid4().hex[:8]}{extension}"
        upload_dir = os.path.join(
            effective_data_root(_project_root()), "data", "processed",
            "agent_uploads",
            secure_filename(session_id) or "session",
            uuid.uuid4().hex[:8])
        os.makedirs(upload_dir, exist_ok=True)
        file_path = os.path.join(upload_dir, safe_name)
        uploaded.save(file_path)
        file_name = os.path.basename(uploaded.filename)
    else:
        data = request.get_json(silent=True) or {}
        message = str(data.get("message", "")).strip()
        session_id = str(data.get("session_id") or uuid.uuid4())
        agent_mode = str(data.get("agent_mode", "rule"))

    if not message and not file_path:
        return jsonify({"code": 1, "msg": "message 不能为空"}), 400
    if agent_mode not in ("rule", "vlm"):
        agent_mode = "rule"

    try:
        # V4.3.1：按会话串行（保护 ChatMemory），不同会话互不阻塞。
        with get_chat_session_lock(session_id):
            agent = get_chat_agent(session_id, agent_mode)
            reply = agent.respond(message, file_path=file_path,
                                  file_name=file_name)
        actual_mode = "vlm" if agent.vlm_router is not None else "rule"
        warning = None
        if agent_mode == "vlm" and actual_mode != "vlm":
            warning = ("VLM 不可用，已回退规则版："
                       + (_runtime._chat_vlm_error or "未知原因"))
        elif agent.last_vlm_error:
            warning = ("VLM 调用失败，已回退规则版："
                       + agent.last_vlm_error)
        images = []
        for item in (reply.images or []):
            url = _output_url(item.get("path"))
            if url:
                images.append({"url": url, "caption": item.get("caption", "")})
        return jsonify({
            "code": 0,
            "session_id": session_id,
            "reply": reply.text,
            "intent": reply.intent,
            "tool_calls": reply.tool_calls,
            "citations": reply.citations,
            "pending_action": reply.pending_action,
            "sample_name": reply.sample_name,
            "images": images,
            "agent_mode": actual_mode,
            "agent_warning": warning,
        })
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"Agent 失败: {exc}"}), 500


@bp.route("/api/identity")
def api_identity():
    """V4.3：助手身份与能力（前端身份卡/能力面板数据源，来自权威配置）。"""
    from src.agent.capabilities.registry import (get_capabilities,
                                                 get_capability_summary)
    from src.agent.config.assistant_identity import get_identity
    root = _project_root()
    caps = get_capabilities(root)
    return jsonify({"code": 0, "identity": get_identity(),
                    "capability_summary": get_capability_summary(root),
                    "by_status": caps["by_status"],
                    "capabilities": caps["capabilities"]})


@bp.route("/api/files", methods=["POST"])
def api_upload_file():
    """V4.3.1：上传文件 → 真实保存 → 网格校验 → file_id/可用操作。"""
    from src.agent.context.upload import UploadError, save_uploaded_file

    uploaded = request.files.get("file")
    if uploaded is None:
        return jsonify({"code": 1, "msg": "缺少 file 字段"}), 400
    conversation_id = str(
        request.form.get("conversation_id")
        or request.form.get("session_id") or uuid.uuid4())
    try:
        record = save_uploaded_file(
            uploaded, conversation_id, _project_root(), get_file_store())
    except UploadError as exc:
        return jsonify({"code": 1, "msg": exc.message,
                        "detail": exc.detail}), 400
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"上传失败: {exc}"}), 500
    card = _file_response(record)
    return jsonify({
        "code": 0,
        "conversation_id": conversation_id,
        "file": card,
        "available_actions": card.get("available_actions") or [],
        "unavailable_actions": card.get("unavailable_actions") or [],
    })


@bp.route("/api/files/<file_id>")
def api_get_file(file_id: str):
    record = get_file_store().get(file_id)
    if not record:
        return jsonify({"code": 1, "msg": "文件上下文不存在或已失效"}), 404
    card = _file_response(record)
    return jsonify({"code": 0, "file": card,
                    "available_actions": card.get("available_actions") or []})


@bp.route("/agent/v3/chat", methods=["POST"])
def agent_v3_chat():
    """V4.3.1 专业助手端点：文件上下文 → 计划 → 任务 → 确认 → 执行。

    JSON：{message, session_id?, file_id?, action?, confirm?}
    multipart：message + file + session_id? + action? + confirm?
    """
    from src.agent.context.upload import UploadError, save_uploaded_file

    uploaded = request.files.get("file")
    record = None
    if uploaded is not None:
        message = request.form.get("message", "").strip()
        conversation_id = str(
            request.form.get("session_id")
            or request.form.get("conversation_id") or uuid.uuid4())
        confirm = request.form.get("confirm") in ("1", "true", "True")
        action = str(request.form.get("action") or "").strip().lower()
        try:
            record = save_uploaded_file(
                uploaded, conversation_id, _project_root(), get_file_store())
        except UploadError as exc:
            return jsonify({"code": 1, "msg": exc.message,
                            "detail": exc.detail}), 400
    else:
        data = request.get_json(silent=True) or {}
        message = str(data.get("message", "")).strip()
        conversation_id = str(
            data.get("session_id") or data.get("conversation_id")
            or uuid.uuid4())
        file_id = str(data.get("file_id") or "").strip()
        action = str(data.get("action") or "").strip().lower()
        confirm = bool(data.get("confirm", False))
        if file_id:
            record = get_file_store().get(file_id)
            if record is None:
                return jsonify({"code": 1,
                                "msg": "文件上下文不存在或已失效，请重新上传"}), 404
        elif conversation_id and (action or _refers_to_file(message)):
            # 只有明确指代文件时才复用会话最近文件，避免"查病例"被文件劫持
            record = get_file_store().get_last_for_conversation(conversation_id)

    file_id = record["file_id"] if record else ""
    file_path = record["actual_storage_path"] if record else None
    card = _file_response(record) if record else None

    if not message and record is None:
        return jsonify({"code": 1, "msg": "message 不能为空"}), 400
    if not message and record is not None:
        return jsonify({
            "code": 0, "status": "waiting_for_user",
            "reply": _file_only_reply(record, card),
            "conversation_id": conversation_id,
            "file": card, "task_id": None, "plan": None,
            "available_actions": card.get("available_actions") or [],
            "unavailable_actions": card.get("unavailable_actions") or [],
            "uploaded_file": card["original_filename"],
        })
    if action and not message:
        message = _ACTION_MESSAGES.get(action, "")

    params = {"action": action, "file_id": file_id} if file_id else {}
    try:
        pipeline = get_v3_pipeline()
        # 不再持全局锁：每个请求独立；重任务由 TaskService 调度。
        out = pipeline.answer(
            message, confirm=confirm, file_path=file_path,
            params=params, conversation_id=conversation_id,
            file_id=file_id, task_service=app_attr("_get_task_service")())
        out["uploaded_file"] = (
            card["original_filename"] if card else None)
        out["file"] = card
        out["available_actions"] = (
            card.get("available_actions") if card else []) or []
        out["conversation_id"] = conversation_id
        return jsonify({"code": 0, **out})
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"V3 管道失败: {exc}"}), 500


@bp.route("/agent/vlm/status")
def agent_vlm_status():
    """VLM 依赖/权重自检（不加载模型，不占显存）。"""
    service_url = settings.vlm_service_url
    try:
        from src.agent.vlm.cloud import cloud_status
        cloud = cloud_status()
        if cloud is not None:
            return jsonify({
                "available": bool(cloud.get("ok")),
                "provider": "cloud_api",
                "mode": "cloud",
                "providers": cloud.get("providers", []),
                "stats": cloud.get("stats", {}),
            })
    except Exception:  # noqa: BLE001
        pass
    if service_url:
        try:
            from src.agent.vlm.http_client import HttpVLMClient
            health = HttpVLMClient(service_url).health()
            model = health.get("model") or {}
            return jsonify({
                "available": bool(health.get("ok")),
                "service_url": service_url,
                "model_path": health.get("model_path"),
                "device": health.get("device"),
                "model_type": model.get("model_type"),
                "quantize": model.get("quantize"),
                "quantize_mode": model.get("quantize_mode"),
                "python": sys.executable,
            })
        except Exception as exc:  # noqa: BLE001
            return jsonify({
                "available": False,
                "service_url": service_url,
                "error": f"{type(exc).__name__}: {exc}",
                "python": sys.executable,
            }), 200
    try:
        import transformers  # noqa: F401
        import qwen_vl_utils  # noqa: F401
        from src.agent.vlm.qwen2vl import describe, resolve_model_path
        path = resolve_model_path()
        weights = describe()
        return jsonify({"available": True, "model_path": str(path),
                        "model_type": weights.get("model_type"),
                        "quantize": weights.get("quantize_requested"),
                        "quantize_mode": weights.get("quantize_mode"),
                        "transformers": transformers.__version__,
                        "python": sys.executable})
    except Exception as exc:  # noqa: BLE001
        return jsonify({
            "available": False,
            "error": f"{type(exc).__name__}: {exc}",
            "python": sys.executable,
        }), 200
