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


class V5Agent:
    def __init__(self, root_dir: str,
                 registry: ToolRegistry | None = None,
                 on_event: Callable[[dict[str, Any]], None] | None = None,
                 search_handler: Callable[[str], Any] | None = None) -> None:
        self.root_dir = root_dir
        self._registry = registry or self._default_registry(root_dir)
        self.unified = UnifiedToolService(self._registry)
        self.resolver = CapabilityResolver(self._registry)
        self.planner = V5Planner(self.resolver)
        self.executor = V5Executor(self.unified, on_event)
        self._search = search_handler
        self._on_event = on_event or (lambda event: None)

    @staticmethod
    def _default_registry(root_dir: str) -> ToolRegistry:
        from src.agent.tools.project_tools import ProjectToolbox
        return ProjectToolbox(root_dir=root_dir).registry

    # ------------------------------------------------------------------
    # 主入口：返回结构化响应（不直接面向 HTTP，供上层适配）
    # ------------------------------------------------------------------

    def handle(self, text: str, context: WorkspaceContext,
               confirm_step: str | None = None,
               should_cancel: Callable[[], bool] | None = None
               ) -> dict[str, Any]:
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
            if plan.status == "pending" and all(
                    s.status != "needs_confirmation" for s in plan.steps):
                plan.status = "running"
            report = self.executor.execute(plan, context,
                                           confirm_step=confirm_step,
                                           should_cancel=should_cancel)
            self._sync_plan(plan, report)
            context.current_plan = plan.to_dict()  # 执行后状态回写上下文
            if report.status == "waiting_confirmation":
                return self._answer(
                    "waiting_confirmation",
                    f"步骤 {report.needs_confirm_step} 需要您确认后执行："
                    f"{self._describe_step(plan, report.needs_confirm_step)}",
                    data={"plan": plan.to_dict(), "report": report.to_dict()})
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
                           confirm_step: str | None = None) -> dict[str, Any]:
        current = context.current_plan
        if not current:
            return self._answer("plan_rejected", "当前没有可调整的计划")
        from src.agent.planner import TaskPlan
        prev = TaskPlan.from_dict(current)
        plan = self.planner.replan(prev, new_goal=new_goal,
                                   drop_steps=drop_steps, context=context)
        context.set_plan(plan.to_dict())
        report = self.executor.execute(plan, context,
                                       confirm_step=confirm_step)
        self._sync_plan(plan, report)
        context.current_plan = plan.to_dict()  # 执行后状态回写上下文
        return self._answer(
            "task_result",
            self._summarize(plan, report),
            data={"plan": plan.to_dict(), "report": report.to_dict(),
                  "replanned": True})

    def confirm_and_continue(self, context: WorkspaceContext,
                             step_id: str) -> dict[str, Any]:
        """用户确认后继续执行等待中的计划。"""
        return self.replan_and_execute(context, new_goal=None,
                                       drop_steps=None,
                                       confirm_step=step_id)

    # ------------------------------------------------------------------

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
