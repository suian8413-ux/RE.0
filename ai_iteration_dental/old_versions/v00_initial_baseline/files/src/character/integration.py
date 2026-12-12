# -*- coding: utf-8 -*-
"""Character System 与 RE.0 Task Event 的受控接入层（RE0-CHARACTER-MIGRATION-001 M3）。

职责边界（character_adapter_contract.md / 任务书 §3.2）：
  - 把 TaskStore 的 task_events 行转成 CharacterEvent 喂给 CharacterManager；
  - **单向**：Task System 通知 Character System；Character 绝不写任务状态、
    不调用工具、不做确认、不反向修改任何业务对象；
  - **零业务侵入**：TaskStore 只提供通用监听器列表（不知道 Character 存在），
    本模块由组合根（src/server/app.py::_get_task_service，全服务唯一引用点）挂接；
  - **异常隔离**：本层任何异常都被吞掉并计数（runtime_counters），绝不外溢——
    Character 崩溃不影响 Agent / 任务执行；
  - **可选性**：character 包不可导入时，组合根静默降级，服务照常启动。

依赖：仅标准库 + 本包（character_adapter_contract 的零外部依赖契约延续）。
"""
from __future__ import annotations

import threading
from typing import Any

from .event_protocol import normalize
from .manager import CharacterManager
from .models import CharacterProfile, CharacterStatus

__all__ = ["CharacterRuntime", "attach_character_runtime"]


