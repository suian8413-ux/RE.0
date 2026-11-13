# -*- coding: utf-8 -*-
"""V5 Agent API Blueprint（A1 阶段 1 骨架）。

依据：A0_http_api_design.md + A1U3_api_contract_final.md（冻结版）。
- 路由只负责接收请求、校验参数、调用业务服务、返回响应（A1.1 要求）；
- V5Agent 任务落库经统一 TaskService（不创建第二事实源）；
- 会话消息持久化经 ChatStore（chat_messages 表，D1 契约）；
- 错误响应统一 envelope {ok:false, error_code, error_message, detail}。
"""
from __future__ import annotations

import os
import threading
import uuid
from pathlib import Path

from flask import Blueprint, jsonify, request, send_from_directory

_UI_V5_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "ui", "v5")

_MAX_MESSAGE_LEN = 4000
_MAX_UPLOAD_BYTES = 512 * 1024 * 1024  # M5-A：上传大小上限 512MB


def validate_upload_size(size: int) -> str | None:
    """上传入口守卫：空文件与超上限返回拒绝原因，合法返回 None。

    M5-A 发现 V5 上传此前只查扩展名（弱于 V4：V4 有空文件拒绝+
    网格校验），本函数补齐大小维度；内容级网格校验仍按设计在
    分割/检查工具执行时进行。独立成纯函数以便单测（蓝图是绑定
    真实根目录的模块单例，不适合直接做隔离测试）。
    """
    if size <= 0:
        return "上传文件为空"
    if size > _MAX_UPLOAD_BYTES:
        return (f"文件超过大小上限 "
                f"({_MAX_UPLOAD_BYTES // 1024 // 1024}MB)")
    return None

_v5_state: dict = {}  # 单例容器：agent / chats / contexts / provider


def _get_task_service():
    provider = _v5_state.get("task_service_provider")
    if provider is not None:
        return provider()
    # 兜底：独立装配（测试场景）；正常部署经 app.py 注入共享实例
    from src.agent.runtime.service import TaskService
    from src.agent.tools.v5_registry import build_v5_registry
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    # M3-B2：与 app.py 使用同一装配入口，保证兜底路径也带医学影像工具
    return TaskService(root, build_v5_registry(root))


def _get_chats():
    if "chats" not in _v5_state:
        from src.agent.context.store import ChatStore
        root = _v5_state["root_dir"]
        _v5_state["chats"] = ChatStore(root)
    return _v5_state["chats"]


_startup_lock = threading.Lock()


def _startup_report(*, force: bool = False):
    """启动恢复报告（懒计算 + 缓存，M4-A4）。

    为什么懒计算：`app.py` 在导入期就注册蓝图，如果这里立刻扫盘，
    每次导入（含测试收集）都要付一次全量 reconcile 的代价。
    为什么缓存：启动检查的结论在进程生命周期内不变——票据不落盘
    （ADR-004），同进程内重跑只会得到同样结果，除非磁盘被外部改动，
    那种情况用 `?recheck=1` 显式要求。

    返回 None 表示检查本身失败（已记入 `startup_error`），由路由转 500；
    检查失败不等于服务不可用，因此不抛异常打断请求。
    """
    if os.environ.get("RE0_SKIP_STARTUP_CHECK") in ("1", "true", "yes"):
        return None
    with _startup_lock:
        cached = _v5_state.get("startup_report")
        if cached is not None and not force:
            return cached
        try:
            from src.agent.v5.recovery import recover_on_startup
            report = recover_on_startup(_v5_state["root_dir"])
        except Exception as exc:  # noqa: BLE001
            _v5_state["startup_error"] = f"{type(exc).__name__}: {exc}"[:300]
            _v5_state["startup_report"] = None
            return None
        _v5_state["startup_report"] = report
        _v5_state.pop("startup_error", None)
        if not report.ok:
            _v5_state["startup_error"] = "；".join(report.warnings[:3])
        return report


def _get_agent():
    if "agent" not in _v5_state:
        from src.agent.v5.agent_core import V5Agent
        service = _get_task_service()
        _v5_state["agent"] = V5Agent(
            root_dir=_v5_state["root_dir"],
            registry=getattr(service, "registry", None),
            task_service=service)
    return _v5_state["agent"]


def _get_context(session_id: str):
    contexts = _v5_state.setdefault("contexts", {})
    if session_id not in contexts:
        from src.agent.v5.context import WorkspaceContext
        contexts[session_id] = WorkspaceContext(
            conversation_id=session_id, root_dir=_v5_state["root_dir"])
    return contexts[session_id]


def _err(code: str, message: str, http: int, detail: dict | None = None):
    return jsonify({"ok": False, "error_code": code,
                    "error_message": message, "detail": detail or {}}), http


