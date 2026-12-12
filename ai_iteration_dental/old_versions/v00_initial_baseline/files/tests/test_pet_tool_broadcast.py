# -*- coding: utf-8 -*-
"""P3 tool 播报测试（CHAR-AUTO-002 Phase 2）。退出码 0=全通过。"""
from __future__ import annotations
import itertools
import json, os, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.agent.context.store import TaskStore
from src.character.adapters.pet_channel import CompanionPetAdapter, PET_AGENT_KEY
from src.character.integration import attach_character_runtime
from src.character.manager import CharacterManager
from src.character.models import CharacterEvent, CharacterState, CharacterStatus
_results = []
def eq(n, a, e):
    _results.append((n, a == e, "" if a == e else f"actual={a!r} expected={e!r}"))
_seq = itertools.count(1)

def ev(t, tid="tA", step="s1", tool="", status=""):
    p = {}
    if tool: p["tool"] = tool
    if status: p["status"] = status
    return CharacterEvent(event_type=t, timestamp="t",
                          event_id=f"e_{next(_seq):05d}_{t}_{tid}_{tool}_{status}",
                          task_id=tid, step_id=step, payload=p)
def status(state, tool=""):
    return CharacterStatus(state=state, task_id="tA", task_status="RUNNING",
                           updated_at="t", last_event_id="", is_degraded=False, tool=tool)
def read_lines(d):
    f = Path(d) / f"{PET_AGENT_KEY}.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.exists() else []
def test_manager_tool_lifecycle():
    m = CharacterManager()
    m.consume(ev("task_created"))
    m.consume(ev("task_started", status="RUNNING"))
    m.consume(ev("step_started", tool="run_segmentation"))
    eq("M1 step_started 登记 tool", m.current().tool, "run_segmentation")
    m.consume(ev("step_succeeded", step="s1"))
    eq("M2 succeeded 保持 tool（仍在执行）", m.current().tool, "run_segmentation")
    m.consume(ev("task_finished", status="COMPLETED"))
    eq("M3 终态清空", m.current().tool, "")
    m.consume(ev("task_started", status="RUNNING"))
    m.consume(ev("step_started", tool="render_sample"))
    m.consume(ev("task_created", "tB"))
    eq("M4 新任务 THINKING 清空旧工具", m.current().tool, "")
def test_manager_rejects_reason_as_tool():
    m = CharacterManager()
    m.consume(ev("task_started", status="RUNNING"))
    m.consume(CharacterEvent(event_type="step_started", timestamp="t",
                             event_id="e_reason", task_id="tA", step_id="s1",
                             payload={"detail": "模型权重文件缺失，无法执行"}))
    eq("R1 中文 reason 不误匹配为 tool", m.current().tool, "")
def test_adapter_tool_line():
    tmp = Path(tempfile.mkdtemp(prefix="re0_tool_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    try:
        a = CompanionPetAdapter(); a.initialize(None)
        a.update_state(status(CharacterState.EXECUTING, tool="run_segmentation"))
        time.sleep(0.25)
        lines = read_lines(tmp)
        eq("A1 working 行携带 tool", lines[-1].get("tool"), "run_segmentation")
        a.update_state(status(CharacterState.WAITING_CONFIRMATION))
        time.sleep(0.2)
        lines = read_lines(tmp)
        eq("A2 attention 行无 tool 字段", "tool" in lines[-1], False)
        a.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)
def test_adapter_omit_tool_env():
    tmp = Path(tempfile.mkdtemp(prefix="re0_tool_om_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    os.environ["RE0_COMPANION_OMIT_TOOL"] = "1"
    try:
        a = CompanionPetAdapter(); a.initialize(None)
        a.update_state(status(CharacterState.EXECUTING, tool="run_segmentation"))
        time.sleep(0.25)
        lines = read_lines(tmp)
        eq("O1 OMIT_TOOL 下无 tool 字段", "tool" in lines[-1], False)
        a.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)
        os.environ.pop("RE0_COMPANION_OMIT_TOOL", None)
def test_e2e_store_to_tool_line():
    tmp = Path(tempfile.mkdtemp(prefix="re0_tool_e2e_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp / "pet")
    try:
        store = TaskStore(tmp / "db")
        adapter = CompanionPetAdapter()
        runtime = attach_character_runtime(store, adapters=[adapter])
        store.create(task_id="tA", conversation_id="", file_id="", goal="g",
                     kind="workflow", status="CREATED", plan={"goal": "g", "steps": []})
        store.add_event("tA", "task_started", status="RUNNING")
        store.add_event("tA", "step_started", step_id="s1", detail="run_segmentation")
        time.sleep(0.3)
        lines = read_lines(tmp / "pet")
        working = [x for x in lines if x["state"] == "working"]
        eq("E1 真实事件流 working 行携带 detail 解析出的 tool",
           bool(working) and working[-1].get("tool"), "run_segmentation")
        runtime.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)
def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try: fn()
            except Exception as exc:
                _results.append((name, False, f"EXC {type(exc).__name__}: {exc}"))
    passed = sum(1 for _, ok, _ in _results if ok); failed = len(_results) - passed
    print("=" * 66)
    for n, ok, msg in _results:
        print(f"[{'PASS' if ok else 'FAIL'}] {n}" + (f"  <- {msg}" if msg else ""))
    print("=" * 66); print(f"passed: {passed}   failed: {failed}   total: {len(_results)}")
    print("=" * 66)
    return 0 if failed == 0 else 1
if __name__ == "__main__":
    sys.exit(main())
