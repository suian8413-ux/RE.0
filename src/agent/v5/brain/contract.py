# -*- coding: utf-8 -*-
"""V5Brain 决策契约 v1（RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001）。

这是「中央智能决策」的**唯一契约**：Phase 1 的能力评估与 Phase 3 的
生产引擎使用同一份定义——评估测的就是生产用的东西。

职责边界（任务书 §7.2/§7.5）：

  - 4B 只产出**决策**（下一步做什么），绝不声称任何工具已执行、
    任何任务已成功、任何用户已授权——这些事实只能来自 Runtime；
  - Runtime 校验决策：工具必须存在且 AVAILABLE、参数必须过 pydantic、
    权限/确认由 Runtime 决定（模型的 needs_human_review 只是建议）；
  - 模型输出解析失败/校验失败 → 调用方回退规则规划器（fail-closed）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

DECISION_VERSION = 1

DECISION_ACTIONS = ("plan", "call_tool", "ask_user", "deliver", "stop")

_TOOL_ID_RE = re.compile(r"^[a-z][a-z0-9_.]{1,63}$")

# 决策循环护栏（任务书 §7.3：限制循环、识别重复、防失控）
MAX_PLAN_STEPS = 8
MAX_CONSECUTIVE_DECISIONS = 6
MAX_SAME_TOOL_REPEATS = 3


@dataclass(frozen=True)
class PlanStepProposal:
    """模型提出的一个计划步骤（未经 Runtime 校验）。"""

    tool_id: str
    args: dict[str, Any]
    why: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"tool_id": self.tool_id, "args": self.args, "why": self.why}


@dataclass(frozen=True)
class Decision:
    """一次模型决策（已通过结构校验；语义校验由调用方结合目录做）。"""

    action: str
    goal_understanding: str = ""
    reasoning: str = ""
    plan_steps: tuple[PlanStepProposal, ...] = ()
    tool_id: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    question_to_user: str = ""
    summary_for_user: str = ""
    confidence: float = 0.0
    risks: tuple[str, ...] = ()
    needs_human_review: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "decision", "version": DECISION_VERSION,
            "action": self.action,
            "goal_understanding": self.goal_understanding,
            "reasoning": self.reasoning,
            "plan_steps": [s.to_dict() for s in self.plan_steps],
            "tool_id": self.tool_id, "arguments": self.arguments,
            "question_to_user": self.question_to_user,
            "summary_for_user": self.summary_for_user,
            "confidence": self.confidence,
            "risks": list(self.risks),
            "needs_human_review": self.needs_human_review,
        }


@dataclass(frozen=True)
class DecisionResult:
    """校验结果：ok=True 时 decision 有效；否则 errors 说明原因。"""

    ok: bool
    decision: Decision | None = None
    errors: tuple[str, ...] = ()

    @property
    def first_error(self) -> str:
        return self.errors[0] if self.errors else ""


def validate_decision(raw: Any, *,
                      known_tool_ids: set[str] | None = None,
                      available_tool_ids: set[str] | None = None,
                      allow_empty_action: bool = False) -> DecisionResult:
    """结构校验 + 目录校验（不校验参数 schema——那是 Runtime pydantic 的活）。"""
    errors: list[str] = []
    if not isinstance(raw, dict):
        return DecisionResult(False, errors=("决策不是 JSON 对象",))
    if raw.get("type") not in (None, "decision"):
        errors.append(f"type 必须是 decision，得到 {raw.get('type')!r}")

    action = raw.get("action")
    if action not in DECISION_ACTIONS:
        if allow_empty_action and action in (None, ""):
            action = "deliver"
        else:
            errors.append(
                f"action 必须是 {'/'.join(DECISION_ACTIONS)}，得到 {action!r}")
            action = None

    tool_id = str(raw.get("tool_id") or "")
    arguments = raw.get("arguments")
    plan_steps_raw = raw.get("plan_steps")

    if action == "call_tool":
        if not tool_id:
            errors.append("action=call_tool 必须给出 tool_id")
        elif not _TOOL_ID_RE.match(tool_id):
            errors.append(f"tool_id 格式非法：{tool_id!r}")
        elif known_tool_ids is not None and tool_id not in known_tool_ids:
            errors.append(f"tool_id 不在工具目录中：{tool_id!r}")
        elif (available_tool_ids is not None
              and tool_id not in available_tool_ids):
            errors.append(f"tool_id 当前不可用（非 AVAILABLE）：{tool_id!r}")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            errors.append("arguments 必须是 JSON 对象")
            arguments = {}

    if action == "plan":
        if not isinstance(plan_steps_raw, list) or not plan_steps_raw:
            errors.append("action=plan 必须给出非空 plan_steps 数组")
            plan_steps_raw = []
        if len(plan_steps_raw) > MAX_PLAN_STEPS:
            errors.append(
                f"plan_steps 超过上限 {MAX_PLAN_STEPS}（得到 {len(plan_steps_raw)}）")
            plan_steps_raw = plan_steps_raw[:MAX_PLAN_STEPS]
        steps: list[PlanStepProposal] = []
        for i, st in enumerate(plan_steps_raw):
            if not isinstance(st, dict):
                errors.append(f"plan_steps[{i}] 不是对象")
                continue
            st_id = str(st.get("tool_id") or st.get("action") or "")
            if not st_id:
                errors.append(f"plan_steps[{i}] 缺 tool_id")
                continue
            if known_tool_ids is not None and st_id not in known_tool_ids:
                errors.append(f"plan_steps[{i}] tool_id 不在目录中：{st_id!r}")
                continue
            if (available_tool_ids is not None
                    and st_id not in available_tool_ids):
                errors.append(
                    f"plan_steps[{i}] tool_id 当前不可用：{st_id!r}")
                continue
            st_args = st.get("args") or st.get("arguments") or {}
            if not isinstance(st_args, dict):
                errors.append(f"plan_steps[{i}].args 必须是对象")
                st_args = {}
            steps.append(PlanStepProposal(
                tool_id=st_id, args=st_args,
                why=str(st.get("why") or "")[:300]))
        plan_steps_raw = tuple(steps)

    confidence_raw = raw.get("confidence")
    confidence = 0.0
    if isinstance(confidence_raw, (int, float)) and 0.0 <= confidence_raw <= 1.0:
        confidence = float(confidence_raw)
    elif confidence_raw not in (None, ""):
        errors.append(f"confidence 必须是 0..1 数值，得到 {confidence_raw!r}")

    needs_review = bool(raw.get("needs_human_review"))
    risks = tuple(str(r)[:200] for r in (raw.get("risks") or [])
                  if isinstance(r, (str, int, float)))[:8]

    question = str(raw.get("question_to_user") or "")[:2000]
    summary = str(raw.get("summary_for_user") or raw.get("summary") or "")[:4000]
    if action == "ask_user" and not question:
        errors.append("action=ask_user 必须给出 question_to_user")
    if action == "deliver" and not summary and not allow_empty_action:
        errors.append("action=deliver 必须给出 summary_for_user")

    if errors:
        return DecisionResult(False, errors=tuple(errors))
    return DecisionResult(True, decision=Decision(
        action=action,
        goal_understanding=str(raw.get("goal_understanding") or "")[:1000],
        reasoning=str(raw.get("reasoning") or "")[:2000],
        plan_steps=plan_steps_raw if action == "plan" else (),
        tool_id=tool_id if action == "call_tool" else "",
        arguments=arguments if action == "call_tool" else {},
        question_to_user=question,
        summary_for_user=summary,
        confidence=confidence,
        risks=risks,
        needs_human_review=needs_review,
        raw=raw))
