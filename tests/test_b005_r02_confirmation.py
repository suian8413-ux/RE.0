# -*- coding: utf-8 -*-
"""B005-R02 确认机制安全整改测试矩阵。

运行：
    cd <worktree> && "D:/RE.0/.venv/Scripts/python.exe" tests/test_b005_r02_confirmation.py

覆盖（任务书 Phase 4 §整改要求）：
  - Ledger 单元：签发/消费/过期/单次/跨会话/跨计划/伪造；
  - 攻击矩阵：伪造凭据、重放、跨任务、跨步骤、过期确认、无凭据（旧协议）、
    一次确认不解锁全计划、replan 重新落确认门、拒绝作废凭据；
  - 回归：正常确认流（通过 test_v5_agent_core.py 的既有用例）。

自执行脚本风格；退出码 0=全通过。
"""
from __future__ import annotations

import sys
import json
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent.v5.agent_core import V5Agent  # noqa: E402
from src.agent.v5.confirmation import ConfirmationLedger  # noqa: E402
from src.agent.v5.context import WorkspaceContext  # noqa: E402

_results: list[tuple[str, bool, str]] = []


def eq(name: str, actual, expected) -> None:
    ok = actual == expected
    _results.append((name, ok, "" if ok else f"actual={actual!r} expected={expected!r}"))


def _make_agent(td: str) -> V5Agent:
    """与 test_v5_agent_core 同款最小环境（run_segmentation 需确认）。"""
    from src.agent.tools.registry import PermissionLevel, ToolRegistry, ToolSpec
    from pydantic import BaseModel

    root = Path(td)

    class _SegArgs(BaseModel):
        input_path: str
        jaw: str = "auto"
        mode: str = "auto"
        output_dir: str | None = None

    class _SampleArgs(BaseModel):
        sample_id: str

    calls: list[str] = []

    def seg_handler(args):
        calls.append("segment")
        return {"status": "success", "output_dir": str(root / "output"),
                "teeth": [11], "tooth_count": 1}

    def qc_handler(args):
        calls.append("qc")
        return {"overall": "PASS", "failures": []}

    reg = ToolRegistry()
    reg.register(ToolSpec("get_sample_info", "病例信息", PermissionLevel.READ,
                          _SampleArgs, lambda a: {"sample_id": a.sample_id}))
    reg.register(ToolSpec("run_segmentation", "分割", PermissionLevel.SAFE_ACTION,
                          _SegArgs, seg_handler, requires_confirmation=True))
    reg.register(ToolSpec("run_quality_control", "QC", PermissionLevel.READ,
                          _SampleArgs, qc_handler))
    agent = V5Agent(str(root), registry=reg)
    return agent, calls


def _start_task(agent: V5Agent, td: str, name: str = "in.obj"):
    ctx = WorkspaceContext("conv_1", td)
    fake = Path(td) / name
    fake.write_bytes(b"solid\nendsolid\n")
    out = agent.handle(f"分割 {fake}", ctx)
    assert out["type"] == "waiting_confirmation", out
    conf = out["data"]["confirmation"]
    return ctx, conf


# ── L 组：Ledger 单元 ───────────────────────────────────────────
def test_ledger_basics() -> None:
    ledger = ConfirmationLedger(ttl_s=60, clock=time.time)
    rec = ledger.issue("c1", "plan_1", 1, "step_seg")
    eq("L1 签发携带绑定四元组",
       (rec.conversation_id, rec.plan_id, rec.plan_version, rec.step_id),
       ("c1", "plan_1", 1, "step_seg"))
    ok = ledger.consume(rec.token, conversation_id="c1", plan_id="plan_1")
    eq("L2 正常消费返回记录", ok is not None, True)
    eq("L3 单次消费：重放被拒", ledger.consume(rec.token), None)
    eq("L4 消费后 pending 清空", ledger.pending("c1"), [])

    # 伪造凭据（任意字符串）
    eq("L5 伪造 token 被拒", ledger.consume("forged-token-xyz"), None)
    # 空 token
    eq("L6 空 token 被拒", ledger.consume(""), None)


def test_ledger_expiry() -> None:
    now = {"t": 1000.0}
    ledger = ConfirmationLedger(ttl_s=10, clock=lambda: now["t"])
    rec = ledger.issue("c1", "plan_1", 1, "s1")
    now["t"] = 1005.0   # 未过期
    eq("E1 未过期可消费", ledger.consume(rec.token) is not None, True)
    rec2 = ledger.issue("c1", "plan_1", 1, "s2")
    now["t"] = 1020.0   # 已过期
    eq("E2 过期确认被拒", ledger.consume(rec2.token), None)
    eq("E3 过期后 pending 自清", ledger.pending("c1"), [])


def test_ledger_cross_binding() -> None:
    ledger = ConfirmationLedger()
    rec = ledger.issue("c1", "plan_1", 1, "s1")
    eq("X1 跨会话被拒", ledger.consume(rec.token, conversation_id="c2"), None)
    eq("X2 跨计划被拒", ledger.consume(rec.token, plan_id="plan_9"), None)
    eq("X3 正会话正计划可消费", ledger.consume(
        rec.token, conversation_id="c1", plan_id="plan_1") is not None, True)


