# -*- coding: utf-8 -*-
"""V5 Phase 2：Agent 门面（V5Agent）。

流程：意图理解 → 直答（身份/寒暄/能力/知识）或澄清，
或 动态规划 → 统一执行 → 评估 → 重规划（失败/目标变化）。
用户控制权：需确认步骤暂停等待 confirm；全程事件回调可观测。
"""
from __future__ import annotations

from typing import Any, Callable

from src.agent.config.assistant_identity import identity_text
from src.agent.state_vocab import PLAN_TO_TASK_V5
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
        # B005-R02：服务端确认授权账本——确认授权的唯一权威来源
        self.confirmations = ConfirmationLedger()

    @staticmethod
    def _default_registry(root_dir: str) -> ToolRegistry:
        from src.agent.tools.project_tools import ProjectToolbox
        return ProjectToolbox(root_dir=root_dir).registry

    # ------------------------------------------------------------------
    # 主入口：返回结构化响应（不直接面向 HTTP，供上层适配）
    # ------------------------------------------------------------------

    def handle(self, text: str, context: WorkspaceContext,
               should_cancel: Callable[[], bool] | None = None
               ) -> dict[str, Any]:
        """对话主入口。

        B005-R02：移除 confirm_step 参数——确认授权一律经 ConfirmationLedger
        签发的一次性凭据（confirm_and_continue），首条消息携带的任何"确认"
        声明不再具有授权效力。
        """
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
            # G2：规划期阶段提示（无 planning 事件词，见 state_mapper B006R2-R09）
            self._set_phase_hint(context, "planning")
            try:
                plan = self.planner.build_plan(intent, context)
            except PlanningError as exc:
                self._set_phase_hint(context, "")
                return self._answer("plan_rejected", str(exc),
                                    data={"kind": intent.kind})
            context.set_plan(plan.to_dict())
            task_id = self._ensure_task(plan, context,
                                        reason="plan_created")
            if plan.status == "pending" and all(
                    s.status != "needs_confirmation" for s in plan.steps):
                plan.status = "running"
            self._set_phase_hint(context, "")  # 此后事件流（EXECUTING 等）接管
            report = self.executor.execute(
                plan, context, confirmed_steps=None,   # B005-R02：首跑无预授权
                should_cancel=should_cancel,
                on_event=self._task_event_emitter(task_id))
            self._sync_plan(plan, report)
            context.current_plan = plan.to_dict()  # 执行后状态回写上下文
            self._persist_task_state(task_id, plan)
            if report.status == "waiting_confirmation":
                return self._answer(
                    "waiting_confirmation",
                    f"步骤 {report.needs_confirm_step} 需要您确认后执行："
                    f"{self._describe_step(plan, report.needs_confirm_step)}",
                    data={"plan": plan.to_dict(), "report": report.to_dict(),
                          **self._issue_confirmation(context, plan, report)})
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
    # ------------------------------------------------------------------

    def replan_and_execute(self, context: WorkspaceContext,
                           new_goal: str | None = None,
                           drop_steps: list[str] | None = None) -> dict[str, Any]:
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有可调整的计划")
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
            plan, context, confirmed_steps=None,   # 重规划后确认需重新授权
            on_event=self._task_event_emitter(task_id))
        self._sync_plan(plan, report)
        context.current_plan = plan.to_dict()  # 执行后状态回写上下文
        self._persist_task_state(task_id, plan)
        if report.status == "waiting_confirmation":
            # B005-R02：重规划后的暂停与首跑暂停同构——返回 waiting_confirmation
            # 类型并下发新凭据（否则前端拿不到 token，确认按钮无法授权）
            return self._answer(
                "waiting_confirmation",
                f"重规划完成。步骤 {report.needs_confirm_step} 需要您确认后执行："
                f"{self._describe_step(plan, report.needs_confirm_step)}",
                data={"plan": plan.to_dict(), "report": report.to_dict(),
                      "replanned": True,
                      **self._issue_confirmation(context, plan, report)})
        return self._answer(
            "task_result",
            self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "replanned": True})

    def confirm_and_continue(self, context: WorkspaceContext,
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
        base_emit = self._task_event_emitter(task_id)
        # 长任务可观测性：确认请求会同步等待分割结束。旧实现只在全部结束后
        # 回写计划，前端轮询期间只能看到 WAITING_FOR_CONFIRMATION。
        # 这里在确认时先推进 RUNNING，并在每个步骤事件后同步计划快照，
        # 让 /api/tasks/<id> 能实时反映 running / succeeded / failed。
        if self._service is not None and task_id:
            try:
                self._service.update_task_plan(
                    task_id, plan.to_dict(), status="RUNNING")
                self._service.record_event(
                    task_id, "task_confirmed",
                    detail=f"步骤 {record.step_id} 已授权执行")
            except Exception:  # noqa: BLE001 — 状态同步失败不阻断执行
                pass

        def _emit_with_progress(event: dict[str, Any]) -> None:
            if base_emit:
                base_emit(event)
            if self._service is not None and task_id:
                try:
                    self._service.update_task_plan(
                        task_id, plan.to_dict(), status="RUNNING")
                except Exception:  # noqa: BLE001 — 事件落库失败不中断执行
                    pass

        report = self.executor.execute(
            plan, context, confirmed_steps={record.step_id},
            on_event=_emit_with_progress)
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

    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # A1：任务落库辅助（经 TaskService，不绕过统一入口）
    # ------------------------------------------------------------------

    # 词表单源（RE0-FUSION-DESIGN-001 §2.1）：V5 语义映射见 src/agent/state_vocab.py
    _PLAN_STATUS_TO_TASK = PLAN_TO_TASK_V5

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

    def _set_phase_hint(self, context: WorkspaceContext, phase: str) -> None:
        """把规划等阶段提示写到共享 TaskService（G2，纯展示语义）。"""
        service = getattr(self, "_service", None)
        if service is not None and hasattr(service, "set_phase_hint"):
            try:
                service.set_phase_hint(phase)
            except Exception:  # noqa: BLE001 — 提示失败不影响任务
                pass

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
