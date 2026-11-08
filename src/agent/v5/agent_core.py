# -*- coding: utf-8 -*-
"""V5 Phase 2：Agent 门面（V5Agent）。

流程：意图理解 → 直答（身份/寒暄/能力/知识）或澄清，
或 动态规划 → 统一执行 → 评估 → 重规划（失败/目标变化）。
用户控制权：需确认步骤暂停等待 confirm；全程事件回调可观测。
"""
from __future__ import annotations

from typing import Any, Callable

from src.agent.config.assistant_identity import identity_text
from src.agent.tools.protocol import ToolCallRequest, ToolCallResult
from src.agent.tools.registry import ToolRegistry
from src.agent.tools.unified import UnifiedToolService
from src.agent.v5.capability_resolver import CapabilityResolver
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
from src.agent.v5.authorization import get_authority, session_principal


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
        # M3-A：统一服务端确认授权账本（票据签发/消费/撤销）
        self._authority = get_authority()

    @staticmethod
    def _default_registry(root_dir: str) -> ToolRegistry:
        from src.agent.tools.project_tools import ProjectToolbox
        return ProjectToolbox(root_dir=root_dir).registry

    # ------------------------------------------------------------------
    # 主入口：返回结构化响应（不直接面向 HTTP，供上层适配）
    # ------------------------------------------------------------------

    def _prepare_grants(self, context: WorkspaceContext,
                        token: str | None, session_id: str
                        ) -> tuple[dict[str, str], dict[str, Any] | None]:
        """把服务端签发的票据绑定到「当前等待确认的唯一步骤」。

        无法确定唯一步骤时返回空授权，工具层将拒绝执行（不猜测、不放行）。
        """
        if not token:
            return {}, None
        cur = context.current_plan or {}
        waiting = [s for s in (cur.get("steps") or [])
                   if s.get("status") == "needs_confirmation"]
        if len(waiting) != 1:
            return {}, None
        step = waiting[0]
        return ({str(step["step_id"]): token}, {
            "principal": session_principal(session_id),
            "conversation_id": session_id,
            "task_id": context.current_task_id or "",
        })

    def handle(self, text: str, context: WorkspaceContext,
               confirm_step: str | None = None,
               should_cancel: Callable[[], bool] | None = None,
               confirmation_token: str | None = None,
               session_id: str = ""
               ) -> dict[str, Any]:
        # M3-A：票据只能由服务端签发；这里只把「已签发 token」交给 Executor，
        # 客户端提供的裸 confirm_step 不再是授权。
        grants, gctx = self._prepare_grants(context, confirmation_token,
                                            session_id)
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
                plan, context, confirm_step=confirm_step,
                should_cancel=should_cancel,
                on_event=self._task_event_emitter(task_id),
                step_grants=grants, grant_context=gctx)
            self._sync_plan(plan, report)
            context.current_plan = plan.to_dict()  # 执行后状态回写上下文
            self._persist_task_state(task_id, plan)
            if report.status == "waiting_confirmation":
                # M3-A：等待确认时由**服务端**签发一次性票据；
                # 客户端只能原样出示，不能自行构造或猜测 step_id。
                step = next((s for s in plan.steps
                             if s.step_id == report.needs_confirm_step), None)
                grant = self._authority.issue(
                    principal=session_principal(session_id),
                    conversation_id=session_id,
                    plan_id=plan.plan_id,
                    plan_version=plan.plan_version,
                    step_id=report.needs_confirm_step or "",
                    tool_id=step.action if step else "",
                    arguments=dict(step.args) if step else {},
                    task_id=task_id)
                return self._answer(
                    "waiting_confirmation",
                    f"步骤 {report.needs_confirm_step} 需要您确认后执行："
                    f"{self._describe_step(plan, report.needs_confirm_step)}",
                    data={"plan": plan.to_dict(), "report": report.to_dict(),
                          "confirmation": grant.public_view()})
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
    # 重规划入口（2-F）：用户改目标 / 失败后调整
    # ------------------------------------------------------------------

    def replan_and_execute(self, context: WorkspaceContext,
                           new_goal: str | None = None,
                           drop_steps: list[str] | None = None,
                           confirm_step: str | None = None,
                           confirmation_token: str | None = None,
                           session_id: str = "") -> dict[str, Any]:
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有可调整的计划")
        # M3-A：真正的重规划（改目标/删步骤）使旧计划票据全部失效，
        # 防止旧票据在新计划上重放。
        if new_goal or drop_steps:
            self._authority.revoke_plan(str(current.get("plan_id") or ""))
        grants, gctx = self._prepare_grants(context, confirmation_token,
                                            session_id)
        from src.agent.planner import TaskPlan
        prev = TaskPlan.from_dict(current)
        plan = self.planner.replan(prev, new_goal=new_goal,
                                   drop_steps=drop_steps, context=context)
        context.set_plan(plan.to_dict())
        task_id = self._ensure_task(plan, context, reason="plan_revised")
        report = self.executor.execute(
            plan, context, confirm_step=confirm_step,
            on_event=self._task_event_emitter(task_id),
            step_grants=grants, grant_context=gctx)
        self._sync_plan(plan, report)
        context.current_plan = plan.to_dict()  # 执行后状态回写上下文
        self._persist_task_state(task_id, plan)
        return self._answer(
            "task_result",
            self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "replanned": True})

    def confirm_and_continue(self, context: WorkspaceContext,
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
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有等待确认的计划")
        grants, gctx = self._prepare_grants(context, confirmation_token,
                                            session_id)
        if not grants:
            return self._answer(
                "authorization_denied",
                "未找到唯一的等待确认步骤，票据绑定不明确，已拒绝执行")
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
        context.current_plan = plan.to_dict()
        self._persist_task_state(task_id, plan)
        return self._answer(
            "task_result", self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "confirmed": True})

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
                plan, conversation_id=str(context.conversation_id or ""))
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

    @staticmethod
    def _summarize(plan, report) -> str:
        ok = [s for s in report.steps if s["status"] == "succeeded"]
        if report.status == "completed":
            return (f"任务完成（计划 {plan.plan_id} v{plan.plan_version}）："
                    f"{len(ok)}/{len(plan.steps)} 步成功。")
        if report.status == "failed":
            reason = report.failures[0]["reason"] if report.failures else ""
            return (f"任务未完成：{reason}"
                    + ("（建议重规划）" if report.replan_hint else ""))
        return f"任务状态：{report.status}"
