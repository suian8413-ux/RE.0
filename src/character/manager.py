# -*- coding: utf-8 -*-
"""CharacterManager：进程内状态机 + 幂等去重 + 降级隔离。

契约（Batch006 第三轮 §四 第 4~6 条）：
  - 重复 event_id 直接返回当前状态，不重复推进；
  - 未知事件不改变状态，不抛异常；
  - 缺少 task_id 允许（task_id=""），状态照常更新；
  - **任何内部异常都不得向外抛出**：置 is_degraded=True + WARNING，
    Agent 侧的调用方永远拿到一个 CharacterStatus，拿不到异常。
  - **is_degraded 是"曾降级"粘性标志**（审查 F-N9 语义裁定）：一次性内部
    异常后保持置位直到 reset()，用于让"发生过降级"持续可观测——
    自愈清零会掩盖间歇性故障；需要"当前是否健康"语义的消费者应
    比较 updated_at 与最近 consume 行为。

第一版为进程内单例状态，零持久化（用户 5.2 C-04 允许）。
`_seen` 是有界 FIFO（max_events），被淘汰的事件若再次到达会被当作新事件——
这是"有界内存"的必然代价，登记为 B006R2-R24。

D5 粘性（RE0-CHARACTER-MIGRATION-001 M2 新增）：
WAITING_CONFIRMATION 是受保护状态——只有权威离开事件（task_confirmed /
task_rejected / task_failed / task_cancelled / task_interrupted /
task_finished(终态 status)）能让状态离开；普通过程事件一律被吸收
（counters["protected"] 计数），且权威离开时若仍有其他任务在等待
（`_waiting` 集合，多任务聚合口径）同样维持等待。
规则详情与测试矩阵见 docs/companion/character_migration/character_state_transition.md。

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

        # D5 粘性（RE0-CHARACTER-MIGRATION-001 M2）：当前登记为"等待用户确认"的
        # 任务集合。它是 _state == WAITING_CONFIRMATION 时的任务级投影：
        #   - 任一任务在集合中 → 展示态保持 WAITING_CONFIRMATION（多任务聚合口径）；
        #   - 集合的增删只由 _apply（状态落定后）与 _waiting_leave（权威离开判定）维护。
        self._waiting: set[str] = set()

        # 当前工作工具名（CHAR-AUTO-002 P3 tool 播报）：step_started 事件携带
        # tool 时登记，仅展示用途（桌宠 working 行 tool 字段来源），非授权语义；
        # 状态离开执行/思考类时清空，防止旧工具名污染新任务。
        self._tool: str = ""

        # 计数器：让"未知词有多少条"这类问题可被观测，而不是只能看日志。
        # protected（M2 新增）= 处于等待确认态时被粘性规则吸收的事件数
        #（含普通过程事件，以及权威离开但其他任务仍在等待的场景）。
        self._counters = {
            "consumed": 0, "duplicates": 0, "unknown": 0, "errors": 0,
            "protected": 0,
        }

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
                tool=self._tool,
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

            # ── D5 粘性保护（WAITING_CONFIRMATION 是受保护状态）──────────
            # 规则（character_state_transition.md §粘性）：
            #   处于 WAITING_CONFIRMATION 时，只有"权威离开事件"能让状态离开：
            #   task_confirmed / task_rejected / task_failed / task_cancelled /
            #   task_interrupted / task_finished(终态 status)。
            #   普通过程事件（task_created / task_started / step_started /
            #   step_succeeded / step_skipped / cancel_requested / 未知词）一律
            #   吸收——它们不能覆盖"Agent 还在等用户"这一真实业务事实。
            #   保留决策点：
            #   - cancel_requested 只是请求（可能被拒），不构成离开，以
            #     task_cancelled 终态为准；
            #   - task_finished 是多义词：仅终态 status 视为权威离开；
            #   - 权威离开但集合中仍有其他任务在等待 → 维持等待（多任务聚合）；
            #   - keepalive 属未来 P3 Writer/Adapter 层机制，不进本协议。
            if self._state is CharacterState.WAITING_CONFIRMATION:
                leave = self._waiting_leave(event)
                if not leave or self._waiting:
                    if leave and self._waiting:
                        # 审查 F-N10：权威离开但他人仍等待 → 展示绑定切换到
                        # 剩余等待者（确定性取最小 task_id），nav 深链不再指向
                        # 已离开的旧任务
                        remaining = min(self._waiting)
                        self._task_id = remaining
                        self._task_status = "WAITING_FOR_CONFIRMATION"
                        self._updated_at = _now_text()
                    self._counters["protected"] += 1
                    if not is_known(event.event_type):
                        # 可观测性与 _apply 路径对齐：被吸收的未知词也要计数
                        self._counters["unknown"] += 1
                    self._remember(key)
                    return self.current()
                # 唯一等待任务权威离开 → 放行到正常映射（_apply 维护投影）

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

    # ── D5 粘性规则（RE0-CHARACTER-MIGRATION-001 M2）────────────────
    #: 处于 WAITING_CONFIRMATION 时允许离开状态的权威事件词。
    _WAITING_LEAVE_EVENTS = frozenset({
        "task_confirmed",      # 用户确认 → EXECUTING（SIMPLE_MAP）
        "task_rejected",       # 用户拒绝 → IDLE
        "task_failed",         # 失败 → ERROR
        "task_cancelled",      # 已取消（终态事件，非 cancel_requested 请求）→ WARNING
        "task_interrupted",    # 中断（重启恢复/人工处理）→ WARNING
    })
    #: task_finished 的 payload["status"] 中视为权威离开的终态集合。
    _WAITING_TERMINAL_STATUS = frozenset({
        "COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED", "REJECTED",
    })
    #: task_finished 的 payload["status"] 中表示"仍应等待"的非终态集合。
    _WAITING_KEEP_STATUS = frozenset({
        "WAITING_FOR_CONFIRMATION", "WAITING_FOR_INPUT",
    })

    def _waiting_leave(self, event: CharacterEvent) -> bool:
        """等待确认态下的离开判定（D5 粘性的唯一决策点）。

        返回 True 表示权威离开（放行到正常映射）；False 表示受保护。
        副作用仅限等待集合的登记维护（step_needs_confirmation /
        task_finished(仍等待) 重新登记该任务），不改 _state——状态变更
        统一由 _apply 在映射后落定，保证投影（_waiting）与展示态一致。
        """
        event_type = str(event.event_type or "")
        task_id = str(event.task_id or "")

        if event_type == "task_finished":
            status = str((event.payload or {}).get("status") or "").strip().upper()
            if status in self._WAITING_KEEP_STATUS:
                if task_id:
                    self._waiting.add(task_id)     # 重申仍在等待（多任务簿记）
                return False
            if status in self._WAITING_TERMINAL_STATUS:
                if task_id:
                    self._waiting.discard(task_id)
                else:
                    self._waiting.clear()          # 无 task_id 的全局终态：保守清空
                return True
            return False                           # RUNNING/READY/CREATED 等：不构成离开

        if event_type == "step_needs_confirmation":
            if task_id:
                self._waiting.add(task_id)         # 重申/新增等待登记
            return True                            # 放行：map_event 会再次落到等待态

        if event_type in self._WAITING_LEAVE_EVENTS:
            if task_id:
                self._waiting.discard(task_id)
            else:
                self._waiting.clear()
            return True

        return False                               # 其余一切事件：受保护

    def _apply(
        self,
        event: CharacterEvent,
        key: str,
        next_state: CharacterState,
    ) -> None:
        self._state = next_state
        if event.task_id:
            self._task_id = event.task_id
            # 等待集合投影维护：状态落定后，以最终事实修正登记
            if next_state is CharacterState.WAITING_CONFIRMATION:
                self._waiting.add(event.task_id)
            else:
                self._waiting.discard(event.task_id)
        status = str((event.payload or {}).get("status") or "")
        if status:
            self._task_status = status
        # tool 播报（CHAR-AUTO-002）：step_started 携带结构化工具名时登记；
        # 仅 EXECUTING 态保留（新任务 THINKING/终态/等待均清空，防旧工具名污染）。
        tool = str((event.payload or {}).get("tool") or "")
        if event_type := str(event.event_type or ""):
            if event_type == "step_started" and tool:
                self._tool = tool[:64]
            elif next_state is not CharacterState.EXECUTING:
                self._tool = ""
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
        self._waiting.clear()   # 降级后等待登记不可信，清空（与 offline 同口径，F2）
        self._tool = ""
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
            self._waiting.clear()   # 连接级失效：等待登记随之作废（重申事件会重新登记）
            self._tool = ""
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
            self._waiting.clear()
            self._tool = ""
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
            "tool": self._tool,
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
