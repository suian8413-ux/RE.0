# -*- coding: utf-8 -*-
"""CharacterManager：进程内状态机 + 幂等去重 + 降级隔离。

契约（Batch006 第三轮 §四 第 4~6 条）：
  - 重复 event_id 直接返回当前状态，不重复推进；
  - 未知事件不改变状态，不抛异常；
  - 缺少 task_id 允许（task_id=""），状态照常更新；
  - **任何内部异常都不得向外抛出**：置 is_degraded=True + WARNING，
    Agent 侧的调用方永远拿到一个 CharacterStatus，拿不到异常。

第一版为进程内单例状态，零持久化（用户 5.2 C-04 允许）。
`_seen` 是有界 FIFO（max_events），被淘汰的事件若再次到达会被当作新事件——
这是"有界内存"的必然代价，登记为 B006R2-R24。

依赖：仅标准库（collections / threading / time）。
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict

from .event_protocol import dedup_key, is_known
from .models import CharacterEvent, CharacterProfile, CharacterState, CharacterStatus
from .state_mapper import map_event

__all__ = ["CharacterManager"]


def _now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class CharacterManager:
    """角色状态机。

    典型用法::

        mgr = CharacterManager()
        for event in adapter.poll():
            mgr.consume(event)          # 永不抛异常
        status = mgr.current()
        snap = mgr.snapshot()          # 给前端/日志用
    """

    def __init__(
        self,
        profile: CharacterProfile | None = None,
        max_events: int = 200,
    ) -> None:
        self._profile = profile or CharacterProfile()
        self._max_events = max(1, int(max_events))

        self._state: CharacterState = CharacterState.IDLE
        self._task_id: str = ""
        self._task_status: str = ""
        self._last_event_id: str = ""
        self._is_degraded: bool = False
        self._degrade_reason: str = ""
        self._updated_at: str = _now_text()

        self._seen: "OrderedDict[str, None]" = OrderedDict()
        self._lock = threading.RLock()

        # 计数器：让"未知词有多少条"这类问题可被观测，而不是只能看日志
        self._counters = {"consumed": 0, "duplicates": 0, "unknown": 0, "errors": 0}

    # ── 只读视图 ────────────────────────────────────────────────
    def current(self) -> CharacterStatus:
        """返回不可变状态快照。不会抛异常。"""
        with self._lock:
            return CharacterStatus(
                state=self._state,
                task_id=self._task_id,
                task_status=self._task_status,
                updated_at=self._updated_at,
                last_event_id=self._last_event_id,
                is_degraded=self._is_degraded,
            )

    @property
    def profile(self) -> CharacterProfile:
        return self._profile

    @property
    def degrade_reason(self) -> str:
        return self._degrade_reason

    @property
    def counters(self) -> dict:
        with self._lock:
            data = dict(self._counters)
        data["seen"] = len(self._seen)
        return data

    # ── 事件消费 ────────────────────────────────────────────────
    def consume(self, event: CharacterEvent) -> CharacterStatus:
        """消费单个事件并返回最新状态。

        **本方法永不抛异常。** 任何内部错误都会转成 WARNING + is_degraded=True。
        """
        with self._lock:
            try:
                key = dedup_key(event)
            except Exception as exc:                       # 事件结构异常
                return self._degrade(exc)

            if key in self._seen:
                self._counters["duplicates"] += 1
                self._seen.move_to_end(key)                # 使重复命中延长存活
                return self.current()

            try:
                next_state = map_event(event, self._state)
            except Exception as exc:                       # mapper 异常
                self._remember(key)
                return self._degrade(exc)

            try:
                self._apply(event, key, next_state)
            except Exception as exc:                       # 状态写入异常
                self._remember(key)
                return self._degrade(exc)

            return self.current()

    def consume_many(self, events: list[CharacterEvent]) -> CharacterStatus:
        """按顺序消费多个事件。单个事件失败不影响后续事件。"""
        for event in events or []:
            self.consume(event)
        return self.current()

    def _apply(
        self,
        event: CharacterEvent,
        key: str,
        next_state: CharacterState,
    ) -> None:
        self._state = next_state
        if event.task_id:
            self._task_id = event.task_id
        status = str((event.payload or {}).get("status") or "")
        if status:
            self._task_status = status
        self._last_event_id = key
        self._updated_at = _now_text()
        self._counters["consumed"] += 1
        if not is_known(event.event_type):
            self._counters["unknown"] += 1
        self._remember(key)

    def _remember(self, key: str) -> None:
        """记录已消费键，超出 max_events 时按 FIFO 淘汰最老的。"""
        self._seen[key] = None
        self._seen.move_to_end(key)
        while len(self._seen) > self._max_events:
            self._seen.popitem(last=False)

    def _degrade(self, exc: BaseException) -> CharacterStatus:
        """降级：置 WARNING + is_degraded，**不向外抛**。"""
        self._is_degraded = True
        self._degrade_reason = f"{type(exc).__name__}: {exc}"[:200]
        self._state = CharacterState.WARNING
        self._updated_at = _now_text()
        self._counters["errors"] += 1
        return self.current()

    # ── 任务绑定 ────────────────────────────────────────────────
    def bind_task(self, task_id: str, task_status: str = "") -> CharacterStatus:
        """绑定当前任务。task_id 允许为空（表示尚未归属任何任务）。"""
        with self._lock:
            self._task_id = str(task_id or "")
            self._task_status = str(task_status or "")
            self._updated_at = _now_text()
            return self.current()

    def unbind(self) -> CharacterStatus:
        """解除任务绑定，角色状态本身不回退（由事件驱动）。"""
        with self._lock:
            self._task_id = ""
            self._task_status = ""
            self._updated_at = _now_text()
            return self.current()

    def offline(self, reason: str = "") -> CharacterStatus:
        """标记离线（数据源不可用时的降级出口）。

        超出规划文档的 6 个方法，属于第一批必要补充：
        否则 CharacterState.OFFLINE 永远不可达，无法测试也无法使用。
        """
        with self._lock:
            self._state = CharacterState.OFFLINE
            self._is_degraded = True
            self._degrade_reason = (str(reason) or "offline")[:200]
            self._updated_at = _now_text()
            return self.current()

    def reset(self) -> CharacterStatus:
        """完全重置（测试与切换会话用）。"""
        with self._lock:
            self._state = CharacterState.IDLE
            self._task_id = ""
            self._task_status = ""
            self._last_event_id = ""
            self._is_degraded = False
            self._degrade_reason = ""
            self._updated_at = _now_text()
            self._seen.clear()
            for key in self._counters:
                self._counters[key] = 0
            return self.current()

    # ── 序列化 ──────────────────────────────────────────────────
    def snapshot(self) -> dict:
        """结构化快照，供 Adapter / 日志 / 未来 API 使用。"""
        status = self.current()
        return {
            "state": status.state.value,
            "task_id": status.task_id,
            "task_status": status.task_status,
            "updated_at": status.updated_at,
            "last_event_id": status.last_event_id,
            "is_degraded": status.is_degraded,
            "degrade_reason": self._degrade_reason,
            "profile": {
                "character_id": self._profile.character_id,
                "display_name": self._profile.display_name,
                "renderer": self._profile.renderer,
                "asset_ref": self._profile.asset_ref,
            },
            "counters": self.counters,
        }
