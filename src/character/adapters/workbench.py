# -*- coding: utf-8 -*-
"""工作台 Adapter：只生产 JSON，不生产 HTML/JS。

前端（workbench.html）负责视觉渲染，本 Adapter 只回答"现在该显示什么"：
状态词、中文标签、任务绑定、跳转路径、最近通知。

**零 HTML / 零 JS / 零 DOM**——snapshot() 的返回值是纯可序列化 dict。
这是"服务端不拼前端"的边界，避免把渲染逻辑散到两处。
"""
from __future__ import annotations

import time
from collections import deque

from ..interfaces import ICharacterAdapter
from ..models import CharacterCapabilities, CharacterProfile, CharacterState, CharacterStatus

__all__ = ["WorkbenchCharacterAdapter", "STATE_LABELS"]

# 角色状态 → 中文标签（角色侧词表，与 TASK_STATES 是两套，不要混用）
STATE_LABELS: dict[CharacterState, str] = {
    CharacterState.IDLE: "待机",
    CharacterState.LISTENING: "聆听中",
    CharacterState.THINKING: "思考中",
    CharacterState.PLANNING: "规划中",
    CharacterState.EXECUTING: "执行中",
    CharacterState.WAITING_CONFIRMATION: "等待确认",
    CharacterState.COMPLETED: "已完成",
    CharacterState.WARNING: "注意",
    CharacterState.ERROR: "出错",
    CharacterState.OFFLINE: "离线",
}

_NOTIFY_LEVELS = frozenset({"info", "warning", "error"})


def _now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class WorkbenchCharacterAdapter(ICharacterAdapter):
    """工作台出口。全部方法不抛异常。"""

    def __init__(self, workbench_path: str = "/v5/pages/workbench.html") -> None:
        self._workbench_path = str(workbench_path)
        self._profile = CharacterProfile()
        self._status = CharacterStatus()
        self._notifications: deque = deque(maxlen=5)
        self._initialized = False

    # ── ICharacterAdapter ───────────────────────────────────────
    def initialize(self, profile: CharacterProfile) -> CharacterCapabilities:
        try:
            if profile is not None:
                self._profile = profile
            self._initialized = True
        except Exception:            # 外设异常不外抛
            self._initialized = False
        return self.probe()

    def update_state(self, status: CharacterStatus) -> None:
        try:
            if isinstance(status, CharacterStatus):
                self._status = status
        except Exception:
            pass

    def notify(self, message: str, level: str = "info") -> None:
        try:
            safe_level = str(level) if str(level) in _NOTIFY_LEVELS else "info"
            self._notifications.append({
                "message": str(message)[:200],
                "level": safe_level,
                "ts": _now_text(),
            })
        except Exception:
            pass

    def health(self) -> dict:
        return {"type": "workbench", "available": True}

    def interact(self) -> dict | None:
        """第一版不接收用户输入（前端直接走既有 API），恒返回 None。"""
        return None

    def probe(self) -> CharacterCapabilities:
        """工作台是纯 JSON 出口，渲染由前端完成，因此只需声明"可渲染"。"""
        return CharacterCapabilities(
            can_render=True,
            can_animate=False,        # 第一版无动效资源
            can_notify=True,
            can_receive_input=False,  # 第一版无反向输入通道
            probe_result="AVAILABLE",
        )

    def shutdown(self) -> None:
        self._initialized = False

    # ── 序列化 ──────────────────────────────────────────────────
    def snapshot(self) -> dict:
        """前端可直接消费的状态快照（纯 dict，无 HTML）。"""
        status = self._status
        task_id = status.task_id or ""
        return {
            "state": status.state.value,
            "label": STATE_LABELS.get(status.state, status.state.value),
            "task_id": task_id,
            "task_status": status.task_status,
            "is_degraded": status.is_degraded,
            "nav": f"{self._workbench_path}?task={task_id}" if task_id else "",
            "notifications": list(self._notifications),
            "character_id": self._profile.character_id,
            "display_name": self._profile.display_name,
        }

    @property
    def initialized(self) -> bool:
        return self._initialized
