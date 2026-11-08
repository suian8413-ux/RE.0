# -*- coding: utf-8 -*-
"""M3-A 服务端确认授权内核（Confirmation Grant Authority）。

修复 M0 登记的 8 项 P0 中「确认授权」相关缺陷的共同根因：
裸 `confirm=True` / 客户端提供的 `step_id` 曾被视为授权。

本模块确立唯一规则：
  **只有服务端签发的不可预测票据（grant）才能放行高风险工具调用。**
  客户端出示票据，服务端校验并一次性消费；`confirm` 布尔不再构成授权。

票据绑定：
  - principal        服务端派生的会话主体（不信任客户端 user_id）
  - conversation_id  会话
  - plan_id / plan_version / step_id / tool_id
  - arguments_digest 参数摘要（SHA-256，参数变化即失效）
  - TTL / 撤销 / 单次消费

身份边界声明（重要）：当前 V5 **没有真实用户身份认证**。
principal 由服务端从 session 派生，只是「会话级边界」，不是用户身份。
生产环境必须接入真实认证后再把 principal 换为可信用户标识；
本模块拒绝任何来自客户端的 user_id / principal 覆盖。

审计：每次签发、放行、拒绝、撤销都写入进程内审计账本（可导出）。
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

__all__ = [
    "GrantAuthority", "ConfirmationGrant", "GrantError",
    "get_authority", "reset_authority", "arguments_digest", "session_principal",
]

DEFAULT_TTL_S = 600.0
# 进程级密钥：服务重启后所有票据自然失效，且无法跨进程伪造。
_SERVER_SECRET = secrets.token_hex(32)


def session_principal(session_id: str) -> str:
    """从服务端 session 派生主体；不接受客户端传入的 user_id。"""
    return GrantAuthority.derive_principal(str(session_id or ""),
                                           server_secret=_SERVER_SECRET)


class GrantError(RuntimeError):
    """授权契约错误（签发参数不合法等）。"""


def arguments_digest(arguments: dict[str, Any] | None) -> str:
    """稳定参数摘要：排序键 + 规范化 JSON，避免字典顺序造成摘要漂移。"""
    try:
        payload = json.dumps(arguments or {}, sort_keys=True,
                             ensure_ascii=False, separators=(",", ":"),
                             default=str)
    except (TypeError, ValueError) as exc:
        raise GrantError(f"参数无法序列化：{exc}") from exc
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ConfirmationGrant:
    """一次待确认步骤的服务端授权记录（对外为不可变快照）。"""

    token: str
    principal: str
    conversation_id: str
    plan_id: str
    plan_version: int
    step_id: str
    tool_id: str
    arguments_digest: str
    task_id: str
    issued_at: float
    expires_at: float

    def public_view(self) -> dict[str, Any]:
        """可返回给客户端的字段：绝不包含内部 principal 或参数摘要。"""
        return {
            "confirmation_token": self.token,
            "plan_id": self.plan_id,
            "plan_version": self.plan_version,
            "step_id": self.step_id,
            "tool_id": self.tool_id,
            "task_id": self.task_id,
            "expires_at": self.expires_at,
        }


@dataclass
class _Entry:
    grant: ConfirmationGrant
    consumed: bool = False
    revoked: bool = False


@dataclass
class _AuditEvent:
    at: float
    action: str                 # issue / consume / reject / revoke
    token_prefix: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"at": self.at, "action": self.action,
                "token_prefix": self.token_prefix, "detail": self.detail}


class GrantAuthority:
    """进程内授权账本；所有公开方法线程安全，查询/校验永不抛异常。"""

    def __init__(self, ttl_s: float = DEFAULT_TTL_S,
                 clock: Callable[[], float] = time.time) -> None:
        self._ttl = float(ttl_s)
        self._clock = clock
        self._entries: dict[str, _Entry] = {}
        self._audit: list[_AuditEvent] = []
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    def _log(self, action: str, token: str, detail: str) -> None:
        # token 只记录前 6 位，绝不把完整票据写入审计日志
        self._audit.append(_AuditEvent(self._clock(), action,
                                       token[:6] if token else "", detail))

    def _sweep(self, now: float) -> None:
        for tok, e in list(self._entries.items()):
            if e.grant.expires_at <= now or (e.consumed and
                                             now - e.grant.issued_at > self._ttl * 2):
                del self._entries[tok]

    @staticmethod
    def derive_principal(session_id: str, *, server_secret: str) -> str:
        """服务端派生会话主体；不读取、不信任客户端传入的 user_id。"""
        raw = f"{server_secret}|{session_id}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()[:24]

    # ------------------------------------------------------------------
    def issue(self, *, principal: str, conversation_id: str,
              plan_id: str, plan_version: int, step_id: str,
              tool_id: str, arguments: dict[str, Any] | None = None,
              task_id: str = "", ttl_s: float | None = None) -> ConfirmationGrant:
        """服务端签发一次性票据。只能由服务端代码调用，不接受客户端字段覆盖。"""
        for key, val in (("principal", principal), ("conversation_id", conversation_id),
                         ("plan_id", plan_id), ("step_id", step_id), ("tool_id", tool_id)):
            if not val or not isinstance(val, str):
                raise GrantError(f"{key} 必须由服务端提供且非空")
        now = self._clock()
        token = secrets.token_urlsafe(32)          # 256 bit 熵，不可枚举
        grant = ConfirmationGrant(
            token=token, principal=principal,
            conversation_id=conversation_id, plan_id=plan_id,
            plan_version=int(plan_version or 0), step_id=step_id,
            tool_id=tool_id, arguments_digest=arguments_digest(arguments),
            task_id=str(task_id or ""), issued_at=now,
            expires_at=now + float(ttl_s if ttl_s is not None else self._ttl),
        )
        with self._lock:
            self._sweep(now)
            # M3-D（R-4）：同一确认点只允许一张有效票据。
            # 重新签发即让该确认点的旧票失效，否则用户误点两次确认
            # （或前端重发请求）拿到两张票，就能把同一个高风险动作
            # 执行两次——run_segmentation 会跑两遍 900s 分割，
            # export_artifacts 会落两个 zip。
            superseded = 0
            for old_token, old_entry in list(self._entries.items()):
                if (old_entry.consumed or old_entry.revoked
                        or old_entry.grant.plan_id != plan_id
                        or old_entry.grant.plan_version != grant.plan_version
                        or old_entry.grant.step_id != step_id):
                    continue
                old_entry.revoked = True
                superseded += 1
                self._log("revoke", old_token,
                          f"superseded_by_reissue step={step_id}")
            self._entries[token] = _Entry(grant=grant)
            self._log("issue", token,
                      f"plan={plan_id} v{grant.plan_version} step={step_id} "
                      f"tool={tool_id}"
                      + (f" superseded={superseded}" if superseded else ""))
        return grant

    def consume(self, token: str, *, principal: str, conversation_id: str,
                plan_id: str, plan_version: int, step_id: str,
                tool_id: str, arguments: dict[str, Any] | None = None,
                task_id: str | None = None) -> ConfirmationGrant | None:
        """校验并一次性消费票据。任何不匹配/过期/撤销/重放/参数变化 → None。"""
        if not token or not isinstance(token, str):
            return None
        now = self._clock()
        digest = arguments_digest(arguments)
        with self._lock:
            entry = self._entries.get(token)
            if entry is None:
                self._log("reject", token, "unknown_token")
                return None
            g = entry.grant
            checks = (
                ("expired", g.expires_at <= now),
                ("revoked", entry.revoked),
                ("consumed", entry.consumed),
                ("principal_mismatch", g.principal != principal),
                ("conversation_mismatch", g.conversation_id != conversation_id),
                ("plan_id_mismatch", g.plan_id != plan_id),
                ("plan_version_mismatch", g.plan_version != int(plan_version or 0)),
                ("step_id_mismatch", g.step_id != step_id),
                ("tool_id_mismatch", g.tool_id != tool_id),
                ("arguments_changed", g.arguments_digest != digest),
                ("task_id_mismatch", task_id is not None and g.task_id != task_id),
            )
            for reason, bad in checks:
                if bad:
                    self._log("reject", token, reason)
                    return None
            entry.consumed = True
            self._log("consume", token,
                      f"plan={plan_id} step={step_id} tool={tool_id}")
            return g

    def inspect(self, token: str) -> dict[str, Any] | None:
        """只读查询票据的绑定信息（不消费、不改状态、不写审计）。

        为什么需要：一个计划里可能有多个待确认步骤（分割链是
        segment → collect 两次确认）。Agent 层若假设「全局只有一个
        待确认步骤」，多确认计划就永远无法推进。改为以票据自身绑定的
        step_id 为准，只看它是否确实处于待确认状态。

        只返回 public_view：principal 与参数摘要不出本进程。
        """
        if not token or not isinstance(token, str):
            return None
        now = self._clock()
        with self._lock:
            entry = self._entries.get(token)
            if entry is None or entry.consumed or entry.revoked:
                return None
            if entry.grant.expires_at <= now:
                return None
            return entry.grant.public_view()

    def reject(self, token: str, reason: str) -> None:
        """记录一次被拒绝的授权尝试（不消费、不改状态）。

        为什么需要：Agent 层在票据**无法绑定到任何待确认步骤**时会提前
        返回空授权，此时不会走到 `consume()`，伪造/失效票据的尝试就不会
        进审计日志。安全审计必须能看见攻击尝试，因此在这里补一条记录。
        票据只记前 6 位，不落完整 token。
        """
        with self._lock:
            self._log("reject", token or "", f"unbindable:{reason}")

    def revoke_plan(self, plan_id: str) -> int:
        """重规划 / 拒绝 / 任务取消时，使该计划的所有票据立即失效。"""
        n = 0
        with self._lock:
            for e in self._entries.values():
                if e.grant.plan_id == plan_id and not e.revoked:
                    e.revoked = True
                    n += 1
            self._log("revoke", "", f"plan={plan_id} count={n}")
        return n

    def revoke_all(self) -> int:
        with self._lock:
            n = sum(1 for e in self._entries.values() if not e.revoked)
            for e in self._entries.values():
                e.revoked = True
            self._log("revoke", "", f"all count={n}")
        return n

    def audit_log(self) -> list[dict[str, Any]]:
        with self._lock:
            return [e.to_dict() for e in self._audit]

    def pending_count(self) -> int:
        with self._lock:
            self._sweep(self._clock())
            return sum(1 for e in self._entries.values()
                       if not e.consumed and not e.revoked)


# 进程内单例：Executor / API / TaskService 共享同一账本。
_instance: GrantAuthority | None = None
_instance_lock = threading.Lock()


def get_authority() -> GrantAuthority:
    global _instance
    with _instance_lock:
        if _instance is None:
            _instance = GrantAuthority()
        return _instance


def reset_authority(authority: GrantAuthority | None = None) -> GrantAuthority:
    """仅用于测试注入（可控时钟 / 隔离账本），生产不调用。"""
    global _instance
    with _instance_lock:
        _instance = authority or GrantAuthority()
        return _instance
