<<<<<<< HEAD
"""
Flask 后端服务器：为 teeth_viewer_web.html 提供所有 API。

文件路径: src/server/app.py
作用: 接收 UI 上传的牙齿 3D 模型，调用推理模块，返回分割结果
新增文件
依赖: flask, src.inference.predictor, src.utils.paths
"""

import os
import sys
import json
import shutil
import tempfile
import platform
import threading
import time
import uuid

import numpy as np
from flask import (Flask, Response, request, jsonify, send_from_directory,
                   send_file, stream_with_context)
from werkzeug.utils import secure_filename

# ── 路径设置 ─────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from utils.paths import (ANNOTATIONS_LOWER_DIR, ANNOTATIONS_UPPER_DIR,
                         OUTPUT_DIR, SRC_DIR, find_annotation)
from inference.predictor import (predict_single, predict_single_enhanced,
                                 load_model, preprocess_mesh, run_inference,
                                 weld_mesh_vertices, CrownInputError,
                                 MissingCrownAnchorError)
from preprocess.voxelizer import GRID_SIZE, MIN_BOUND, PITCH, voxelize
from preprocess.mesh_loader import load_mesh_as_arrays
from preprocess.normalization import normalize_and_align
from preprocess.synth_crown_only import trim_crown_only
from preprocess.curvature import build_model_input

# ══════════════════════════════════════════════════════════
#  Flask 应用初始化
# ══════════════════════════════════════════════════════════

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB

# 全局模型缓存：按颌各一份（2026-10-17 上颌权重就位，上下颌都要能分割）
_models = {}

# Agent 聊天会话（2026-10-23）：每个浏览器 session 一个 ChatAgent。
_chat_agents = {}
_chat_locks: dict[str, threading.Lock] = {}
_chat_lock = threading.Lock()   # 只保护 _chat_agents/_chat_locks 字典

# V4.3.1：专业助手管道（AgentRouter + RAG + 4B）单例
# 只在创建时加锁；answer 本身不再持全局锁，避免跨会话串行。
_v3_pipeline_lock = threading.Lock()
_v3_pipeline = None

# V4.3.1：文件上下文 / 任务编排单例
_context_lock = threading.Lock()
_file_store = None
_task_service = None


def _get_chat_session_lock(session_id: str) -> threading.Lock:
    with _chat_lock:
        lock = _chat_locks.get(session_id)
        if lock is None:
            lock = threading.Lock()
            _chat_locks[session_id] = lock
        return lock


def _get_v3_pipeline():
    global _v3_pipeline
    if _v3_pipeline is None:
        with _v3_pipeline_lock:
            if _v3_pipeline is None:
                sys.path.insert(0, str(_PROJECT_ROOT))
                from scripts.agent_pipeline import AssistantPipeline
                _v3_pipeline = AssistantPipeline(enable_vlm=True)
    return _v3_pipeline


def _get_file_store():
    global _file_store
    if _file_store is None:
        with _context_lock:
            if _file_store is None:
                from src.agent.context.store import FileStore
                _file_store = FileStore(_PROJECT_ROOT)
    return _file_store


def _get_task_service():
    global _task_service
    if _task_service is None:
        with _context_lock:
            if _task_service is None:
                from src.agent.runtime.service import TaskService
                from src.agent.tools.v5_registry import build_v5_registry
                # M3-B2：V5 唯一装配入口——V4 工具 + 医学影像工具
                _task_service = TaskService(
                    _PROJECT_ROOT, build_v5_registry(_PROJECT_ROOT))
    return _task_service

# V5 Agent API 蓝图（A1 唯一改动点）：共享 TaskService 单例，root 隔离不变
from src.server.v5_agent_api import register_v5_blueprint
register_v5_blueprint(app, _get_task_service)

_chat_toolbox = None
_chat_vlm_router = None
_chat_vlm_failed = False
_chat_vlm_error = None

# 无同名标注 → 无法锚定牙冠域切面时的提示（2026-10-06：新模型下"不切割"不再产垃圾，
# 改为放行 + 显眼警告；用户勾选「此文件无牙龈」可静默）。
# 实测：新模型切割域逐类 Dice 0.869，未切割域 0.425~0.540。
NO_CUT_WARNING = ("未做牙冠域切割（找不到同名标注，无法锚定切面）。"
                  "若这是带牙龈的临床扫描，准确率会明显下降"
                  "（实测逐类 Dice 0.43~0.54，有标注时 0.87）。"
                  "若该文件本身无牙龈（牙模/牙冠域对象），可勾选「此文件无牙龈」跳过本提示。")

# 切割面在牙齿锚点外侧保留的余量（归一化单位；≈0.5mm 量级）
CUT_MARGIN_PITCH = 0.015


def get_model(jaw_type: str = "lower"):
    """获取全局模型单例，上下颌分别缓存。

    参数:
        jaw_type: 'lower' 或 'upper'

    返回:
        (model, device)。同一 jaw 只加载一次。
    """
    if jaw_type not in ("lower", "upper"):
        raise ValueError(f"jaw_type 必须是 lower 或 upper，收到 {jaw_type!r}")
    if jaw_type not in _models:
        _models[jaw_type] = load_model(jaw_type)
    return _models[jaw_type]


def _anchor_cut_keep(vn_z, pred, jaw_type: str):
    """模型预测锚定的牙冠域切面（归一化空间 z 轴，两端点共用）。

    normalize_and_align 的朝向约定（见 normalization.py:105-109）：
      - lower: 牙齿朝 +z，切掉最低牙齿体素下方的牙龈，保留 z >= z_cut；
      - upper: y/z 镜像后牙齿朝 -z，切掉最高牙齿体素上方的牙龈/腭侧，
               保留 z <= z_cut。

    参数:
        vn_z:  (N,) 归一化空间顶点 z 坐标
        pred:  (128,128,128) 体素预测（>0 为牙齿）
        jaw_type: 'lower' / 'upper'

    返回:
        (keep_mask, z_cut)；模型未检出牙齿时 (None, None)。
    """
    fgi = np.argwhere(pred > 0)
    if len(fgi) == 0:
        return None, None
    if jaw_type == "lower":
        z_cut = (float(MIN_BOUND[2])
                 + (float(fgi[:, 2].min()) + 0.5) * float(PITCH)
                 - CUT_MARGIN_PITCH)
        return np.asarray(vn_z) >= z_cut, z_cut
    z_cut = (float(MIN_BOUND[2])
             + (float(fgi[:, 2].max()) + 0.5) * float(PITCH)
             + CUT_MARGIN_PITCH)
    return np.asarray(vn_z) <= z_cut, z_cut


# ══════════════════════════════════════════════════════════
#  Agent 聊天接口（2026-10-23）
# ══════════════════════════════════════════════════════════

def _get_chat_agent(session_id: str, agent_mode: str = "rule"):
    """每个浏览器 session 一个 ChatAgent；按请求切换规则/VLM 路由。"""
    global _chat_toolbox, _chat_vlm_router, _chat_vlm_failed, _chat_vlm_error
    from src.agent.chat.agent import ChatAgent
    from src.agent.tools.project_tools import ProjectToolbox

    if _chat_toolbox is None:
        _chat_toolbox = ProjectToolbox()

    agent = _chat_agents.get(session_id)
    if agent is None:
        with _chat_lock:
            agent = _chat_agents.get(session_id)
            if agent is None:
                agent = ChatAgent(toolbox=_chat_toolbox)
                _chat_agents[session_id] = agent

    want_vlm = agent_mode == "vlm" or os.environ.get("RE0_CHAT_VLM") == "1"
    if want_vlm and _chat_vlm_failed:
        # 服务启动慢导致的首次失败不应永久锁死规则版：探活成功后清除标记。
        # 仅对独立服务生效；主进程内加载失败仍需人工排查，避免反复加载模型。
        service_url = os.environ.get("RE0_VLM_URL")
        if service_url:
            try:
                from src.agent.vlm.http_client import HttpVLMClient
                HttpVLMClient(service_url).health()
            except Exception:  # noqa: BLE001
                pass
            else:
                _chat_vlm_failed = False
                _chat_vlm_error = ""
                _chat_vlm_router = None
    if want_vlm and not _chat_vlm_failed:
        if _chat_vlm_router is None:
            try:
                from src.agent.vlm.router import VLMRouter
                service_url = os.environ.get("RE0_VLM_URL")
                if service_url:
                    from src.agent.vlm.http_client import HttpVLMClient
                    client = HttpVLMClient(service_url)
                    print(f"[OK] Chat VLM 使用独立服务: {service_url}")
                else:
                    from src.agent.vlm.qwen2vl import Qwen2VLClient
                    client = Qwen2VLClient()
                    print("[OK] Chat VLM 使用主进程内加载")
                _chat_vlm_router = VLMRouter(
                    client, _chat_toolbox.registry.specs())
            except Exception as exc:  # noqa: BLE001
                _chat_vlm_failed = True
                _chat_vlm_error = f"{type(exc).__name__}: {exc}"
                print(f"[WARN] Chat VLM 加载失败，使用规则版：{_chat_vlm_error}")
        agent.vlm_router = _chat_vlm_router
    else:
        agent.vlm_router = None
    return agent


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


@app.route("/agent/chat", methods=["POST"])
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
            _PROJECT_ROOT, "data", "processed", "agent_uploads",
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
        with _get_chat_session_lock(session_id):
            agent = _get_chat_agent(session_id, agent_mode)
            reply = agent.respond(message, file_path=file_path,
                                  file_name=file_name)
        actual_mode = "vlm" if agent.vlm_router is not None else "rule"
        warning = None
        if agent_mode == "vlm" and actual_mode != "vlm":
            warning = ("VLM 不可用，已回退规则版："
                       + (_chat_vlm_error or "未知原因"))
        elif agent.last_vlm_error:
            warning = ("VLM 调用失败，已回退规则版："
                       + agent.last_vlm_error)
        images = []
        for item in (reply.images or []):
            url = _output_url(item.get("path"))
            if url:
                images.append({
                    "url": url,
                    "caption": item.get("caption", ""),
                })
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


@app.route("/api/identity")
def api_identity():
    """V4.3：助手身份与能力（前端身份卡/能力面板数据源，来自权威配置）。"""
    from src.agent.config.assistant_identity import get_identity
    from src.agent.capabilities.registry import (
        get_capabilities, get_capability_summary)
    ident = get_identity()
    caps = get_capabilities(_PROJECT_ROOT)
    return jsonify({"code": 0, "identity": ident,
                    "capability_summary": get_capability_summary(
                        _PROJECT_ROOT),
                    "by_status": caps["by_status"],
                    "capabilities": caps["capabilities"]})


_ACTION_MESSAGES = {
    "segment": "分割这个文件",
    "segment_and_check": "先检查这个文件的完整性，再分割并检查质量",
    "check": "检查这个文件的网格完整性",
}

_FILE_REFERENCE_WORDS = (
    "这个文件", "该文件", "上传的", "刚传", "这个模型", "这份模型",
    "这个网格", "该网格", "这个牙模", "这份牙模",
)


