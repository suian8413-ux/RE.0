# -*- coding: utf-8 -*-
"""V5 Phase 2-D / 2-F：动态规划器与重规划。

- build_plan：按意图与能力状态组合步骤（含依赖与确认节点）；
- replan：目标变化或失败后生成新版本计划，保留已成功步骤
  （不无故重复已完成的动作），plan_version 递增并留历史。

计划结构复用 V4 的 TaskPlan/PlanStep（JSONL 兼容），不做推倒重建。
"""
from __future__ import annotations

import time
import uuid
from typing import Any

from src.agent.planner import PlanStep, TaskPlan
from src.agent.v5.capability_resolver import CapabilityResolver
from src.agent.v5.intent import (
    EXPORT,
    JAW_CLASSIFY,
    MODEL_INSPECT,
    QC,
    SEGMENTATION,
    WORKFLOW,
)


class PlanningError(Exception):
    pass


def _new_plan(goal: str, kind: str, steps: list[PlanStep],
              version: int = 1) -> TaskPlan:
    return TaskPlan(
        plan_id=f"plan_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
        goal=goal, kind=kind, steps=steps, plan_version=version,
        created_at=time.strftime("%Y-%m-%d %H:%M:%S"))


class V5Planner:
    def __init__(self, resolver: CapabilityResolver) -> None:
        self._resolver = resolver

    # ------------------------------------------------------------------
    # 2-D：动态生成计划
    # ------------------------------------------------------------------

    def build_plan(self, intent, context) -> TaskPlan:
        """按意图生成计划；步骤依赖与确认节点由真实工具能力决定。

        - 工具 requires_confirmation=True → 步骤标记 needs_confirmation
          （PlanStep 语义：执行前等待用户确认）；
        - 能力不可用（UNAVAILABLE/NOT_IMPLEMENTED）→ PlanningError，
          由上层转述限制（不编造能力）。
        """
        goal = intent.goal
        kind = intent.kind
        sample = intent.sample_id or context.sample_id
        input_path = intent.input_path or context.latest_file()

        if kind == SEGMENTATION and not input_path:
            raise PlanningError("缺少输入文件（.obj/.stl/.ply）")

        steps: list[PlanStep] = []
        if kind in (MODEL_INSPECT, WORKFLOW, QC, EXPORT) and sample:
            steps.append(self._step("inspect", "inspect",
                                    {"sample_id": sample},
                                    "读取病例信息与产物概况"))
        if kind in (JAW_CLASSIFY, WORKFLOW) and (input_path or sample):
            steps.append(self._step("jaw", "jaw",
                                    {"input_path": input_path or ""},
                                    "判断上/下颌"))
        if kind in (SEGMENTATION, WORKFLOW):
            if not self._resolver.is_usable("segment"):
                raise PlanningError("分割能力当前不可用："
                                    + (self._resolver.resolve_action("segment")
                                       .get("reason") or ""))
            out_dir = None
            if input_path:
                from src.agent.planner import unique_output_dir
                out_dir = unique_output_dir(input_path, context.root_dir)
            steps.append(self._step("segment", "segment",
                                    {"input_path": input_path or "",
                                     "jaw": "auto",
                                     "output_dir": out_dir},
                                    "执行牙齿分割（需确认）",
                                    needs_confirm=True))
            if sample or out_dir:
                steps.append(self._step("qc", "qc",
                                        {"sample_id": sample or ""},
                                        "分割结果质量检查",
                                        depends_on=["segment"]))
        if kind in (QC,) and sample:
            steps.append(self._step("qc", "qc", {"sample_id": sample},
                                    "质量检查"))
        if kind == QC and not sample:
            # 真实业务约束：QC 检查的是分割产物，不是原始输入文件
            raise PlanningError(
                "质量检查依赖分割产物。当前病例还没有分割结果，"
                "请先要求分割该病例（例如「分割这个病例的牙齿并检查质量」），"
                "分割完成后再执行质量检查。")
        if kind in (EXPORT, WORKFLOW) and (sample or steps):
            steps.append(self._step("export", "export",
                                    {"sample_id": sample or ""},
                                    "打包导出报告",
                                    depends_on=[s.step_id for s in steps[-1:]]))

        if not steps:
            if kind in (MODEL_INSPECT, QC) and input_path and not sample:
                raise PlanningError(
                    "病例检视和质量检查基于已导入系统的病例数据"
                    "（sample_id），暂不支持直接检视原始文件。"
                    "您可以先要求分割该病例（分割完成后会生成可检视的"
                    "病例数据），或使用「导入病例」将文件纳入系统。")
            raise PlanningError("无法为该目标生成可执行步骤")
        return _new_plan(goal, kind, steps)

    # ------------------------------------------------------------------
    # 2-F：重规划（失败 / 用户改目标）
    # ------------------------------------------------------------------

    def replan(self, previous: TaskPlan, new_goal: str | None = None,
               drop_steps: list[str] | None = None,
               context=None) -> TaskPlan:
        """生成下一版本计划：
        - plan_version + 1，plan_id 新分配（历史版本留存在 context）；
        - 已 succeeded 的步骤按 (action, args) 等价保留，不重复执行；
        - drop_steps 中的步骤（如不可用能力）被移除；
        - new_goal 变更目标文本但保留可复用步骤。
        """
        version = (previous.plan_version or 1) + 1
        goal = new_goal or previous.goal
        kept: list[PlanStep] = []
        for step in previous.steps:
            if step.step_id in (drop_steps or []):
                continue
            if step.status == "succeeded":
                retained = PlanStep(
                    step_id=step.step_id, action=step.action,
                    args=dict(step.args),
                    description=step.description,
                    depends_on=list(step.depends_on),
                    status="succeeded", result=step.result,
                    optional=step.optional)
                kept.append(retained)
            elif step.status in ("failed", "skipped"):
                retained = PlanStep(
                    step_id=step.step_id, action=step.action,
                    args=dict(step.args), description=step.description,
                    depends_on=list(step.depends_on), status="pending",
                    optional=step.optional)
                kept.append(retained)
            elif step.status in ("needs_confirmation", "pending", "running"):
                # B005-R02（D3）：重规划不得把需确认步骤降级为 pending 绕过确认——
                # 原需确认步骤（或其工具仍要求确认）在新版本计划中必须重新落
                # needs_confirmation，等待新一轮服务端凭据授权。
                still_needs_confirm = (
                    step.status == "needs_confirmation"
                    or bool(self._resolver.resolve_action(
                        step.action).get("requires_confirmation")))
                retained = PlanStep(
                    step_id=step.step_id, action=step.action,
                    args=dict(step.args), description=step.description,
                    depends_on=list(step.depends_on),
                    status="needs_confirmation" if still_needs_confirm
                    else "pending",
                    optional=step.optional)
                kept.append(retained)
            else:  # 未知状态：保守保留原样
                kept.append(PlanStep.from_dict(step.to_dict()))
        plan = _new_plan(goal, previous.kind, kept, version=version)
        return plan

    # ------------------------------------------------------------------

    def _step(self, step_id: str, action_alias: str, args: dict[str, Any],
              description: str, needs_confirm: bool = False,
              depends_on: list[str] | None = None) -> PlanStep:
        state = self._resolver.resolve_action(action_alias)
        tool_id = state.get("tool_id")
        confirm = needs_confirm or bool(state.get("requires_confirmation"))
        return PlanStep(
            step_id=step_id, action=tool_id or action_alias,
            args=args, description=description,
            depends_on=depends_on or [],
            status="needs_confirmation" if confirm else "pending")
