# -*- coding: utf-8 -*-
"""Character System 状态模型。

设计约束（Batch006 第三轮 §四）：
  - 角色状态（CharacterState）与 TaskStatus / StepStatus 是**两套词表**，不互相替代；
  - CharacterStatus.task_status 保留后端原始状态词，`state` 只是角色侧派生视图；
  - 全部为不可变数据结构，避免跨线程共享时被就地篡改。

依赖：仅 Python 标准库（dataclasses / enum）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

__all__ = [
    "CharacterState",
    "CharacterEvent",
    "CharacterProfile",
    "CharacterCapabilities",
    "CharacterStatus",
]


class CharacterState(Enum):
    """角色状态 10 态（Batch006 第三轮 §四 列出的全部取值）。

    注意：本枚举**不对应** task_events 的 event_type，也不对应 tasks.status。
    映射关系见 state_mapper.map_event()。
    """

    IDLE = "IDLE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    PLANNING = "PLANNING"
    EXECUTING = "EXECUTING"
    WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
    COMPLETED = "COMPLETED"
    WARNING = "WARNING"
    ERROR = "ERROR"
    OFFLINE = "OFFLINE"


@dataclass(frozen=True)
class CharacterEvent:
    """规范化后的角色事件（唯一输入结构）。

    event_id:
        幂等键。来源有两种：
          - 从 task_events 表读出：直接用数据库自增 event_id（字符串化）；
          - 从 Agent emit() 回调构造：**没有 event_id**，此时留空，
            由 event_protocol.dedup_key() 退化为内容哈希。
    event_type:
        真实事件词（见 event_protocol.ALL_EVENTS，15 个）。
        **允许出现集合外的词**（生产库实测存在 diagnostic_write），
        未知词由 state_mapper 保持当前状态，不抛异常。
    payload:
        附加信息字典。`status` 键承载 task_events.status 列的值，
        `task_finished` 的多义性判定完全依赖它。
    """

    event_type: str
    timestamp: str = ""
    event_id: str = ""
    conversation_id: str = ""
    task_id: str = ""
    step_id: str = ""
    payload: dict = field(default_factory=dict)
    source: str = "task_events"


@dataclass(frozen=True)
class CharacterProfile:
    """角色静态描述。第一版不含视觉资源实体，asset_ref 允许为空。"""

    character_id: str = "re0-default"
    display_name: str = "RE.0"
    renderer: str = "workbench"
    asset_ref: str = ""


@dataclass(frozen=True)
class CharacterCapabilities:
    """Adapter 能力探测结果。

    probe_result 取值：
        AVAILABLE        能力可用，已就绪
        NONE             目标不存在（例如无桌宠进程）
        NOT_IMPLEMENTED  目标存在但本版本未实现
        ERROR            探测过程出错
    """

    can_render: bool = False
    can_animate: bool = False
    can_notify: bool = False
    can_receive_input: bool = False
    probe_result: str = "NONE"


@dataclass(frozen=True)
class CharacterStatus:
    """角色当前状态快照（不可变）。

    `task_status` 是后端原始状态词（如 WAITING_FOR_CONFIRMATION），
    **不被 `state` 覆盖**——这是"角色状态不替代任务状态"的数据层保证。
    """

    state: CharacterState = CharacterState.IDLE
    task_id: str = ""
    task_status: str = ""
    updated_at: str = ""
    last_event_id: str = ""
    is_degraded: bool = False
    # 当前工作工具名（step_started 携带时登记；仅展示用途，非授权语义。
    # CHAR-AUTO-002 P3 tool 播报：桌宠协议 working 行的 tool 字段来源）
    tool: str = ""
