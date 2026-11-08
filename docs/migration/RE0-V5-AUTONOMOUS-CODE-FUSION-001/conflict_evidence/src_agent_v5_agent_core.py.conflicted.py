# -*- coding: utf-8 -*-
"""V5 Phase 2：Agent 门面（V5Agent）。

流程：意图理解 → 直答（身份/寒暄/能力/知识）或澄清，
或 动态规划 → 统一执行 → 评估 → 重规划（失败/目标变化）。
用户控制权：需确认步骤暂停等待 confirm；全程事件回调可观测。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from src.agent.config.assistant_identity import identity_text
from src.agent.tools.protocol import ToolCallRequest, ToolCallResult
from src.agent.tools.registry import ToolRegistry
from src.agent.tools.unified import UnifiedToolService
from src.agent.v5.capability_resolver import CapabilityResolver
from src.agent.v5.confirmation import ConfirmationLedger
from src.agent.v5.context import WorkspaceContext
from src.agent.v5.executor_v5 import V5Executor
from src.agent.v5.intent import (
    CAPABILITY,
    CHITCHAT,
    CLARIFICATION,
    IDENTITY,
    KNOWLEDGE,
    classify,
)
from src.agent.v5.planner_v5 import PlanningError, V5Planner
from src.agent.v5.authorization import GrantError, get_authority, session_principal


class V5Agent:
    def __init__(self, root_dir: str,
                 registry: ToolRegistry | None = None,
                 on_event: Callable[[dict[str, Any]], None] | None = None,
                 search_handler: Callable[[str], Any] | None = None,
                 task_service: Any | None = None) -> None:
        self.root_dir = root_dir
        self._registry = registry or self._default_registry(root_dir)
        self.unified = UnifiedToolService(self._registry)
        self.resolver = CapabilityResolver(self._registry)
        self.planner = V5Planner(self.resolver)
        self.executor = V5Executor(self.unified, on_event)
        self._search = search_handler
        self._on_event = on_event or (lambda event: None)
        # A1：统一任务落库入口（TaskService），None 时保持原内存行为（测试兼容）
        self._service = task_service
<<<<<<< HEAD
        # M3-A：统一服务端确认授权账本（票据签发/消费/撤销）
        self._authority = get_authority()
=======
        # B005-R02：服务端确认授权账本——确认授权的唯一权威来源
        self.confirmations = ConfirmationLedger()
>>>>>>> main

    @staticmethod
    def _default_registry(root_dir: str) -> ToolRegistry:
        from src.agent.tools.v5_registry import build_v5_registry
        return build_v5_registry(root_dir)

    # ------------------------------------------------------------------
    # 主入口：返回结构化响应（不直接面向 HTTP，供上层适配）
    # ------------------------------------------------------------------

    def _prepare_grants(self, context: WorkspaceContext,
                        token: str | None, session_id: str
                        ) -> tuple[dict[str, str], dict[str, Any] | None,
                                   dict[str, Any] | None]:
        """把服务端签发的票据绑定到「当前等待确认的步骤」。

        M3-C：不再假设「全局只有一个待确认步骤」。分割链要确认两次
        （segment → collect），若仍要求唯一，多确认计划将永远推进不下去。
        现在以**票据自身绑定的 step_id** 为准，只校验该步骤确实处于
        待确认状态；票据无效或绑定步骤不在等待列表时返回空授权，
        由统一 ToolExecutor 判定拒绝（不猜测、不放行）。

        M5：第三个返回值专门报告「票据属于别的实例」。这种票据在本账本里
        根本不存在，`inspect()` 只会说「查不到」，于是主链路给出的是含糊的
        「票据无效」，A4 在 Executor 侧加的 `ticket_from_other_instance`
        诊断永远走不到——多 worker 部署恰恰最需要说清这一种拒绝。
        """
        if not token:
            return {}, None, None
        # `accepts()` 只在**能解析出实例前缀且与本实例不同**时返回 False；
        # 无法解析的伪造字符串会被放行到后面的「票据不存在」路径，
        # 所以这里不会把伪造票据误报成跨实例。
        accepts = getattr(self._authority, "accepts", None)
        if callable(accepts) and not accepts(token):
            issuer = getattr(self._authority, "instance_of",
                             lambda t: None)(token) or "?"
            self._authority.reject(token, f"foreign_instance:{issuer}")
            return {}, None, {
                "error_code": "ticket_from_other_instance",
                "issuer": issuer,
                "instance": getattr(self._authority, "instance_id", "?"),
            }
        cur = context.current_plan or {}
        waiting = {str(s.get("step_id")) for s in (cur.get("steps") or [])
                   if s.get("status") == "needs_confirmation"}
        bound = self._authority.inspect(token) or {}
        step_id = str(bound.get("step_id") or "")
        if not step_id:
            # 票据无效/过期/已消费/已撤销：记审计后拒绝，不猜测绑定目标
            self._authority.reject(token, "unknown_expired_or_consumed")
            return {}, None, None
        if step_id not in waiting:
            self._authority.reject(token, f"step_not_waiting:{step_id}")
            return {}, None, None
        return ({step_id: token}, {
            "principal": session_principal(session_id),
            "conversation_id": session_id,
            "task_id": context.current_task_id or "",
        }, None)

    @staticmethod
    def _foreign_ticket_answer(err: dict[str, Any]) -> dict[str, Any]:
        """跨实例票据的拒绝答复：说清是谁签的，而不是「票据无效」。"""
        issuer = str(err.get("issuer") or "?")
        me = str(err.get("instance") or "?")
        return {
            "type": "authorization_denied",
            "text": (f"该确认票据由实例 {issuer} 签发，当前实例 {me} 无法校验；"
                     "本次没有执行任何操作。多实例部署需启用 sticky session，"
                     "或重新发起确认以取得本实例签发的票据。"),
            "data": {"error_code": "ticket_from_other_instance",
                     "issuer": issuer, "instance": me},
        }

    def handle(self, text: str, context: WorkspaceContext,
<<<<<<< HEAD
               confirm_step: str | None = None,
               should_cancel: Callable[[], bool] | None = None,
               confirmation_token: str | None = None,
               session_id: str = ""
               ) -> dict[str, Any]:
        # M3-C：会话标识只能来自服务端。调用方未显式传入时回落到上下文
        # 自带的 conversation_id（同样是服务端分配的），绝不使用客户端
        # 传入的 user_id 或空串——空会话无法签发可审计票据。
        session_id = session_id or context.conversation_id or ""
        # M3-A：票据只能由服务端签发；这里只把「已签发 token」交给 Executor，
        # 客户端提供的裸 confirm_step 不再是授权。
        grants, gctx, auth_error = self._prepare_grants(
            context, confirmation_token, session_id)
        if auth_error:
            # 跨实例票据：直接拒绝并说清原因。若照常往下走，Executor 只会
            # 报「需要确认」并再签一张票，用户会卡在确认↔票据不认的循环里。
            return self._foreign_ticket_answer(auth_error)
=======
               should_cancel: Callable[[], bool] | None = None
               ) -> dict[str, Any]:
        """对话主入口。

        B005-R02：移除 confirm_step 参数——确认授权一律经 ConfirmationLedger
        签发的一次性凭据（confirm_and_continue），首条消息携带的任何"确认"
        声明不再具有授权效力。
        """
>>>>>>> main
        context.last_instruction = text
        intent = classify(text, self.root_dir,
                          context_files=context.files)

        # ---- 直答类 ----
        if intent.kind == IDENTITY:
            return self._answer("identity", identity_text())
        if intent.kind == CHITCHAT:
            return self._answer("chitchat",
                                "你好！我是 RE.0 智能助手。可以直接提出"
                                "目标，例如“分割这个文件”或“检查病例质量”。")
        if intent.kind == CAPABILITY:
            return self._answer("capability", self.resolver.describe(),
                                data={"capabilities": self.resolver.report()})
        if intent.kind == KNOWLEDGE:
            return self._knowledge(intent, context)

        # ---- 任务类 ----
        if intent.is_task:
            # 用户在本次指令里明确点名的病例成为「当前工作样本」，
            # 后续「查看结果 / 再检查一次」不必重复报 sample_id。
            if intent.sample_id:
                context.sample_id = intent.sample_id
            if intent.missing:
                context.pending_question = "；".join(intent.missing)
                return self._clarify(context, intent)
            try:
                plan = self.planner.build_plan(intent, context)
            except PlanningError as exc:
                return self._answer("plan_rejected", str(exc),
                                    data={"kind": intent.kind})
            context.set_plan(plan.to_dict())
            task_id = self._ensure_task(plan, context,
                                        reason="plan_created")
            if plan.status == "pending" and all(
                    s.status != "needs_confirmation" for s in plan.steps):
                plan.status = "running"
            report = self.executor.execute(
                plan, context, confirmed_steps=None,   # B005-R02：首跑无预授权
                should_cancel=should_cancel,
                on_event=self._task_event_emitter(task_id),
                step_grants=grants, grant_context=gctx)
            self._sync_plan(plan, report)
            self._sync_context_sample(plan, context, task_id)
            context.current_plan = plan.to_dict()  # 执行后状态回写上下文
            self._persist_task_state(task_id, plan)
            if report.status == "waiting_confirmation":
<<<<<<< HEAD
                return self._await_confirmation(plan, report, task_id,
                                                session_id)
=======
                return self._answer(
                    "waiting_confirmation",
                    f"步骤 {report.needs_confirm_step} 需要您确认后执行："
                    f"{self._describe_step(plan, report.needs_confirm_step)}",
                    data={"plan": plan.to_dict(), "report": report.to_dict(),
                          **self._issue_confirmation(context, plan, report)})
>>>>>>> main
            return self._answer(
                "task_result",
                self._summarize(plan, report),
                data={"plan": plan.to_dict(), "report": report.to_dict()})

        # ---- 澄清 ----
        question = ("您想完成什么目标？可以要求：查看病例信息、判断上/下颌、"
                    "牙齿分割、质量检查、导出报告。")
        context.pending_question = question
        return self._clarify(context, intent, question)

    # ------------------------------------------------------------------
<<<<<<< HEAD
    # 等待确认的统一出口 / 重规划入口（2-F）
=======
    # B005-R02：服务端确认凭据签发
    # ------------------------------------------------------------------

    def _issue_confirmation(self, context: WorkspaceContext, plan,
                            report) -> dict[str, Any]:
        """待确认暂停时签发一次性服务端凭据（挂入响应 data.confirmation）。"""
        record = self.confirmations.issue(
            conversation_id=context.conversation_id,
            plan_id=str(plan.plan_id or ""),
            plan_version=int(plan.plan_version or 0),
            step_id=str(report.needs_confirm_step or ""))
        return {"confirmation": {
            "token": record.token,
            "plan_id": record.plan_id,
            "plan_version": record.plan_version,
            "step_id": record.step_id,
            "expires_in_s": int(record.expires_at - record.issued_at)}}

    # ------------------------------------------------------------------
    # 重规划入口（2-F）：用户改目标 / 失败后调整
>>>>>>> main
    # ------------------------------------------------------------------

    def _await_confirmation(self, plan, report, task_id: str,
                            session_id: str) -> dict[str, Any]:
        """等待确认时的统一出口：由服务端签发一次性票据。

        客户端只能原样出示票据，不能自行构造或猜测 step_id。
        handle / replan_and_execute 共用，保证两条路径票据语义一致。
        """
        step = next((s for s in plan.steps
                     if s.step_id == report.needs_confirm_step), None)
        try:
            grant = self._authority.issue(
                principal=session_principal(session_id),
                conversation_id=session_id,
                plan_id=plan.plan_id,
                plan_version=plan.plan_version,
                step_id=report.needs_confirm_step or "",
                tool_id=step.action if step else "",
                arguments=dict(step.args) if step else {},
                task_id=task_id)
        except GrantError as exc:
            # 没有服务端会话标识就签不出可审计票据：
            # 明确拒绝，而不是抛异常让上层拿到 500。
            return self._answer(
                "authorization_denied",
                f"当前会话缺少服务端授权的会话标识，无法签发"
                f"确认票据（{exc}）；该操作未执行。",
                data={"plan": plan.to_dict(),
                      "report": report.to_dict()})
        return self._answer(
            "waiting_confirmation",
            f"步骤 {report.needs_confirm_step} 需要您确认后执行："
            f"{self._describe_step(plan, report.needs_confirm_step)}",
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "confirmation": grant.public_view()})

    def replan_and_execute(self, context: WorkspaceContext,
                           new_goal: str | None = None,
<<<<<<< HEAD
                           drop_steps: list[str] | None = None,
                           confirm_step: str | None = None,
                           confirmation_token: str | None = None,
                           session_id: str = "") -> dict[str, Any]:
=======
                           drop_steps: list[str] | None = None) -> dict[str, Any]:
>>>>>>> main
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有可调整的计划")
        session_id = session_id or context.conversation_id or ""
        # M3-A：真正的重规划（改目标/删步骤）使旧计划票据全部失效，
        # 防止旧票据在新计划上重放。
        if new_goal or drop_steps:
            self._authority.revoke_plan(str(current.get("plan_id") or ""))
        grants, gctx, auth_error = self._prepare_grants(
            context, confirmation_token, session_id)
        if auth_error:
            return self._foreign_ticket_answer(auth_error)
        from src.agent.planner import TaskPlan
        prev = TaskPlan.from_dict(current)
        # B005-R02：旧计划的待确认凭据全部作废——replan 生成新 plan_id，
        # 旧 token 即便未过期也无法匹配新计划（双保险：显式失效）
        self.confirmations.invalidate_plan(str(prev.plan_id or ""))
        plan = self.planner.replan(prev, new_goal=new_goal,
                                   drop_steps=drop_steps, context=context)
        context.set_plan(plan.to_dict())
        task_id = self._ensure_task(plan, context, reason="plan_revised")
        report = self.executor.execute(
<<<<<<< HEAD
            plan, context, confirm_step=confirm_step,
            on_event=self._task_event_emitter(task_id),
            step_grants=grants, grant_context=gctx)
=======
            plan, context, confirmed_steps=None,   # 重规划后确认需重新授权
            on_event=self._task_event_emitter(task_id))
>>>>>>> main
        self._sync_plan(plan, report)
        self._sync_context_sample(plan, context, task_id)
        context.current_plan = plan.to_dict()  # 执行后状态回写上下文
        self._persist_task_state(task_id, plan)
        if report.status == "waiting_confirmation":
<<<<<<< HEAD
            # 重规划后旧票据已被 revoke，必须重新签发绑定新计划的票据，
            # 否则用户改完参数会卡在「需要确认但拿不到票」的死角。
            out = self._await_confirmation(plan, report, task_id, session_id)
            (out.get("data") or {})["replanned"] = True
            return out
=======
            # B005-R02：重规划后的暂停与首跑暂停同构——返回 waiting_confirmation
            # 类型并下发新凭据（否则前端拿不到 token，确认按钮无法授权）
            return self._answer(
                "waiting_confirmation",
                f"重规划完成。步骤 {report.needs_confirm_step} 需要您确认后执行："
                f"{self._describe_step(plan, report.needs_confirm_step)}",
                data={"plan": plan.to_dict(), "report": report.to_dict(),
                      "replanned": True,
                      **self._issue_confirmation(context, plan, report)})
>>>>>>> main
        return self._answer(
            "task_result",
            self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "replanned": True})

    def confirm_and_continue(self, context: WorkspaceContext,
<<<<<<< HEAD
                             step_id: str = "",
                             confirmation_token: str | None = None,
                             session_id: str = "") -> dict[str, Any]:
        """用户确认后继续执行等待中的计划。

        M3-A：必须出示服务端签发的票据；裸 step_id / 客户端布尔标记都不是授权。
        不经过 replan，保证票据绑定的 plan_id / plan_version 不被改变。
        """
        if not confirmation_token:
            return self._answer(
                "authorization_denied",
                "该操作需要服务端签发的确认票据；请重新发起确认流程")
        session_id = session_id or context.conversation_id or ""
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有等待确认的计划")
        grants, gctx, auth_error = self._prepare_grants(
            context, confirmation_token, session_id)
        if auth_error:
            return self._foreign_ticket_answer(auth_error)
        if not grants:
            return self._answer(
                "authorization_denied",
                "确认票据无效、已失效，或与当前待确认步骤不匹配，已拒绝执行")
        if step_id and step_id not in grants:
            return self._answer(
                "authorization_denied",
                "客户端声明的 step_id 与票据绑定不一致，已拒绝执行")
        from src.agent.planner import TaskPlan
        plan = TaskPlan.from_dict(current)
        task_id = context.current_task_id or ""
        report = self.executor.execute(
            plan, context, on_event=self._task_event_emitter(task_id),
            step_grants=grants, grant_context=gctx)
        self._sync_plan(plan, report)
        self._sync_context_sample(plan, context, task_id)
        context.current_plan = plan.to_dict()
        self._persist_task_state(task_id, plan)
        if report.status == "waiting_confirmation":
            denied = next((f for f in report.failures
                           if f.get("authorization")), {})
            if denied:
                # 票据未通过校验：工具没有执行，计划保持可确认状态。
                return self._answer(
                    "authorization_denied",
                    "确认票据未通过校验，操作未执行："
                    + str(denied.get("reason") or "票据无效或已失效")
                    + "。计划仍保持待确认状态，请重新发起确认。",
                    data={"plan": plan.to_dict(),
                          "report": report.to_dict()})
            # 票据本身有效，但前面还有未确认的步骤（多确认计划，
            # 如分割链 segment → collect）：按执行顺序推进到下一个确认点。
            return self._await_confirmation(plan, report, task_id,
                                            session_id)
        return self._answer(
            "task_result", self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "confirmed": True})
=======
                             token: str) -> dict[str, Any]:
        """用户确认后继续执行等待中的计划（B005-R02：凭据授权）。

        token 必须是本账本为当前计划的待确认步骤签发的未消费凭据；
        step_id 由账本记录反查——客户端自报的 step_id 不再是授权依据。
        """
        plan_dict = context.current_plan
        if not plan_dict:
            return self._answer("plan_rejected", "当前没有可确认的计划")
        # 审查 P2（取消传播）：任务已终态（取消/失败/中断等）时凭据不得放行
        task_id = str(context.current_task_id or "")
        if self._service is not None and task_id:
            try:
                task = self._service.tasks.get(task_id) or {}
                if str(task.get("status") or "") in getattr(
                        self._service.tasks, "TERMINAL", set()):
                    return self._answer(
                        "confirmation_invalid",
                        "任务已终止，确认凭据随之作废。",
                        data={"plan": plan_dict})
            except Exception:
                pass    # 状态查询失败不阻断正常确认流（fail open 于查询、fail closed 于授权）
        record = self.confirmations.consume(
            token, conversation_id=context.conversation_id,
            plan_id=str(plan_dict.get("plan_id") or ""),
            plan_version=int(plan_dict.get("plan_version") or 0))
        if record is None:
            # 伪造/重放/过期/跨计划/跨会话 → 拒绝放行，计划保持等待
            return self._answer(
                "confirmation_invalid",
                "确认凭据无效或已过期。请重新确认（页面将获取新的确认凭据）。",
                data={"plan": plan_dict})
        from src.agent.planner import TaskPlan
        plan = TaskPlan.from_dict(plan_dict)
        task_id = str(context.current_task_id or "")
        report = self.executor.execute(
            plan, context, confirmed_steps={record.step_id},
            on_event=self._task_event_emitter(task_id))
        self._sync_plan(plan, report)
        context.current_plan = plan.to_dict()
        self._persist_task_state(task_id, plan)
        extra = (self._issue_confirmation(context, plan, report)
                 if report.status == "waiting_confirmation" else {})
        if report.status == "waiting_confirmation":
            return self._answer(
                "waiting_confirmation",
                f"步骤 {report.needs_confirm_step} 需要您确认后执行："
                f"{self._describe_step(plan, report.needs_confirm_step)}",
                data={"plan": plan.to_dict(), "report": report.to_dict(),
                      **extra})
        return self._answer(
            "task_result",
            self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "confirmed": record.step_id, **extra})
>>>>>>> main

    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # A1：任务落库辅助（经 TaskService，不绕过统一入口）
    # ------------------------------------------------------------------

    _PLAN_STATUS_TO_TASK = {
        "pending": "CREATED",
        "running": "RUNNING",
        "needs_confirmation": "WAITING_FOR_CONFIRMATION",
        "completed": "COMPLETED",
        "failed": "FAILED",
        "cancelled": "CANCELLED",
        "interrupted": "INTERRUPTED",
    }

    def _ensure_task(self, plan, context, reason: str = "plan_created"
                     ) -> str:
        """确保计划关联任务记录；返回 task_id（无落库能力时返回空串）。"""
        if self._service is None:
            return ""
        task_id = context.current_task_id
        if task_id:
            self._service.record_event(
                task_id, reason,
                detail=f"{plan.plan_id} v{plan.plan_version}"
                       f"（kept={sum(1 for s in plan.steps if s.status == 'succeeded')}）")
            return task_id
        try:
            payload = self._service.create_task(
                plan, conversation_id=str(context.conversation_id or ""),
                sample_id=str(context.sample_id or ""))
        except Exception:  # noqa: BLE001 — 落库失败不阻断对话主链路
            return ""
        task_id = str(payload.get("task_id") or "")
        context.current_task_id = task_id
        return task_id

    def _task_event_emitter(self, task_id: str):
        """把执行器步骤事件按 task_id 转发落库（无落库时返回 None）。"""
        if self._service is None or not task_id:
            return None

        def _emit(event: dict[str, Any]) -> None:
            try:
                self._service.record_event(
                    task_id, str(event.get("type") or ""),
                    step_id=str(event.get("step") or ""),
                    detail=str(event.get("reason") or event.get("tool") or ""))
            except Exception:  # noqa: BLE001 — 事件缺失不回滚状态
                pass

        return _emit

    def _persist_task_state(self, task_id: str, plan) -> None:
        """执行后同步计划快照与状态（终态时写终态事件）。"""
        if self._service is None or not task_id:
            return
        try:
            status = self._PLAN_STATUS_TO_TASK.get(plan.status, "FAILED")
            error = next((s.error for s in plan.steps if s.status == "failed"),
                         "")
            self._service.update_task_plan(task_id, plan.to_dict(),
                                           status=status, error=error)
            if plan.status in ("completed", "failed", "cancelled",
                               "interrupted"):
                self._service.finish_task(task_id, status, error=error,
                                          plan_dict=plan.to_dict())
        except Exception:  # noqa: BLE001
            pass

    def _knowledge(self, intent, context) -> dict[str, Any]:
        if self._search is None:
            # 经统一工具系统调用 project.search（search_docs）
            result = self.unified.call(ToolCallRequest(
                tool_id="project.search",
                arguments={"query": intent.goal, "limit": 5}))
            if result.ok:
                return self._answer("knowledge",
                                    "以下是项目文档检索结果：",
                                    data={"hits": result.data})
            return self._answer("knowledge",
                                "知识检索当前不可用：" + (result.error_message
                                                        or "未知原因"))
        return self._answer("knowledge", self._search(intent.goal))

    def _clarify(self, context, intent, question: str | None = None) \
            -> dict[str, Any]:
        msg = question or ("信息不足：" + "；".join(intent.missing)
                           + "。请补充后重试。")
        return {"type": "clarification", "text": msg,
                "intent": intent.kind}

    @staticmethod
    def _answer(answer_type: str, text: str,
                data: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"type": answer_type, "text": text, "data": data or {}}

    @staticmethod
    def _sync_plan(plan, report) -> None:
        for step in plan.steps:
            for rec in report.steps:
                if rec["step_id"] == step.step_id:
                    step.status = rec["status"]
                    if rec["status"] == "failed":
                        step.error = rec.get("reason", "")
        if report.status == "completed":
            plan.status = "completed"
        elif report.status == "failed":
            plan.status = "failed"
        elif report.status == "waiting_confirmation":
            plan.status = "needs_confirmation"

    @staticmethod
    def _describe_step(plan, step_id: str) -> str:
        return next((s.description or s.action for s in plan.steps
                     if s.step_id == step_id), step_id)

    def _sync_context_sample(self, plan, context, task_id: str = "") -> None:
        """分割成功后把真实产物目录写成当前样本，供后续「查看结果/QC」使用。

        只认 `run_segmentation` 的 succeeded 结果里的 `output_dir`，
        不从用户文本或计划参数猜样本名。

        同时把 sample_id 回写到任务记录（M4-A4）：否则「分割前创建的任务」
        在库里永远没有样本线索，重启后无法判断它产出的东西该和谁对上。
        回写失败不影响主链路——样本索引本身可由 reconcile 从磁盘重建。
        """
        # M4-B：先把「任务↔产物」的边补上。它独立于 sample 回写，
        # 所以放在最前面，避免下面按 run_segmentation 命中后提前 return。
        self._sync_task_artifacts(plan, task_id)
        for step in reversed(plan.steps):
            if step.action == "run_segmentation" and step.status == "succeeded":
                result = step.result if isinstance(step.result, dict) else {}
                out_dir = result.get("output_dir")
                if out_dir:
                    sample = Path(str(out_dir)).name
                    context.sample_id = sample
                    context.note_artifact(sample)
                    if task_id and self._service is not None:
                        try:
                            self._service.set_task_sample(task_id, sample)
                        except Exception:  # noqa: BLE001
                            pass
                return

    def _sync_task_artifacts(self, plan, task_id: str) -> None:
        """把 collect 真实登记的产物关联到任务（M4-A2 的表终于有了写入路径）。

        M4-A2 建了 `task_artifacts` 与 `link_artifacts()`，但**全项目零调用**，
        于是「按 task_id 查产物」在真实链路上永远返回空——表是真的、边是假的。
        单测造边、所以测不出来；G3 真跑一次才暴露：collect 登记 29 件产物，
        任务侧 0 条边。

        artifact_id 从**产物库按 sample_id 查真实登记行**，不从步骤 summary 拼：
        summary 只是线索，登记表才是事实。
        """
        if not task_id or self._service is None:
            return
        collect = None
        for step in plan.steps:
            if (step.action == "collect_imaging_result"
                    and step.status == "succeeded"):
                collect = step
        if collect is None:
            return
        result = collect.result if isinstance(collect.result, dict) else {}
        sample_id = str(result.get("sample_id") or "")
        if not sample_id:
            return
        store = getattr(self._service, "tasks", None)
        if store is None:
            return
        try:
            from src.imaging.artifacts import ArtifactStore
            db = Path(self.root_dir) / "artifacts" / "artifact_registry.sqlite3"
            rows = ArtifactStore(db).records(sample_id)
            ids = [str(r.get("artifact_id")) for r in rows if r.get("artifact_id")]
            if ids:
                store.link_artifacts(task_id, sample_id, ids,
                                     step_id=collect.step_id)
        except Exception:  # noqa: BLE001
            # 关联失败不阻断主链路：产物本身已登记，边可由 reconcile 重建。
            # 这里刻意不重试——写库失败多半是锁竞争，重试只会拖长确认响应。
            pass

    @staticmethod
    def _summarize(plan, report) -> str:
        ok = [s for s in report.steps if s["status"] == "succeeded"]
        if report.status == "failed":
            reason = report.failures[0]["reason"] if report.failures else ""
            return (f"任务未完成：{reason}"
                    + ("（建议重规划）" if report.replan_hint else ""))
        if report.status != "completed":
            return f"任务状态：{report.status}"

        details: list[str] = []
        for step in report.steps:
            if step["status"] != "succeeded":
                continue
            summary = step.get("summary") or {}
            if summary.get("jaw"):
                conf = summary.get("confidence")
                details.append(
                    f"颌位判断：{'下颌' if summary['jaw'] == 'lower' else '上颌'}"
                    + (f"（置信度 {conf:.2f}）" if isinstance(conf, (int, float))
                       else ""))
            if summary.get("tooth_count") is not None:
                details.append(f"分割出 {summary['tooth_count']} 颗牙")
            elif summary.get("sample_teeth") is not None:
                details.append(f"病例含 {summary['sample_teeth']} 颗牙")
            elif summary.get("report_path"):
                details.append(f"报告已导出到 {summary['report_path']}")
            elif "artifact_count" in summary:
                details.append(
                    f"登记产物 {summary['artifact_count']} 个"
                    f"（三维对象 {summary.get('object_count', 0)} 个，"
                    f"QC {summary.get('qc')}）")
            elif "object_count" in summary:
                details.append(f"视口可加载对象 {summary['object_count']} 个")
            elif "zip_rel_path" in summary:
                details.append(
                    f"导出 {summary.get('count')} 个产物到 "
                    f"{summary.get('zip_rel_path')}")
            elif "total" in summary and "count" in summary:
                details.append(f"产物 {summary['count']}/{summary['total']} 条")
            elif summary.get("qc"):
                details.append(f"QC {summary['qc']}")
            elif "faces" in summary:
                details.append(
                    f"输入校验通过（{summary.get('format')}，"
                    f"{summary.get('vertices')} 顶点 / {summary.get('faces')} 面）")

        head = (f"任务完成（计划 {plan.plan_id} v{plan.plan_version}）："
                f"{len(ok)}/{len(plan.steps)} 步成功。")
        return head + ("　" + "；".join(details) + "。" if details else "")
