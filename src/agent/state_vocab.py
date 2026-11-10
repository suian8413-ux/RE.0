# -*- coding: utf-8 -*-
"""任务状态词表单源（RE0-FUSION-DESIGN-001 §2.1，融合缺口 G1）。

历史问题：plan→task 状态映射在 runtime/service.py、v5/agent_core.py、
server/v5_agent_api.py 三处各自维护，且 v5_agent_api.py 把
WAITING_FOR_CONFIRMATION 误拼为 WAITING_CONFIRMATION，前端拿到的
状态词不一致。本模块自本版本起是**唯一权威**：

- 任务级状态词表 TASK_STATES（10 态，对应 tasks.status 列与 API 响应）；
- 计划/步骤级状态词表 PLAN_STATES（planner.py 的 plan.status 取值）；
- 两套有意的语义映射：V4（TaskService 落库，pending→READY）与
  V5（V5Agent 入口，pending→CREATED）——语义差异是历史事实，本模块
  如实保留，只收敛**拼写**与**维护点**；
- normalize_task_status() 兼容旧拼写的容错归一（读旧库/旧前端数据用）。

前端通过 GET /api/v5/capabilities 的 `states` 字段取同一词表，
不得在前端二次硬编码任务状态枚举。
"""
from __future__ import annotations

__all__ = [
    "TASK_STATES",
    "PLAN_STATES",
    "PLAN_TO_TASK_V4",
    "PLAN_TO_TASK_V5",
    "normalize_task_status",
    "WAITING_FOR_CONFIRMATION",
    "LEGACY_TYPO_ALIASES",
]

# 任务级状态（tasks.status 列 / /api/tasks 与 /api/v5/* 响应）
CREATED = "CREATED"
PLANNING = "PLANNING"
READY = "READY"
RUNNING = "RUNNING"
WAITING_FOR_INPUT = "WAITING_FOR_INPUT"
WAITING_FOR_CONFIRMATION = "WAITING_FOR_CONFIRMATION"
COMPLETED = "COMPLETED"
FAILED = "FAILED"
CANCELLED = "CANCELLED"
INTERRUPTED = "INTERRUPTED"

TASK_STATES = (
    CREATED, PLANNING, READY, RUNNING, WAITING_FOR_INPUT,
    WAITING_FOR_CONFIRMATION, COMPLETED, FAILED, CANCELLED, INTERRUPTED,
)

# 计划级状态（src/agent/planner.py TaskPlan.status 取值）
PLAN_STATES = (
    "pending", "needs_input", "running", "needs_confirmation",
    "completed", "failed", "cancelled", "interrupted",
)

# V4 语义：TaskService 落库映射（原 runtime/service.py _PLAN_TO_TASK）
PLAN_TO_TASK_V4 = {
    "pending": READY,
    "needs_input": WAITING_FOR_INPUT,
    "running": RUNNING,
    "needs_confirmation": WAITING_FOR_CONFIRMATION,
    "completed": COMPLETED,
    "failed": FAILED,
    "cancelled": CANCELLED,
    "interrupted": INTERRUPTED,
}

# V5 语义：V5Agent 入口映射（原 v5/agent_core.py _PLAN_STATUS_TO_TASK）
PLAN_TO_TASK_V5 = {
    "pending": CREATED,
    "running": RUNNING,
    "needs_confirmation": WAITING_FOR_CONFIRMATION,
    "completed": COMPLETED,
    "failed": FAILED,
    "cancelled": CANCELLED,
    "interrupted": INTERRUPTED,
}

# 历史拼写容错：旧库/旧响应里的 WAITING_CONFIRMATION（缺 FOR_）
LEGACY_TYPO_ALIASES = {
    "WAITING_CONFIRMATION": WAITING_FOR_CONFIRMATION,
}


def normalize_task_status(status: str | None) -> str:
    """归一化任务状态词：大写化 + 修正历史拼写；未知词原样返回。"""
    s = str(status or "").strip().upper()
    if not s:
        return ""
    return LEGACY_TYPO_ALIASES.get(s, s)
