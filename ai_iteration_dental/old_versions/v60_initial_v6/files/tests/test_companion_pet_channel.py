# -*- coding: utf-8 -*-
"""P3 桌宠 JSONL 通道测试矩阵（RE0-CHARACTER-001 Phase 5）。

运行：
    cd <worktree> && "D:/RE.0/.venv/Scripts/python.exe" tests/test_companion_pet_channel.py

覆盖：六态映射全表、变化检测、keepalive 重申、1MB 轮转（缩小阈值）、
单写者锁、DISABLE/DIR 环境开关、写失败降级、优雅退出 sleeping、
真实事件链端到端（TaskStore→Runtime→Adapter→文件）。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent.context.store import TaskStore  # noqa: E402
from src.character.adapters.pet_channel import (  # noqa: E402
    CompanionPetAdapter,
    PET_AGENT_KEY,
    SIX_STATE_MAP,
)
from src.character.integration import CharacterRuntime  # noqa: E402
from src.character.models import (  # noqa: E402
    CharacterState,
    CharacterStatus,
)

_results: list[tuple[str, bool, str]] = []


def eq(name: str, actual, expected) -> None:
    ok = actual == expected
    _results.append((name, ok, "" if ok else f"actual={actual!r} expected={expected!r}"))


def status(state: CharacterState) -> CharacterStatus:
    return CharacterStatus(state=state, task_id="", task_status="",
                           updated_at="2026-11-08 00:00:00",
                           last_event_id="", is_degraded=False)


def read_lines(directory: Path) -> list[dict]:
    f = directory / f"{PET_AGENT_KEY}.jsonl"
    if not f.exists():
        return []
    out = []
    for raw in f.read_text(encoding="utf-8").splitlines():
        if raw.strip():
            out.append(json.loads(raw))
    return out


def states_of(lines: list[dict]) -> list[str]:
    return [line["state"] for line in lines]


def new_adapter_dir() -> tuple[CompanionPetAdapter, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_p3_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    adapter = CompanionPetAdapter()
    return adapter, tmp


# ── P1 六态映射全表 ─────────────────────────────────────────────
def test_p1_six_state_mapping() -> None:
    adapter, tmp = new_adapter_dir()
    try:
        adapter.initialize(None)
        seq = [
            (CharacterState.THINKING, "thinking"),
            (CharacterState.PLANNING, "thinking"),        # 同词：变化检测不落盘
            (CharacterState.EXECUTING, "working"),
            (CharacterState.WAITING_CONFIRMATION, "attention"),
            (CharacterState.WARNING, "attention"),        # 同词不落盘
            (CharacterState.ERROR, "error"),
            (CharacterState.COMPLETED, "idle"),
            (CharacterState.IDLE, "idle"),                # 同词不落盘
        ]
        for st, _ in seq:
            adapter.update_state(status(st))
        time.sleep(0.3)
        lines = read_lines(tmp)
        eq("P1 映射+变化检测后落盘序列", states_of(lines),
           ["thinking", "working", "attention", "error", "idle"])
        for line in lines:
            eq(f"P1 行字段白名单 {line.get('state')}",
               sorted(line.keys()), ["agent", "state", "ts"])
            eq(f"P1 agent 标识 {line.get('state')}", line["agent"], PET_AGENT_KEY)
        adapter.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P2 LISTENING→thinking（预留态映射）──────────────────────────
def test_p2_listening() -> None:
    adapter, tmp = new_adapter_dir()
    try:
        adapter.initialize(None)
        adapter.update_state(status(CharacterState.LISTENING))
        time.sleep(0.2)
        eq("P2 LISTENING→thinking", states_of(read_lines(tmp)), ["thinking"])
        adapter.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P3 keepalive 重申 ───────────────────────────────────────────
def test_p3_keepalive() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_ka_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    try:
        adapter = CompanionPetAdapter(keepalive_s=1.0)
        adapter.initialize(None)
        adapter.update_state(status(CharacterState.EXECUTING))
        time.sleep(2.2)    # >1 个 keepalive 周期
        lines = read_lines(tmp)
        eq("P3 keepalive 期间重申 working（≥2 行）", len(states_of(lines)) >= 2, True)
        eq("P3 重申行词不变", set(states_of(lines)), {"working"})
        adapter.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P4 轮转 ─────────────────────────────────────────────────────
def test_p4_rotation() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_rot_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    try:
        adapter = CompanionPetAdapter(rotate_bytes=300, keepalive_s=3600)
        adapter.initialize(None)
        words = ["thinking", "working", "attention", "error", "idle"] * 6
        for w in words:
            st = {"thinking": CharacterState.THINKING,
                  "working": CharacterState.EXECUTING,
                  "attention": CharacterState.WAITING_CONFIRMATION,
                  "error": CharacterState.ERROR,
                  "idle": CharacterState.IDLE}[w]
            adapter.update_state(status(st))
        time.sleep(0.4)
        rotated = tmp / f"{PET_AGENT_KEY}.jsonl.1"
        eq("P4 轮转文件存在", rotated.exists(), True)
        # 轮转后新主文件继续可写（轮转可能恰好发生在队尾——补一次转换验证）
        adapter.update_state(status(CharacterState.THINKING))
        adapter.update_state(status(CharacterState.EXECUTING))
        time.sleep(0.3)
        eq("P4 主文件继续可写", states_of(read_lines(tmp)), ["thinking", "working"])
        adapter.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P5 单写者锁 ────────────────────────────────────────────────
def test_p5_writer_lock() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_lock_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    try:
        a1 = CompanionPetAdapter()
        eq("P5a 第一写者启动成功", a1.initialize(None).probe_result, "AVAILABLE")
        a2 = CompanionPetAdapter()
        caps = a2.initialize(None)
        eq("P5b 第二写者拿不到锁（不伪造可用）", caps.probe_result, "NONE")
        a1.shutdown()
        a2.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P6 DISABLE 开关 ────────────────────────────────────────────
def test_p6_disable() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_dis_"))
    old = os.environ.get("RE0_COMPANION_DISABLE")
    os.environ["RE0_COMPANION_DISABLE"] = "1"
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    try:
        adapter = CompanionPetAdapter()
        caps = adapter.initialize(None)
        eq("P6a DISABLE 下 probe NONE", caps.probe_result, "NONE")
        adapter.update_state(status(CharacterState.EXECUTING))
        time.sleep(0.2)
        eq("P6b DISABLE 下零落盘", read_lines(tmp), [])
        adapter.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)
        if old is not None:
            os.environ["RE0_COMPANION_DISABLE"] = old
        else:
            os.environ.pop("RE0_COMPANION_DISABLE", None)


# ── P7 写失败降级（目录被文件占位）──────────────────────────────
def test_p7_unwritable_dir() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_bad_"))
    blocker = tmp / "occupied"
    blocker.write_text("not a dir", encoding="utf-8")
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(blocker)
    try:
        adapter = CompanionPetAdapter()
        caps = adapter.initialize(None)   # mkdir 应失败 → 通道离线
        eq("P7a 启动失败不伪造可用", caps.probe_result, "NONE")
        adapter.update_state(status(CharacterState.EXECUTING))  # 不崩溃
        eq("P7b 零异常存活（errors 已记录）", len(adapter.errors) >= 1, True)
        adapter.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P8 优雅退出 sleeping（幂等）────────────────────────────────
def test_p8_shutdown_sleeping() -> None:
    adapter, tmp = new_adapter_dir()
    adapter.initialize(None)
    adapter.update_state(status(CharacterState.EXECUTING))
    time.sleep(0.2)
    adapter.shutdown()
    eq("P8a 退出前状态序列含 working",
       states_of(read_lines(tmp)), ["working", "sleeping"])
    adapter.shutdown()   # 幂等
    eq("P8b 重复 shutdown 不再追加", states_of(read_lines(tmp)),
       ["working", "sleeping"])


# ── P9 真实事件链端到端 ────────────────────────────────────────
def test_p9_end_to_end() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_e2e_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    try:
        store = TaskStore(tmp / "db")
        from src.character.integration import attach_character_runtime
        adapter = CompanionPetAdapter()
        runtime = attach_character_runtime(store, adapters=[adapter])
        store.create(task_id="task_A", conversation_id="", file_id="",
                     goal="g", kind="workflow", status="CREATED",
                     plan={"goal": "g", "steps": []})
        store.add_event("task_A", "task_started", status="RUNNING")
        store.add_event("task_A", "step_needs_confirmation", step_id="s1")
        store.add_event("task_A", "task_confirmed", status="RUNNING")
        store.add_event("task_A", "step_succeeded", step_id="s1")
        store.add_event("task_A", "task_finished", status="COMPLETED")
        time.sleep(0.4)
        lines = read_lines(tmp)
        eq("P9a 端到端落盘序列（thinking→working→attention→working→idle）",
           states_of(lines),
           ["thinking", "working", "attention", "working", "idle"])
        runtime.shutdown()   # 含 adapter.shutdown → sleeping
        eq("P9b 优雅退出 sleeping", states_of(read_lines(tmp))[-1], "sleeping")
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P10 OFFLINE 停止重申 ───────────────────────────────────────
def test_p10_offline_stops_keepalive() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="re0_pet_off_"))
    os.environ["RE0_COMPANION_EVENTS_DIR"] = str(tmp)
    try:
        adapter = CompanionPetAdapter(keepalive_s=1.0)
        adapter.initialize(None)
        adapter.update_state(status(CharacterState.EXECUTING))
        adapter.update_state(status(CharacterState.OFFLINE))   # 无六态对应
        count_after_offline = len(read_lines(tmp))
        time.sleep(2.0)
        eq("P10 OFFLINE 后不再重申", len(read_lines(tmp)), count_after_offline)
        adapter.shutdown()
    finally:
        os.environ.pop("RE0_COMPANION_EVENTS_DIR", None)


# ── P11 映射表完整性 ───────────────────────────────────────────
def test_p11_map_completeness() -> None:
    for st in CharacterState:
        if st is not CharacterState.OFFLINE:
            eq(f"P11 {st.value} 有六态映射", st in SIX_STATE_MAP, True)
    eq("P11 OFFLINE 走 shutdown sleeping 语义", CharacterState.OFFLINE in SIX_STATE_MAP,
       False)
    for word in SIX_STATE_MAP.values():
        eq(f"P11 六态词合法 {word}", word in
           {"idle", "thinking", "working", "attention", "sleeping", "error"}, True)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("test_p"):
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