def _map_answer(result: dict) -> tuple[str, dict | None]:
    """V5Agent 响应 → 契约 type 词。"""
    rtype = result.get("type") or "chat"
    mapping = {
        "identity": "chat", "chitchat": "chat", "capability": "chat",
        "knowledge": "chat", "clarification": "clarify",
        "waiting_confirmation": "plan", "task_result": "task_result",
        "plan_rejected": "error",
        # B005-R02：无效确认凭据必须以 error 型暴露（审查 P2）——
        # 不得伪装成正常 chat 让监控/前端无法识别伪造/重放/过期
        "confirmation_invalid": "error",
    }
    return mapping.get(rtype, "chat"), result


def register_v5_blueprint(app, task_service_provider=None) -> None:
    """注册 V5 蓝图（app.py 唯一改动点调用本函数）。"""
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    _v5_state["root_dir"] = root
    if task_service_provider is not None:
        _v5_state["task_service_provider"] = task_service_provider

    bp = Blueprint("v5_agent", __name__)

    # ── POST /api/v5/chat ─────────────────────────────────────────
    @bp.route("/api/v5/chat", methods=["POST"])
    def v5_chat():
        data = request.get_json(silent=True) or {}
        message = str(data.get("message") or "")
        if len(message) > _MAX_MESSAGE_LEN:
            return _err("INVALID_PARAM",
                        f"message 超长（≤{_MAX_MESSAGE_LEN} 字符）", 400)
        session_id = str(data.get("session_id") or ""
                         ) or f"s_{uuid.uuid4().hex[:8]}"
        client_msg_id = str(data.get("client_msg_id") or "")
        file_ids = data.get("file_ids") or []
        if not isinstance(file_ids, list):
            return _err("INVALID_PARAM", "file_ids 必须为数组", 400)

        # file_ids 归属校验（防跨会话引用）；通过后作为附件进入 Agent 消息
        attachments: list[dict] = []
        if file_ids:
            files_store = _get_task_service().files
            for fid in file_ids:
                record = files_store.get(str(fid))
                if record is None:
                    return _err("FILE_NOT_FOUND",
                                f"文件 {fid} 不存在", 404)
                if record.get("conversation_id") not in ("", session_id):
                    return _err("PERMISSION_DENIED",
                                "文件不属于当前会话", 403,
                                {"file_id": fid})
                attachments.append({
                    "file_id": record["file_id"],
                    "filename": record["original_filename"],
                    "file_type": record["file_type"],
                    "file_size": record["file_size"],
                    "path": record["actual_storage_path"],
                })

        if not message and attachments:
            message = "（上传了病例文件，请检查该文件并给出下一步建议）"
        if not message:
            return _err("INVALID_PARAM", "message 不能为空", 400)

        chats = _get_chats()
        user_msg = chats.add_message(
            conversation_id=session_id, role="user", content=message,
            client_msg_id=client_msg_id,
            metadata={"attachments": attachments} if attachments else None)

        # 附件挂载到工作区上下文（intent 经 context.files 取真实输入路径，
        # 不污染对话文本；文件必须真实存在）
        if attachments:
            context = _get_context(session_id)
            for a in attachments:
                context.attach_file(a["path"])

        context = _get_context(session_id)
        action = data.get("action")
<<<<<<< HEAD
        # M3-A：客户端声明的 step_id 仅用于兼容提示，不再是授权凭据。
        confirm_step = str(data.get("confirm_step") or data.get("step_id")
                           or "") or None
        # 服务端签发的票据由客户端原样出示；裸 confirm=True / 客户端 token 无效。
=======
        # B005-R02：确认授权凭据（服务端签发的一次性 token）；客户端自报的
        # confirm_step/step_id 不再构成授权依据
>>>>>>> main
        confirmation_token = str(data.get("confirmation_token") or "") or None
        try:
            if action == "confirm":
                result = _get_agent().confirm_and_continue(
<<<<<<< HEAD
                    context, step_id=confirm_step or "",
                    confirmation_token=confirmation_token,
                    session_id=session_id)
=======
                    context, token=confirmation_token or "")