def test_ledger_invalidate() -> None:
    ledger = ConfirmationLedger()
    r1 = ledger.issue("c1", "plan_1", 1, "s1")
    r2 = ledger.issue("c1", "plan_2", 1, "s1")
    eq("IV1 invalidate_plan 只清本计划", ledger.invalidate_plan("plan_1"), 1)
    eq("IV2 旧计划 token 失效", ledger.consume(r1.token), None)
    eq("IV3 他计划 token 仍有效", ledger.consume(
        r2.token, conversation_id="c1", plan_id="plan_2") is not None, True)


# ── A 组：端到端攻击矩阵（经 V5Agent 真实链路）──────────────────
def test_attack_forge_and_replay() -> None:
    with tempfile.TemporaryDirectory() as td:
        agent, calls = _make_agent(td)
        ctx, conf = _start_task(agent, td)
        calls.clear()
        # A1 伪造凭据 → 拒绝 + 零工具调用
        out = agent.confirm_and_continue(ctx, "forged-abc")
        eq("A1a 伪造凭据被拒", out["type"], "confirmation_invalid")
        eq("A1b 拒绝时零工具调用", calls, [])
        eq("A1c 计划保持等待", out["data"]["plan"]["status"],
           "needs_confirmation")
        # A2 旧协议无凭据（confirm_step-only 已废除）→ 拒绝
        out = agent.confirm_and_continue(ctx, "")
        eq("A2 无凭据确认被拒（D2 修复）", out["type"], "confirmation_invalid")
        # A3 正确凭据 → 放行
        out = agent.confirm_and_continue(ctx, conf["token"])
        eq("A3a 正确凭据放行执行", out["type"], "task_result")
        eq("A3b 分割已执行", calls, ["segment", "qc"])
        # A4 重放同一凭据 → 拒绝
        out = agent.confirm_and_continue(ctx, conf["token"])
        eq("A4 重放被拒", out["type"], "confirmation_invalid")


def test_one_confirm_unlocks_only_one_step() -> None:
    """D1 修复验证：两个需确认步骤，确认第一个只放行第一个。"""
    with tempfile.TemporaryDirectory() as td:
        agent, calls = _make_agent(td)
        ctx = WorkspaceContext("conv_1", td)
        fake = Path(td) / "in.obj"
        fake.write_bytes(b"solid\nendsolid\n")
        # 构造双需确认计划：确认后的分割 + 人为再插一个需确认步骤
        out = agent.handle(f"分割 {fake}", ctx)
        conf1 = out["data"]["confirmation"]
        plan_dict = out["data"]["plan"]
        # 人为把 QC 步骤也标记为需确认（模拟计划含多个确认点）
        for s in plan_dict["steps"]:
            if s["action"] == "run_quality_control":
                s["status"] = "needs_confirmation"
        from src.agent.planner import TaskPlan
        plan = TaskPlan.from_dict(plan_dict)
        ctx.set_plan(plan.to_dict())
        # 确认第一个步骤
        out = agent.confirm_and_continue(ctx, conf1["token"])
        eq("A5a 第一个需确认步骤已执行", "segment" in calls, True)
        # 第二个需确认步骤（QC）再次暂停——一次确认未解锁全计划
        eq("A5b 二次暂停（D1 修复）", out["type"], "waiting_confirmation")
        conf2 = out["data"]["confirmation"]
        eq("A5c 新凭据指向 QC 步骤", conf2["step_id"],
           next(s["step_id"] for s in plan_dict["steps"]
                if s["action"] == "run_quality_control"))
        # 旧凭据（第一个）对 QC 步骤无效
        out = agent.confirm_and_continue(ctx, conf1["token"])
        eq("A5d 旧凭据被拒（重放/错步）", out["type"], "confirmation_invalid")
        out = agent.confirm_and_continue(ctx, conf2["token"])
        eq("A5e 第二凭据放行 QC", out["type"], "task_result")
        eq("A5f QC 已执行", calls, ["segment", "qc"])


def test_replan_regates_and_invalidates() -> None:
    """D3 修复验证：replan 后旧凭据失效、需确认步骤重新落门。"""
    with tempfile.TemporaryDirectory() as td:
        agent, calls = _make_agent(td)
        ctx, conf = _start_task(agent, td)
        # replan → 旧凭据失效
        out = agent.replan_and_execute(ctx, new_goal=None)
        eq("R1a replan 后再次暂停（重新落确认门）", out["type"],
           "waiting_confirmation")
        conf2 = out["data"]["confirmation"]
        eq("R1b 新凭据属于新计划版本", conf2["plan_version"],
           conf["plan_version"] + 1)
        out = agent.confirm_and_continue(ctx, conf["token"])
        eq("R1c 旧计划凭据被拒（D3 修复）", out["type"], "confirmation_invalid")
        out = agent.confirm_and_continue(ctx, conf2["token"])
        eq("R1d 新凭据放行", out["type"], "task_result")
        eq("R1e 分割执行一次", calls, ["segment", "qc"])