def _refers_to_file(text: str) -> bool:
    return any(word in (text or "") for word in _FILE_REFERENCE_WORDS)


def _file_response(record) -> dict:
    from src.agent.features.registry import file_card
    return file_card(record, _PROJECT_ROOT)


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


@app.route("/api/files", methods=["POST"])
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
            uploaded, conversation_id, _PROJECT_ROOT, _get_file_store())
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


@app.route("/api/files/<file_id>")
def api_get_file(file_id: str):
    record = _get_file_store().get(file_id)
    if not record:
        return jsonify({"code": 1, "msg": "文件上下文不存在或已失效"}), 404
    card = _file_response(record)
    return jsonify({"code": 0, "file": card,
                    "available_actions": card.get("available_actions") or []})


@app.route("/agent/v3/chat", methods=["POST"])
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
                uploaded, conversation_id, _PROJECT_ROOT,
                _get_file_store())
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
            record = _get_file_store().get(file_id)
            if record is None:
                return jsonify({"code": 1,
                                "msg": "文件上下文不存在或已失效，请重新上传"}), 404
        elif conversation_id and (action or _refers_to_file(message)):
            # 只有明确指代文件时才复用会话最近文件，避免"查病例"被文件劫持
            record = _get_file_store().get_last_for_conversation(
                conversation_id)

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
        pipeline = _get_v3_pipeline()
        # 不再持全局锁：每个请求独立；重任务由 TaskService 调度。
        out = pipeline.answer(
            message, confirm=confirm, file_path=file_path,
            params=params, conversation_id=conversation_id,
            file_id=file_id, task_service=_get_task_service())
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


def _task_grant_binding(task_id: str, payload: dict) -> dict:
    """M3-A：构造与 TaskService.confirm() 消费端一致的服务端票据绑定。"""
    plan = payload.get("plan") or {}
    return {
        "plan_id": str(plan.get("plan_id") or task_id),
        "plan_version": plan.get("plan_version") or payload.get("plan_version") or 0,
        "step_id": str(plan.get("pending_step_id") or task_id),
        "tool_id": str(plan.get("kind") or "task"),
        "task_id": task_id,
    }


@app.route("/api/tasks/<task_id>")
def api_task_detail(task_id: str):
    try:
        payload = _get_task_service().payload(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    # M3-A：等待确认时由服务端签发票据（不可预测、绑定任务、一次性）。
    # 客户端只能原样出示，不能自行构造。
    if payload.get("status") == "WAITING_FOR_CONFIRMATION":
        from src.agent.v5.authorization import get_authority, session_principal
        sid = str(request.args.get("session_id") or "")
        binding = _task_grant_binding(task_id, payload)
        grant = get_authority().issue(
            principal=session_principal(sid), conversation_id=sid,
            arguments={}, **binding)
        payload["confirmation"] = grant.public_view()
    return jsonify({"code": 0, **payload})


@app.route("/api/tasks/<task_id>/confirm", methods=["POST"])
def api_task_confirm(task_id: str):
    data = request.get_json(silent=True) or {}
    token = str(data.get("confirmation_token")
                or request.form.get("confirmation_token") or "") or None
    sid = str(data.get("session_id")
              or request.form.get("session_id") or "")
    try:
        payload = _get_task_service().confirm(
            task_id, grant_token=token, session_id=sid)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    except PermissionError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 409
    return jsonify({"code": 0, **payload})


@app.route("/api/tasks/<task_id>/cancel", methods=["POST"])
def api_task_cancel(task_id: str):
    try:
        payload = _get_task_service().cancel(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    return jsonify({"code": 0, **payload})


@app.route("/api/tasks/<task_id>/events")
def api_task_events(task_id: str):
    """V4.3.1：SSE 兼容接口（前端当前用轮询；后续可切换为事件流）。"""
    service = _get_task_service()
    try:
        service.payload(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404

    def _stream():
        last = 0
        deadline = time.time() + 600
        while time.time() < deadline:
            for event in service.tasks.events(task_id):
                if event["event_id"] <= last:
                    continue
                last = event["event_id"]
                yield ("event: " + event["event_type"] + "\n"
                       + "data: " + json.dumps(event, ensure_ascii=False)
                       + "\n\n")
            task = service.tasks.get(task_id)
            if task and task["status"] in ("COMPLETED", "FAILED",
                                           "CANCELLED", "INTERRUPTED"):
                yield "event: done\ndata: {}\n\n"
                return
            time.sleep(0.8)

    return Response(stream_with_context(_stream()),
                    mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache",
                             "X-Accel-Buffering": "no"})


@app.route("/api/qc/<sample_id>")
def api_qc(sample_id: str):
    """V4.1：QC 四态报告（真实 qc.py 结果，前端不得二次加工状态）。"""
    from src.agent.qc import run_full_qc
    try:
        return jsonify({"code": 0,
                        **run_full_qc(sample_id, _PROJECT_ROOT)})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"code": 1, "msg": f"QC 失败: {exc}"}), 500


