# -*- coding: utf-8 -*-
"""B005-R02：服务端确认授权账本（ConfirmationLedger）。

整改目标（RE0-CHARACTER-001 Phase 4 / B005-R02）：

  确认授权的**唯一权威来源是服务端账本**，不再是客户端自报的 step_id 字符串。
  修复的四个已证实缺陷：

  - D1 一次确认解锁全计划 → 账本按 (plan_id, step_id) 粒度授权，executor
    逐步骤查询，后续需确认步骤照常暂停；
  - D2 confirm_step 客户端可控 → 客户端只能出示账本签发的 token，step_id
    由账本记录反查，客户端声明无效；
  - D3 replan 重置 needs_confirmation 后绕过确认 → replan 对需确认步骤
    重新落 needs_confirmation（re-gate），旧计划 token 全部失效；
  - 伪造/重放/跨计划/过期 → token 单次消费 + 绑定 (conversation_id,
    plan_id, plan_version, step_id) + TTL 过期。

设计约束：
  - 账本是**进程内存态**（与 WorkspaceContext 同生命周期口径；服务重启后
    待确认计划本就不可恢复——V5 现状，登记为已知边界）；
  - token = secrets.token_urlsafe(16)（128 bit 熵，不可枚举）；
  - 线程安全（RLock + 过期惰性清扫）；
  - 不改变任务业务语义：账本只决定"executor 是否放行工具调用"，任务
    状态仍由 TaskService 管理。
"""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field

__all__ = ["ConfirmationLedger", "ConfirmationRecord"]

DEFAULT_TTL_S = 600.0  # 10 分钟：等待确认是人工节奏，过期即作废重新发起


@dataclass(frozen=True)
class ConfirmationRecord:
    """一次待确认步骤的服务端授权记录。"""

    token: str
    conversation_id: str
    plan_id: str
    plan_version: int
    step_id: str
    issued_at: float
    expires_at: float
    used: bool = False


@dataclass
class _Entry:
    record: ConfirmationRecord
    # 单次消费标记独立于 record（record 是 frozen 快照，供返回/日志）
    consumed: bool = False
    executed: bool = False


class ConfirmationLedger:
    """进程内确认授权账本。所有方法线程安全；查询类方法永不抛异常。"""

    def __init__(self, ttl_s: float = DEFAULT_TTL_S,
                 clock: "callable" = time.time) -> None:
        self._ttl = float(ttl_s)
        self._clock = clock
        self._entries: dict[str, _Entry] = {}   # token -> entry
        self._lock = threading.RLock()

    # ── 签发 ────────────────────────────────────────────────────
    def issue(self, conversation_id: str, plan_id: str, plan_version: int,
              step_id: str) -> ConfirmationRecord:
        """为 (会话, 计划, 步骤) 签发一次性确认凭据。"""
        now = self._clock()
        token = secrets.token_urlsafe(16)
        record = ConfirmationRecord(
            token=token, conversation_id=str(conversation_id or ""),
            plan_id=str(plan_id or ""), plan_version=int(plan_version or 0),
            step_id=str(step_id or ""), issued_at=now,
            expires_at=now + self._ttl)
        with self._lock:
            self._sweep(now)
            self._entries[token] = _Entry(record=record)
        return record

    # ── 消费（确认放行）─────────────────────────────────────────
    def consume(self, token: str, *, conversation_id: str = "",
                plan_id: str = "") -> ConfirmationRecord | None:
        """校验并消费凭据。任何不匹配/过期/已用/未知 → None（拒绝放行）。

        消费成功后凭据进入 confirmed 状态；executor 在该步骤实际调用工具时
        经 :meth:`authorize_step` 放行并立即清除——授权一次只对一个步骤的
        一次工具调用有效。
        """
        token = str(token or "")
        with self._lock:
            self._sweep(self._clock())
            entry = self._entries.get(token)
            if entry is None or entry.consumed or entry.executed:
                return None
            rec = entry.record
            if rec.expires_at <= self._clock():
                self._entries.pop(token, None)
                return None
            if conversation_id and rec.conversation_id != str(conversation_id):
                return None    # 跨会话串用
            if plan_id and rec.plan_id != str(plan_id):
                return None    # 跨计划串用（含 replan 后旧 token）
            entry.consumed = True
            return rec

    # ── executor 查询（逐步骤授权）─────────────────────────────
    def authorize_step(self, plan_id: str, step_id: str) -> bool:
        """executor 对需确认步骤调用工具前查询：放行并立即消费（单次）。"""
        with self._lock:
            for token, entry in self._entries.items():
                if (not entry.consumed and not entry.executed
                        and entry.record.plan_id == str(plan_id or "")
                        and entry.record.step_id == str(step_id or "")):
                    if entry.record.expires_at <= self._clock():
                        self._entries.pop(token, None)
                        return False
                    entry.executed = True    # 授权即消费：一次一步
                    return True
            return False

    # ── 失效 ───────────────────────────────────────────────────
    def invalidate_plan(self, plan_id: str) -> int:
        """作废某计划的全部待确认凭据（replan/拒绝/取消时调用）。"""
        plan_id = str(plan_id or "")
        removed = 0
        with self._lock:
            for token in [t for t, e in self._entries.items()
                          if e.record.plan_id == plan_id and not e.executed]:
                self._entries.pop(token, None)
                removed += 1
        return removed

    def invalidate_conversation(self, conversation_id: str) -> int:
        with self._lock:
            targets = [t for t, e in self._entries.items()
                       if e.record.conversation_id == str(conversation_id or "")]
            for token in targets:
                self._entries.pop(token, None)
        return len(targets)

    # ── 观测 ───────────────────────────────────────────────────
    def pending(self, conversation_id: str = "") -> list[ConfirmationRecord]:
        """当前未消费凭据快照（诊断用；永不抛异常）。"""
        with self._lock:
            self._sweep(self._clock())
            return [e.record for e in self._entries.values()
                    if not e.consumed and not e.executed
                    and (not conversation_id
                         or e.record.conversation_id == conversation_id)]

    def _sweep(self, now: float) -> None:
        expired = [t for t, e in self._entries.items()
                   if e.record.expires_at <= now]
        for token in expired:
            self._entries.pop(token, None)
