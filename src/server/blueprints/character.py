# -*- coding: utf-8 -*-
"""Character / Avatar 运行时蓝图（``/api/v5/character*``）。

角色运行时的装配发生在 ``src/server/app.py::_attach_character_runtime``
（测试直接 import 该函数与 ``_character_runtime`` 变量），因此路由通过
:func:`app_attr` 读取 app 模块上的活状态，保证与装配链共享同一对象。
"""
from __future__ import annotations

import threading
import time
import uuid

from flask import Blueprint, jsonify, request

from ._bindings import app_attr

bp = Blueprint("character", __name__)

# 测试面板事件缓冲（仅本蓝图使用）
_character_test_lock = threading.RLock()
_character_test_events: list = []

_CHARACTER_TEST_TARGETS = {
    "THINKING": [("task_created", {})],
    "EXECUTING": [("task_started", {"status": "RUNNING"}), ("step_started", {})],
    "WAITING_CONFIRMATION": [("step_needs_confirmation", {})],
    "ERROR": [("task_failed", {"status": "FAILED"})],
    "IDLE": [("task_rejected", {})],
    "WARNING": [("task_interrupted", {"status": "INTERRUPTED"})],
    "COMPLETED": [("task_finished", {"status": "COMPLETED"})],
}


@bp.route("/api/v5/character", methods=["GET"])
def api_v5_character():
    data = {"ok": True,
            "runtime_attached": False,
            "snapshot": None, "adapters": [], "pet": None,
            "events": [], "test": {"snapshot": None, "events": []}}
    try:
        # 先确保装配（懒加载单例），再取快照——首次调用自举
        svc = app_attr("_get_task_service")()
        runtime = app_attr("_character_runtime")
        data["runtime_attached"] = runtime is not None
        if runtime is not None:
            data["snapshot"] = runtime.snapshot()
            data["adapters"] = runtime.adapter_reports()
            for a in data["adapters"]:
                if a.get("type") == "pet_jsonl":
                    data["pet"] = a
        data["events"] = svc.tasks.recent_events(80)
        # 规划期阶段提示（G2）：前端在 snapshot.state=THINKING 期间用它区分
        # "规划中/思考中"
        data["phase_hint"] = getattr(svc, "phase_hint", "")
        # avatar 活快照（attach 静态状态 + 运行时健康；失败保底静态状态）
        try:
            from src.character.avatar.integration import avatar_snapshot
            # 审计修复：活快照必须后 update 覆盖静态值——attach 时的
            # bridge_online 是启动瞬间缓存，渲染器恢复/掉线后旧值会整场说谎
            _av_snap = dict(app_attr("_avatar_runtime_status"))
            _av_snap.update(avatar_snapshot())
            data["avatar"] = _av_snap
        except Exception:
            data["avatar"] = app_attr("_avatar_runtime_status")
        manager = app_attr("_character_test_manager")
        if manager is not None:
            data["test"] = {"snapshot": manager.snapshot(),
                            "events": list(_character_test_events)[-30:]}
    except Exception as exc:
        data["ok"] = False
        data["error"] = f"{type(exc).__name__}"
    return jsonify(data)


@bp.route("/api/v5/character/avatar/reset", methods=["POST"])
def api_v5_avatar_reset():
    """RE0-AI-AVATAR-SYSTEM-001 M5：角色回正（失败静默降级）。"""
    try:
        from src.character.avatar.integration import avatar_reset
        return jsonify(avatar_reset())
    except Exception as exc:
        return jsonify({"ok": False, "error": f"{type(exc).__name__}"})


@bp.route("/api/v5/character/avatar/switch", methods=["POST"])
def api_v5_avatar_switch():
    """RE0-AI-AVATAR-SYSTEM-001 M6：运行时切换角色（注册表白名单内）。"""
    try:
        from src.character.avatar.integration import switch_character
        payload = request.get_json(silent=True) or {}
        return jsonify(switch_character(str(payload.get("character_id") or "")))
    except Exception as exc:
        return jsonify({"ok": False, "error": f"{type(exc).__name__}"})


@bp.route("/api/v5/character/avatar/interact", methods=["POST"])
def api_v5_avatar_interact():
    """RE.0-P2 P1-C：全身形象点击互动（服务端白名单预设，动作+表情组合）。"""
    try:
        from src.character.avatar.integration import avatar_interact
        payload = request.get_json(silent=True) or {}
        return jsonify(avatar_interact(str(payload.get("kind") or "")))
    except Exception as exc:
        return jsonify({"ok": False, "error": f"{type(exc).__name__}"})


@bp.route("/api/v5/character/avatar/state", methods=["POST"])
def api_v5_avatar_state():
    """M8：前端状态覆盖通道（失败静默降级）。"""
    try:
        from src.character.avatar.integration import avatar_state_override
        payload = request.get_json(silent=True) or {}
        return jsonify(avatar_state_override(str(payload.get("state") or "")))
    except Exception as exc:
        return jsonify({"ok": False, "error": f"{type(exc).__name__}"})


@bp.route("/api/v5/character/test", methods=["POST"])
def api_v5_character_test():
    manager = app_attr("_character_test_manager")
    if manager is None:
        return jsonify({"ok": False, "error_code": "NOT_ATTACHED",
                        "error_message": "Character 运行时未挂接"}), 503
    data = request.get_json(silent=True) or {}
    action = str(data.get("action") or "state")
    tool = str(data.get("tool") or "").strip()[:64]
    event_cls = app_attr("_CharacterEvent")
    with _character_test_lock:
        if action == "reset":
            manager.reset()
            _character_test_events.clear()
            return jsonify({"ok": True, "test": {
                "snapshot": manager.snapshot(), "events": []}})
        if action == "offline":
            manager.offline("test panel")
            _character_test_events.append({
                "ts": time.time(), "event_type": "offline", "tool": "",
                "state": manager.current().state.value})
            return jsonify({"ok": True, "test": {
                "snapshot": manager.snapshot(),
                "events": list(_character_test_events)[-30:]}})
        target = str(data.get("target") or "").strip().upper()
        if target not in _CHARACTER_TEST_TARGETS:
            return jsonify({"ok": False, "error_code": "INVALID_TARGET",
                            "error_message": f"未知目标状态 {target!r}"}), 400
        applied = []
        for event_type, payload in _CHARACTER_TEST_TARGETS[target]:
            event = event_cls(event_type=event_type, timestamp="",
                              event_id=f"test_{uuid.uuid4().hex[:12]}",
                              task_id="test_character_agent", step_id="",
                              payload=dict(payload))
            if target == "EXECUTING" and event_type == "step_started" and tool:
                event.payload["tool"] = tool
            manager.consume(event)
            applied.append(event_type)
        _character_test_events.append({
            "ts": time.time(), "event_type": applied[-1], "tool": tool,
            "state": manager.current().state.value, "target": target})
        return jsonify({"ok": True, "test": {
            "snapshot": manager.snapshot(),
            "events": list(_character_test_events)[-30:]}})
