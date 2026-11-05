# -*- coding: utf-8 -*-
"""V3.0 阶段三回归：任务规划器 Schema/模板/执行/缺参诚实性。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_task_planner.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.planner import build_plan, execute_plan  # noqa: E402
from src.agent.router.router import AgentRouter  # noqa: E402
from src.agent.tools.project_tools import ProjectToolbox  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def main() -> None:
    router = AgentRouter(ROOT, tool_registry=ProjectToolbox(
        root_dir=ROOT).registry)

    # ── 计划生成：缺参诚实性 ──
    r = router.route("帮我处理这个下颌模型，完成牙齿分割并检查结果。")
    plan = (r.fallback or {}).get("plan") or {}
    check("分割+检查意图生成 4 步计划", len(plan.get("steps", [])) == 4,
          str(len(plan.get("steps", []))))
    check("缺 input_path 时进入 waiting_for_input", r.status == "needs_input"
          and bool(plan.get("missing_inputs")), r.status)
    check("缺参计划不标记任何步骤已执行",
          all(s["status"] == "pending" for s in plan.get("steps", [])))

    r = router.route("把报告生成并打包成 zip")
    plan = (r.fallback or {}).get("plan") or {}
    check("报告+打包意图生成 2 步计划", len(plan.get("steps", [])) == 2)
    check("缺 sample_id 进入 waiting_for_input", r.status == "needs_input"
          and bool(plan.get("missing_inputs")))

    # ── 计划生成：已有病例 → 只读检查计划可执行 ──
    r = router.route("01343APK 分割结果帮我检查一下质量。")
    plan = (r.fallback or {}).get("plan") or {}
    check("已有病例生成 3 步只读检查计划",
          len(plan.get("steps", [])) == 3
          and plan.get("status") != "needs_input", str(plan)[:100])

    if plan.get("steps"):
        sid = plan["steps"][0]["args"].get("sample_id")
        r2 = router.route(f"{sid} 的检测结果怎么样")
        # 不强求 completed（01343APK 无 manifest），只要求不崩溃且状态合法
        check("执行路径状态合法", r2.status in ("completed", "failed"),
              r2.status)

    # ── 单步意图不误触发计划（回归） ──
    r = router.route("01343APK_upper 的单牙指标。")
    check("单工具查询不被计划器劫持",
          not (r.fallback or {}).get("plan"), r.summary()[:80])

    # ── execute_plan 单元：失败即停 + 依赖跳过 ──
    from src.agent.planner import TaskPlan, PlanStep
    p = TaskPlan(plan_id="t", goal="g", kind="test", steps=[
        PlanStep("s1", "get_metrics", {"sample_id": "no_such_case"},
                 "会失败"),
        PlanStep("s2", "get_render_summary", {"sample_id": "no_such_case"},
                 "依赖 s1", depends_on=["s1"]),
    ])
    p2 = execute_plan(p, ProjectToolbox(root_dir=ROOT).registry)
    s1 = next(s for s in p2.steps if s.step_id == "s1")
    s2 = next(s for s in p2.steps if s.step_id == "s2")
    check("失败步骤标记 failed", s1.status == "failed", s1.status)
    check("依赖步骤被跳过", s2.status == "skipped", s2.status)
    check("计划整体 failed", p2.status == "failed", p2.status)

    print(f"\n任务规划回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