@app.route("/api/mcp/status")
def api_mcp_status():
    """V4.2：MCP 生态真实状态（不虚构连接状态）。

    架构事实：MCP Server 为 stdio 传输，由 MCP 客户端按需拉起子进程；
    Flask 进程内不存在常驻 MCP 连接——connection_state 如实标
    not_applicable。本地 13 工具的最近调用来自 AuditLogger 真实日志。
    """
    import asyncio

    from src.agent.mcp_server.server import build_server

    # MCP 注册清单（真实实例化获取）
    server = build_server()

    async def _collect():
        tools = await server.list_tools()
        return [{"name": t.name,
                 "description": (t.description or "")[:120],
                 "read_only": bool(t.annotations and t.annotations.read_only_hint)
                 if t.annotations else None} for t in tools]

    mcp_tools = asyncio.run(_collect())

    # 本地工具最近调用（AuditLogger 真实日志，output/_agent/audit.jsonl）
    audit_path = os.path.join(_PROJECT_ROOT, "output", "_agent",
                              "audit.jsonl")
    recent: dict[str, dict] = {}
    if os.path.isfile(audit_path):
        with open(audit_path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()[-500:]
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            tool = entry.get("tool")
            if tool:
                recent[tool] = {"ok": entry.get("ok"),
                                "timestamp": entry.get("timestamp", "")}
    return jsonify({
        "code": 0,
        "service": "re0-project",
        "transport": "stdio（由 MCP 客户端按需拉起，无常驻连接）",
        "connection_state": "not_applicable（stdio 按需拉起，无持久连接可测）",
        "in_flask_process": False,
        "mcp_registered_tools": mcp_tools,
        "local_tools_recent_calls": recent,
        "note": ("'最近调用'仅覆盖本地 ToolRegistry 工具（审计日志）;"
                 "MCP 协议级调用发生在 MCP 客户端进程，本服务无法检测。"),
    })


@app.route("/api/tasks")
def api_tasks():
    """V4.3.1：任务列表（优先新任务库；无记录时回退旧 tasks.jsonl）。"""
    from src.agent.taskstore import query_tasks
    status = request.args.get("status") or None
    sample_id = request.args.get("sample_id") or None
    try:
        limit = min(50, max(1, int(request.args.get("limit", 10))))
    except ValueError:
        limit = 10

    service = _get_task_service()
    try:
        rows = service.list(limit=50).get("tasks") or []
    except Exception:  # noqa: BLE001
        rows = []
    mapped = []
    for row in rows:
        plan = row.get("plan") or {}
        result = service._result(plan)  # 轻量：只读计划内已有结果
        display = {
            "COMPLETED": "succeeded",
            "FAILED": "failed",
            "CANCELLED": "cancelled",
            "INTERRUPTED": "interrupted",
            "WAITING_FOR_CONFIRMATION": "needs_review",
            "RUNNING": "running",
            "CREATED": "pending",
            "WAITING_FOR_INPUT": "needs_input",
        }.get(row.get("status"), str(row.get("status", "")).lower())
        item = {
            "task_id": row.get("task_id"),
            "task_type": row.get("kind"),
            "goal": row.get("goal"),
            "status": display,
            "created_at": row.get("created_at"),
            "recorded_at": row.get("updated_at"),
            "sample_ids": [result["sample_id"]] if result.get(
                "sample_id") else [],
            "steps": plan.get("steps") or [],
            "error_message": row.get("error", ""),
            "source": "v431",
        }
        if status and display != status:
            continue
        if sample_id and sample_id not in item["sample_ids"]:
            continue
        mapped.append(item)
    if mapped:
        return jsonify({"code": 0, "available": True,
                        "total": len(mapped),
                        "tasks": mapped[:limit],
                        "note": "来自 output/agent/agent_context.db 真实任务记录"})
    return jsonify({"code": 0,
                    **query_tasks(_PROJECT_ROOT, status=status,
                                  sample_id=sample_id, limit=limit)})


@app.route("/agent/vlm/status")
def agent_vlm_status():
    """VLM 依赖/权重自检（不加载模型，不占显存）。"""
    service_url = os.environ.get("RE0_VLM_URL")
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


# ══════════════════════════════════════════════════════════
#  页面路由
# ══════════════════════════════════════════════════════════

@app.route("/")
def index():
    """健康检查 + 重定向到查看器。"""
    return jsonify({"status": "ok", "message": "Teeth Segmentation Server"})


@app.route("/viewer")
def viewer():
    """返回 3D 查看器页面。"""
    html_path = os.path.join(SRC_DIR, "ui", "teeth_viewer_web.html")
    if not os.path.exists(html_path):
        return "HTML 文件不存在", 404
    return send_file(html_path, mimetype="text/html")


# ══════════════════════════════════════════════════════════
#  核心 API
# ══════════════════════════════════════════════════════════

@app.route("/segment", methods=["POST"])
def segment():
    """接收上传的牙齿模型文件，执行 AI 分割，返回牙齿列表。

    请求: multipart/form-data
        - file: .obj / .stl / .ply 文件
        - jaw_type: 'lower' 或 'upper'

    返回: JSON
        - code: 0=成功, 1=失败
        - teeth: [{name, glb_url}, ...]
        - sample_name: 样本名称
        - msg: 错误信息（失败时）
    """
    # 参数校验
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    # 保存上传文件到临时目录
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    # 原始文件名必须留着：牙冠域切割的锚点靠它找同名标注 JSON
    upload_name = os.path.basename(file.filename)
    # 用户声明"此文件无牙龈"（牙模/已是牙冠域）→ 无标注时静默，不报警告
    assume_crown = request.form.get("assume_crown", "0") in ("1", "true", "True")

    try:
        model, device = get_model(jaw_type)

        # 推理（无同名标注时放行但不切割，见 NO_CUT_WARNING）
        cut_meta = {}
        results = predict_single(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
            base_name=upload_name,
            on_missing_anchor="pass",
            meta_out=cut_meta,
        )
        if not cut_meta.get("applied") and not assume_crown:
            cut_meta["warning"] = NO_CUT_WARNING

        if not results:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        # 找到输出目录（results 里的 glb_path 都在同一目录下）
        sample_dir = os.path.dirname(results[0]["glb_path"])
        sample_name = os.path.basename(sample_dir)

        # 构建返回数据
        teeth = []
        for r in results:
            # glb_url 是相对于 output/ 的路径
            glb_rel = os.path.relpath(r["glb_path"], OUTPUT_DIR)
            glb_url = "/output/" + glb_rel.replace("\\", "/")
            teeth.append({
                "name": r["name"],
                "glb_url": glb_url,
            })

        msg = f"分割完成，共 {len(teeth)} 颗牙齿"
        if cut_meta.get("warning"):
            msg += " · ⚠ " + cut_meta["warning"]
        return jsonify({
            "code": 0,
            "teeth": teeth,
            "sample_name": sample_name,
            "cut": cut_meta,
            "msg": msg,
        })

    except MissingCrownAnchorError as e:
        # 缺同名标注：模型只在切割域上训练过，明确失败而不是静默产出垃圾
        return jsonify({"code": 1, "reason": "no_annotation", "msg": str(e)}), 400

    except CrownInputError as e:
        # 切割异常（标注长度不匹配 / 保留比例越界）
        return jsonify({"code": 1, "reason": "cut_failed", "msg": str(e)}), 422

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        # 清理临时文件
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


@app.route("/segment-enhanced", methods=["POST"])
def segment_enhanced():
    """增强版分割：返回原始 mesh + 顶点标签（高质量可视化）。

    请求: multipart/form-data
        - file: .obj / .stl / .ply 文件
        - jaw_type: 'lower' 或 'upper'

    返回: JSON
        - code: 0=成功, 1=失败
        - verts: (N, 3) 顶点坐标
        - faces: (M, 3) 面片索引
        - vertex_labels: (N,) 顶点标签 (0=bg, 1..14=tooth)
        - teeth_info: [{name, fdi_id, vertex_count}, ...]
        - msg: 错误信息（失败时）
    """
    # 参数校验
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    # 保存上传文件到临时目录
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    # 原始文件名必须留着：牙冠域切割的锚点靠它找同名标注 JSON
    upload_name = os.path.basename(file.filename)
    # 用户声明"此文件无牙龈"（牙模/已是牙冠域）→ 无标注时静默，不报警告
    assume_crown = request.form.get("assume_crown", "0") in ("1", "true", "True")

    try:
        model, device = get_model(jaw_type)

        # 增强版推理（无同名标注时放行但不切割，见 NO_CUT_WARNING）
        result = predict_single_enhanced(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
            base_name=upload_name,
            on_missing_anchor="pass",
        )
        cut_meta = dict(result.get('cut') or {})
        if not cut_meta.get("applied") and not assume_crown:
            cut_meta["warning"] = NO_CUT_WARNING

        if not result['teeth_info']:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        # 返回顶点坐标、面片、标签
        # 注意：顶点坐标需要转换为列表才能 JSON 序列化
        return jsonify({
            "code": 0,
            "verts": result['verts_orig'].tolist(),
            "faces": result['faces_orig'].tolist(),
            "vertex_labels": result['vertex_labels'].tolist(),
            "teeth_info": result['teeth_info'],
            "cut": cut_meta,
            "msg": f"增强分割完成，共 {len(result['teeth_info'])} 颗牙齿",
        })

    except MissingCrownAnchorError as e:
        # 缺同名标注：模型只在切割域上训练过，明确失败而不是静默产出垃圾
        return jsonify({"code": 1, "reason": "no_annotation", "msg": str(e)}), 400

    except CrownInputError as e:
        # 切割异常（标注长度不匹配 / 保留比例越界）
        return jsonify({"code": 1, "reason": "cut_failed", "msg": str(e)}), 422

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        # 清理临时文件
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


# ══════════════════════════════════════════════════════════
#  历史记录 API
# ══════════════════════════════════════════════════════════

@app.route("/api/samples")
def list_samples():
    """列出所有历史分割记录。

    返回: JSON
        - code: 0=成功
        - samples: [{name, tooth_count}, ...]
    """
    if not os.path.isdir(OUTPUT_DIR):
        return jsonify({"code": 0, "samples": []})

    samples = []
    for name in sorted(os.listdir(OUTPUT_DIR)):
        sample_dir = os.path.join(OUTPUT_DIR, name)
        if not os.path.isdir(sample_dir):
            continue
        # 统计 .stl 文件数
        stl_count = len([f for f in os.listdir(sample_dir) if f.endswith(".stl")])
        if stl_count > 0:
            samples.append({"name": name, "tooth_count": stl_count})

    return jsonify({"code": 0, "samples": samples})


@app.route("/api/teeth/<sample_name>")
def get_sample_teeth(sample_name):
    """获取某个样本的牙齿列表。

    参数:
        sample_name: 样本名称（目录名）

    返回: JSON
        - code: 0=成功
        - teeth: [{name, glb_url}, ...]
    """
    sample_dir = os.path.join(OUTPUT_DIR, sample_name)
    if not os.path.isdir(sample_dir):
        return jsonify({"code": 1, "msg": f"样本不存在: {sample_name}"}), 404

    teeth = []
    for fname in sorted(os.listdir(sample_dir)):
        if fname.endswith(".glb"):
            glb_url = f"/output/{sample_name}/{fname}"
            teeth.append({"name": fname.replace(".glb", ".stl"), "glb_url": glb_url})

    return jsonify({"code": 0, "teeth": teeth})


# ══════════════════════════════════════════════════════════
#  预处理查看 / 切割预览（2026-10-05 新增，独立于分割流程）
# ══════════════════════════════════════════════════════════

def _accept_mesh_upload():
    """公共文件校验。成功 → ((tmp_dir, tmp_path, jaw_type, base), None)；
    失败 → (None, (响应, 状态码))。"""
    if "file" not in request.files:
        return None, (jsonify({"code": 1, "msg": "未上传文件"}), 400)
    file = request.files["file"]
    if not file.filename:
        return None, (jsonify({"code": 1, "msg": "文件名为空"}), 400)
    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return None, (jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400)
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return None, (jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400)
    tmp_dir = tempfile.mkdtemp(prefix="teeth_preview_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    base = os.path.splitext(os.path.basename(file.filename))[0]
    return (tmp_dir, tmp_path, jaw_type, base), None


@app.route("/preprocess-view", methods=["POST"])
def preprocess_view():
    """预处理可视化：返回 归一化网格 + 128³ 体素占用（模型真实输入）。

    与 batch_preprocess 同口径：默认先做牙冠域切割（12.stl 式）——
      ① 服务器存在同名标注 JSON → 标注锚定切割（与切割管线同款，原始空间）
      ② 否则（临床文件）→ 对应颌的模型预测锚定（归一化空间切割）
    传表单 cut=0 可查看未切割的原始预处理结果。
    返回: {code, verts, faces, voxel_lin, pitch, min_bound, fg_ratio, n_voxels, cut, msg}
    """
    task, err = _accept_mesh_upload()
    if err is not None:
        return err
    tmp_dir, tmp_path, jaw_type, base = task
    do_cut = request.form.get("cut", "1") not in ("0", "false", "False")
    try:
        verts, faces = load_mesh_as_arrays(tmp_path)
        cut_note = "未切割"
        normed_verts = None  # 模型锚定路径已在归一化空间完成切割

        if do_cut:
            jp = _find_annotation(base, jaw_type)
            if jp is not None:
                with open(jp, "r", encoding="utf-8") as f:
                    lab = np.asarray(json.load(f)["labels"], dtype=np.int64)
                try:
                    verts, faces, _lab, _used, tinfo = trim_crown_only(verts, faces, lab)
                    cut_note = (f"牙冠域切割·标注锚定"
                                f"（{os.path.basename(jp)}，保留 {tinfo['frac']:.0%}）")
                except ValueError as ex:
                    cut_note = f"未切割（标注锚定失败: {ex}）"
            else:
                # 无同名标注：先用对应颌的模型跑未切割体素，按牙齿锚点定切面
                voxel_uncut, _vo, faces_uncut, _npx, verts_uncut = preprocess_mesh(tmp_path, jaw_type)
                model, device = get_model(jaw_type)
                model_in = build_model_input(voxel_uncut, verts_uncut, faces_uncut)
                pred, _probs = run_inference(model, model_in, device)
                vn_u = np.asarray(verts_uncut, dtype=np.float64)
                keep_v, z_cut = _anchor_cut_keep(vn_u[:, 2], pred, jaw_type)
                if keep_v is not None:
                    keep_f = keep_v[faces_uncut].all(axis=1)
                    if keep_v.mean() > 0.05 and int(keep_f.sum()) > 0:
                        used = np.unique(faces_uncut[keep_f])
                        remap = np.full(len(vn_u), -1, dtype=np.int64)
                        remap[used] = np.arange(len(used))
                        normed_verts = vn_u[used]
                        faces = remap[faces_uncut[keep_f]]
                        # 2026-10-06 实测：未切割输入上模型预测不可靠，该锚点偏 3.5~15mm
                        cut_note = (f"牙冠域切割·模型锚定（保留 {keep_v.mean():.0%}）"
                                    f" · 警告：模型锚点实测偏 3.5~15mm，仅供参考")
                    else:
                        cut_note = "未切割（模型锚定异常）"
                else:
                    cut_note = "未切割（模型未检出牙齿）"

        if normed_verts is None:
            vn, fn = normalize_and_align(verts, faces, jaw=jaw_type)
            vn = np.asarray(vn, dtype=np.float64)
        else:
            vn, fn = normed_verts, faces
        fn = np.asarray(fn, dtype=np.int64)

        voxel = voxelize(vn, fn, grid_size=GRID_SIZE)
        # 焊接（STL 面汤 → 共享顶点）供前端高效渲染
        _vw, fw, (vnw,), _inv = weld_mesh_vertices(vn, fn, extras=(vn,))
        vnw = np.asarray(vnw, dtype=np.float64)
        idx = np.argwhere(voxel > 0)
        lin = (idx[:, 0].astype(np.int64) * GRID_SIZE + idx[:, 1]) * GRID_SIZE + idx[:, 2]
        fg_ratio = float((voxel > 0).mean())
        return jsonify({
            "code": 0,
            "verts": np.round(vnw, 4).tolist(),
            "faces": np.asarray(fw).tolist(),
            "voxel_lin": lin.tolist(),
            "pitch": float(PITCH),
            "min_bound": float(MIN_BOUND[0]),
            "fg_ratio": fg_ratio,
            "n_voxels": int(lin.size),
            "cut": bool(do_cut),
            "msg": (f"{cut_note} · 归一化网格 {len(vnw):,} 顶点，"
                    f"体素 {int(lin.size):,}，前景占比 {fg_ratio:.2%}"),
        })
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"预处理失败: {str(e)}"}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _find_annotation(base_name, jaw_type):
    """训练样例 QC：按文件名到标注目录找同名 JSON（共享 helper，2026-10-06 下沉）。"""
    return find_annotation(base_name, jaw_type)


def _write_obj(path, verts, faces):
    with open(path, "w", encoding="utf-8") as f:
        for v in verts:
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
        for t in faces:
            f.write(f"f {t[0] + 1} {t[1] + 1} {t[2] + 1}\n")


@app.route("/cut-preview", methods=["POST"])
def cut_preview():
    """牙模化切割预览：切掉牙龈 → 12.stl 式牙冠域（返回切割后网格 + 下载链接）。

    切割锚定（归一化空间；下颌牙齿朝 +z、上颌朝 -z，见 _anchor_cut_keep）：
      ① 服务器存在同名标注 JSON → 标注锚定（与 synth_crown_only 同口径）
      ② 否则 → 对应颌的模型预测锚定（下颌取最低 / 上颌取最高牙齿体素）
    """
    task, err = _accept_mesh_upload()
    if err is not None:
        return err
    tmp_dir, tmp_path, jaw_type, base = task
    try:
        voxel, verts_orig, faces_orig, _np, verts_norm = preprocess_mesh(tmp_path, jaw_type)
        # 双通道输入须在焊接前拼（凹度逐顶点算，顶点集不能变）
        model_in = build_model_input(voxel, verts_norm, faces_orig)
        vw, fw, (vnw,), inv = weld_mesh_vertices(verts_orig, faces_orig, extras=(verts_norm,))
        vnw = np.asarray(vnw, dtype=np.float64)
        fw = np.asarray(fw, dtype=np.int64)

        jp = _find_annotation(base, jaw_type)
        if jp is not None:
            with open(jp, "r", encoding="utf-8") as f:
                lab = np.asarray(json.load(f)["labels"], dtype=np.int64)
            lab_w = np.zeros(len(vw), dtype=np.int64)
            lab_w[inv] = lab
            tooth = lab_w > 0
            if int(tooth.sum()) < 100:
                return jsonify({"code": 1, "msg": "同名标注里牙齿顶点过少"}), 400
            if jaw_type == "lower":
                # 牙冠朝 +z：切在最低牙齿顶点的牙龈侧
                z_cut = float(np.percentile(vnw[tooth, 2], 0.5)) - CUT_MARGIN_PITCH
                keep_v = vnw[:, 2] >= z_cut
            else:
                # 牙冠朝 -z：切在最高牙齿顶点的牙龈侧
                z_cut = float(np.percentile(vnw[tooth, 2], 99.5)) + CUT_MARGIN_PITCH
                keep_v = vnw[:, 2] <= z_cut
            anchor = f"标注锚定（{os.path.basename(jp)}）"
        else:
            model, device = get_model(jaw_type)
            pred, _probs = run_inference(model, model_in, device)
            keep_v, z_cut = _anchor_cut_keep(vnw[:, 2], pred, jaw_type)
            if keep_v is None:
                return jsonify({"code": 1, "msg": "模型未检出牙齿，无法锚定切割"}), 400
            # 2026-10-06 实测：未切割输入上模型预测不可靠，该锚点偏 3.5~15mm
            anchor = "模型预测锚定（警告：锚点实测偏 3.5~15mm，仅供参考）"

        keep_f = keep_v[fw].all(axis=1)
        if keep_v.mean() < 0.05 or int(keep_f.sum()) == 0:
            return jsonify({"code": 1, "msg": "切割后几何为空（锚定异常）"}), 500

        used = np.unique(fw[keep_f])
        remap = np.full(len(vw), -1, dtype=np.int64)
        remap[used] = np.arange(len(used))
        out_v = vnw[used]
        out_f = remap[fw[keep_f]]

        # 保存预览文件（归一化空间坐标）供下载
        out_name = base + "_cut_preview.obj"
        out_dir = os.path.join(OUTPUT_DIR, "cut_preview")
        os.makedirs(out_dir, exist_ok=True)
        _write_obj(os.path.join(out_dir, out_name), out_v, out_f)

        return jsonify({
            "code": 0,
            "verts": np.round(out_v, 4).tolist(),
            "faces": out_f.tolist(),
            "kept_frac": float(keep_v.mean()),
            "z_cut": z_cut,
            "anchor": anchor,
            "download_url": f"/output/cut_preview/{out_name}",
            "msg": f"{anchor}，保留顶点 {keep_v.mean():.0%}（预览为归一化空间）",
        })
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"切割失败: {str(e)}"}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ══════════════════════════════════════════════════════════
#  静态文件服务（输出目录）
# ══════════════════════════════════════════════════════════

