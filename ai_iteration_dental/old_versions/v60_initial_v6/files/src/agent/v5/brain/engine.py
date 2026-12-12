# -*- coding: utf-8 -*-
"""V5Brain 动态决策引擎（RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001 Phase 3）。

把 4B（Qwen3-VL-4B）接入 V5 主链的**决策层**：

    用户消息 + 病例上下文 + 工具目录 + 真实观察
        → 4B 决策（JSON 契约 v1）
        → Runtime 校验（目录/状态/pydantic/权限）
        → TaskPlan → 既有 V5Executor 执行（授权链不变）
        → 观察回灌 → 下一决策（有界循环）

铁律（任务书 §7.3/§7.5 的 Runtime 侧落地）：

  1. 模型只产生决策；执行/成功/授权事实只能来自 Runtime；
  2. 全部决策过 validate_decision + pydantic 参数校验，非法步骤丢弃
     并记录（不静默）；
  3. 决策循环有界：MAX_BRAIN_DECISIONS / MAX_EXECUTION_ROUNDS /
     同工具同参数重复检测；超限即停，如实说明；
  4. 模型不可用/输出不合法 → 回退规则规划器（fail-closed），回退原因
     写入 notes 随响应暴露，绝不静默降级成模板假答；
  5. 失败后不自动重执行：失败恢复建议只作为文本（需用户再发起），
     避免无护栏的自动重试。
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.agent.planner import TaskPlan
from src.agent.tools.registry import ToolRegistry
from src.agent.v5.brain.client import BrainClient
from src.agent.v5.brain.contract import (
    MAX_CONSECUTIVE_DECISIONS, Decision, validate_decision)
from src.agent.v5.brain.prompts import (
    build_tool_catalog, decision_payload, format_catalog, format_tool_schemas)
from src.agent.v5.case_context import assemble_case_context
from src.agent.v5.capability_resolver import CapabilityResolver
from src.agent.v5.context import WorkspaceContext

_DIRECT_INTENTS = {"identity", "chitchat", "capability_query", "knowledge_query"}


@dataclass
class BrainOutcome:
    """一次 brain 介入的结果（含诚实 notes）。"""

    used: bool = False                       # 本次是否真的用上了模型决策
    decision: Decision | None = None
    plan: TaskPlan | None = None
    notes: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)  # latency/retries...

    @property
    def latency_ms(self) -> float:
        return float(self.meta.get("latency_ms") or 0)


class V5Brain:
    """决策引擎：初始规划 + 执行后观察决策（有界）。"""

    def __init__(self, root_dir: str,
                 registry: ToolRegistry,
                 resolver: CapabilityResolver,
                 client: BrainClient | None = None) -> None:
        self.root_dir = root_dir
        self._registry = registry
        self._resolver = resolver
        self._client = client or BrainClient()
        self._catalog_text = format_catalog(build_tool_catalog(registry))
        self._known = {c["tool_id"] for c in build_tool_catalog(registry)}
        self._available = {c["tool_id"] for c in build_tool_catalog(registry)
                           if c["status"] == "AVAILABLE"}
        self._unavailable = self._known - self._available
        # 进程级决策预算（跨 handle 累计的护栏上限由调用方控制；
        # 这里只保证单次 handle 内有界——见 engine 方法内计数）

    # ------------------------------------------------------------------
    # 开关与健康
    # ------------------------------------------------------------------

    @staticmethod
    def mode() -> str:
        """RE0_AGENT_BRAIN：on=必须用（不可用则报错），auto=尽力+回退，
        off=纯规则（等价历史行为）。

        默认 off：不改变任何既有行为（任务书 §3.3 不破坏现有业务）；
        启用中央智能需显式设置 RE0_AGENT_BRAIN=auto|on。
        """
        return (os.environ.get("RE0_AGENT_BRAIN") or "off").strip().lower()

    def enabled(self) -> bool:
        return self.mode() != "off"

    def health(self) -> dict[str, Any] | None:
        return self._client.health()

    # ------------------------------------------------------------------
    # 初始规划
    # ------------------------------------------------------------------

    def decide_initial(self, user_text: str,
                       context: WorkspaceContext) -> BrainOutcome:
        """初始决策：整计划或单步或追问。失败 → used=False（回退规则）。"""
        outcome = BrainOutcome()
        case_ctx = assemble_case_context(self.root_dir, context.sample_id)
        system, user = decision_payload(
            user_text, case_ctx, self._catalog_text, mode="plan")
        payload, meta = self._client.decide(
            system, user, known_tool_ids=self._known)
        outcome.meta = {"latency_ms": meta.latency_ms,
                        "retries": meta.retries,
                        "raw_chars": len(meta.raw_text)}
        if payload is None:
            outcome.notes.append(self._unavailable_note(meta))
            return outcome
        vr = validate_decision(payload, known_tool_ids=self._known,
                               available_tool_ids=self._available)
        if not vr.ok:
            outcome.notes.append(
                "brain_invalid_decision: " + "; ".join(vr.errors)[:200])
            return outcome
        decision = vr.decision
        outcome.decision = decision
        outcome.used = True
        if decision.action == "ask_user":
            return outcome
        if decision.action in ("deliver", "stop"):
            return outcome
        proposals = (decision.plan_steps if decision.action == "plan"
                     else [_PS(decision.tool_id, decision.arguments)])
        plan = self._plan_from_proposals(
            decision.goal_understanding or user_text, proposals, outcome)
        if plan is not None:
            outcome.plan = plan
        return outcome

    # ------------------------------------------------------------------
    # 执行后观察决策
    # ------------------------------------------------------------------

    def decide_next(self, user_text: str, context: WorkspaceContext,
                    report: Any, plan: TaskPlan) -> BrainOutcome:
        """观察真实执行报告后决定：继续 / 追问 / 交付 / 建议。"""
        outcome = BrainOutcome()
        observations = self._observations_from_report(report, plan)
        case_ctx = assemble_case_context(self.root_dir, context.sample_id)
        mode = "observe_deliver" if report.status == "completed" else "next"
        system, user = decision_payload(
            user_text, case_ctx, self._catalog_text, mode=mode,
            observations=observations)
        payload, meta = self._client.decide(
            system, user, known_tool_ids=self._known)
        outcome.meta = {"latency_ms": meta.latency_ms,
                        "retries": meta.retries,
                        "raw_chars": len(meta.raw_text)}
        if payload is None:
            outcome.notes.append(self._unavailable_note(meta))
            return outcome
        vr = validate_decision(payload, known_tool_ids=self._known,
                               available_tool_ids=self._available,
                               allow_empty_action=(mode == "observe_deliver"))
        if not vr.ok:
            outcome.notes.append(
                "brain_invalid_next: " + "; ".join(vr.errors)[:200])
            return outcome
        outcome.decision = vr.decision
        outcome.used = True
        return outcome

    def followup_plan(self, decision: Decision,
                      outcome: BrainOutcome) -> TaskPlan | None:
        """观察决策提议继续执行时，把 plan_steps 转成可执行计划。"""
        if decision.action != "plan" or not decision.plan_steps:
            return None
        return self._plan_from_proposals(
            decision.goal_understanding or "follow_up",
            decision.plan_steps, outcome)

    def recovery_note(self, decision: Decision) -> str | None:
        """失败恢复：只产出文本建议（不自动执行）。"""
        if decision.action in ("ask_user",):
            return decision.question_to_user or None
        if decision.summary_for_user:
            return decision.summary_for_user
        if decision.reasoning:
            return decision.reasoning
        return None

    # ------------------------------------------------------------------
    # 内部：提案 → 计划（Runtime 校验层）
    # ------------------------------------------------------------------

    _PATH_ARG_KEYS = ("path", "input_path")


    def _plan_from_proposals(self, goal: str, proposals, outcome: BrainOutcome
                             ) -> TaskPlan | None:
        from src.agent.planner import PlanStep
        steps: list[PlanStep] = []
        notes = outcome.notes
        prev_id: str | None = None
        seen_calls: set[tuple[str, str]] = set()
        for i, prop in enumerate(proposals):
            tool_id = prop.tool_id
            spec = self._registry.get(tool_id)
            if spec is None:
                notes.append(f"drop_step[{i}]: 未注册工具 {tool_id!r}")
                continue
            try:
                spec.arguments_model.model_validate(prop.args)
            except Exception as exc:  # noqa: BLE001
                notes.append(
                    f"drop_step[{i}]: {tool_id} 参数不合法 "
                    f"{str(exc)[:160]}")
                continue
            call_key = (tool_id, _canon(prop.args))
            if call_key in seen_calls:
                notes.append(
                    f"drop_step[{i}]: {tool_id} 同参数重复调用（防循环，"
                    "同一调用每次计划只执行一次）")
                continue
            seen_calls.add(call_key)
            step_id = f"b{i + 1}"
            depends = [prev_id] if (prev_id and steps) else []
            steps.append(PlanStep(
                step_id=step_id, action=tool_id,
                args=_normalize_path_args(prop.args),
                description=(prop.why or tool_id)[:200],
                depends_on=depends,
                status="needs_confirmation"
                if bool(spec.requires_confirmation) else "pending"))
            prev_id = step_id
        if not steps:
            notes.append("brain_plan_empty: 校验后无有效步骤")
            return None
        from src.agent.v5.planner_v5 import _new_plan
        plan = _new_plan(goal[:200], "brain", list(steps))
        return plan

    def _observations_from_report(self, report: Any,
                                  plan: TaskPlan) -> list[dict[str, Any]]:
        obs: list[dict[str, Any]] = []
        for step in plan.steps:
            summary = ""
            if step.status == "succeeded":
                summary = _brief(step.result)
            elif step.error:
                summary = step.error[:240]
            obs.append({"tool_id": step.action, "status": step.status,
                        "summary": summary})
        if report.status == "failed":
            failures = getattr(report, "failures", None) or []
            for f in failures[:4]:
                obs.append({
                    "tool_id": str(f.get("tool_id") or f.get("tool") or "?"),
                    "status": "failed",
                    "summary": str(f.get("error") or f.get("message")
                                   or "")[:240]})
        return obs

    def _unavailable_note(self, meta: Any) -> str:
        err = (meta.extra or {}).get("error") or (meta.extra or {}).get(
            "parse_error") or "无输出"
        return f"brain_unavailable: {err[:160]}（已回退规则规划器）"


class _PS:
    """轻量提案（call_tool 单步时替代 PlanStepProposal）。"""

    def __init__(self, tool_id: str, args: dict[str, Any]) -> None:
        self.tool_id = tool_id
        self.args = args or {}
        self.why = ""


def _canon(args: dict[str, Any]) -> str:
    import json
    try:
        return json.dumps(args, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return str(args)


def _normalize_path_args(args: dict[str, Any]) -> dict[str, Any]:
    """4B 计划路径归一（融合集成修复）。

    `validate_imaging_input` / `collect_imaging_result` 只接受相对隔离根
    的路径（safe_join 拒绝绝对路径）。规则规划器在规划期做 _rel_to_root，
    brain 计划此前没有归一 —— 4B 给出的绝对路径会原样下发、执行期被
    路径守卫正确拒绝，表现为"工具坏了"。此处在 Runtime 校验层统一归一：
    项目根内的绝对路径 → 相对化；根外路径原样保留（执行器 fail-closed
    拒绝，不放宽安全边界）。
    """
    from src.agent.v5.planner_v5 import _rel_to_root
    root = Path(__file__).resolve().parents[4]
    out = dict(args)
    for key in V5Brain._PATH_ARG_KEYS:
        val = out.get(key)
        if isinstance(val, str) and val:
            rel = _rel_to_root(val, root)
            if rel:
                out[key] = rel
    return out


def _brief(result: Any, limit: int = 240) -> str:
    if result is None:
        return ""
    if isinstance(result, dict):
        # 摘取常见有意义字段，避免把整个产物倾倒给模型
        for key in ("summary", "overall", "status", "sample_id",
                    "tooth_count", "state_counts", "artifact_count"):
            if key in result:
                return f"{key}={result[key]}"[:limit]
        return f"keys={list(result.keys())[:8]}"[:limit]
    return str(result)[:limit]
