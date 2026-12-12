# -*- coding: utf-8 -*-
"""Character 事件协议：真实事件词集合、规范化、去重键。

事件词来源：`src/agent/runtime/service.py`、`src/agent/v5/executor_v5.py`、
`src/server/v5_agent_api.py` 的源码写入点，以及生产 `task_events` 表实测（15 词，见
research/agent_upgrade_v5/batch006/round2/01_scope/r3a_character_scope.md §4.1）。

一处必须说明的裁定（两份规划文档存在冲突，此处按"不丢数据"原则裁定）：

    r3a_character_scope.md §3.2 写 "未知 event_type 返回 None"；
    r3b_adapter_scope.md   §7 A4 写 "事件词未知…normalize 不丢弃"。

本实现采用后者：normalize() **只在结构不可解析时返回 None**（非 dict、缺 event_type），
对**集合外的 event_type 照常构造 CharacterEvent**。理由：

  1. 生产库真实存在 1 条 `diagnostic_write`，它是"存在非源码产生事件"的证据；
  2. 丢弃会掩盖数据质量信号，让未知词在统计里消失；
  3. "未知词不改变状态"的职责属于 state_mapper，不属于 normalize。

依赖：仅标准库（hashlib / time / frozenset）。
"""
from __future__ import annotations

import hashlib
import time

from .models import CharacterEvent

__all__ = [
    "TASK_EVENTS",
    "STEP_EVENTS",
    "OTHER_EVENTS",
    "ALL_EVENTS",
    "normalize",
    "dedup_key",
    "is_known",
]

# ── 真实事件词全集（15 个）──────────────────────────────────────
TASK_EVENTS = frozenset({
    "task_created",
    "task_started",
    "task_finished",
    "task_confirmed",
    "task_failed",
    "task_interrupted",
    "task_cancelled",
    "task_rejected",
})

STEP_EVENTS = frozenset({
    "step_started",
    "step_succeeded",
    "step_needs_confirmation",
    "step_skipped",
    "step_failed",
})

# 非 task/step 前缀但仍出现在 task_events 中的词
OTHER_EVENTS = frozenset({
    "cancel_requested",
    "diagnostic_write",
})

ALL_EVENTS = TASK_EVENTS | STEP_EVENTS | OTHER_EVENTS

assert len(ALL_EVENTS) == 15, f"事件词应为 15 个，实际 {len(ALL_EVENTS)}"


def is_known(event_type: str) -> bool:
    """是否为源码已知事件词（未知词不算错误，只用于统计）。"""
    return str(event_type or "") in ALL_EVENTS


def _now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _first_text(raw: dict, *keys: str) -> str:
    for key in keys:
        value = raw.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def normalize(
    raw: dict,
    *,
    conversation_id: str = "",
    source: str = "task_events",
) -> CharacterEvent | None:
    """把 task_events 行 / Agent emit dict 统一为 CharacterEvent。

    支持两种输入形态：

        task_events 行： {event_id, task_id, ts, event_type, step_id, status, detail}
        emit 回调 dict： {type, step, tool}                 （executor_v5.py:103）

    返回 None 的**唯一**情形是结构不可解析：非 dict，或取不到 event_type。
    集合外的 event_type **不丢弃**（见模块 docstring 的裁定说明）。

    注意：原始数据缺少时间戳时，此处会填入当前时间。因此同一个 raw dict
    不应被 normalize 两次（两次得到不同 timestamp，去重键会不同）。
    """
    if not isinstance(raw, dict):
        return None

    event_type = _first_text(raw, "event_type", "type")
    if not event_type:
        return None

    event_id = _first_text(raw, "event_id", "id")
    task_id = _first_text(raw, "task_id", "task")
    step_id = _first_text(raw, "step_id", "step")
    timestamp = _first_text(raw, "ts", "timestamp", "created_at") or _now_text()
    conversation = _first_text(raw, "conversation_id") or str(conversation_id or "")

    payload: dict = {}
    status = _first_text(raw, "status")
    if status:
        payload["status"] = status
    detail = raw.get("detail")
    if detail not in (None, ""):
        payload["detail"] = str(detail)
    tool = _first_text(raw, "tool")
    if tool:
        payload["tool"] = tool

    return CharacterEvent(
        event_type=event_type,
        timestamp=timestamp,
        event_id=event_id,
        conversation_id=conversation,
        task_id=task_id,
        step_id=step_id,
        payload=payload,
        source=str(source or "task_events"),
    )


def dedup_key(event: CharacterEvent) -> str:
    """幂等键：event_id 优先；缺失时退化为内容哈希。

    退化场景就是 emit() 回调路径——它只带 {"type","step","tool"}，没有 event_id
    （executor_v5.py:103）。此时用 (task_id, step_id, event_type, timestamp)
    四元组做 sha1 前 16 位，保证同一事件重复投递得到同一键。

    退化键加 "h:" 前缀，与数据库自增 id 空间隔离，避免两者意外相等。
    """
    if event.event_id:
        return event.event_id
    material = "|".join((
        event.task_id or "",
        event.step_id or "",
        event.event_type or "",
        event.timestamp or "",
    ))
    digest = hashlib.sha1(material.encode("utf-8")).hexdigest()[:16]
    return "h:" + digest
