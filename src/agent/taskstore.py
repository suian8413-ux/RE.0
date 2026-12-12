# -*- coding: utf-8 -*-
"""V3.0 阶段五：任务生命周期管理（TaskStore）。

设计（任务书 §方向四，复用不重复造轮子）：
  - 记录源 = TaskPlan（阶段三计划器）执行完毕后的结构化事实；
  - 存储 = output/agent/tasks.jsonl（JSONL 追加，每任务一行）；
  - 只记录含执行类动作（SAFE_ACTION）的计划；纯只读检查不入库；
  - 状态映射：completed→succeeded / needs_confirmation→needs_review /
    failed→failed / pending→pending；
  - 查询：query_tasks(status/sample_id/limit)，回答历史问题必须来自真实记录。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

_SAFE_ACTIONS = {"run_segmentation", "render_sample", "prepare_report",
                 "export_report"}

_STATUS_MAP = {"completed": "succeeded", "failed": "failed",
               "needs_confirmation": "needs_review", "pending": "pending"}


def tasks_path(root_dir: str | Path) -> Path:
    from src.utils.paths import effective_data_root
    return Path(effective_data_root(root_dir)) / "output" / "agent" / "tasks.jsonl"


def plan_worth_recording(plan_dict: dict) -> bool:
    return any(s.get("action") in _SAFE_ACTIONS
               for s in plan_dict.get("steps", []))


def record_task(plan_dict: dict, root_dir: str | Path) -> dict | None:
    """计划执行完毕后写任务记录；纯只读计划返回 None。"""
    if not plan_worth_recording(plan_dict):
        return None
    sample_ids = sorted({s["args"].get("sample_id")
                         for s in plan_dict.get("steps", [])
                         if s.get("args", {}).get("sample_id")})
    record = {
        "task_id": plan_dict.get("plan_id"),
        "task_type": plan_dict.get("kind"),
        "goal": plan_dict.get("goal"),
        "sample_ids": sample_ids,
        "status": _STATUS_MAP.get(plan_dict.get("status"),
                                  plan_dict.get("status")),
        "created_at": plan_dict.get("created_at"),
        "recorded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "steps": [{"step_id": s.get("step_id"), "action": s.get("action"),
                   "status": s.get("status"), "error": s.get("error", "")}
                  for s in plan_dict.get("steps", [])],
        "error_message": next(
            (s.get("error") for s in plan_dict.get("steps", [])
             if s.get("error")), ""),
        "output_paths": [s["args"].get("sample_id")
                         for s in plan_dict.get("steps", [])
                         if s.get("status") == "succeeded"
                         and s.get("args", {}).get("sample_id")],
    }
    path = tasks_path(root_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return record


def query_tasks(root_dir: str | Path, status: str | None = None,
                sample_id: str | None = None,
                limit: int = 10) -> dict[str, Any]:
    """从真实任务记录回答历史问题；无记录时如实返回空。"""
    path = tasks_path(root_dir)
    if not path.is_file():
        return {"available": True, "total": 0, "tasks": [],
                "note": "尚无任务记录（只有执行类任务会入库）"}
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    if status:
        rows = [r for r in rows if r.get("status") == status]
    if sample_id:
        rows = [r for r in rows if sample_id in (r.get("sample_ids") or [])]
    rows = rows[-limit:]
    return {"available": True, "total": len(rows), "tasks": rows,
            "note": "来自 output/agent/tasks.jsonl 真实任务记录"}
