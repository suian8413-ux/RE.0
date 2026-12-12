# -*- coding: utf-8 -*-
"""V3.0 阶段五回归：任务生命周期（TaskStore 记录/查询/状态映射）。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_task_store.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.taskstore import (  # noqa: E402
    query_tasks, record_task, tasks_path)

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def _plan(kind: str, status: str, actions: list[str],
          sample: str = "TESTCASE") -> dict:
    return {
        "plan_id": f"plan_test_{kind}_{status}",
        "kind": kind, "goal": "g", "status": status,
        "created_at": "2026-11-05 00:00:00",
        "steps": [{"step_id": f"s{i+1}", "action": a,
                   "status": "succeeded" if status == "completed"
                   else ("failed" if i == 0 and status == "failed"
                         else "pending"),
                   "error": "x" if (status == "failed" and i == 0) else "",
                   "args": {"sample_id": sample}} for i, a in enumerate(actions)],
    }


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # 纯只读计划不入库
        readonly = _plan("segment_and_check", "completed",
                         ["get_sample_info", "get_metrics",
                          "get_render_summary"])
        check("纯只读计划不入库", record_task(readonly, root) is None)
        # 执行类计划入库
        rec = record_task(_plan("report_and_export", "completed",
                                ["prepare_report", "export_report"]), root)
        check("执行类计划入库", rec is not None and rec["status"] == "succeeded")
        record_task(_plan("segment_and_check", "failed",
                          ["run_segmentation"]), root)
        record_task(_plan("render_only", "needs_confirmation",
                          ["render_sample"]), root)
        check("tasks.jsonl 共 3 条", len(
            query_tasks(root, limit=100)["tasks"]) == 3)
        # 过滤
        check("按状态过滤 failed → 1 条",
              len(query_tasks(root, status="failed")["tasks"]) == 1)
        check("needs_confirmation → needs_review 映射",
              len(query_tasks(root, status="needs_review")["tasks"]) == 1)
        check("按病例过滤",
              len(query_tasks(root, sample_id="TESTCASE")["tasks"]) == 3)
        check("不存在的病例 → 0 条",
              len(query_tasks(root, sample_id="NOPE")["tasks"]) == 0)
        q = query_tasks(root)
        check("查询不编造：note 声明来源", "tasks.jsonl" in q["note"])

    # 空项目：如实返回空
    with tempfile.TemporaryDirectory() as tmp:
        q = query_tasks(tmp)
        check("无记录时如实返回 total=0",
              q["total"] == 0 and q["available"] is True)

    # 真实 router 端到端：报告+打包 → 入库 → query_task_history 可查
    from src.agent.router.router import AgentRouter
    from src.agent.tools.project_tools import ProjectToolbox
    router = AgentRouter(ROOT, tool_registry=ProjectToolbox(
        root_dir=ROOT).registry)
    router.route("把 00OMSZGW 的报告生成并打包成 zip。")
    q = router.tool_registry.call("query_task_history",
                                  {"limit": 3, "sample_id": "00OMSZGW"})
    tasks = (q.data or {}).get("tasks", [])
    check("真实端到端：任务入库并可查询", q.ok and len(tasks) >= 1
          and tasks[-1]["task_type"] == "report_and_export",
          str(q.error))

    print(f"\n任务生命周期回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