@app.route("/output/<path:filepath>")
def serve_output(filepath):
    """提供输出目录下的 GLB/STL 文件下载。"""
    return send_from_directory(OUTPUT_DIR, filepath)


# ══════════════════════════════════════════════════════════
#  下载 API（保存到桌面）
# ══════════════════════════════════════════════════════════

def _get_desktop_path():
    """跨平台获取桌面路径。"""
    if platform.system() == "Windows":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    elif platform.system() == "Darwin":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    else:
        return os.path.join(os.path.expanduser("~"), "桌面")


def _get_artifact_store():
    """M3-A：受控产物登记库（独立业务库，不是生产 agent_context.db）。

    M4 将把它整合进 V5 正式存储层；在此之前下载只认已登记的产物。
    """
    from src.imaging.artifacts import ArtifactStore
    db = os.path.join(_PROJECT_ROOT, "artifacts", "artifact_registry.sqlite3")
    os.makedirs(os.path.dirname(db), exist_ok=True)
    return ArtifactStore(db)


@app.route("/api/download-to-desktop", methods=["POST"])
def download_to_desktop():
    """M3-A 安全下载（P0-08）：只认服务端登记的 artifact_id。

    不再接受客户端 sample_name / tooth_name，不再写服务器桌面，
    路径由服务端解析并做根约束与 SHA-256 校验。
    """
    data = request.get_json(silent=True) or {}
    aid = str(data.get("artifact_id")
              or request.form.get("artifact_id") or "")
    from src.imaging.security.artifact_access import (
        ArtifactAccessError, resolve_artifact)
    try:
        path = resolve_artifact(aid, store=_get_artifact_store(),
                                root=_PROJECT_ROOT)
    except ArtifactAccessError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 403
    return send_file(str(path), as_attachment=True,
                     download_name=path.name)


@app.route("/api/download-all-to-desktop", methods=["POST"])
def download_all_to_desktop():
    """M3-A 安全批量导出（P0-01）：只认已登记的 artifact_id 列表，内存 zip。

    不枚举客户端给定目录、不创建客户端指定目标目录、不写服务器桌面。
    """
    data = request.get_json(silent=True) or {}
    ids = data.get("artifact_ids") or []
    if not isinstance(ids, list) or not ids:
        return jsonify({"code": 1, "msg": "缺少 artifact_ids"}), 400
    from src.imaging.security.artifact_access import (
        ArtifactAccessError, build_artifact_zip)
    try:
        buf, _names = build_artifact_zip(
            [str(x) for x in ids], store=_get_artifact_store(),
            root=_PROJECT_ROOT)
    except ArtifactAccessError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 403
    return send_file(buf, as_attachment=True,
                     download_name="re0_artifacts.zip",
                     mimetype="application/zip")


# ══════════════════════════════════════════════════════════
#  启动
# ══════════════════════════════════════════════════════════

def create_app():
    """工厂函数：创建并返回 Flask 应用。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return app


if __name__ == "__main__":
    print("=" * 50)
    print("[*] 牙齿分割服务器")
    print("=" * 50)
    print(f"项目根目录: {_PROJECT_ROOT}")
    print(f"输出目录  : {OUTPUT_DIR}")
    print(f"查看器地址: http://localhost:8000/viewer")
    print("=" * 50)

    # 预加载模型（上下颌各一份）
    print("正在加载模型...")
    for _jaw in ("lower", "upper"):
        try:
            get_model(_jaw)
        except FileNotFoundError as e:
            print(f"[WARN] {_jaw} 模型未找到（该颌请求会失败）: {e}")
    print("模型加载完成！\n")

=======
"""
Flask 后端服务器：为 teeth_viewer_web.html 提供所有 API。

