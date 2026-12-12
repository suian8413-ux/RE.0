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
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

__all__ = [
    "GrantAuthority", "ConfirmationGrant", "GrantError", "INSTANCE_ID",
    "get_authority", "reset_authority", "arguments_digest", "session_principal",
    "current_instance_id",
]

DEFAULT_TTL_S = 600.0
# P2-A（一次授权执行到底）：用户对某个计划版本的**整体授权**有效期。
# 独立于单步票据 TTL：真实分割链（segment ≤900s + collect ≤300s）从
# 确认到后续需确认步骤到达可能超过 600s，工作流授权必须覆盖全链。
# 版本绑定 + 撤销联动（revoke_plan）保证范围不会外溢。
WORKFLOW_TTL_S = 1800.0
# 进程级密钥：服务重启后所有票据自然失效，且无法跨进程伪造。
_SERVER_SECRET = secrets.token_hex(32)


def _make_instance_id() -> str:
    """本进程的实例标识（M4-A4）。

    票据格式为 `<instance_id>.<secret>`，收到别家实例的票时能给出
    「票据来自其他实例」而不是含糊的「无效」，让多 worker 部署的故障可诊断。
    多 worker 场景应显式设置 RE0_INSTANCE_ID，否则每个进程各拿一个随机 ID。
    """
    override = os.environ.get("RE0_INSTANCE_ID", "").strip()
    if override:
        safe = re.sub(r"[^A-Za-z0-9_-]", "", override)[:16]
        if safe:
            return safe
    return "i" + secrets.token_hex(4)


INSTANCE_ID = _make_instance_id()


def current_instance_id() -> str:
    return INSTANCE_ID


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
class _WorkflowAuth:
    """P2-A：用户对某个计划版本的整体授权记录（内部，不外发）。

    语义：用户出示有效票据确认了该计划的任一需确认步骤，即视为对
    **该计划版本全部需确认步骤**的一次授权（用户在计划卡上看到的
    就是完整步骤列表）。后续步骤由服务端自动派生内部票据执行，
    不再重复打扰用户。绑定 principal/conversation，跨会话/换病例
    不继承；重规划换版本、撤销计划即刻失效。
    """

    principal: str
    conversation_id: str
    plan_id: str
    plan_version: int
    task_id: str
    authorized_at: float
    expires_at: float
    derived_issues: int = 0


@dataclass
class _AuditEvent:
    at: float
    action: str                 # issue / consume / reject / revoke
    token_prefix: str           # 最多 6 位，不足以重建票据
    detail: str
    # 签发/校验该票的实例（M4-A4）。实例标识不是秘密——它同时写在
    # tasks.issuer_instance_id 里——所以单独成列，而不是靠加长
    # token_prefix 去「看见」它（那会让短伪造票据被整条记进审计）。
    instance: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"at": self.at, "action": self.action,
                "token_prefix": self.token_prefix, "detail": self.detail,
                "instance": self.instance}


