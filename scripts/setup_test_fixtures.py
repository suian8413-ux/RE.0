# -*- coding: utf-8 -*-
"""为隔离 worktree 准备真实数据冒烟测试所需的最小夹具。

背景：tests/test_task_planner.py 与 tests/test_task_store.py 是对真实
output/ 数据目录的冒烟测试。融合树中有真实样本与任务记录（01343APK、
00OMSZGW），新 worktree 没有。本脚本用 taskstore 自身 API 与最小目录
结构重建等效夹具——只造测试环境，不伪造任何业务结论：

- output/01343APK/            空样本目录（router 仅按目录判存在）；
- output/agent/tasks.jsonl    经 record_task 写入一条真实格式的历史
                              任务记录（含 00OMSZGW）。

用法：python scripts/setup_test_fixtures.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent.taskstore import record_task  # noqa: E402


def main() -> int:
    sample_dir = ROOT / "output" / "01343APK"
    sample_dir.mkdir(parents=True, exist_ok=True)
    print(f"[fixture] {sample_dir}")

    tasks_jsonl = ROOT / "output" / "agent" / "tasks.jsonl"
    tasks_jsonl.parent.mkdir(parents=True, exist_ok=True)
    existing = tasks_jsonl.read_text(encoding="utf-8") if tasks_jsonl.is_file() else ""
    if "00OMSZGW" not in existing:
        plan = {
            "plan_id": "fixture_00OMSZGW_001",
            "kind": "check",
            "goal": "00OMSZGW 分割结果帮我检查一下质量。（夹具）",
            "status": "completed",
            "created_at": "2026-11-12 00:00:00",
            "steps": [
                {"step_id": "s1", "action": "get_sample_info",
                 "args": {"sample_id": "00OMSZGW"}, "status": "succeeded",
                 "error": ""},
                {"step_id": "s2", "action": "get_metrics",
                 "args": {"sample_id": "00OMSZGW"}, "status": "succeeded",
                 "error": ""},
            ],
        }
        rec = record_task(plan, ROOT)
        if rec is None:
            record = {
                "task_id": plan["plan_id"], "task_type": plan["kind"],
                "goal": plan["goal"], "sample_ids": ["00OMSZGW"],
                "status": "COMPLETED", "created_at": plan["created_at"],
                "recorded_at": "2026-11-12 00:00:00", "steps": [],
                "error_message": "", "output_paths": ["00OMSZGW"],
            }
            with tasks_jsonl.open("a", encoding="utf-8") as f:
                import json
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"[fixture] {tasks_jsonl} += 00OMSZGW")
    else:
        print(f"[fixture] {tasks_jsonl} 已含 00OMSZGW，跳过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