def test_reject_invalidates_tokens() -> None:
    with tempfile.TemporaryDirectory() as td:
        agent, calls = _make_agent(td)
        ctx, conf = _start_task(agent, td)
        # 模拟拒绝路径的账本失效（v5_agent_api reject 分支行为）
        plan_id = str((ctx.current_plan or {}).get("plan_id") or "")
        agent.confirmations.invalidate_plan(plan_id)
        ctx.current_task_id = ""
        ctx.current_plan = None
        eq("J1 拒绝后凭据作废（不残留授权）", ledger_pending_empty(agent), True)
        eq("J2 作废后确认被拒", agent.confirm_and_continue(
            ctx, conf["token"])["type"], "plan_rejected")
        eq("J3 零工具调用", calls, [])


def ledger_pending_empty(agent: V5Agent) -> bool:
    return agent.confirmations.pending() == []


# ── V 组：审查修复回归（plan_version 绑定 / 终态任务 / pending 脱敏）──
def test_review_fixes() -> None:
    ledger = ConfirmationLedger()
    rec = ledger.issue("c1", "plan_1", 3, "s1")
    eq("V1 plan_version 匹配可消费", ledger.consume(
        rec.token, conversation_id="c1", plan_id="plan_1",
        plan_version=3) is not None, True)
    rec2 = ledger.issue("c1", "plan_1", 3, "s2")
    eq("V2 plan_version 不匹配被拒（纵深防御；token 保持未消费）",
       ledger.consume(rec2.token, conversation_id="c1", plan_id="plan_1",
                      plan_version=4), None)
    # 脱敏检查用独立账本（V2 的 token 保持待用属 fail-closed 合理语义）
    ledger2 = ConfirmationLedger()
    rec3 = ledger2.issue("c1", "plan_1", 3, "s3")
    pend = ledger2.pending("c1")
    eq("V3 pending 单条且 token 已脱敏", len(pend), 1)
    eq("V4 脱敏格式不含完整 token", pend[0]["token_masked"], rec3.token[:6] + "…")
    eq("V5 裸 token 不在快照中", rec3.token in json.dumps(pend), False)


def test_terminal_task_blocks_confirm() -> None:
    """审查 P2（取消传播）：任务已 CANCELLED 时凭据不放行。"""
    with tempfile.TemporaryDirectory() as td:
        agent, calls = _make_agent(td)

        class _FakeStore:
            TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}

            def __init__(self):
                self.rows = {}

            def get(self, task_id):
                return self.rows.get(task_id) or {}

            def set_status(self, task_id, status):
                self.rows[task_id] = {"status": status}

        class _FakeService:
            def __init__(self, store):
                self.tasks = store
                self._n = 0

            def create_task(self, plan, conversation_id=""):
                self._n += 1
                task_id = f"task_fake_{self._n}"
                self.tasks.set_status(task_id, "CREATED")
                return {"task_id": task_id}

            def record_event(self, *a, **k):
                pass

        store = _FakeStore()
        agent._service = _FakeService(store)
        ctx = WorkspaceContext("conv_1", td)
        fake = Path(td) / "in.obj"
        fake.write_bytes(b"solid\nendsolid\n")
        out = agent.handle(f"分割 {fake}", ctx)
        assert out["type"] == "waiting_confirmation", out
        conf = out["data"]["confirmation"]
        task_id = str(ctx.current_task_id or "")
        eq("T0 任务经 fake service 落库", bool(task_id), True)
        store.set_status(task_id, "CANCELLED")   # 用户取消（任意路径）
        calls.clear()
        out = agent.confirm_and_continue(ctx, conf["token"])
        eq("T1 终态任务确认被拒", out["type"], "confirmation_invalid")
        eq("T2 零工具调用", calls, [])
        # 拒绝发生在 consume 之前 → 凭据保持未消费（不做授权事件），由 TTL
        # 自然过期；"未消费"即"未授权"的可审计证据
        eq("T3 凭据保持未消费（未消费=未授权）", len(agent.confirmations.pending()), 1)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith(("test_ledger", "test_attack", "test_one_confirm",
                            "test_replan", "test_reject", "test_review",
                            "test_terminal")):
            try:
                fn()
            except Exception as exc:
                _results.append((name, False, f"EXC {type(exc).__name__}: {exc}"))
    passed = sum(1 for _, ok, _ in _results if ok)
    failed = len(_results) - passed
    print("=" * 66)
    for name, ok, msg in _results:
        mark = "PASS" if ok else "FAIL"
        line = f"[{mark}] {name}"
        if msg:
            line += f"  <- {msg}"
        print(line)
    print("=" * 66)
    print(f"passed: {passed}   failed: {failed}   total: {len(_results)}")
    print("=" * 66)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
