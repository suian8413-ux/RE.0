# -*- coding: utf-8 -*-
"""事件 → 角色状态映射（纯函数，无副作用，不读数据库，不读时钟）。

映射依据：research/agent_upgrade_v5/batch006/round2/01_scope/r3a_character_scope.md §4.2，
事件词取 event_protocol.ALL_EVENTS 的 15 个真实词。

三个必须写清的设计裁定：

1. `task_finished` 是多义词，必须同时看 payload["status"]。
   生产库实测：同一个 event_type 下既有 status=COMPLETED，也有
   status=WAITING_FOR_CONFIRMATION 与 status=FAILED。
   只按 event_type 映射会把"等待确认"错判成"已完成"。

2. `step_succeeded` **不判定全部完成**。
   规划文档写了"全部完成（由 manager 判定）→ COMPLETED"，但 manager 没有计划上下文
   （不知道总步数），强行推断只能靠猜。本实现让 step_succeeded 恒 → EXECUTING，
   COMPLETED 只由 `task_finished(status=COMPLETED)` 触发。这是有意的保守取舍。

3. 未知事件词 → 保持当前状态，**不降级为 ERROR**。
   生产库有 1 条 diagnostic_write（源码零命中），证明事件词不封闭。

`PLANNING` 状态在真实事件流中**没有对应事件**（无 planning 事件词）。
第一版保留枚举但永不产生，登记为 B006R2-R09，不伪造映射。
"""
from __future__ import annotations

from .models import CharacterEvent, CharacterState

__all__ = ["map_event", "SIMPLE_MAP", "TASK_FINISHED_STATUS_MAP"]


# 单义事件直接映射（无需附加条件）
SIMPLE_MAP: dict[str, CharacterState] = {
    "task_created": CharacterState.THINKING,
    "task_started": CharacterState.EXECUTING,
    "step_started": CharacterState.EXECUTING,
    "step_succeeded": CharacterState.EXECUTING,
    "step_needs_confirmation": CharacterState.WAITING_CONFIRMATION,
    "task_confirmed": CharacterState.EXECUTING,
    "step_failed": CharacterState.ERROR,
    "task_failed": CharacterState.ERROR,
    "task_cancelled": CharacterState.WARNING,
    "task_interrupted": CharacterState.WARNING,
    "cancel_requested": CharacterState.WARNING,
    "task_rejected": CharacterState.IDLE,
}

# task_finished 需要看 payload["status"]（生产库该列有值）
TASK_FINISHED_STATUS_MAP: dict[str, CharacterState] = {
    "COMPLETED": CharacterState.COMPLETED,
    "WAITING_FOR_CONFIRMATION": CharacterState.WAITING_CONFIRMATION,
    "WAITING_FOR_INPUT": CharacterState.WAITING_CONFIRMATION,
    "FAILED": CharacterState.ERROR,
    "CANCELLED": CharacterState.WARNING,
    "INTERRUPTED": CharacterState.WARNING,
    "RUNNING": CharacterState.EXECUTING,
    "READY": CharacterState.EXECUTING,
    "CREATED": CharacterState.THINKING,
    # M3 审查修复（F1）：manager._WAITING_TERMINAL_STATUS 声明 REJECTED 为权威
    # 终态离开，本表必须对齐——否则 task_finished(REJECTED) 会被粘性放行后
    # 落回 current（等待态）并被 _apply 重新登记，"用户拒绝"被静默吞掉。
    # 语义锚：task_rejected 事件词 → IDLE（SIMPLE_MAP），同一业务事实同语义。
    "REJECTED": CharacterState.IDLE,
}

# 显式"保持当前"的事件（写出来是为了让读者知道这不是遗漏）
HOLD_EVENTS = frozenset({"step_skipped"})


def map_event(event: CharacterEvent, current: CharacterState) -> CharacterState:
    """单事件 → 下一状态。

    参数：
        event   已规范化的角色事件
        current 当前角色状态

    返回：
        下一状态。任何未知/无法判定的情形都返回 current 本身（不抛异常）。

    本函数对入参不做类型校验之外的兜底——真正的异常兜底在 manager 层，
    因为"Character 异常不影响 Agent"是 manager 的契约，不是纯函数的。
    """
    if not isinstance(event, CharacterEvent):
        raise TypeError(
            f"map_event 需要 CharacterEvent，收到 {type(event).__name__}"
        )
    event_type = str(event.event_type or "")

    if event_type in HOLD_EVENTS:
        return current

    if event_type == "task_finished":
        status = str((event.payload or {}).get("status") or "").strip().upper()
        # status 缺失时不做任何猜测：保持当前，交由 adapter 修数据
        return TASK_FINISHED_STATUS_MAP.get(status, current)

    return SIMPLE_MAP.get(event_type, current)
