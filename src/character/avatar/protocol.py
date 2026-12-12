# -*- coding: utf-8 -*-
"""Avatar Control Protocol（ACP）v1.0 —— 统一角色协议。

设计来源：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 §3.3。
定位：AI 大脑（4B）/ 角色决策系统 / 角色适配器 三层之间的**唯一命令契约**。

硬性规则（计划原文）：
  - 模型不能直接发送任意 JS 或脚本给角色，必须经过本协议校验；
  - 协议必须支持未来新增动作，**不得**把当前 Kujira 的动作名称硬编码成全局规范
    （因此 expression / motion 在协议层只是不透明字符串，合法性由 manifest 在适配层裁决）；
  - 必须处理：空字段 / 非法动作 / 未知表情 / 重复事件 / 过期事件 / 动作冲突 / 超时 / 中断 / 状态恢复。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

import time
import uuid

__all__ = [
    "ACP_VERSION",
    "ACP_STATES",
    "ACP_EMOTIONS",
    "PRIORITY_AMBIENT",
    "PRIORITY_NORMAL",
    "PRIORITY_STATE",
    "PRIORITY_ATTENTION",
    "PRIORITY_CRITICAL",
    "MAX_PRIORITY",
    "MAX_REASON_LEN",
    "EVENT_MAX_AGE_S",
    "make_acp",
    "validate_acp",
    "compatibility_notes",
    "is_expired",
]


ACP_VERSION = "1.0"

# 计划 §6.1 建议状态（11 态）。
ACP_STATES = (
    "idle", "listening", "thinking", "responding", "speaking",
    "executing", "waiting_confirmation", "success", "warning", "error",
    "interrupted",
)

# 计划 §6.3 第一版情绪（8 种）。与状态正交：state=thinking + emotion=curious 合法。
ACP_EMOTIONS = (
    "neutral", "happy", "curious", "surprised", "concerned", "confused",
    "serious", "sad",
)

# 优先级档（数值越大越优先）。§6.2：错误/警告 > 等待确认 > 任务执行 > 说话 > 思考 > 倾听 > 待机。
PRIORITY_AMBIENT = 0      # 待机环境层（微动作/待机姿态）
PRIORITY_NORMAL = 1       # 常规情绪/装饰动作
PRIORITY_STATE = 2        # 状态驱动的表达（进入 executing/success 等的伴随动作）
PRIORITY_ATTENTION = 3    # 等待用户确认等需要注意的状态
PRIORITY_CRITICAL = 4     # 错误/中断，可打断一切
MAX_PRIORITY = 4

MAX_REASON_LEN = 200
EVENT_MAX_AGE_S = 30.0    # 过期事件：接收方拒绝执行（防陈旧指令突进）


def make_acp(
    state=None, emotion=None, expression=None, motion=None,
    speaking=False, speech=None, priority=PRIORITY_NORMAL,
    duration_ms=None, reason="", conversation_id="",
    event_id=None, timestamp=None,
) -> dict:
    """构造一条 ACP 命令。只填默认值，不做校验（校验交给 validate_acp）。"""
    return {
        "protocol_version": ACP_VERSION,
        "event_id": event_id or ("acp-" + uuid.uuid4().hex[:12]),
        "conversation_id": conversation_id or "",
        "state": state,
        "emotion": emotion,
        "expression": expression,
        "motion": motion,
        "speaking": bool(speaking),
        "speech": speech if isinstance(speech, dict) else None,
        "priority": int(priority),
        "duration_ms": int(duration_ms) if duration_ms is not None else None,
        "timestamp": float(timestamp) if timestamp is not None else time.time(),
        "reason": str(reason)[:MAX_REASON_LEN],
    }


def validate_acp(payload) -> tuple[bool, list]:
    """校验一条 ACP 命令。返回 (ok, errors)；errors 为机器可读字符串列表。

    不抛异常。payload 非字典 → 直接 (False, ["payload-not-a-dict"])。
    """
    if not isinstance(payload, dict):
        return False, ["payload-not-a-dict"]
    errors: list = []
    if payload.get("protocol_version") != ACP_VERSION:
        errors.append("protocol-version-must-be-" + ACP_VERSION)
    event_id = payload.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        errors.append("event-id-required")
    state = payload.get("state")
    if state is not None and state not in ACP_STATES:
        errors.append("unknown-state:" + str(state))
    emotion = payload.get("emotion")
    if emotion is not None and emotion not in ACP_EMOTIONS:
        errors.append("unknown-emotion:" + str(emotion))
    for key in ("expression", "motion"):
        v = payload.get(key)
        if v is not None and (not isinstance(v, str) or not v or len(v) > 64):
            errors.append("invalid-" + key)
    if not isinstance(payload.get("speaking", False), bool):
        errors.append("speaking-must-be-bool")
    speech = payload.get("speech")
    if speech is not None and not isinstance(speech, dict):
        errors.append("speech-must-be-dict-or-null")
    if speech is not None and not isinstance(speech.get("enabled", False), bool):
        errors.append("speech-enabled-must-be-bool")
    try:
        pri = int(payload.get("priority", PRIORITY_NORMAL))
        if pri < PRIORITY_AMBIENT or pri > MAX_PRIORITY:
            errors.append("priority-out-of-range")
    except (TypeError, ValueError):
        errors.append("priority-not-int")
    duration = payload.get("duration_ms")
    if duration is not None:
        try:
            if int(duration) < 0:
                errors.append("duration-negative")
        except (TypeError, ValueError):
            errors.append("duration-not-int")
    ts = payload.get("timestamp")
    if ts is not None:
        try:
            float(ts)
        except (TypeError, ValueError):
            errors.append("timestamp-not-number")
    return (len(errors) == 0), errors


def compatibility_notes(state, emotion) -> list:
    """状态×情绪组合的兼容性提示（计划 §6.3：error+happy 一般不应作为默认组合）。

    返回 notes 字符串列表（非错误）。调用方可据此降级情绪。
    """
    notes: list = []
    if state in ("error", "warning") and emotion == "happy":
        notes.append("error-warning-with-happy-clamped")
    if state == "success" and emotion == "sad":
        notes.append("success-with-sad-clamped")
    return notes


def clamp_emotion_for_state(state, emotion):
    """按兼容性规则返回修正后的情绪（无修正则原样返回）。"""
    if state in ("error", "warning") and emotion == "happy":
        return "concerned"
    if state == "success" and emotion == "sad":
        return "concerned"
    return emotion


def is_expired(payload, now=None, max_age_s=EVENT_MAX_AGE_S) -> bool:
    """事件过期判定：timestamp 距今超过 max_age_s 视为过期（接收方拒执行）。"""
    try:
        ts = float(payload.get("timestamp") or 0.0)
    except (TypeError, ValueError):
        return True
    if ts <= 0:
        return True
    now = now if now is not None else time.time()
    return (now - ts) > max_age_s
