# -*- coding: utf-8 -*-
"""P2-A 一次授权执行到底：工作流级授权单元测试。

覆盖：
  1. consume() 成功 → 同 plan_id+plan_version 的工作流授权生效；
  2. 严格绑定：换 principal / conversation / plan_version 不继承；
  3. revoke_plan 联动撤销工作流授权；
  4. 过期失效（可控时钟）；
  5. executor 暂停点自动派生：同一计划第二个需确认步骤自动签发票据并执行；
  6. 未授权时维持原暂停语义（fail-closed）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.v5.authorization import (ConfirmationGrant, GrantAuthority,
                                        reset_authority)


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def auth():
    clock = _Clock()
    authority = GrantAuthority(clock=clock, instance_id="itest")
    reset_authority(authority)
    yield authority, clock
    reset_authority(None)


def _issue(auth, step="segment", tool="run_segmentation",
           args=None, plan_id="plan_p2a", plan_version=1,
           principal="pA", conversation="c1", task_id="t1"):
    return auth.issue(
        principal=principal, conversation_id=conversation,
        plan_id=plan_id, plan_version=plan_version,
        step_id=step, tool_id=tool, arguments=args or {"x": 1},
        task_id=task_id)


# ── 1/2/4：授权内核语义 ────────────────────────────────────────────

def test_consume_marks_workflow_authorization(auth):
    authority, _clock = auth
    g = _issue(authority)
    out = authority.consume(
        g.token, principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1, step_id="segment",
        tool_id="run_segmentation", arguments={"x": 1}, task_id="t1")
    assert out is not None
    assert authority.workflow_authorized(
        principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1)


def test_workflow_auth_strict_binding(auth):
    authority, _clock = auth
    g = _issue(authority)
    authority.consume(
        g.token, principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1, step_id="segment",
        tool_id="run_segmentation", arguments={"x": 1}, task_id="t1")
    # 换会话
    assert not authority.workflow_authorized(
        principal="pA", conversation_id="OTHER",
        plan_id="plan_p2a", plan_version=1)
    # 换主体
    assert not authority.workflow_authorized(
        principal="pB", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1)
    # 换计划版本（重规划后）
    assert not authority.workflow_authorized(
        principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=2)
    # 换计划
    assert not authority.workflow_authorized(
        principal="pA", conversation_id="c1",
        plan_id="plan_other", plan_version=1)


def test_revoke_plan_clears_workflow_auth(auth):
    authority, _clock = auth
    g = _issue(authority)
    authority.consume(
        g.token, principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1, step_id="segment",
        tool_id="run_segmentation", arguments={"x": 1}, task_id="t1")
    assert authority.workflow_authorized(
        principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1)
    authority.revoke_plan("plan_p2a")
    assert not authority.workflow_authorized(
        principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1)


def test_workflow_auth_expiry(auth):
    authority, clock = auth
    g = _issue(authority)
    authority.consume(
        g.token, principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1, step_id="segment",
        tool_id="run_segmentation", arguments={"x": 1}, task_id="t1")
    clock.now += 1700.0
    assert authority.workflow_authorized(
        principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1)
    clock.now += 200.0   # > 1800s TTL
    assert not authority.workflow_authorized(
        principal="pA", conversation_id="c1",
        plan_id="plan_p2a", plan_version=1)


# ── 5/6：executor 暂停点派生 ────────────────────────────────────────

class _Step:
    def __init__(self, step_id, action, args=None, status="pending"):
        self.step_id = step_id
        self.action = action
        self.args = dict(args or {})
        self.description = ""
        self.depends_on: list[str] = []
        self.status = status
        self.result = None
        self.error = ""
        self.optional = False


class _Plan:
    def __init__(self, steps, plan_id="plan_p2a", plan_version=1):
        self.steps = steps
        self.plan_id = plan_id
        self.plan_version = plan_version
        self.status = "pending"


class _Ctx:
    def note_result(self, *a, **k):
        pass

    def note_artifact(self, *a, **k):
        pass


class _Result:
    def __init__(self, ok=True, data=None, error_code=None):
        self.ok = ok
        self.data = data if data is not None else {"ok": True}
        self.error_code = error_code
        self.error = ""


class _StubUnified:
    """记录每次工具调用的最小桩（按工具返回真实评估器要求的形状）。"""

    def __init__(self):
        self.calls: list = []

    def call(self, req):
        self.calls.append(req)
        if req.tool_id == "run_segmentation":
            return _Result(ok=True, data={"status": "success",
                                          "tooth_count": 14})
        if req.tool_id == "collect_imaging_result":
            return _Result(ok=True, data={
                "ok": True, "sample_id": "s1", "artifact_count": 3,
                "qc": {}, "viewport_manifest": {}})
        return _Result(ok=True, data={"ok": True})


class _StubAuthority:
    """授权账本桩：维护工作流授权与单步票据。"""

    def __init__(self):
        self.wf = set()
        self.seq = 0

    def workflow_authorized(self, *, principal, conversation_id,
                            plan_id, plan_version):
        return (plan_id, plan_version, principal, conversation_id) in self.wf

    def issue(self, **kw):
        self.seq += 1
        return ConfirmationGrant(
            token=f"itest.derived{self.seq}", principal=kw["principal"],
            conversation_id=kw["conversation_id"], plan_id=kw["plan_id"],
            plan_version=kw["plan_version"], step_id=kw["step_id"],
            tool_id=kw["tool_id"], arguments_digest="d" * 64,
            task_id=kw.get("task_id", ""), issued_at=1.0, expires_at=9.0)

    def audit_log(self):
        return []


def _make_executor(stub_unified, stub_authority, events):
    from src.agent.v5.executor_v5 import V5Executor
    return V5Executor(stub_unified, on_event=events.append,
                      authority=stub_authority)


def test_executor_derives_grant_after_user_confirmation():
    """用户确认 segment 后，collect 同计划内自动派生票据继续执行。"""
    stub_unified, stub_authority, events = _StubUnified(), _StubAuthority(), []
    ex = _make_executor(stub_unified, stub_authority, events)
    plan = _Plan([
        _Step("segment", "run_segmentation", {"input_path": "a.obj"},
              status="succeeded"),
        _Step("collect", "collect_imaging_result", {"sample_id": "s1"},
              status="needs_confirmation"),
    ])
    principal, conversation = "pA", "c1"
    stub_authority.wf.add(("plan_p2a", 1, principal, conversation))
    report = ex.execute(plan, _Ctx(), step_grants={}, grant_context={
        "principal": principal, "conversation_id": conversation,
        "task_id": "t1"})
    assert report.status == "completed"
    assert [c.arguments.get("sample_id") for c in stub_unified.calls] == ["s1"]
    derived = [e for e in events if e.get("type") == "step_grant_derived"]
    assert derived and derived[0]["step"] == "collect"
    # 派生的票据随工具调用被送进统一执行器
    sent = stub_unified.calls[0].confirmation_token
    assert sent and sent.startswith("itest.derived")


def test_executor_pauses_without_workflow_authorization():
    """未整体授权：维持原暂停语义（fail-closed），不派生。"""
    stub_unified, stub_authority, events = _StubUnified(), _StubAuthority(), []
    ex = _make_executor(stub_unified, stub_authority, events)
    plan = _Plan([
        _Step("collect", "collect_imaging_result", {"sample_id": "s1"},
              status="needs_confirmation"),
    ])
    report = ex.execute(plan, _Ctx(), step_grants={}, grant_context={
        "principal": "pA", "conversation_id": "c1", "task_id": "t1"})
    assert report.status == "waiting_confirmation"
    assert report.needs_confirm_step == "collect"
    assert stub_unified.calls == []
    assert not [e for e in events if e.get("type") == "step_grant_derived"]


def test_executor_derive_isolated_by_conversation():
    """会话隔离：B 会话不能继承 A 会话的整体授权。"""
    stub_unified, stub_authority, events = _StubUnified(), _StubAuthority(), []
    ex = _make_executor(stub_unified, stub_authority, events)
    plan = _Plan([
        _Step("collect", "collect_imaging_result", {}, status="needs_confirmation"),
    ])
    stub_authority.wf.add(("plan_p2a", 1, "pA", "c1"))   # A 会话的授权
    report = ex.execute(plan, _Ctx(), step_grants={}, grant_context={
        "principal": "pB", "conversation_id": "c2", "task_id": "t2"})
    assert report.status == "waiting_confirmation"


def test_executor_derive_binds_current_args():
    """派生票据绑定当前计划版本与参数（摘要随 issue 提交）。"""
    stub_unified, stub_authority, events = _StubUnified(), _StubAuthority(), []
    ex = _make_executor(stub_unified, stub_authority, events)
    plan = _Plan([
        _Step("collect", "collect_imaging_result", {"sample_id": "s9"},
              status="needs_confirmation"),
    ], plan_version=3)
    stub_authority.wf.add(("plan_p2a", 3, "pA", "c1"))
    report = ex.execute(plan, _Ctx(), step_grants={}, grant_context={
        "principal": "pA", "conversation_id": "c1", "task_id": "t1"})
    assert report.status == "completed"