文件路径: src/server/app.py
作用: 接收 UI 上传的牙齿 3D 模型，调用推理模块，返回分割结果
新增文件
依赖: flask, src.inference.predictor, src.utils.paths
"""

import os
import sys
import json
import shutil
import tempfile
import platform
import threading
import time
import uuid

import numpy as np
from flask import (Flask, Response, request, jsonify, send_from_directory,
                   send_file, stream_with_context)
from werkzeug.utils import secure_filename

# ── 路径设置 ─────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from utils.paths import (ANNOTATIONS_LOWER_DIR, ANNOTATIONS_UPPER_DIR,
                         OUTPUT_DIR, SRC_DIR, find_annotation)
from inference.predictor import (predict_single, predict_single_enhanced,
                                 load_model, preprocess_mesh, run_inference,
                                 weld_mesh_vertices, CrownInputError,
                                 MissingCrownAnchorError)
from preprocess.voxelizer import GRID_SIZE, MIN_BOUND, PITCH, voxelize
from preprocess.mesh_loader import load_mesh_as_arrays
from preprocess.normalization import normalize_and_align
from preprocess.synth_crown_only import trim_crown_only
from preprocess.curvature import build_model_input

# ══════════════════════════════════════════════════════════
#  Flask 应用初始化
# ══════════════════════════════════════════════════════════

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB

# 全局模型缓存：按颌各一份（2026-10-17 上颌权重就位，上下颌都要能分割）
_models = {}

# Agent 聊天会话（2026-10-23）：每个浏览器 session 一个 ChatAgent。
_chat_agents = {}
_chat_locks: dict[str, threading.Lock] = {}
_chat_lock = threading.Lock()   # 只保护 _chat_agents/_chat_locks 字典

# V4.3.1：专业助手管道（AgentRouter + RAG + 4B）单例
# 只在创建时加锁；answer 本身不再持全局锁，避免跨会话串行。
_v3_pipeline_lock = threading.Lock()
_v3_pipeline = None

# V4.3.1：文件上下文 / 任务编排单例
_context_lock = threading.Lock()

# Character System 运行时（M3 可选增强；None = 未挂接/降级）
_character_runtime = None
_file_store = None
_task_service = None


def _get_chat_session_lock(session_id: str) -> threading.Lock:
    with _chat_lock:
        lock = _chat_locks.get(session_id)
        if lock is None:
            lock = threading.Lock()
            _chat_locks[session_id] = lock
        return lock


def _get_v3_pipeline():
    global _v3_pipeline
    if _v3_pipeline is None:
        with _v3_pipeline_lock:
            if _v3_pipeline is None:
                sys.path.insert(0, str(_PROJECT_ROOT))
                from scripts.agent_pipeline import AssistantPipeline
                _v3_pipeline = AssistantPipeline(enable_vlm=True)
    return _v3_pipeline


def _get_file_store():
    global _file_store
    if _file_store is None:
        with _context_lock:
            if _file_store is None:
                from src.agent.context.store import FileStore
                _file_store = FileStore(_PROJECT_ROOT)
    return _file_store


def _get_task_service():
    global _task_service
    if _task_service is None:
        with _context_lock:
            if _task_service is None:
                from src.agent.runtime.service import TaskService
                from src.agent.tools.project_tools import ProjectToolbox
                toolbox = ProjectToolbox(root_dir=_PROJECT_ROOT)
                _task_service = TaskService(
                    _PROJECT_ROOT, toolbox.registry)
                _attach_character_runtime(_task_service)
    return _task_service


def _attach_character_runtime(service) -> None:
    """M3 接线：TaskStore 事件 → Character System（可选增强，失败静默降级）。

    契约（RE0-CHARACTER-MIGRATION-001 M3 / character_adapter_contract.md）：
    - **单向**：仅把 task_events 行通知 Character；Character 无任何回写路径，
      不改变任务语义/顺序/成败判定（TaskStore 监听器为 post-commit 旁路）；
    - **可选组件**：character 导入失败或挂接失败都不影响服务启动与任务执行
      （try/except 全包，降级为无角色状态）；
    - **全服务唯一引用点**：src/server 中只有本文件允许 import character
      （C3 守卫按此契约演化，见 character_security_review.md §C3）；
    - V5 蓝图与本服务共享同一 TaskService 单例（app.py:113 注释），故
      V3/V4/V5 三代链路的事件全部经此单点进入 Character System。
    """
    global _character_runtime, _character_test_manager
    global _CharacterEvent, _CharacterState
    try:
        from src.character.adapters.pet_channel import CompanionPetAdapter
        from src.character.integration import attach_character_runtime
        adapters = []
        if os.environ.get("RE0_COMPANION_DISABLE") != "1":
            # P3 桌宠 JSONL 通道（单向脱敏输出；RE0_COMPANION_EVENTS_DIR 可
            # 重定向到测试目录；RE0_COMPANION_DISABLE=1 整体停用）
            adapters.append(CompanionPetAdapter())
        _character_runtime = attach_character_runtime(service.tasks,
                                                      adapters=adapters)
        # CHAR-AUTO-002.1：隔离测试 Agent（工作台测试面板专用）——独立
        # CharacterManager 实例，与真实 runtime/任务状态完全隔离（§10.2）；
        # 类引用经本 try 块统一导入（C3 守卫：character 引用只在 app.py 且受保护）
        from src.character.manager import CharacterManager as _CM
        from src.character.models import (
            CharacterEvent as _CEv,
            CharacterState as _CSt,
            CharacterProfile as _CPf,
        )
        _character_test_manager = _CM(profile=_CPf(
            character_id="test_character_agent", display_name="测试角色"))
        _CharacterEvent, _CharacterState = _CEv, _CSt
    except Exception:
        _character_runtime = None  # 可选组件不可用：静默降级，不记录敏感信息
        _character_test_manager = None
    # F4 登记（CHAR-AUTO-002.1 更新）：runtime 出口 = Adapter 集合 + 本文件
    # 的只读快照端点 GET /api/v5/character（前端工作台数据源）与隔离测试端点
    # POST /api/v5/character/test。前端与桌宠共享同一状态权威（CharacterRuntime）。

# ── Character 工作台数据接口（CHAR-AUTO-002.1 Phase 3；全部只读 + 隔离测试） ──
_character_test_manager = None             # 隔离测试 Agent（独立 CharacterManager）
_character_test_events: list = []          # 测试 Agent 事件环（≤50，内存态）
_character_test_lock = threading.RLock()
_CharacterEvent = None
_CharacterState = None


@app.route("/api/v5/character", methods=["GET"])
def api_v5_character():
    """Character 统一状态与事件接口（前端工作台 + 全局组件唯一数据源）。

    snapshot/adapters 来自 CharacterRuntime（状态权威）；events 复用
    task_events 事实源（不新建存储）；test 为隔离测试 Agent（独立
    CharacterManager，与真实业务状态零耦合）。
    """
    try:
        # 先确保装配（懒加载单例），再取快照——首次调用自举（审查 W2 修复）
        _get_task_service()
    except Exception as exc:  # noqa: BLE001
        return jsonify({"ok": False, "runtime_attached": False,
                        "snapshot": None, "adapters": [], "pet": None,
                        "events": [], "test": None,
                        "error": f"{type(exc).__name__}"})
    data = {"ok": True,
            "runtime_attached": _character_runtime is not None,
            "snapshot": None, "adapters": [], "pet": None,
            "events": [], "test": {"snapshot": None, "events": []}}
    try:
        if _character_runtime is not None:
            data["snapshot"] = _character_runtime.snapshot()
            data["adapters"] = _character_runtime.adapter_reports()
            for a in data["adapters"]:
                if a.get("type") == "pet_jsonl":
                    data["pet"] = a
        svc = _get_task_service()
        data["events"] = svc.tasks.recent_events(80)
        if _character_test_manager is not None:
            with _character_test_lock:
                data["test"] = {"snapshot": _character_test_manager.snapshot(),
                                "events": list(_character_test_events)[-30:]}
    except Exception as exc:  # noqa: BLE001 — 展示接口失败不携带敏感细节
        data["ok"] = False
        data["error"] = f"{type(exc).__name__}"
    return jsonify(data)


# 测试面板语义目标 → 真实事件词（只使用 15 词协议，不伪造协议外事件）
_CHARACTER_TEST_TARGETS = {
    "THINKING": [("task_created", {})],
    "EXECUTING": [("task_started", {"status": "RUNNING"}),
                  ("step_started", {})],
    "WAITING_CONFIRMATION": [("step_needs_confirmation", {})],
    "ERROR": [("task_failed", {"status": "FAILED"})],
    "IDLE": [("task_rejected", {})],
    "WARNING": [("task_interrupted", {"status": "INTERRUPTED"})],
    "COMPLETED": [("task_finished", {"status": "COMPLETED"})],
}


@app.route("/api/v5/character/test", methods=["POST"])
def api_v5_character_test():
    """隔离测试 Agent 状态驱动（工作台测试面板）。不触碰真实任务/产物。"""
    if _character_test_manager is None or _CharacterEvent is None:
        return jsonify({"ok": False, "error_code": "NOT_ATTACHED",
                        "error_message": "Character 运行时未挂接"}), 503
    data = request.get_json(silent=True) or {}
    action = str(data.get("action") or "state")
    tool = str(data.get("tool") or "").strip()[:64]
    with _character_test_lock:
        if action == "reset":
            _character_test_manager.reset()
            _character_test_events.clear()
            return jsonify({"ok": True, "test": {
                "snapshot": _character_test_manager.snapshot(),
                "events": []}})
        if action == "offline":
            _character_test_manager.offline("test panel")
            _character_test_events.append(
                {"ts": time.time(), "event_type": "offline", "tool": "",
                 "state": _character_test_manager.current().state.value})
            return jsonify({"ok": True, "test": {
                "snapshot": _character_test_manager.snapshot(),
                "events": list(_character_test_events)[-30:]}})
        target = str(data.get("target") or "").strip().upper()
        if target not in _CHARACTER_TEST_TARGETS:
            return jsonify({"ok": False, "error_code": "INVALID_TARGET",
                            "error_message": f"未知目标状态 {target!r}"}), 400
        applied = []
        for event_type, payload in _CHARACTER_TEST_TARGETS[target]:
            event = _CharacterEvent(
                event_type=event_type, timestamp="",
                event_id=f"test_{uuid.uuid4().hex[:12]}",
                task_id="test_character_agent", step_id="",
                payload=dict(payload))
            if target == "EXECUTING" and event_type == "step_started" and tool:
                event.payload["tool"] = tool
            _character_test_manager.consume(event)
            applied.append(event_type)
        _character_test_events.append(
            {"ts": time.time(), "event_type": applied[-1], "tool": tool,
             "state": _character_test_manager.current().state.value,
             "target": target})
        del applied
        return jsonify({"ok": True, "test": {
            "snapshot": _character_test_manager.snapshot(),
            "events": list(_character_test_events)[-30:]}})


# V5 Agent API 蓝图（A1 唯一改动点）：共享 TaskService 单例，root 隔离不变
from src.server.v5_agent_api import register_v5_blueprint
register_v5_blueprint(app, _get_task_service)

_chat_toolbox = None
_chat_vlm_router = None
_chat_vlm_failed = False
_chat_vlm_error = None

# 无同名标注 → 无法锚定牙冠域切面时的提示（2026-10-06：新模型下"不切割"不再产垃圾，
# 改为放行 + 显眼警告；用户勾选「此文件无牙龈」可静默）。
# 实测：新模型切割域逐类 Dice 0.869，未切割域 0.425~0.540。
NO_CUT_WARNING = ("未做牙冠域切割（找不到同名标注，无法锚定切面）。"
                  "若这是带牙龈的临床扫描，准确率会明显下降"
                  "（实测逐类 Dice 0.43~0.54，有标注时 0.87）。"
                  "若该文件本身无牙龈（牙模/牙冠域对象），可勾选「此文件无牙龈」跳过本提示。")

# 切割面在牙齿锚点外侧保留的余量（归一化单位；≈0.5mm 量级）
CUT_MARGIN_PITCH = 0.015


def get_model(jaw_type: str = "lower"):
    """获取全局模型单例，上下颌分别缓存。

    参数:
        jaw_type: 'lower' 或 'upper'

    返回:
        (model, device)。同一 jaw 只加载一次。
    """
    if jaw_type not in ("lower", "upper"):
        raise ValueError(f"jaw_type 必须是 lower 或 upper，收到 {jaw_type!r}")
    if jaw_type not in _models:
        _models[jaw_type] = load_model(jaw_type)
    return _models[jaw_type]


def _anchor_cut_keep(vn_z, pred, jaw_type: str):
    """模型预测锚定的牙冠域切面（归一化空间 z 轴，两端点共用）。

    normalize_and_align 的朝向约定（见 normalization.py:105-109）：
      - lower: 牙齿朝 +z，切掉最低牙齿体素下方的牙龈，保留 z >= z_cut；
      - upper: y/z 镜像后牙齿朝 -z，切掉最高牙齿体素上方的牙龈/腭侧，
               保留 z <= z_cut。

    参数:
        vn_z:  (N,) 归一化空间顶点 z 坐标
        pred:  (128,128,128) 体素预测（>0 为牙齿）
        jaw_type: 'lower' / 'upper'

    返回:
        (keep_mask, z_cut)；模型未检出牙齿时 (None, None)。
    """
    fgi = np.argwhere(pred > 0)
    if len(fgi) == 0:
        return None, None
    if jaw_type == "lower":
        z_cut = (float(MIN_BOUND[2])
                 + (float(fgi[:, 2].min()) + 0.5) * float(PITCH)
                 - CUT_MARGIN_PITCH)
        return np.asarray(vn_z) >= z_cut, z_cut
    z_cut = (float(MIN_BOUND[2])
             + (float(fgi[:, 2].max()) + 0.5) * float(PITCH)
             + CUT_MARGIN_PITCH)
    return np.asarray(vn_z) <= z_cut, z_cut


# ══════════════════════════════════════════════════════════
#  Agent 聊天接口（2026-10-23）
# ══════════════════════════════════════════════════════════

def _get_chat_agent(session_id: str, agent_mode: str = "rule"):
    """每个浏览器 session 一个 ChatAgent；按请求切换规则/VLM 路由。"""
    global _chat_toolbox, _chat_vlm_router, _chat_vlm_failed, _chat_vlm_error
    from src.agent.chat.agent import ChatAgent
    from src.agent.tools.project_tools import ProjectToolbox

    if _chat_toolbox is None:
        _chat_toolbox = ProjectToolbox()

    agent = _chat_agents.get(session_id)
    if agent is None:
        with _chat_lock:
            agent = _chat_agents.get(session_id)
            if agent is None:
                agent = ChatAgent(toolbox=_chat_toolbox)
                _chat_agents[session_id] = agent

    want_vlm = agent_mode == "vlm" or os.environ.get("RE0_CHAT_VLM") == "1"
    if want_vlm and _chat_vlm_failed:
        # 服务启动慢导致的首次失败不应永久锁死规则版：探活成功后清除标记。
        # 仅对独立服务生效；主进程内加载失败仍需人工排查，避免反复加载模型。
        service_url = os.environ.get("RE0_VLM_URL")
        if service_url:
            try:
                from src.agent.vlm.http_client import HttpVLMClient
                HttpVLMClient(service_url).health()
            except Exception:  # noqa: BLE001
                pass
            else:
                _chat_vlm_failed = False
                _chat_vlm_error = ""
                _chat_vlm_router = None
    if want_vlm and not _chat_vlm_failed:
        if _chat_vlm_router is None:
            try:
                from src.agent.vlm.router import VLMRouter
                service_url = os.environ.get("RE0_VLM_URL")
                if service_url:
                    from src.agent.vlm.http_client import HttpVLMClient
                    client = HttpVLMClient(service_url)
                    print(f"[OK] Chat VLM 使用独立服务: {service_url}")
                else:
                    from src.agent.vlm.qwen2vl import Qwen2VLClient
                    client = Qwen2VLClient()
                    print("[OK] Chat VLM 使用主进程内加载")
                _chat_vlm_router = VLMRouter(
                    client, _chat_toolbox.registry.specs())
            except Exception as exc:  # noqa: BLE001
                _chat_vlm_failed = True
                _chat_vlm_error = f"{type(exc).__name__}: {exc}"
                print(f"[WARN] Chat VLM 加载失败，使用规则版：{_chat_vlm_error}")
        agent.vlm_router = _chat_vlm_router
    else:
        agent.vlm_router = None
    return agent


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


@app.route("/agent/chat", methods=["POST"])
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
            _PROJECT_ROOT, "data", "processed", "agent_uploads",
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
        with _get_chat_session_lock(session_id):
            agent = _get_chat_agent(session_id, agent_mode)
            reply = agent.respond(message, file_path=file_path,
                                  file_name=file_name)
        actual_mode = "vlm" if agent.vlm_router is not None else "rule"
        warning = None
        if agent_mode == "vlm" and actual_mode != "vlm":
            warning = ("VLM 不可用，已回退规则版："
                       + (_chat_vlm_error or "未知原因"))
        elif agent.last_vlm_error:
            warning = ("VLM 调用失败，已回退规则版："
                       + agent.last_vlm_error)
        images = []
        for item in (reply.images or []):
            url = _output_url(item.get("path"))
            if url:
                images.append({
                    "url": url,
                    "caption": item.get("caption", ""),
                })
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


@app.route("/api/identity")
def api_identity():
    """V4.3：助手身份与能力（前端身份卡/能力面板数据源，来自权威配置）。"""
    from src.agent.config.assistant_identity import get_identity
    from src.agent.capabilities.registry import (
        get_capabilities, get_capability_summary)
    ident = get_identity()
    caps = get_capabilities(_PROJECT_ROOT)
    return jsonify({"code": 0, "identity": ident,
                    "capability_summary": get_capability_summary(
                        _PROJECT_ROOT),
                    "by_status": caps["by_status"],
                    "capabilities": caps["capabilities"]})


_ACTION_MESSAGES = {
    "segment": "分割这个文件",
    "segment_and_check": "先检查这个文件的完整性，再分割并检查质量",
    "check": "检查这个文件的网格完整性",
}

_FILE_REFERENCE_WORDS = (
    "这个文件", "该文件", "上传的", "刚传", "这个模型", "这份模型",
    "这个网格", "该网格", "这个牙模", "这份牙模",
)


def _refers_to_file(text: str) -> bool:
    return any(word in (text or "") for word in _FILE_REFERENCE_WORDS)


def _file_response(record) -> dict:
    from src.agent.features.registry import file_card
    return file_card(record, _PROJECT_ROOT)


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


@app.route("/api/files", methods=["POST"])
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
            uploaded, conversation_id, _PROJECT_ROOT, _get_file_store())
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


@app.route("/api/files/<file_id>")
def api_get_file(file_id: str):
    record = _get_file_store().get(file_id)
    if not record:
        return jsonify({"code": 1, "msg": "文件上下文不存在或已失效"}), 404
    card = _file_response(record)
    return jsonify({"code": 0, "file": card,
                    "available_actions": card.get("available_actions") or []})


@app.route("/agent/v3/chat", methods=["POST"])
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
                uploaded, conversation_id, _PROJECT_ROOT,
                _get_file_store())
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
            record = _get_file_store().get(file_id)
            if record is None:
                return jsonify({"code": 1,
                                "msg": "文件上下文不存在或已失效，请重新上传"}), 404
        elif conversation_id and (action or _refers_to_file(message)):
            # 只有明确指代文件时才复用会话最近文件，避免"查病例"被文件劫持
            record = _get_file_store().get_last_for_conversation(
                conversation_id)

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
        pipeline = _get_v3_pipeline()
        # 不再持全局锁：每个请求独立；重任务由 TaskService 调度。
        out = pipeline.answer(
            message, confirm=confirm, file_path=file_path,
            params=params, conversation_id=conversation_id,
            file_id=file_id, task_service=_get_task_service())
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


@app.route("/api/tasks/<task_id>")
def api_task_detail(task_id: str):
    try:
        payload = _get_task_service().payload(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    return jsonify({"code": 0, **payload})


@app.route("/api/tasks/<task_id>/confirm", methods=["POST"])
def api_task_confirm(task_id: str):
    try:
        payload = _get_task_service().confirm(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    except ValueError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 409
    return jsonify({"code": 0, **payload})


@app.route("/api/tasks/<task_id>/cancel", methods=["POST"])
def api_task_cancel(task_id: str):
    try:
        payload = _get_task_service().cancel(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    return jsonify({"code": 0, **payload})


@app.route("/api/tasks/<task_id>/events")
def api_task_events(task_id: str):
    """V4.3.1：SSE 兼容接口（前端当前用轮询；后续可切换为事件流）。"""
    service = _get_task_service()
    try:
        service.payload(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404

    def _stream():
        last = 0
        deadline = time.time() + 600
        while time.time() < deadline:
            for event in service.tasks.events(task_id):
                if event["event_id"] <= last:
                    continue
                last = event["event_id"]
                yield ("event: " + event["event_type"] + "\n"
                       + "data: " + json.dumps(event, ensure_ascii=False)
                       + "\n\n")
            task = service.tasks.get(task_id)
            if task and task["status"] in ("COMPLETED", "FAILED",
                                           "CANCELLED", "INTERRUPTED"):
                yield "event: done\ndata: {}\n\n"
                return
            time.sleep(0.8)

    return Response(stream_with_context(_stream()),
                    mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache",
                             "X-Accel-Buffering": "no"})


@app.route("/api/qc/<sample_id>")
def api_qc(sample_id: str):
    """V4.1：QC 四态报告（真实 qc.py 结果，前端不得二次加工状态）。"""
    from src.agent.qc import run_full_qc
    try:
        return jsonify({"code": 0,
                        **run_full_qc(sample_id, _PROJECT_ROOT)})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"code": 1, "msg": f"QC 失败: {exc}"}), 500


@app.route("/api/mcp/status")
def api_mcp_status():
    """V4.2：MCP 生态真实状态（不虚构连接状态）。

    架构事实：MCP Server 为 stdio 传输，由 MCP 客户端按需拉起子进程；
    Flask 进程内不存在常驻 MCP 连接——connection_state 如实标
    not_applicable。本地 13 工具的最近调用来自 AuditLogger 真实日志。
    """
    import asyncio

    from src.agent.mcp_server.server import build_server

    # MCP 注册清单（真实实例化获取）
    server = build_server()

    async def _collect():
        tools = await server.list_tools()
        return [{"name": t.name,
                 "description": (t.description or "")[:120],
                 "read_only": bool(t.annotations and t.annotations.read_only_hint)
                 if t.annotations else None} for t in tools]

    mcp_tools = asyncio.run(_collect())

    # 本地工具最近调用（AuditLogger 真实日志，output/_agent/audit.jsonl）
    audit_path = os.path.join(_PROJECT_ROOT, "output", "_agent",
                              "audit.jsonl")
    recent: dict[str, dict] = {}
    if os.path.isfile(audit_path):
        with open(audit_path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()[-500:]
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            tool = entry.get("tool")
            if tool:
                recent[tool] = {"ok": entry.get("ok"),
                                "timestamp": entry.get("timestamp", "")}
    return jsonify({
        "code": 0,
        "service": "re0-project",
        "transport": "stdio（由 MCP 客户端按需拉起，无常驻连接）",
        "connection_state": "not_applicable（stdio 按需拉起，无持久连接可测）",
        "in_flask_process": False,
        "mcp_registered_tools": mcp_tools,
        "local_tools_recent_calls": recent,
        "note": ("'最近调用'仅覆盖本地 ToolRegistry 工具（审计日志）;"
                 "MCP 协议级调用发生在 MCP 客户端进程，本服务无法检测。"),
    })


@app.route("/api/tasks")
def api_tasks():
    """V4.3.1：任务列表（优先新任务库；无记录时回退旧 tasks.jsonl）。"""
    from src.agent.taskstore import query_tasks
    status = request.args.get("status") or None
    sample_id = request.args.get("sample_id") or None
    try:
        limit = min(50, max(1, int(request.args.get("limit", 10))))
    except ValueError:
        limit = 10

    service = _get_task_service()
    try:
        rows = service.list(limit=50).get("tasks") or []
    except Exception:  # noqa: BLE001
        rows = []
    mapped = []
    for row in rows:
        plan = row.get("plan") or {}
        result = service._result(plan)  # 轻量：只读计划内已有结果
        display = {
            "COMPLETED": "succeeded",
            "FAILED": "failed",
            "CANCELLED": "cancelled",
            "INTERRUPTED": "interrupted",
            "WAITING_FOR_CONFIRMATION": "needs_review",
            "RUNNING": "running",
            "CREATED": "pending",
            "WAITING_FOR_INPUT": "needs_input",
        }.get(row.get("status"), str(row.get("status", "")).lower())
        item = {
            "task_id": row.get("task_id"),
            "task_type": row.get("kind"),
            "goal": row.get("goal"),
            "status": display,
            "created_at": row.get("created_at"),
            "recorded_at": row.get("updated_at"),
            "sample_ids": [result["sample_id"]] if result.get(
                "sample_id") else [],
            "steps": plan.get("steps") or [],
            "error_message": row.get("error", ""),
            "source": "v431",
        }
        if status and display != status:
            continue
        if sample_id and sample_id not in item["sample_ids"]:
            continue
        mapped.append(item)
    if mapped:
        return jsonify({"code": 0, "available": True,
                        "total": len(mapped),
                        "tasks": mapped[:limit],
                        "note": "来自 output/agent/agent_context.db 真实任务记录"})
    return jsonify({"code": 0,
                    **query_tasks(_PROJECT_ROOT, status=status,
                                  sample_id=sample_id, limit=limit)})


@app.route("/agent/vlm/status")
def agent_vlm_status():
    """VLM 依赖/权重自检（不加载模型，不占显存）。"""
    service_url = os.environ.get("RE0_VLM_URL")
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


# ══════════════════════════════════════════════════════════
#  页面路由
# ══════════════════════════════════════════════════════════

@app.route("/")
def index():
    """健康检查 + 重定向到查看器。"""
    return jsonify({"status": "ok", "message": "Teeth Segmentation Server"})


@app.route("/viewer")
def viewer():
    """返回 3D 查看器页面。"""
    html_path = os.path.join(SRC_DIR, "ui", "teeth_viewer_web.html")
    if not os.path.exists(html_path):
        return "HTML 文件不存在", 404
    return send_file(html_path, mimetype="text/html")


# ══════════════════════════════════════════════════════════
#  核心 API
# ══════════════════════════════════════════════════════════

@app.route("/segment", methods=["POST"])
def segment():
    """接收上传的牙齿模型文件，执行 AI 分割，返回牙齿列表。

    请求: multipart/form-data
        - file: .obj / .stl / .ply 文件
        - jaw_type: 'lower' 或 'upper'

    返回: JSON
        - code: 0=成功, 1=失败
        - teeth: [{name, glb_url}, ...]
        - sample_name: 样本名称
        - msg: 错误信息（失败时）
    """
    # 参数校验
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    # 保存上传文件到临时目录
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    # 原始文件名必须留着：牙冠域切割的锚点靠它找同名标注 JSON
    upload_name = os.path.basename(file.filename)
    # 用户声明"此文件无牙龈"（牙模/已是牙冠域）→ 无标注时静默，不报警告
    assume_crown = request.form.get("assume_crown", "0") in ("1", "true", "True")

    try:
        model, device = get_model(jaw_type)

        # 推理（无同名标注时放行但不切割，见 NO_CUT_WARNING）
        cut_meta = {}
        results = predict_single(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
            base_name=upload_name,
            on_missing_anchor="pass",
            meta_out=cut_meta,
        )
        if not cut_meta.get("applied") and not assume_crown:
            cut_meta["warning"] = NO_CUT_WARNING

        if not results:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        # 找到输出目录（results 里的 glb_path 都在同一目录下）
        sample_dir = os.path.dirname(results[0]["glb_path"])
        sample_name = os.path.basename(sample_dir)

        # 构建返回数据
        teeth = []
        for r in results:
            # glb_url 是相对于 output/ 的路径
            glb_rel = os.path.relpath(r["glb_path"], OUTPUT_DIR)
            glb_url = "/output/" + glb_rel.replace("\\", "/")
            teeth.append({
                "name": r["name"],
                "glb_url": glb_url,
            })

        msg = f"分割完成，共 {len(teeth)} 颗牙齿"
        if cut_meta.get("warning"):
            msg += " · ⚠ " + cut_meta["warning"]
        return jsonify({
            "code": 0,
            "teeth": teeth,
            "sample_name": sample_name,
            "cut": cut_meta,
            "msg": msg,
        })

    except MissingCrownAnchorError as e:
        # 缺同名标注：模型只在切割域上训练过，明确失败而不是静默产出垃圾
        return jsonify({"code": 1, "reason": "no_annotation", "msg": str(e)}), 400

    except CrownInputError as e:
        # 切割异常（标注长度不匹配 / 保留比例越界）
        return jsonify({"code": 1, "reason": "cut_failed", "msg": str(e)}), 422

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        # 清理临时文件
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


@app.route("/segment-enhanced", methods=["POST"])
def segment_enhanced():
    """增强版分割：返回原始 mesh + 顶点标签（高质量可视化）。

    请求: multipart/form-data
        - file: .obj / .stl / .ply 文件
        - jaw_type: 'lower' 或 'upper'

    返回: JSON
        - code: 0=成功, 1=失败
        - verts: (N, 3) 顶点坐标
        - faces: (M, 3) 面片索引
        - vertex_labels: (N,) 顶点标签 (0=bg, 1..14=tooth)
        - teeth_info: [{name, fdi_id, vertex_count}, ...]
        - msg: 错误信息（失败时）
    """
    # 参数校验
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    # 保存上传文件到临时目录
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    # 原始文件名必须留着：牙冠域切割的锚点靠它找同名标注 JSON
    upload_name = os.path.basename(file.filename)
    # 用户声明"此文件无牙龈"（牙模/已是牙冠域）→ 无标注时静默，不报警告
    assume_crown = request.form.get("assume_crown", "0") in ("1", "true", "True")

    try:
        model, device = get_model(jaw_type)

        # 增强版推理（无同名标注时放行但不切割，见 NO_CUT_WARNING）
        result = predict_single_enhanced(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
            base_name=upload_name,
            on_missing_anchor="pass",
        )
        cut_meta = dict(result.get('cut') or {})
        if not cut_meta.get("applied") and not assume_crown:
            cut_meta["warning"] = NO_CUT_WARNING

        if not result['teeth_info']:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        # 返回顶点坐标、面片、标签
        # 注意：顶点坐标需要转换为列表才能 JSON 序列化
        return jsonify({
            "code": 0,
            "verts": result['verts_orig'].tolist(),
            "faces": result['faces_orig'].tolist(),
            "vertex_labels": result['vertex_labels'].tolist(),
            "teeth_info": result['teeth_info'],
            "cut": cut_meta,
            "msg": f"增强分割完成，共 {len(result['teeth_info'])} 颗牙齿",
        })

    except MissingCrownAnchorError as e:
        # 缺同名标注：模型只在切割域上训练过，明确失败而不是静默产出垃圾
        return jsonify({"code": 1, "reason": "no_annotation", "msg": str(e)}), 400

    except CrownInputError as e:
        # 切割异常（标注长度不匹配 / 保留比例越界）
        return jsonify({"code": 1, "reason": "cut_failed", "msg": str(e)}), 422

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        # 清理临时文件
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


# ══════════════════════════════════════════════════════════
#  历史记录 API
# ══════════════════════════════════════════════════════════

@app.route("/api/samples")
def list_samples():
    """列出所有历史分割记录。

    返回: JSON
        - code: 0=成功
        - samples: [{name, tooth_count}, ...]
    """
    if not os.path.isdir(OUTPUT_DIR):
        return jsonify({"code": 0, "samples": []})

    samples = []
    for name in sorted(os.listdir(OUTPUT_DIR)):
        sample_dir = os.path.join(OUTPUT_DIR, name)
        if not os.path.isdir(sample_dir):
            continue
        # 统计 .stl 文件数
        stl_count = len([f for f in os.listdir(sample_dir) if f.endswith(".stl")])
        if stl_count > 0:
            samples.append({"name": name, "tooth_count": stl_count})

    return jsonify({"code": 0, "samples": samples})


@app.route("/api/teeth/<sample_name>")
def get_sample_teeth(sample_name):
    """获取某个样本的牙齿列表。

    参数:
        sample_name: 样本名称（目录名）

    返回: JSON
        - code: 0=成功
        - teeth: [{name, glb_url}, ...]
    """
    sample_dir = os.path.join(OUTPUT_DIR, sample_name)
    if not os.path.isdir(sample_dir):
        return jsonify({"code": 1, "msg": f"样本不存在: {sample_name}"}), 404

    teeth = []
    for fname in sorted(os.listdir(sample_dir)):
        if fname.endswith(".glb"):
            glb_url = f"/output/{sample_name}/{fname}"
            teeth.append({"name": fname.replace(".glb", ".stl"), "glb_url": glb_url})

    return jsonify({"code": 0, "teeth": teeth})


# ══════════════════════════════════════════════════════════
#  预处理查看 / 切割预览（2026-10-05 新增，独立于分割流程）
# ══════════════════════════════════════════════════════════

def _accept_mesh_upload():
    """公共文件校验。成功 → ((tmp_dir, tmp_path, jaw_type, base), None)；
    失败 → (None, (响应, 状态码))。"""
    if "file" not in request.files:
        return None, (jsonify({"code": 1, "msg": "未上传文件"}), 400)
    file = request.files["file"]
    if not file.filename:
        return None, (jsonify({"code": 1, "msg": "文件名为空"}), 400)
    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return None, (jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400)
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return None, (jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400)
    tmp_dir = tempfile.mkdtemp(prefix="teeth_preview_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    base = os.path.splitext(os.path.basename(file.filename))[0]
    return (tmp_dir, tmp_path, jaw_type, base), None


@app.route("/preprocess-view", methods=["POST"])
def preprocess_view():
    """预处理可视化：返回 归一化网格 + 128³ 体素占用（模型真实输入）。

    与 batch_preprocess 同口径：默认先做牙冠域切割（12.stl 式）——
      ① 服务器存在同名标注 JSON → 标注锚定切割（与切割管线同款，原始空间）
      ② 否则（临床文件）→ 对应颌的模型预测锚定（归一化空间切割）
    传表单 cut=0 可查看未切割的原始预处理结果。
    返回: {code, verts, faces, voxel_lin, pitch, min_bound, fg_ratio, n_voxels, cut, msg}
    """
    task, err = _accept_mesh_upload()
    if err is not None:
        return err
    tmp_dir, tmp_path, jaw_type, base = task
    do_cut = request.form.get("cut", "1") not in ("0", "false", "False")
    try:
        verts, faces = load_mesh_as_arrays(tmp_path)
        cut_note = "未切割"
        normed_verts = None  # 模型锚定路径已在归一化空间完成切割

        if do_cut:
            jp = _find_annotation(base, jaw_type)
            if jp is not None:
                with open(jp, "r", encoding="utf-8") as f:
                    lab = np.asarray(json.load(f)["labels"], dtype=np.int64)
                try:
                    verts, faces, _lab, _used, tinfo = trim_crown_only(verts, faces, lab)
                    cut_note = (f"牙冠域切割·标注锚定"
                                f"（{os.path.basename(jp)}，保留 {tinfo['frac']:.0%}）")
                except ValueError as ex:
                    cut_note = f"未切割（标注锚定失败: {ex}）"
            else:
                # 无同名标注：先用对应颌的模型跑未切割体素，按牙齿锚点定切面
                voxel_uncut, _vo, faces_uncut, _npx, verts_uncut = preprocess_mesh(tmp_path, jaw_type)
                model, device = get_model(jaw_type)
                model_in = build_model_input(voxel_uncut, verts_uncut, faces_uncut)
                pred, _probs = run_inference(model, model_in, device)
                vn_u = np.asarray(verts_uncut, dtype=np.float64)
                keep_v, z_cut = _anchor_cut_keep(vn_u[:, 2], pred, jaw_type)
                if keep_v is not None:
                    keep_f = keep_v[faces_uncut].all(axis=1)
                    if keep_v.mean() > 0.05 and int(keep_f.sum()) > 0:
                        used = np.unique(faces_uncut[keep_f])
                        remap = np.full(len(vn_u), -1, dtype=np.int64)
                        remap[used] = np.arange(len(used))
                        normed_verts = vn_u[used]
                        faces = remap[faces_uncut[keep_f]]
                        # 2026-10-06 实测：未切割输入上模型预测不可靠，该锚点偏 3.5~15mm
                        cut_note = (f"牙冠域切割·模型锚定（保留 {keep_v.mean():.0%}）"
                                    f" · 警告：模型锚点实测偏 3.5~15mm，仅供参考")
                    else:
                        cut_note = "未切割（模型锚定异常）"
                else:
                    cut_note = "未切割（模型未检出牙齿）"

        if normed_verts is None:
            vn, fn = normalize_and_align(verts, faces, jaw=jaw_type)
            vn = np.asarray(vn, dtype=np.float64)
        else:
            vn, fn = normed_verts, faces
        fn = np.asarray(fn, dtype=np.int64)

        voxel = voxelize(vn, fn, grid_size=GRID_SIZE)
        # 焊接（STL 面汤 → 共享顶点）供前端高效渲染
        _vw, fw, (vnw,), _inv = weld_mesh_vertices(vn, fn, extras=(vn,))
        vnw = np.asarray(vnw, dtype=np.float64)
        idx = np.argwhere(voxel > 0)
        lin = (idx[:, 0].astype(np.int64) * GRID_SIZE + idx[:, 1]) * GRID_SIZE + idx[:, 2]
        fg_ratio = float((voxel > 0).mean())
        return jsonify({
            "code": 0,
            "verts": np.round(vnw, 4).tolist(),
            "faces": np.asarray(fw).tolist(),
            "voxel_lin": lin.tolist(),
            "pitch": float(PITCH),
            "min_bound": float(MIN_BOUND[0]),
            "fg_ratio": fg_ratio,
            "n_voxels": int(lin.size),
            "cut": bool(do_cut),
            "msg": (f"{cut_note} · 归一化网格 {len(vnw):,} 顶点，"
                    f"体素 {int(lin.size):,}，前景占比 {fg_ratio:.2%}"),
        })
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"预处理失败: {str(e)}"}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _find_annotation(base_name, jaw_type):
    """训练样例 QC：按文件名到标注目录找同名 JSON（共享 helper，2026-10-06 下沉）。"""
    return find_annotation(base_name, jaw_type)


def _write_obj(path, verts, faces):
    with open(path, "w", encoding="utf-8") as f:
        for v in verts:
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
        for t in faces:
            f.write(f"f {t[0] + 1} {t[1] + 1} {t[2] + 1}\n")


@app.route("/cut-preview", methods=["POST"])
def cut_preview():
    """牙模化切割预览：切掉牙龈 → 12.stl 式牙冠域（返回切割后网格 + 下载链接）。

    切割锚定（归一化空间；下颌牙齿朝 +z、上颌朝 -z，见 _anchor_cut_keep）：
      ① 服务器存在同名标注 JSON → 标注锚定（与 synth_crown_only 同口径）
      ② 否则 → 对应颌的模型预测锚定（下颌取最低 / 上颌取最高牙齿体素）
    """
    task, err = _accept_mesh_upload()
    if err is not None:
        return err
    tmp_dir, tmp_path, jaw_type, base = task
    try:
        voxel, verts_orig, faces_orig, _np, verts_norm = preprocess_mesh(tmp_path, jaw_type)
        # 双通道输入须在焊接前拼（凹度逐顶点算，顶点集不能变）
        model_in = build_model_input(voxel, verts_norm, faces_orig)
        vw, fw, (vnw,), inv = weld_mesh_vertices(verts_orig, faces_orig, extras=(verts_norm,))
        vnw = np.asarray(vnw, dtype=np.float64)
        fw = np.asarray(fw, dtype=np.int64)

        jp = _find_annotation(base, jaw_type)
        if jp is not None:
            with open(jp, "r", encoding="utf-8") as f:
                lab = np.asarray(json.load(f)["labels"], dtype=np.int64)
            lab_w = np.zeros(len(vw), dtype=np.int64)
            lab_w[inv] = lab
            tooth = lab_w > 0
            if int(tooth.sum()) < 100:
                return jsonify({"code": 1, "msg": "同名标注里牙齿顶点过少"}), 400
            if jaw_type == "lower":
                # 牙冠朝 +z：切在最低牙齿顶点的牙龈侧
                z_cut = float(np.percentile(vnw[tooth, 2], 0.5)) - CUT_MARGIN_PITCH
                keep_v = vnw[:, 2] >= z_cut
            else:
                # 牙冠朝 -z：切在最高牙齿顶点的牙龈侧
                z_cut = float(np.percentile(vnw[tooth, 2], 99.5)) + CUT_MARGIN_PITCH
                keep_v = vnw[:, 2] <= z_cut
            anchor = f"标注锚定（{os.path.basename(jp)}）"
        else:
            model, device = get_model(jaw_type)
            pred, _probs = run_inference(model, model_in, device)
            keep_v, z_cut = _anchor_cut_keep(vnw[:, 2], pred, jaw_type)
            if keep_v is None:
                return jsonify({"code": 1, "msg": "模型未检出牙齿，无法锚定切割"}), 400
            # 2026-10-06 实测：未切割输入上模型预测不可靠，该锚点偏 3.5~15mm
            anchor = "模型预测锚定（警告：锚点实测偏 3.5~15mm，仅供参考）"

        keep_f = keep_v[fw].all(axis=1)
        if keep_v.mean() < 0.05 or int(keep_f.sum()) == 0:
            return jsonify({"code": 1, "msg": "切割后几何为空（锚定异常）"}), 500

        used = np.unique(fw[keep_f])
        remap = np.full(len(vw), -1, dtype=np.int64)
        remap[used] = np.arange(len(used))
        out_v = vnw[used]
        out_f = remap[fw[keep_f]]

        # 保存预览文件（归一化空间坐标）供下载
        out_name = base + "_cut_preview.obj"
        out_dir = os.path.join(OUTPUT_DIR, "cut_preview")
        os.makedirs(out_dir, exist_ok=True)
        _write_obj(os.path.join(out_dir, out_name), out_v, out_f)

        return jsonify({
            "code": 0,
            "verts": np.round(out_v, 4).tolist(),
            "faces": out_f.tolist(),
            "kept_frac": float(keep_v.mean()),
            "z_cut": z_cut,
            "anchor": anchor,
            "download_url": f"/output/cut_preview/{out_name}",
            "msg": f"{anchor}，保留顶点 {keep_v.mean():.0%}（预览为归一化空间）",
        })
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"切割失败: {str(e)}"}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ══════════════════════════════════════════════════════════
#  静态文件服务（输出目录）
# ══════════════════════════════════════════════════════════

@app.route("/output/<path:filepath>")
def serve_output(filepath):
    """提供输出目录下的 GLB/STL 文件下载。"""
    return send_from_directory(OUTPUT_DIR, filepath)


# ══════════════════════════════════════════════════════════
#  下载 API（保存到桌面）
# ══════════════════════════════════════════════════════════

def _get_desktop_path():
    """跨平台获取桌面路径。"""
    if platform.system() == "Windows":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    elif platform.system() == "Darwin":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    else:
        return os.path.join(os.path.expanduser("~"), "桌面")


@app.route("/api/download-to-desktop", methods=["POST"])
def download_to_desktop():
    """将单颗牙齿 STL 保存到桌面。

    请求: form-data
        - sample_name: 样本名
        - tooth_name: 牙齿文件名（如 tooth_31.stl）
    """
    sample_name = request.form.get("sample_name", "")
    tooth_name = request.form.get("tooth_name", "")

    if not sample_name or not tooth_name:
        return jsonify({"code": 1, "msg": "缺少参数"}), 400

    src_path = os.path.join(OUTPUT_DIR, sample_name, tooth_name)
    if not os.path.exists(src_path):
        return jsonify({"code": 1, "msg": f"文件不存在: {tooth_name}"}), 404

    desktop = _get_desktop_path()
    dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, tooth_name)

    shutil.copy2(src_path, dest_path)
    return jsonify({"code": 0, "msg": f"已保存到桌面: 牙齿分割结果/{sample_name}/{tooth_name}"})


@app.route("/api/download-all-to-desktop", methods=["POST"])
def download_all_to_desktop():
    """将某个样本的所有 STL 保存到桌面。

    请求: form-data
        - sample_name: 样本名
    """
    sample_name = request.form.get("sample_name", "")
    if not sample_name:
        return jsonify({"code": 1, "msg": "缺少 sample_name"}), 400

    sample_dir = os.path.join(OUTPUT_DIR, sample_name)
    if not os.path.isdir(sample_dir):
        return jsonify({"code": 1, "msg": f"样本不存在: {sample_name}"}), 404

    desktop = _get_desktop_path()
    dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)
    os.makedirs(dest_dir, exist_ok=True)

    count = 0
    for fname in os.listdir(sample_dir):
        if fname.endswith(".stl"):
            shutil.copy2(os.path.join(sample_dir, fname), os.path.join(dest_dir, fname))
            count += 1

    return jsonify({
        "code": 0,
        "msg": f"已保存 {count} 个文件到桌面: 牙齿分割结果/{sample_name}/",
    })


# ══════════════════════════════════════════════════════════
#  启动
# ══════════════════════════════════════════════════════════

def create_app():
    """工厂函数：创建并返回 Flask 应用。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return app


if __name__ == "__main__":
    print("=" * 50)
    print("[*] 牙齿分割服务器")
    print("=" * 50)
    print(f"项目根目录: {_PROJECT_ROOT}")
    print(f"输出目录  : {OUTPUT_DIR}")
    print(f"查看器地址: http://localhost:8000/viewer")
    print("=" * 50)

    # 预加载模型（上下颌各一份）
    print("正在加载模型...")
    for _jaw in ("lower", "upper"):
        try:
            get_model(_jaw)
        except FileNotFoundError as e:
            print(f"[WARN] {_jaw} 模型未找到（该颌请求会失败）: {e}")
    print("模型加载完成！\n")

>>>>>>> main
    app.run(host="0.0.0.0", port=8000, debug=False)