class CharacterRuntime:
    """进程内 Character 子系统运行时：监听器 → Manager → Adapter 广播。

    典型用法（组合根）::

        runtime = attach_character_runtime(task_service.tasks)
        ...
        runtime.shutdown()
    """

    def __init__(self, manager: CharacterManager | None = None,
                 adapters: list | tuple = ()) -> None:
        self._manager = manager or CharacterManager()
        self._adapters = list(adapters)
        self._store: Any = None
        self._attached = False
        self._lock = threading.Lock()
        self._counters = {"consumed": 0, "dropped": 0, "errors": 0}

    # ── 生命周期 ────────────────────────────────────────────────
    def attach(self, task_store: Any, *, resync: bool = True) -> None:
        """挂接到 TaskStore（幂等：重复 attach 同一 store 不重复注册）。

        换 store 重挂（审查修复 F7/F-N2/F-N8）：摘除旧监听器与注册新监听器
        在运行时锁内完成（防并发 attach 泄漏幽灵监听器）；跨 store 重挂先
        manager.reset()——旧事实源的等待登记对新事实源不可信，避免陈旧
        WAITING 永久锁死显示态。
        resync=True（默认）时按真实任务表重演活跃任务状态（重启恢复）。
        """
        if task_store is None:
            return
        with self._lock:
            if self._attached and self._store is task_store:
                return
            previous, self._store, self._attached = self._store, task_store, True
            if previous is not None and previous is not task_store:
                previous.remove_event_listener(self._on_event)
                self._manager.reset()   # F-N8：换事实源 → 旧状态/等待登记全部作废
            task_store.add_event_listener(self._on_event)
        if resync:
            self.resync(task_store)

    def resync(self, task_store: Any = None) -> int:
        """从任务事实源重演活跃任务状态（进程重启恢复）。

        只重演**活跃**状态（CREATED/PLANNED/RUNNING/WAITING_FOR_CONFIRMATION）；
        终态任务不产生角色事件（空闲基线由无事件自然达成）。合成事件使用稳定
        event_id（`resync_<task_id>_<状态序>`）——重复 resync 经 dedup 幂等。
        返回重演的事件条数。**永不抛异常**（失败静默降级，计数 errors）。
        """
        store = task_store if task_store is not None else self._store
        if store is None:
            return 0
        replayed = 0
        try:
            tasks = store.list(limit=501)
        except Exception:
            with self._lock:
                self._counters["errors"] += 1
            return 0
        if len(tasks) > 500:
            # 截断可观测（审查 F-N7）：>500 条时不与"0 活跃任务"混同
            with self._lock:
                self._counters["resync_truncated"] = \
                    self._counters.get("resync_truncated", 0) + 1
            tasks = tasks[:500]
        # 由轻到重排序重演顺序，保证等待态最后落定（聚合口径）。
        # 词表与 service._PLAN_TO_TASK 真实落库状态对齐（审查 F-N1：
        # WAITING_FOR_INPUT 是真实持久化状态，事件路径认它，resync 不容排除）。
        order = {"CREATED": 0, "PLANNED": 1, "READY": 1, "RUNNING": 2,
                 "WAITING_FOR_CONFIRMATION": 3, "WAITING_FOR_INPUT": 3}
        active = [t for t in tasks if str(t.get("status") or "") in order]
        active.sort(key=lambda t: (order.get(str(t.get("status")), 9),
                                   str(t.get("task_id") or "")))
        for task in active:
            task_id = str(task.get("task_id") or "")
            status = str(task.get("status") or "")
            if not task_id:
                continue
            for event_type, payload in self._resync_events(status):
                try:
                    event = normalize({
                        "event_id": f"resync_{task_id}_{event_type}_{payload.get('status', '')}",
                        "task_id": task_id,
                        "ts": str(task.get("updated_at") or ""),
                        "event_type": event_type,
                        "step_id": "",
                        "status": payload.get("status", ""),
                        "detail": "resync",
                    })
                    if event is None:
                        continue
                    before = self._manager.counters["consumed"]
                    self._manager.consume(event)
                    if self._manager.counters["consumed"] > before:
                        # 只把真实推进计入 replayed（审查 F-N3：dedup 命中不算重演）
                        replayed += 1
                except Exception:
                    with self._lock:
                        self._counters["errors"] += 1
        if replayed:
            self._broadcast(self._manager.current())
        return replayed

    @staticmethod
    def _resync_events(status: str) -> list[tuple[str, dict]]:
        """任务状态 → 合成事件序列（只造 15 词内的真实语义事件）。"""
        if status in ("CREATED", "PLANNED", "READY"):
            return [("task_created", {"status": status})]
        if status == "RUNNING":
            return [("task_created", {"status": "RUNNING"}),
                    ("task_started", {"status": "RUNNING"})]
        if status in ("WAITING_FOR_CONFIRMATION", "WAITING_FOR_INPUT"):
            # 末事件携带真实等待 status 词（审查 F-N11：task_status 显示与 DB 一致）
            return [("task_created", {"status": "RUNNING"}),
                    ("task_started", {"status": "RUNNING"}),
                    ("step_needs_confirmation",
                     {"status": "WAITING_FOR_CONFIRMATION"})]
        return []

    def detach(self) -> None:
        """解除挂接（幂等）。"""
        with self._lock:
            store = self._store
            self._store = None
            self._attached = False
        if store is not None:
            store.remove_event_listener(self._on_event)

    def shutdown(self) -> None:
        """停止监听并逐个关闭 Adapter（幂等；**永不抛异常**）。"""
        self.detach()
        for adapter in self._adapters:
            try:
                adapter.shutdown()
            except Exception:
                pass  # Adapter 关闭失败不影响运行时回收

    # ── 事件消费（TaskStore 监听器回调）──────────────────────────
    def _on_event(self, record: dict) -> None:
        """post-commit 事件回调。**永不抛异常**（TaskStore 监听器契约）。"""
        try:
            event = normalize(record)
            if event is None:
                with self._lock:
                    self._counters["dropped"] += 1
                return
            self._extract_tool(event, record)
            self._manager.consume(event)   # Manager 自身承诺永不抛异常
            with self._lock:
                self._counters["consumed"] += 1
            self._broadcast(self._manager.current())
        except Exception:
            with self._lock:
                self._counters["errors"] += 1

    # tool 播报（CHAR-AUTO-002）：V5 的 step_started 把工具名放在 detail
    # （agent_core._task_event_emitter：reason 为空时 detail=tool）。此处做
    # 受限启发式提取——仅 step_started 且 detail 形如工具标识（小写字母开头，
    # [a-z0-9_.] 组成，≤64 字符）才视为工具名；中文 reason 文本不会命中，
    # 不存在把错误消息误当工具名的路径（误匹配后果仅限展示词，非授权语义）。
    import re as _re
    _TOOL_LIKE = _re.compile(r"^[a-z][a-z0-9_.]{0,63}$")

    def _extract_tool(self, event, record: dict) -> None:
        try:
            if str(event.event_type or "") != "step_started":
                return
            if event.payload.get("tool"):
                return
            detail = str((event.payload or {}).get("detail") or "")
            if detail and self._TOOL_LIKE.match(detail):
                event.payload["tool"] = detail
        except Exception:
            pass

    def _broadcast(self, status: CharacterStatus) -> None:
        """向全部 Adapter 广播状态。单个 Adapter 异常只计错误，不外溢。"""
        for adapter in self._adapters:
            try:
                adapter.update_state(status)
            except Exception:
                with self._lock:
                    self._counters["errors"] += 1

    def adapter_reports(self) -> list[dict]:
        """各 Adapter 健康报告（供前端工作台/诊断；只读，永不抛异常）。"""
        out = []
        for adapter in self._adapters:
            entry = {"type": type(adapter).__name__}
            health = getattr(adapter, "health", None)
            try:
                detail = health() if callable(health) else {"available": True}
                entry.update(detail if isinstance(detail, dict) else {})
            except Exception as exc:
                entry["error"] = f"{type(exc).__name__}"
            out.append(entry)
        return out

    # ── 只读视图 ────────────────────────────────────────────────
    @property
    def manager(self) -> CharacterManager:
        return self._manager

    @property
    def attached(self) -> bool:
        return self._attached

    def snapshot(self) -> dict:
        """运行时快照 = Manager 快照 + 运行时计数（供日志/未来健康检查）。"""
        with self._lock:
            counters = dict(self._counters)
        snap = self._manager.snapshot()
        snap["runtime_counters"] = counters
        snap["attached"] = self._attached
        snap["adapters"] = len(self._adapters)
        return snap


def attach_character_runtime(task_store: Any, *,
                             manager: CharacterManager | None = None,
                             adapters: list | tuple = ()) -> CharacterRuntime:
    """组合根入口：创建运行时 → 初始化 Adapter（失败者跳过）→ 挂接事件源。

    Adapter 初始化异常不阻断挂接（该 Adapter 被跳过，其余照常）——
    角色表现层永远不能成为任务事件的门槛。
    """
    runtime = CharacterRuntime(manager=manager, adapters=adapters)
    healthy = []
    for adapter in runtime._adapters:
        try:
            adapter.initialize(CharacterProfile())
        except Exception:
            continue  # 跳过不可用 Adapter
        healthy.append(adapter)
    runtime._adapters = healthy
    runtime.attach(task_store)
    return runtime
