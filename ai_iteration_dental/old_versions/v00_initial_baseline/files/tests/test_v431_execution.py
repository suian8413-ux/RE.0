# -*- coding: utf-8 -*-
"""V4.3.1 执行链路回归：参数注入 / 确认续跑 / 超时 / 任务事件。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_v431_execution.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.context.store import TaskStore  # noqa: E402
from src.agent.planner import (  # noqa: E402
    PlanStep, TaskPlan, execute_plan, unique_output_dir)
from src.agent.router.router import AgentRouter  # noqa: E402
from src.agent.tools.registry import (  # noqa: E402
    PermissionLevel, ToolRegistry, ToolSpec)
from src.agent.v5.authorization import GrantAuthority  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


class _PathArgs(BaseModel):
    input_path: str


class _SlowArgs(BaseModel):
    seconds: float = 0.5


def _mesh(tmp: Path) -> Path:
    path = tmp / "demo.obj"
    path.write_text(
        "v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\n"
        "f 1 2 3\nf 1 2 4\nf 2 3 4\nf 1 3 4\n",
        encoding="utf-8")
    return path


def test_timeout() -> None:
    print("\n[1] ToolSpec.timeout_s 真正生效")
    registry = ToolRegistry()
    calls: list[int] = []
    marker = Path(tempfile.gettempdir()) / f"re0_late_{os.getpid()}.txt"
    marker.unlink(missing_ok=True)

    def _slow(args: _SlowArgs):
        calls.append(1)
        time.sleep(args.seconds)
        marker.write_text("late", encoding="utf-8")
        return {"done": True}

    registry.register(ToolSpec(
        "slow_tool", "睡眠桩", PermissionLevel.READ, _SlowArgs, _slow,
        timeout_s=0.15))
    started = time.time()
    result = registry.call("slow_tool", {"seconds": 0.8})
    elapsed = time.time() - started
    check("超时返回 timeout 错误", not result.ok
          and result.error is not None
          and result.error.code == "timeout", str(result.error))
    check("超时不再阻塞调用方", elapsed < 0.6, f"{elapsed:.2f}s")
    time.sleep(0.9)
    check("桩工具确实被调用（不是未执行）", len(calls) == 1, str(calls))
    check("超时后后台线程仍可能产生迟到写入（已记录风险）",
          marker.exists(), str(marker))
    marker.unlink(missing_ok=True)


def test_resume(tmp: Path) -> None:
    print("\n[2] 确认后续跑：已完成步骤不重复执行")
    registry = ToolRegistry()
    counts = {"detect": 0, "segment": 0}

    def _detect(args: _PathArgs):
        counts["detect"] += 1
        return {"jaw": "lower", "confidence": 0.9}

    def _segment(args):
        counts["segment"] += 1
        return {"sample_id": "demo", "output_dir": str(tmp / "output" / "demo"),
                "fdi_ids": [31]}

    registry.register(ToolSpec("detect_jaw", "桩", PermissionLevel.READ,
                               _PathArgs, _detect))
    registry.register(ToolSpec("run_segmentation", "桩",
                               PermissionLevel.SAFE_ACTION, _PathArgs,
                               _segment, requires_confirmation=True))

    plan = TaskPlan("p1", "分割", "segment_only", steps=[
        PlanStep("s1", "detect_jaw", {"input_path": str(_mesh(tmp))}),
        PlanStep("s2", "run_segmentation",
                 {"input_path": str(_mesh(tmp))}, depends_on=["s1"]),
    ])
    first = execute_plan(plan, registry, confirm=False, root_dir=tmp)
    check("未确认停在 SAFE_ACTION", first.status == "needs_confirmation"
          and counts["segment"] == 0, first.status)

    # M3-A 之后 confirm=True 不再是授权：必须出示服务端签发的票据。
    # 票据在参数最终确定后签发（output_dir 已被 unique_output_dir 固定）。
    # 注意：必须用执行器所用的**同一个**账本（默认 get_authority() 全局单例），
    # 自己 new 一个 GrantAuthority() 会导致「签得出、验不到」。
    from src.agent.v5.authorization import get_authority, reset_authority

    reset_authority()
    authority = get_authority()
    principal = "v431_test"

    def _grant(step, args):
        if step.action != "run_segmentation":
            return None
        return authority.issue(
            principal=principal, conversation_id=principal,
            plan_id=first.plan_id, plan_version=first.plan_version,
            step_id=step.step_id, tool_id=step.action,
            arguments=dict(args), task_id=principal).token

    resumed = execute_plan(first, registry, confirm=True, resume=True,
                           root_dir=tmp, grant_provider=_grant,
                           grant_context={"principal": principal,
                                          "conversation_id": principal,
                                          "task_id": principal})
    check("确认后续跑完成", resumed.status == "completed", resumed.status)
    check("已完成判颌不重复执行", counts["detect"] == 1, str(counts))
    check("分割只执行一次", counts["segment"] == 1, str(counts))
    check("输出目录唯一（不覆盖）",
          "v431" in str(resumed.steps[1].args.get("output_dir")),
          str(resumed.steps[1].args))


def test_router_injection(tmp: Path) -> None:
    print("\n[3] file_path → Skill/计划参数")
    registry = ToolRegistry()
    registry.register(ToolSpec("detect_jaw", "桩", PermissionLevel.READ,
                               _PathArgs, lambda args: {"jaw": "lower"}))
    router = AgentRouter(tmp, tool_registry=registry)
    mesh = _mesh(tmp)
    result = router.route("帮我分割这个文件",
                          params={"input_path": str(mesh)},
                          defer_plan=True)
    plan = (result.fallback or {}).get("plan") or {}
    seg = next((step for step in plan.get("steps", [])
                if step["action"] == "run_segmentation"), {})
    check("分割计划带真实 input_path", result.status == "planned"
          and (seg.get("args") or {}).get("input_path") == str(mesh),
          str(seg)[:160])


def test_capability(root: Path) -> None:
    print("\n[4] 能力询问不调度工具")
    router = AgentRouter(root)
    for query in ("你能帮我分割牙齿吗？", "你会做牙齿分割吗？",
                  "RE.0 支持自动分割吗？"):
        result = router.route(query)
        text = str((result.fallback or {}).get("capability_answer", ""))
        check(f"能力询问不调度：{query}", result.status == "completed"
              and ".obj" in text
              and not any("调度 Skill" in step for step in result.steps),
              result.summary()[:80])


def test_unique_dir(tmp: Path) -> None:
    print("\n[5] 唯一输出目录")
    mesh = _mesh(tmp)
    first = unique_output_dir(mesh, tmp)
    Path(first).mkdir(parents=True)
    second = unique_output_dir(mesh, tmp)
    check("同名输入生成不同输出目录", first != second,
          f"{first} vs {second}")
    check("唯一目录带 v431 标记", "v431" in Path(second).name,
          Path(second).name)


def test_task_store(tmp: Path) -> None:
    print("\n[6] 任务记录与事件")
    store = TaskStore(tmp)
    store.create(task_id="t1", conversation_id="c1", file_id="f1",
                 goal="分割", kind="segment_only", status="CREATED",
                 plan={"steps": []})
    store.add_event("t1", "step_started", step_id="s1", status="running")
    store.update("t1", status="RUNNING")
    task = store.get("t1")
    events = store.events("t1")
    check("任务可持久化读取", task and task["status"] == "RUNNING",
          str(task))
    check("事件流按序记录", len(events) >= 2
          and events[-1]["event_type"] == "step_started", str(events[-1:]))
    check("任务列表可查", any(row["task_id"] == "t1"
                              for row in store.list(limit=5)))


def main() -> None:
    test_timeout()
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        (tmp / "output").mkdir()
        test_resume(tmp)
        test_router_injection(tmp)
        test_capability(ROOT)
        test_unique_dir(tmp)
        test_task_store(tmp)
    print(f"\nV4.3.1 执行链路回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
