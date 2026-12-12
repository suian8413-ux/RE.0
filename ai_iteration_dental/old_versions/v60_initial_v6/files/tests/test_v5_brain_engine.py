# -*- coding: utf-8 -*-
"""V5Brain 引擎单元测试（Phase 3，FakeClient，不依赖真实模型服务）。

覆盖：
  - 契约校验：合法决策 / 非法工具 / 不可用工具 / 坏参数
  - 引擎：提案→计划转换（确认语义、依赖链、重复调用防护、参数丢弃）
  - agent_core 集成：brain 产出计划被执行；ask_user → 澄清；
    deliver → 直接答复；服务不可用 → 回退规则（notes 如实记录）
  - 护栏：RE0_AGENT_BRAIN=off 完全等价历史行为（零模型调用）
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.v5.agent_core import V5Agent  # noqa: E402
from src.agent.v5.brain.client import BrainCallMeta  # noqa: E402
from src.agent.v5.brain.contract import validate_decision  # noqa: E402
from src.agent.v5.context import WorkspaceContext  # noqa: E402
from src.agent.v5.brain.engine import V5Brain  # noqa: E402

_PASSED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED
    mark = "[PASS]" if ok else "[FAIL]"
    print(f"  {mark} {name}" + (f" <- {detail}" if (detail and not ok) else ""))
    if not ok:
        raise AssertionError(name + (f" <- {detail}" if detail else ""))
    _PASSED += 1


class FakeBrainClient:
    """按预设脚本返回决策的假客户端（记录调用次数）。"""

    def __init__(self, script: list[dict | None]) -> None:
        self._script = list(script)
        self.calls = 0

    # known_tool_ids：主树 engine.py 并行改动会在调用时传入工具目录快照，
    # 测试桩按签名兼容接收（不影响断言语义）。
    def decide(self, system_prompt, user_message, *, max_attempts=2,
               known_tool_ids=None):
        self.calls += 1
        payload = self._script.pop(0) if self._script else None
        if isinstance(payload, Exception):
            raise payload
        return payload, BrainCallMeta(latency_ms=1.0, raw_text=json.dumps(
            payload, ensure_ascii=False) if payload else "")

    def health(self):
        return {"model": {"model_path": "fake"}}


class FakeRuleClient(FakeBrainClient):
    """mode=off 时不应被调用；若被调用即测试失败。"""

    def decide(self, *a, **k):
        raise AssertionError("off 模式不应调用模型")


def _decision(**kw) -> dict:
    base = {"type": "decision", "version": 1,
            "goal_understanding": "g", "reasoning": "r", "confidence": 0.9}
    base.update(kw)
    return base


def main() -> int:
    registry = build_v5_registry(ROOT)
    os.environ["RE0_AGENT_BRAIN"] = "on"

    # ── 契约校验 ──
    vr = validate_decision(_decision(action="call_tool",
                                     tool_id="missing_tooth_analysis",
                                     arguments={"sample_id": "X"}),
                           known_tool_ids=set(registry.names()))
    check("合法 call_tool 决策通过", vr.ok, "; ".join(vr.errors))
    vr = validate_decision(_decision(action="call_tool",
                                     tool_id="nuke_everything"),
                           known_tool_ids=set(registry.names()))
    check("目录外工具被拒", not vr.ok)
    avail = {c["tool_id"] for c in
             __import__("src.agent.v5.brain.prompts", fromlist=["build_tool_catalog"])
             .build_tool_catalog(registry) if c["status"] == "AVAILABLE"}
    vr = validate_decision(_decision(action="call_tool",
                                     tool_id="dental_restoration",
                                     arguments={}),
                           known_tool_ids=set(registry.names()),
                           available_tool_ids=avail)
    check("NOT_IMPLEMENTED 工具被拒（不伪装可用）", not vr.ok,
          "; ".join(vr.errors))
    vr = validate_decision(_decision(action="ask_user",
                                     question_to_user="哪颗牙？"),
                           known_tool_ids=set(registry.names()))
    check("ask_user 合法", vr.ok)

    # ── 引擎：提案 → 计划 ──
    brain = V5Brain(str(ROOT), registry, None)
    brain._client = FakeBrainClient([_decision(
        action="plan", plan_steps=[
            {"tool_id": "get_sample_info", "args": {"sample_id": "00OMSZGW"},
             "why": "读病例"},
            {"tool_id": "missing_tooth_analysis",
             "args": {"sample_id": "00OMSZGW", "jaw": "lower"},
             "why": "缺牙分析"},
        ])])
    ctx = WorkspaceContext(conversation_id="t1", root_dir=str(ROOT))
    outcome = brain.decide_initial("检查缺牙", ctx)
    check("brain 决策被采用", outcome.used)
    check("计划生成且含 2 步",
          outcome.plan is not None and len(outcome.plan.steps) == 2)
    if outcome.plan:
        check("需确认工具落在 needs_confirmation 状态",
              outcome.plan.steps[1].status == "needs_confirmation",
              outcome.plan.steps[1].status)
        check("只读工具为 pending",
              outcome.plan.steps[0].status == "pending")
        check("步骤依赖链线性",
              outcome.plan.steps[1].depends_on == ["b1"])

    # 重复调用防护
    brain._client = FakeBrainClient([_decision(
        action="plan", plan_steps=[
            {"tool_id": "get_sample_info", "args": {"sample_id": "A"}},
            {"tool_id": "get_sample_info", "args": {"sample_id": "A"}},
            {"tool_id": "get_sample_info", "args": {"sample_id": "A"}},
        ])])
    outcome = brain.decide_initial("x", WorkspaceContext(conversation_id="t2", root_dir=str(ROOT)))
    check("同参数重复调用被防护（最多 1 次）",
          outcome.plan is not None and len(outcome.plan.steps) == 1,
          str(len(outcome.plan.steps)) if outcome.plan else "no plan")

    # 坏参数丢弃
    brain._client = FakeBrainClient([_decision(
        action="plan", plan_steps=[
            {"tool_id": "get_sample_info", "args": {"no_such_arg": 1}},
            {"tool_id": "get_sample_info", "args": {"sample_id": "A"}},
        ])])
    outcome = brain.decide_initial("x", WorkspaceContext(conversation_id="t3", root_dir=str(ROOT)))
    check("参数不合法步骤被丢弃并记录",
          outcome.plan is not None and len(outcome.plan.steps) == 1
          and any("参数不合法" in n for n in outcome.notes),
          str(outcome.notes))

    # ── agent_core 集成（on + fake） ──
    agent = V5Agent(str(ROOT), registry=registry)
    agent.brain = brain

    brain._client = FakeBrainClient([_decision(
        action="ask_user",
        question_to_user="请指明要复核哪颗牙的可疑缺牙证据？")])
    ctx = WorkspaceContext(conversation_id="t4", root_dir=str(ROOT))
    r = agent.handle("00OMSZGW 分析一下缺牙情况", ctx)
    check("ask_user 决策 → 澄清回复（brain 问题透传）",
          r.get("type") == "clarification"
          and "可疑缺牙证据" in str(r.get("text")), str(r)[:160])

    brain._client = FakeBrainClient([_decision(
        action="call_tool", tool_id="get_sample_info",
        arguments={"sample_id": "00OMSZGW"})])
    ctx = WorkspaceContext(conversation_id="t5", root_dir=str(ROOT))
    r = agent.handle("看看 00OMSZGW 的病例信息", ctx)
    _rep = ((r.get("data") or {}).get("report") or {})
    check("call_tool 决策真实执行（真实样本数据）",
          r.get("type") == "task_result"
          and _rep.get("status") == "completed",
          json.dumps(_rep, ensure_ascii=False)[:200])
    check("brain 元信息随响应暴露",
          isinstance((r.get("data") or {}).get("brain_notes"), list))

    # 服务不可用 → 回退规则（notes 记录，不静默）
    class DownClient(FakeBrainClient):
        def decide(self, *a, **k):
            self.calls += 1
            return None, BrainCallMeta(extra={"error": "unreachable"})

    brain._client = DownClient([])
    ctx = WorkspaceContext(conversation_id="t6", root_dir=str(ROOT))
    r = agent.handle("00OMSZGW 的病例信息", ctx)
    _rep2 = ((r.get("data") or {}).get("report") or {})
    check("模型不可用回退规则规划器（任务仍完成）",
          r.get("type") == "task_result"
          and _rep2.get("status") == "completed")
    check("回退原因如实暴露在 notes",
          any("brain_unavailable" in n
              for n in (r.get("data") or {}).get("brain_notes", [])))

    # ── off 模式：零模型调用（等价历史行为） ──
    os.environ["RE0_AGENT_BRAIN"] = "off"
    agent_off = V5Agent(str(ROOT), registry=registry)
    agent_off.brain._client = FakeRuleClient([])
    ctx = WorkspaceContext(conversation_id="t7", root_dir=str(ROOT))
    r = agent_off.handle("00OMSZGW 的病例信息", ctx)
    check("off 模式：规则链路正常完成任务",
          r.get("type") == "task_result"
          and ((r.get("data") or {}).get("report") or {}).get("status")
          == "completed")
    check("off 模式：模型零调用", agent_off.brain._client.calls == 0)

    os.environ.pop("RE0_AGENT_BRAIN", None)
    print(f"\nV5Brain 引擎回归全部通过：{_PASSED} 项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
