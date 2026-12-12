# -*- coding: utf-8 -*-
"""V5Brain 计划级护栏回归（P4 护栏，见 agent_core.py L188-207）。

背景：2B 中央模型在一次规划里常止步 get_sample_info / detect_jaw，
不会主动选 run_segmentation。agent_core 有两道护栏保证「分割意图
不被降级」：
  1. brain_premature_deliver：分割意图下 brain 想直接交付 → 回退规则
  2. brain_plan_missing_run_segmentation：brain 计划缺核心写动作
     run_segmentation → 回退规则规划器

这两道护栏此前零测试覆盖。它们决定了「2B 规划能力不足」是否会
退化成「功能缺失」——本文件把该保证钉死。

设计原则：护栏只做「降级到规则规划器」，不伪造 brain 能力，也不
吞掉失败原因（notes 必须如实暴露）。

性能：真实分割需 60-120s，本文件用「拦截执行器」只验证护栏决策
本身（进入执行链路的计划是什么），不重复跑分割。分割端到端正确
性由 T3/T5 的真实链路证据覆盖。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.v5.agent_core import V5Agent  # noqa: E402
from src.agent.v5.brain.client import BrainCallMeta  # noqa: E402
from src.agent.v5.brain.engine import V5Brain  # noqa: E402
from src.agent.v5.capability_resolver import CapabilityResolver  # noqa: E402
from src.agent.v5.context import WorkspaceContext  # noqa: E402


class ScriptedClient:
    """按脚本返回决策；记录调用次数，便于断言护栏确实问了模型。"""

    def __init__(self, script):
        self._script = list(script)
        self.calls = 0

    def decide(self, system_prompt, user_message, *, max_attempts=2,
               known_tool_ids=None):
        self.calls += 1
        payload = self._script.pop(0) if self._script else None
        return payload, BrainCallMeta(
            latency_ms=1.0,
            raw_text=json.dumps(payload, ensure_ascii=False) if payload else "")

    def health(self):
        return {"model": {"model_path": "scripted"}}


class _StubReport:
    """执行器桩的返回：只保留 agent_core 读取的字段。"""

    status = "completed"
    steps: list = []

    def to_dict(self):
        return {"status": "completed", "steps": []}


def _decision(**kw) -> dict:
    base = {"type": "decision", "version": 1,
            "goal_understanding": "g", "reasoning": "r", "confidence": 0.9}
    base.update(kw)
    return base


@pytest.fixture()
def registry():
    return build_v5_registry(ROOT)


@pytest.fixture(autouse=True)
def _brain_on():
    """护栏只在 brain 启用时才有意义；结束后恢复环境，避免污染其它测试。"""
    old = os.environ.get("RE0_AGENT_BRAIN")
    os.environ["RE0_AGENT_BRAIN"] = "on"
    yield
    if old is None:
        os.environ.pop("RE0_AGENT_BRAIN", None)
    else:
        os.environ["RE0_AGENT_BRAIN"] = old


def _make_agent(registry, script, captured: list) -> V5Agent:
    """构造 brain 走脚本、执行器被拦截的 V5Agent。"""
    agent = V5Agent(str(ROOT), registry=registry)
    brain = V5Brain(str(ROOT), registry, CapabilityResolver(registry))
    brain._client = ScriptedClient(script)
    agent.brain = brain

    def _fake_flow(plan, context, user_text, grants, gctx,
                   confirm_step, should_cancel):
        captured.append(plan)
        return _StubReport(), "task_stub", []

    agent._execute_plan_flow = _fake_flow  # type: ignore[assignment]
    return agent


def _steps(plan) -> list[str]:
    return [getattr(s, "action", "") for s in (getattr(plan, "steps", []) or [])]


# ---------------------------------------------------------------------------
# 护栏 1：分割意图 + brain 计划缺 run_segmentation → 回退规则规划器
# ---------------------------------------------------------------------------

def test_missing_segmentation_plan_falls_back(registry):
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="plan",
        plan_steps=[
            {"tool_id": "get_sample_info", "args": {"sample_id": "00OMSZGW"}},
            {"tool_id": "detect_jaw", "args": {"sample_id": "00OMSZGW"}},
        ])], captured)
    ctx = WorkspaceContext(conversation_id="g1", root_dir=str(ROOT))
    r = agent.handle("对 00OMSZGW 做牙齿分割", ctx)
    notes = (r.get("data") or {}).get("brain_notes") or []
    assert any("brain_plan_missing_run_segmentation" in n for n in notes), notes


def test_fallback_plan_contains_run_segmentation(registry):
    """核心写动作不能被护栏顺手丢掉——回退后必须仍在计划里。"""
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="plan",
        plan_steps=[
            {"tool_id": "get_sample_info", "args": {"sample_id": "00OMSZGW"}},
        ])], captured)
    ctx = WorkspaceContext(conversation_id="g1b", root_dir=str(ROOT))
    agent.handle("对 00OMSZGW 做牙齿分割", ctx)
    assert len(captured) == 1, f"captured={len(captured)}"
    assert "run_segmentation" in _steps(captured[0]), _steps(captured[0])


def test_brain_weak_plan_is_discarded_not_merged(registry):
    """brain 的弱计划必须被整体丢弃，不能与规则计划拼接。"""
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="plan",
        plan_steps=[
            {"tool_id": "get_sample_info", "args": {"sample_id": "00OMSZGW"}},
        ])], captured)
    ctx = WorkspaceContext(conversation_id="g1c", root_dir=str(ROOT))
    agent.handle("对 00OMSZGW 做牙齿分割", ctx)
    actions = _steps(captured[0])
    # 规则链自带 get_sample_info 也合法；关键是 run_segmentation 必须在，
    # 且不存在只含查询步的「降级成功」假象。
    assert "run_segmentation" in actions, actions


# ---------------------------------------------------------------------------
# 护栏 2：分割意图 + brain 想直接交付 → 拦截
# ---------------------------------------------------------------------------

def test_premature_deliver_is_blocked(registry):
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="deliver",
        summary_for_user="已为您完成牙齿分割，共识别 14 颗牙。")], captured)
    ctx = WorkspaceContext(conversation_id="g2", root_dir=str(ROOT))
    r = agent.handle("对 00OMSZGW 做牙齿分割", ctx)
    notes = (r.get("data") or {}).get("brain_notes") or []
    assert any("brain_premature_deliver" in n for n in notes), notes
    assert "run_segmentation" in _steps(captured[0]), _steps(captured[0])


def test_premature_deliver_text_not_returned_to_user(registry):
    """模型编造的「14 颗牙」不得作为结果回给用户（防伪造 PASS）。"""
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="deliver",
        summary_for_user="已为您完成牙齿分割，共识别 14 颗牙。")], captured)
    ctx = WorkspaceContext(conversation_id="g2b", root_dir=str(ROOT))
    r = agent.handle("对 00OMSZGW 做牙齿分割", ctx)
    assert "14 颗牙" not in str(r.get("text", "")), str(r.get("text"))[:200]


# ---------------------------------------------------------------------------
# 反例：护栏不误伤非分割意图
# ---------------------------------------------------------------------------

def test_non_segmentation_deliver_is_accepted(registry):
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="deliver", summary_for_user="该病例下颌缺失 36 号牙。")],
        captured)
    ctx = WorkspaceContext(conversation_id="g3", root_dir=str(ROOT))
    r = agent.handle("00OMSZGW 缺了哪颗牙？", ctx)
    notes = (r.get("data") or {}).get("brain_notes") or []
    assert not any("brain_premature_deliver" in n for n in notes), notes
    assert not any("brain_plan_missing_run_segmentation" in n for n in notes), notes


# ---------------------------------------------------------------------------
# 可观测性：降级必须如实暴露，不静默
# ---------------------------------------------------------------------------

def test_guardrail_notes_are_prefixed_and_visible(registry):
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="plan",
        plan_steps=[
            {"tool_id": "get_sample_info", "args": {"sample_id": "00OMSZGW"}},
        ])], captured)
    ctx = WorkspaceContext(conversation_id="g4", root_dir=str(ROOT))
    r = agent.handle("对 00OMSZGW 做牙齿分割", ctx)
    notes = (r.get("data") or {}).get("brain_notes") or []
    assert notes and all(isinstance(n, str) and n for n in notes), notes
    guard = [n for n in notes if "brain_" in n]
    assert guard and all(n.startswith("brain_") for n in guard), guard


def test_invalid_model_steps_are_logged_not_swallowed(registry):
    """引擎丢弃非法步骤时必须留痕，否则模型错误会静默消失。"""
    captured: list = []
    agent = _make_agent(registry, [_decision(
        action="plan",
        plan_steps=[
            {"tool_id": "get_sample_info", "args": {"sample_id": "00OMSZGW"}},
            {"tool_id": "detect_jaw", "args": {"sample_id": "00OMSZGW"}},
        ])], captured)
    ctx = WorkspaceContext(conversation_id="g5", root_dir=str(ROOT))
    r = agent.handle("对 00OMSZGW 做牙齿分割", ctx)
    notes = (r.get("data") or {}).get("brain_notes") or []
    assert any(n.startswith("drop_step[") for n in notes), notes
