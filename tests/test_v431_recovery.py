# -*- coding: utf-8 -*-
"""V4.3.1 重启恢复回归：RUNNING 遗留任务 → INTERRUPTED，不盲目重跑。

运行：D:/RE.0/.venv/Scripts/python.exe tests/test_v431_recovery.py
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.context.store import TaskStore  # noqa: E402
from src.agent.planner import PlanStep, TaskPlan  # noqa: E402
from src.agent.runtime.service import TaskService  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _PASSED.append(name)
    print(f"  [ok] {name}" if cond else f"  [FAIL] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def _plan(output_dir: Path, step_status: str = "running") -> dict:
    return {
        "plan_id": "p_recovery", "goal": "分割这个文件",
        "kind": "segment_only", "status": "running", "plan_version": 1,
        "missing_inputs": [], "file_id": "file_x",
        "steps": [
            {"step_id": "s1", "action": "detect_jaw", "status": "succeeded",
             "args": {"input_path": "x.obj"}, "description": "判颌",
             "depends_on": [], "error": "", "result": {"jaw": "lower"}},
            {"step_id": "s2", "action": "run_segmentation",
             "status": step_status,
             "args": {"input_path": "x.obj", "output_dir": str(output_dir)},
             "description": "分割", "depends_on": ["s1"], "error": "",
             "result": None},
        ],
    }


class _NoCallRegistry:
    """恢复流程不应调用任何工具；调用即失败。"""

    def __init__(self) -> None:
        self.calls = 0

    def get(self, name):
        raise KeyError(name)

    def call(self, name, args=None, confirm=False):
        self.calls += 1
        raise AssertionError(f"恢复流程不应调用工具：{name}")


class _FlakyStore(TaskStore):
    """模拟一次 SQLite readonly 瞬时错误，验证任务不会假 RUNNING。"""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.failed_once = False

    def add_event(self, task_id: str, event_type: str, **kwargs) -> None:
        if event_type == "task_started" and not self.failed_once:
            self.failed_once = True
            raise sqlite3.OperationalError(
                "attempt to write a readonly database")
        return super().add_event(task_id, event_type, **kwargs)


def _fake_complete_output(tmp: Path) -> Path:
    out = tmp / "output" / "case_v431_20261105_000000"
    out.mkdir(parents=True)
    (out / "manifest.json").write_text(json.dumps(
        {"status": "success", "jaw": "lower", "mode": "cut",
         "fdi_ids": [31, 32]}), encoding="utf-8")
    for fdi in (31, 32):
        (out / f"tooth_{fdi}.stl").write_bytes(b"stl")
        (out / f"tooth_{fdi}.glb").write_bytes(b"glb")
    return out


def main() -> None:
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        (tmp / "output").mkdir()
        store = TaskStore(tmp)

        out_ok = _fake_complete_output(tmp)
        out_missing = tmp / "output" / "case_missing"
        store.create(task_id="t_complete", conversation_id="c",
                     file_id="f", goal="分割", kind="segment_only",
                     status="RUNNING", plan=_plan(out_ok),
                     worker_id="worker_old")
        store.create(task_id="t_missing", conversation_id="c",
                     file_id="f", goal="分割", kind="segment_only",
                     status="RUNNING", plan=_plan(out_missing),
                     worker_id="worker_old")

        registry = _NoCallRegistry()
        service = TaskService(tmp, registry)
        complete = store.get("t_complete")
        missing = store.get("t_missing")
        check("遗留 RUNNING（产物完整）→ INTERRUPTED",
              complete["status"] == "INTERRUPTED", complete["status"])
        check("完整产物被识别但未自动判成功",
              complete["error"] and "需人工确认" in complete["error"],
              complete["error"][:120])
        artifact = service.payload("t_complete")["artifact_state"]
        check("artifact_state 识别 manifest 一致",
              artifact["manifest_ok"] and artifact["stl"] == 2
              and artifact["fdi"] == 2, json.dumps(artifact,
                                                   ensure_ascii=False))
        check("遗留 RUNNING（无产物）→ INTERRUPTED",
              missing["status"] == "INTERRUPTED", missing["status"])
        check("缺失产物明确说明未重跑",
              "未自动重跑" in missing["error"], missing["error"][:120])
        check("运行中步骤标记 interrupted",
              any(step["status"] == "interrupted"
                  for step in complete["plan"]["steps"]),
              str([step["status"] for step in complete["plan"]["steps"]]))
        check("恢复流程没有调用任何工具", registry.calls == 0,
              str(registry.calls))

        events = store.events("t_complete")
        check("写入 task_interrupted 事件",
              any(e["event_type"] == "task_interrupted" for e in events),
              str([e["event_type"] for e in events]))

        # 本进程创建的 RUNNING 任务，不应被同进程的另一个 service 误判？
        # 单进程部署下新 service 代表新进程，仍应标记（证明不依赖 30 分钟）。
        store.create(task_id="t_new", conversation_id="c", file_id="f",
                     goal="分割", kind="segment_only", status="RUNNING",
                     plan=_plan(out_missing), worker_id=service.worker_id)
        service2 = TaskService(tmp, registry)
        check("不同 worker 的 RUNNING 立即判定（不等 30 分钟）",
              store.get("t_new")["status"] == "INTERRUPTED",
              store.get("t_new")["status"])
        check("第二个 service 也未调用工具", registry.calls == 0,
              str(registry.calls))

        # 执行线程的 DB 瞬时错误 → 必须 FAILED，不能假 RUNNING
        flaky = _FlakyStore(tmp)
        service3 = TaskService(tmp, None, tasks=flaky)
        plan = TaskPlan("p_fault", "检查", "mesh_check", steps=[
            PlanStep("s1", "check_mesh", {"input_path": "x.obj"}, "检查")])
        payload = service3.start(plan, conversation_id="c", file_id="f")
        failed = flaky.get(payload["task_id"])
        check("执行线程异常 → FAILED（不假 RUNNING）",
              failed["status"] == "FAILED", failed["status"])
        check("异常原因落库",
              "readonly" in (failed.get("error") or "").lower(),
              failed.get("error", "")[:120])
        check("写入 task_failed 事件",
              any(e["event_type"] == "task_failed"
                  for e in flaky.events(payload["task_id"])),
              str([e["event_type"] for e in
                   flaky.events(payload["task_id"])]))

    print(f"\n重启恢复回归全部通过：{len(_PASSED)} 项")


if __name__ == "__main__":
    main()