>>>>>>> main
            elif action == "replan":
                result = _get_agent().replan_and_execute(
                    context, new_goal=message, session_id=session_id)
            elif action == "reject":
                from src.agent.v5.authorization import get_authority
                plan = context.current_plan or {}
                get_authority().revoke_plan(str(plan.get("plan_id") or ""))
                if context.current_task_id:
                    _get_task_service().record_event(
                        context.current_task_id, "task_rejected",
                        detail="用户拒绝计划")
                # 拒绝即作废该计划全部待确认凭据（B005-R02：拒绝不可被误解释为授权）
                _agent = _get_agent()
                plan_id = str((context.current_plan or {}).get("plan_id") or "")
                if plan_id:
                    _agent.confirmations.invalidate_plan(plan_id)
                context.current_task_id = ""
                context.current_plan = None
                reply_text = "已拒绝该计划。您可以修改目标后重新提出。"
                agent_msg = chats.add_message(
                    conversation_id=session_id, role="assistant",
                    content=reply_text, message_type="text")
                return jsonify({"ok": True, "type": "chat",
                                "session_id": session_id,
                                "message": {"role": "agent",
                                            "text": reply_text,
                                            "seq": agent_msg["seq"]},
                                "plan": None, "task_id": None,
                                "task_status": None, "error": None})
            else:
                result = _get_agent().handle(
                    message, context,
                    confirmation_token=confirmation_token,
                    session_id=session_id)
        except Exception as exc:  # noqa: BLE001 — 错误协议统一出口
            return _err("INTERNAL_ERROR",
                        "服务内部错误，请稍后重试", 500,
                        {"exception": f"{type(exc).__name__}: {exc}"})

        rtype, result = _map_answer(result)
        plan = (result.get("data") or {}).get("plan")
        plan_summary = None
        if plan:
            plan_summary = {"plan_id": plan.get("plan_id"),
                            "version": plan.get("plan_version"),
                            "status": plan.get("status"),
                            "steps": plan.get("steps")}
        reply_text = str(result.get("text") or "")
        msg_type = {"plan": "plan_card", "task_result": "task_result",
                    "clarify": "clarify"}.get(rtype, "text")
        agent_msg = chats.add_message(
            conversation_id=session_id, role="assistant",
            content=reply_text, message_type=msg_type,
            task_id=str(context.current_task_id or ""),
            metadata={"plan": plan_summary} if plan_summary else None)

        task_status = None
        if plan:
            task_status = {
                "pending": "CREATED", "running": "RUNNING",
                "needs_confirmation": "WAITING_CONFIRMATION",
                "completed": "COMPLETED", "failed": "FAILED",
                "cancelled": "CANCELLED",
                "interrupted": "INTERRUPTED"}.get(plan.get("status"))
        return jsonify({
            "ok": True, "type": rtype, "session_id": session_id,
            "message": {"role": "agent", "text": reply_text,
                        "seq": agent_msg["seq"], "type": msg_type},
            "plan": plan_summary,
            "task_id": context.current_task_id or None,
            "task_status": task_status,
            "data": result.get("data") or {},
            "error": None,
        })

    # ── POST /api/v5/files（multipart 上传；白名单 .obj/.stl/.ply） ──
    @bp.route("/api/v5/files", methods=["POST"])
    def v5_upload_files():
        uploaded = request.files.getlist("files") or (
            [request.files["file"]] if "file" in request.files else [])
        if not uploaded:
            return _err("INVALID_PARAM",
                        "未收到文件（multipart 字段 files）", 400)
        session_id = str(request.form.get("session_id") or "").strip()
        if not session_id:
            return _err("INVALID_PARAM", "session_id 不能为空", 400)
        allowed = (".obj", ".stl", ".ply")
        root = _v5_state.get("root_dir") or os.getcwd()
        files_store = _get_task_service().files
        saved: list[dict] = []
        errors: list[dict] = []
        for item in uploaded:
            original = item.filename or ""
            ext = os.path.splitext(original)[1].lower()
            if ext not in allowed:
                errors.append({"filename": original,
                               "error": f"不支持的格式 {ext or '(无扩展名)'}"
                                        f"（仅 .obj/.stl/.ply）"})
                continue
            upload_dir = os.path.join(
                root, "data", "processed", "v5_uploads",
                "".join(ch if ch.isalnum() or ch in "._-"
                        else "_" for ch in session_id) or "session")
            os.makedirs(upload_dir, exist_ok=True)
            base = os.path.basename(original)
            safe = "".join(ch if ch.isalnum() or ch in "._-"
                           else "_" for ch in base) or f"upload{ext}"
            stored_path = os.path.join(upload_dir,
                                       f"{uuid.uuid4().hex[:8]}_{safe}")
            # M5-A 入口校验（对齐 V4 upload.py 的行为，不弱于旧系统）：
            # 空文件直接拒绝；超大文件占盘且不可能通过后续网格校验，
            # 在入口就拦下。内容级网格校验仍在分割/检查工具执行时进行
            # （validation_status=not_validated 如实标注）。
            item.save(stored_path)
            fsize = os.path.getsize(stored_path)
            guard_error = validate_upload_size(fsize)
            if guard_error:
                os.remove(stored_path)
                errors.append({"filename": original, "error": guard_error})
                continue
            record = files_store.add(
                original_filename=original,
                stored_filename=os.path.basename(stored_path),
                actual_storage_path=str(Path(stored_path)),
                file_size=os.path.getsize(stored_path),
                sha256=files_store.sha256_of(stored_path),
                conversation_id=session_id,
                validation_status="not_validated",
                validation_detail="上传登记成功；网格校验待分割/检查工具执行",
                available_actions=[],
                file_type=ext.lstrip("."))
            saved.append({k: record[k] for k in (
                "file_id", "original_filename", "file_type",
                "file_size", "sha256")})
        if not saved:
            return _err("UNSUPPORTED_FORMAT",
                        "所有文件均被拒绝", 400, {"errors": errors})
        return jsonify({"ok": True, "files": saved,
                        "errors": errors or None})

    # ── GET /api/v5/sessions ──────────────────────────────────────
    @bp.route("/api/v5/sessions")
    def v5_sessions():
        return jsonify({"ok": True, "sessions": _get_chats().conversations()})

    # ── GET /api/v5/sessions/<sid>/messages ───────────────────────
    @bp.route("/api/v5/sessions/<session_id>/messages")
    def v5_messages(session_id):
        try:
            after_seq = int(request.args.get("after_seq", 0))
            limit = min(200, max(1, int(request.args.get("limit", 200))))
        except ValueError:
            return _err("INVALID_PARAM", "after_seq/limit 必须为整数", 400)
        return jsonify({"ok": True, "session_id": session_id,
                        "messages": _get_chats().list_messages(
                            session_id, after_seq=after_seq, limit=limit)})

    # ── GET /api/v5/plans/<plan_id> ───────────────────────────────
    @bp.route("/api/v5/plans/<plan_id>")
    def v5_plan(plan_id):
        tasks = _get_task_service().tasks
        for task in reversed(tasks.list(limit=200)):
            plan = task.get("plan") or {}
            if plan.get("plan_id") == plan_id:
                return jsonify({"ok": True, "task_id": task.get("task_id"),
                                "plan": plan,
                                "plan_version": task.get("plan_version")})
        return _err("TOOL_NOT_FOUND", f"计划 {plan_id} 不存在", 404)

    # ── GET /api/v5/capabilities ──────────────────────────────────
    @bp.route("/api/v5/capabilities")
    def v5_capabilities():
        report = _get_task_service().registry.capability_report()
        return jsonify({"ok": True, "capabilities": report,
                        "checked_at": None})

    # ── GET /api/v5/health ────────────────────────────────────────
    @bp.route("/api/v5/health")
    def v5_health():
        layers = {"flask_process": {"status": "ok"},
                  "api_reachable": {"status": "ok"}}
        try:
            service = _get_task_service()
            registry = service.registry
            spec_count = len(registry.specs()) if hasattr(registry, "specs") \
                else 0
            layers["agent_core"] = {"status": "ok"}
            layers["model_loaded"] = {"status": "not_monitored",
                                      "reason": "暂无模型加载检测接口"}
            layers["tools_registered"] = {"status": "ok",
                                          "count": spec_count}
            layers["gpu"] = {"status": "not_monitored",
                             "reason": "暂无 GPU 检测接口（如实降级）"}
        except Exception as exc:  # noqa: BLE001
            layers["agent_core"] = {"status": "degraded",
                                    "reason": str(exc)[:200]}
        return jsonify({"ok": True, "layers": layers})

    # ── GET /api/v5/startup（M4-A4 启动恢复报告）──────────────────
    # 首次访问触发一次恢复检查，之后返回缓存；?recheck=1 强制重跑。
    # 只读任务状态、只修派生索引——启动检查绝不改写用户的任务事实。
    @bp.route("/api/v5/startup")
    def v5_startup():
        force = str(request.args.get("recheck") or "") in ("1", "true", "yes")
        report = _startup_report(force=force)
        if report is None:
            return _err("STARTUP_CHECK_FAILED",
                        _v5_state.get("startup_error") or "启动检查未完成", 500)
        payload = report.to_dict()
        payload["summary_text"] = report.summary()
        return jsonify({"ok": True, "startup": payload})

    # ── 静态伺服：/v5/<path>（新工作站前端）──────────────────────
    @bp.route("/v5/")
    @bp.route("/v5")
    def v5_index():
        return send_from_directory(_UI_V5_DIR, "index.html")

    @bp.route("/v5/<path:filename>")
    def v5_static(filename):
        return send_from_directory(_UI_V5_DIR, filename)

    app.register_blueprint(bp)

    # ── M4-B：产物查询蓝图（独立模块，只读）──────────────────────
    # 与 Agent 工具层共用同一套业务规则；不新建数据模型。
    from src.server.v5_artifacts_api import register_v5_artifacts_blueprint
    register_v5_artifacts_blueprint(
        app, root_dir=root,
        task_service_provider=task_service_provider)
    return bp
