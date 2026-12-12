# -*- coding: utf-8 -*-
"""任务编排 / QC / 系统状态蓝图。

覆盖：``/api/tasks`` 系列、``/api/qc/<sample_id>``、``/api/mcp/status``。

``_get_task_service`` 仍定义在 ``src/server/app.py``（测试直接 import），
这里通过 :func:`app_attr` 在调用时解析，保持同一单例。
"""
from __future__ import annotations

import json
import os
import time

from flask import Blueprint, Response, jsonify, request, stream_with_context

from utils.paths import OUTPUT_DIR

from ._bindings import app_attr

bp = Blueprint("tasks", __name__)


def _project_root() -> str:
    from utils.paths import ROOT_DIR
    return ROOT_DIR


def _service():
    return app_attr("_get_task_service")()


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


@bp.route("/api/tasks/<task_id>")
def api_task_detail(task_id: str):
    try:
        payload = _service().payload(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    # M3-A：等待确认时由服务端签发票据（不可预测、绑定任务、一次性）。
    # G-P8-01：无会话标识（如匿名轮询）时如实降级——不签发票据也不 500。
    if payload.get("status") == "WAITING_FOR_CONFIRMATION":
        from src.agent.v5.authorization import get_authority, session_principal
        sid = str(request.args.get("session_id") or "")
        if sid:
            try:
                binding = _task_grant_binding(task_id, payload)
                auth = get_authority()
                # G-P8-02：幂等签发——轮询每 2s 拉一次详情，若每次都 issue，
                # 重签压制会撤销上一张票，恢复票据永远活不过一个轮询周期。
                grant = auth.find_live(
                    principal=session_principal(sid), conversation_id=sid,
                    **binding) or auth.issue(
                    principal=session_principal(sid), conversation_id=sid,
                    arguments={}, **binding)
                payload["confirmation"] = grant.public_view()
            except Exception:
                payload["confirmation"] = None
        else:
            payload["confirmation"] = None
    return jsonify({"code": 0, **payload})


@bp.route("/api/tasks/<task_id>/confirm", methods=["POST"])
def api_task_confirm(task_id: str):
    data = request.get_json(silent=True) or {}
    token = str(data.get("confirmation_token")
                or request.form.get("confirmation_token") or "") or None
    sid = str(data.get("session_id")
              or request.form.get("session_id") or "")
    try:
        payload = _service().confirm(task_id, grant_token=token, session_id=sid)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    except PermissionError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"code": 1, "msg": str(exc)}), 409
    return jsonify({"code": 0, **payload})


@bp.route("/api/tasks/<task_id>/cancel", methods=["POST"])
def api_task_cancel(task_id: str):
    try:
        payload = _service().cancel(task_id)
    except KeyError:
        return jsonify({"code": 1, "msg": "任务不存在"}), 404
    return jsonify({"code": 0, **payload})


@bp.route("/api/tasks/<task_id>/events")
def api_task_events(task_id: str):
    """V4.3.1：SSE 兼容接口（前端当前用轮询；后续可切换为事件流）。"""
    service = _service()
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


@bp.route("/api/qc/<sample_id>")
def api_qc(sample_id: str):
    """V4.1：QC 四态报告（真实 qc.py 结果，前端不得二次加工状态）。"""
    from src.agent.qc import run_full_qc
    try:
        return jsonify({"code": 0, **run_full_qc(sample_id, _project_root())})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"code": 1, "msg": f"QC 失败: {exc}"}), 500


@bp.route("/api/mcp/status")
def api_mcp_status():
    """V4.2：MCP 生态真实状态（不虚构连接状态）。

    架构事实：MCP Server 为 stdio 传输，由 MCP 客户端按需拉起子进程；
    Flask 进程内不存在常驻 MCP 连接——connection_state 如实标
    not_applicable。本地 13 工具的最近调用来自 AuditLogger 真实日志。
    """
    import asyncio

    from src.agent.mcp_server.server import build_server

    server = build_server()

    async def _collect():
        tools = await server.list_tools()
        return [{"name": t.name,
                 "description": (t.description or "")[:120],
                 "read_only": bool(t.annotations and t.annotations.read_only_hint)
                 if t.annotations else None} for t in tools]

    mcp_tools = asyncio.run(_collect())

    # 本地工具最近调用（AuditLogger 真实日志，output/_agent/audit.jsonl）
    audit_path = os.path.join(OUTPUT_DIR, "_agent", "audit.jsonl")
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


@bp.route("/api/tasks")
def api_tasks():
    """V4.3.1：任务列表（优先新任务库；无记录时回退旧 tasks.jsonl）。"""
    from src.agent.taskstore import query_tasks
    status = request.args.get("status") or None
    sample_id = request.args.get("sample_id") or None
    try:
        limit = min(50, max(1, int(request.args.get("limit", 10))))
    except ValueError:
        limit = 10

    service = _service()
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
                    **query_tasks(_project_root(), status=status,
                                  sample_id=sample_id, limit=limit)})