class GrantAuthority:
    """进程内授权账本；所有公开方法线程安全，查询/校验永不抛异常。"""

    def __init__(self, ttl_s: float = DEFAULT_TTL_S,
                 clock: Callable[[], float] = time.time,
                 instance_id: str | None = None) -> None:
        self._ttl = float(ttl_s)
        self._clock = clock
        self.instance_id = instance_id or INSTANCE_ID
        self._entries: dict[str, _Entry] = {}
        self._wf_auths: dict[tuple[str, int], _WorkflowAuth] = {}
        self._audit: list[_AuditEvent] = []
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    def _log(self, action: str, token: str, detail: str) -> None:
        # token 只记录前 6 位，绝不把完整票据写入审计日志。
        # 不要把这里改长：reject() 会把客户端任意字符串当 token 传进来，
        # 前缀越长，越可能把一条短伪造票据原样记进日志（M3-C S7-4c、
        # M3-D R3-10 就是盯这个）。实例标识走 instance 列，不靠这里。
        self._audit.append(_AuditEvent(self._clock(), action,
                                       token[:6] if token else "", detail,
                                       self.instance_id))

    @staticmethod
    def instance_of(token: str) -> str | None:
        """从票据解析签发实例。非 `<instance>.<secret>` 格式返回 None。"""
        prefix, sep, rest = str(token or "").partition(".")
        if sep and rest and prefix:
            return prefix
        return None

    def accepts(self, token: str) -> bool:
        """这张票是否可能属于本实例。

        无法解析实例的票据（例如伪造的任意字符串）返回 True，交给后续
        「票据不存在」校验报 invalid，而不是误报成跨实例。
        """
        other = self.instance_of(token)
        return other is None or other == self.instance_id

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
        # M4-A4：票据携带签发实例，跨实例出示时能给出可诊断的错误。
        # 256 bit 熵不变（前缀只是标识，不降低不可枚举性）。
        token = f"{self.instance_id}.{secrets.token_urlsafe(32)}"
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
        if not self.accepts(token):
            # 别家实例的票：本账本里根本不会有，直接给出可诊断的原因
            self._log("reject", token,
                      f"instance_mismatch issuer={self.instance_of(token)}"
                      f" self={self.instance_id}")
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
            # P2-A（一次授权执行到底）：票据消费成功 = 用户对该计划版本的
            # 整体授权生效。后续同一 (plan_id, plan_version) 的需确认步骤
            # 由 executor 经 workflow_authorized() 自动派生内部票据，
            # 不再要求用户重复确认。绑定随票据校验一并带入，不得伪造。
            self._wf_auths[(g.plan_id, g.plan_version)] = _WorkflowAuth(
                principal=g.principal, conversation_id=g.conversation_id,
                plan_id=g.plan_id, plan_version=g.plan_version,
                task_id=g.task_id, authorized_at=now,
                expires_at=now + WORKFLOW_TTL_S)
            self._log("authorize", token,
                      f"workflow plan={g.plan_id} v{g.plan_version} "
                      f"scope=all_confirm_steps")
            self._log("consume", token,
                      f"plan={plan_id} step={step_id} tool={tool_id}")
            return g

    def find_live(self, *, principal: str, conversation_id: str,
                  plan_id: str, plan_version: int, step_id: str,
                  tool_id: str, task_id: str = "") -> "ConfirmationGrant | None":
        """按完整绑定查找未消费的存活票据（幂等签发用，服务端专用）。

        轮询场景（G-P8-02）：任务详情端点每 2s 被拉一次，若每次都
        issue，重签压制会撤销上一张票——用户手里的恢复票据永远活不过
        一个轮询周期，点击确认必然 403。按完整绑定幂等返回同一张
        存活票；找不到才由调用方重新签发。不改变单次消费语义。
        """
        now = self._clock()
        with self._lock:
            self._sweep(now)
            for entry in self._entries.values():
                g = entry.grant
                if (not entry.consumed and not entry.revoked
                        and g.expires_at > now
                        and g.principal == principal
                        and g.conversation_id == conversation_id
                        and g.plan_id == plan_id
                        and g.plan_version == int(plan_version or 0)
                        and g.step_id == step_id
                        and g.tool_id == tool_id
                        and g.task_id == str(task_id or "")):
                    return g
        return None

    def workflow_authorized(self, *, principal: str, conversation_id: str,
                            plan_id: str, plan_version: int) -> bool:
        """P2-A：该计划版本是否已被本会话用户整体授权。

        严格绑定 principal + conversation + plan_id + plan_version：
        换会话 / 换病例 / 重规划换版本都不继承。过期即失效（重新确认）。
        查询永不抛异常；executor 侧任何异常按未授权处理（fail-closed）。
        """
        now = self._clock()
        with self._lock:
            for key, wf in list(self._wf_auths.items()):
                if wf.expires_at <= now:
                    del self._wf_auths[key]
            wf = self._wf_auths.get((str(plan_id), int(plan_version or 0)))
            if wf is None:
                return False
            return (wf.principal == principal
                    and wf.conversation_id == conversation_id)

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
        """重规划 / 拒绝 / 任务取消时，使该计划的所有票据立即失效。

        P2-A：同时撤销该计划的工作流整体授权——授权范围随计划终止。
        """
        n = 0
        with self._lock:
            for e in self._entries.values():
                if e.grant.plan_id == plan_id and not e.revoked:
                    e.revoked = True
                    n += 1
            wf_n = sum(1 for (pid, _v) in list(self._wf_auths)
                       if pid == plan_id)
            for key in [k for k in self._wf_auths if k[0] == plan_id]:
                del self._wf_auths[key]
            self._log("revoke", "", f"plan={plan_id} count={n}"
                      + (f" wf={wf_n}" if wf_n else ""))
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
