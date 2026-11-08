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
    consumed: bool = False   # 客户端确认消费（单次；审查 P2：executed 死标志已删）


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
                plan_id: str = "", plan_version: int | None = None
                ) -> ConfirmationRecord | None:
        """校验并消费凭据。任何不匹配/过期/已用/未知 → None（拒绝放行）。

        绑定校验：conversation_id + plan_id（+ plan_version，调用方提供时）。
        消费即单次：同 token 第二次必 None；executor 的放行由调用方持有
        consume 返回的 record（含 step_id）构造 confirmed_steps 完成——
        账本不再提供第二步查询（审查 P2：authorize_step 死代码已删）。
        """
        token = str(token or "")
        with self._lock:
            self._sweep(self._clock())
            entry = self._entries.get(token)
            if entry is None or entry.consumed:
                return None
            rec = entry.record
            if rec.expires_at <= self._clock():
                self._entries.pop(token, None)
                return None
            if conversation_id and rec.conversation_id != str(conversation_id):
                return None    # 跨会话串用
            if plan_id and rec.plan_id != str(plan_id):
                return None    # 跨计划串用（含 replan 后旧 token）
            if (plan_version is not None
                    and rec.plan_version != int(plan_version)):
                return None    # 版本不匹配（纵深防御：防未来原地改版本路径）
            entry.consumed = True
            return rec

    # ── 失效 ───────────────────────────────────────────────────
    def invalidate_plan(self, plan_id: str) -> int:
        """作废某计划的全部待确认凭据（replan/拒绝/取消时调用）。"""
        plan_id = str(plan_id or "")
        removed = 0
        with self._lock:
            for token in [t for t, e in self._entries.items()
                          if e.record.plan_id == plan_id]:
                self._entries.pop(token, None)
                removed += 1
        return removed

    # ── 观测 ───────────────────────────────────────────────────
    def pending(self, conversation_id: str = "") -> list[dict]:
        """当前未消费凭据的**脱敏**快照（审查 P2：token 打码防泄漏）。"""
        with self._lock:
            self._sweep(self._clock())
            out = []
            for e in self._entries.values():
                if e.consumed:
                    continue
                if conversation_id and e.record.conversation_id != conversation_id:
                    continue
                rec = e.record
                out.append({
                    "token_masked": f"{rec.token[:6]}…",
                    "conversation_id": rec.conversation_id,
                    "plan_id": rec.plan_id,
                    "plan_version": rec.plan_version,
                    "step_id": rec.step_id,
                    "expires_in_s": max(0, int(rec.expires_at - self._clock())),
                })
            return out

    def _sweep(self, now: float) -> None:
        expired = [t for t, e in self._entries.items()
                   if e.record.expires_at <= now]
        for token in expired:
            self._entries.pop(token, None)
