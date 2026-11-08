# -*- coding: utf-8 -*-
"""M3 集成测试：TaskStore 真实事件流 → CharacterRuntime → CharacterManager。

运行：
    cd <迁移 worktree> && "D:/RE.0/.venv/Scripts/python.exe" tests/test_character_integration.py

要点：
  - 使用**真实 TaskStore**（临时目录 SQLite，不碰生产数据）——验证的是真实
    事件出口（add_event post-commit 通知），不是 mock 回调；
  - 覆盖：生命周期（attach/detach/shutdown 幂等）、异常隔离（毒监听器/毒
    Adapter）、D5 粘性经真实事件流生效、多任务聚合、字段缺失容忍。
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent.context.store import TaskStore  # noqa: E402
from src.character.adapters.workbench import WorkbenchCharacterAdapter  # noqa: E402
from src.character.integration import CharacterRuntime, attach_character_runtime  # noqa: E402
from src.character.manager import CharacterManager  # noqa: E402
from src.character.models import CharacterEvent, CharacterState  # noqa: E402

_results: list[tuple[str, bool, str]] = []


def eq(name: str, actual, expected) -> None:
    ok = actual == expected
    _results.append((name, ok, "" if ok else f"actual={actual!r} expected={expected!r}"))


class _PoisonListener:
    """毒监听器：回调必抛——验证 TaskStore 通知旁路的隔离性。"""

    def __call__(self, record: dict) -> None:
        raise RuntimeError("poison listener")


class _PoisonAdapter:
    """毒 Adapter：update_state 必抛——验证广播异常只计数不外溢。"""

    def initialize(self, profile):
        return None

    def update_state(self, status):
        raise RuntimeError("poison adapter")

    def notify(self, message, level="info"):
        pass

    def interact(self):
        return None

    def probe(self):
        return None

    def shutdown(self):
        pass


def new_store() -> tuple[TaskStore, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="re0_char_it_"))
    return TaskStore(tmp), tmp


def make_task(store: TaskStore, task_id: str = "task_A") -> None:
    store.create(task_id=task_id, conversation_id="", file_id="",
                 goal="g", kind="workflow", status="CREATED",
                 plan={"goal": "g", "steps": []})


def run_flow(store: TaskStore, task_id: str = "task_A") -> None:
    """标准业务事件序列：创建→开始→等确认→确认→成功。"""
    make_task(store, task_id)  # task_created
    store.add_event(task_id, "task_started", status="RUNNING")
    store.add_event(task_id, "step_started", step_id="step_seg")
    store.add_event(task_id, "step_needs_confirmation", step_id="step_seg")
    store.add_event(task_id, "task_confirmed", status="RUNNING")
    store.add_event(task_id, "step_succeeded", step_id="step_seg")
    store.add_event(task_id, "task_finished", status="COMPLETED")


# ── I-1 真实事件流驱动状态机 ────────────────────────────────────
def test_i1_real_flow() -> None:
    store, _ = new_store()
    runtime = attach_character_runtime(store)
    try:
        eq("I-1a 初始 IDLE", runtime.manager.current().state, CharacterState.IDLE)
        run_flow(store)
        snap = runtime.snapshot()
        eq("I-1b 终态 COMPLETED（真实 store 事件驱动）",
           snap["state"], "COMPLETED")
        eq("I-1c runtime consumed 计数 = 7（created + 6 个显式事件）",
           snap["runtime_counters"]["consumed"], 7)
        eq("I-1d attached", snap["attached"], True)
        eq("I-1e 零错误零丢弃", (snap["runtime_counters"]["errors"],
                                 snap["runtime_counters"]["dropped"]), (0, 0))
        eq("I-1f 任务事实源不受影响（事件行数守恒）",
           len(store.events("task_A")), 7)
    finally:
        runtime.shutdown()


# ── I-2 D5 粘性经真实事件流生效 ─────────────────────────────────
def test_i2_d5_through_store() -> None:
    store, _ = new_store()
    runtime = attach_character_runtime(store)
    try:
        make_task(store, "task_A")
        store.add_event("task_A", "task_started", status="RUNNING")
        store.add_event("task_A", "step_needs_confirmation", step_id="s1")
        eq("I-2a 进入等待", runtime.manager.current().state,
           CharacterState.WAITING_CONFIRMATION)
        store.add_event("task_A", "step_started", step_id="s_noise")
        eq("I-2b 噪声 step_started 不覆盖等待（真实流验证）",
           runtime.manager.current().state, CharacterState.WAITING_CONFIRMATION)
        store.add_event("task_A", "task_confirmed", status="RUNNING")
        eq("I-2c 权威确认放行", runtime.manager.current().state,
           CharacterState.EXECUTING)
    finally:
        runtime.shutdown()


# ── I-3 监听器异常隔离（毒监听器 + 正常运行时并存）───────────────
def test_i3_poison_listener_isolation() -> None:
    store, _ = new_store()
    poison = _PoisonListener()
    store.add_event_listener(poison)
    runtime = attach_character_runtime(store)
    try:
        make_task(store, "task_A")
        eq("I-3a 毒监听器不阻断写库（事件已落库）",
           len(store.events("task_A")), 1)
        store.add_event("task_A", "task_started", status="RUNNING")
        eq("I-3b Character 仍正常消费", runtime.manager.current().state,
           CharacterState.EXECUTING)
        eq("I-3c runtime 零错误", runtime.snapshot()["runtime_counters"]["errors"], 0)
    finally:
        runtime.shutdown()


# ── I-4 重复 attach 幂等 ────────────────────────────────────────
def test_i4_attach_idempotent() -> None:
    store, _ = new_store()
    runtime = CharacterRuntime()
    ok_first = store.add_event_listener(runtime._on_event)  # 直接注册用于对照
    store.remove_event_listener(runtime._on_event)
    runtime.attach(store)
    runtime.attach(store)  # 重复挂接（F6：必须断言未发生双重注册）
    try:
        make_task(store, "task_A")
        eq("I-4a 重复 attach 只消费一次", runtime.snapshot()["runtime_counters"]["consumed"], 1)
        eq("I-4b 双重注册未发生（零重复事件）",
           runtime.manager.counters["duplicates"], 0)
        eq("I-4c 对照：首挂返回 True（监听器注册机制本身工作）", ok_first, True)
    finally:
        runtime.shutdown()


# ── I-5 shutdown 生命周期 ───────────────────────────────────────
def test_i5_shutdown() -> None:
    store, _ = new_store()
    adapter = WorkbenchCharacterAdapter()
    runtime = attach_character_runtime(store, adapters=[adapter])
    run_flow(store)
    runtime.shutdown()
    counters_after = dict(runtime.snapshot()["runtime_counters"])
    eq("I-5a shutdown 后 attached=False", runtime.snapshot()["attached"], False)
    store.add_event("task_A", "task_started", status="RUNNING")  # 不应再喂给 runtime
    eq("I-5b shutdown 后不再消费", runtime.snapshot()["runtime_counters"]["consumed"],
       counters_after["consumed"])
    runtime.shutdown()  # 幂等（F10：二次 shutdown 后状态必须稳定不变）
    snap2 = runtime.snapshot()
    eq("I-5c 二次 shutdown 后计数/挂接态稳定",
       (snap2["runtime_counters"]["consumed"], snap2["attached"]),
       (counters_after["consumed"], False))


# ── I-6 未知事件词经真实流被吸收 ────────────────────────────────
def test_i6_unknown_event() -> None:
    store, _ = new_store()
    runtime = attach_character_runtime(store)
    try:
        make_task(store, "task_A")   # task_created → THINKING
        store.add_event("task_A", "vendor_custom_event", detail="x")
        snap = runtime.snapshot()
        eq("I-6a 未知词不推进状态（保持 task_created 的 THINKING）",
           snap["state"], "THINKING")
        eq("I-6b manager unknown 计数 1", snap["counters"]["unknown"], 1)
        eq("I-6c runtime 无错误", snap["runtime_counters"]["errors"], 0)
    finally:
        runtime.shutdown()


# ── I-7 结构坏行被丢弃 ──────────────────────────────────────────
def test_i7_malformed_dropped() -> None:
    store, _ = new_store()
    runtime = attach_character_runtime(store)
    try:
        # 直接触发运行时回调（模拟结构坏行：无 event_type）
        runtime._on_event({"task_id": "t", "ts": "2026-11-08 00:00:00"})
        snap = runtime.snapshot()
        eq("I-7 结构坏行 dropped+1 且零异常",
           (snap["runtime_counters"]["dropped"], snap["runtime_counters"]["errors"]),
           (1, 0))
    finally:
        runtime.shutdown()


# ── I-8 Adapter 异常隔离 ────────────────────────────────────────
def test_i8_poison_adapter() -> None:
    store, _ = new_store()
    runtime = attach_character_runtime(store, adapters=[_PoisonAdapter()])
    try:
        make_task(store, "task_A")
        store.add_event("task_A", "task_started", status="RUNNING")
        snap = runtime.snapshot()
        eq("I-8a 毒 Adapter 每次广播只计错误（created+started 共 2 次）",
           snap["runtime_counters"]["errors"], 2)
        eq("I-8b 状态机不受影响", snap["state"], "EXECUTING")
        eq("I-8c 事件流不受影响", len(store.events("task_A")), 2)
    finally:
        runtime.shutdown()


# ── I-9 多任务等待聚合（真实流）─────────────────────────────────
def test_i9_multi_task_aggregation() -> None:
    store, _ = new_store()
    runtime = attach_character_runtime(store)
    try:
        make_task(store, "task_A")
        store.add_event("task_A", "task_started", status="RUNNING")
        store.add_event("task_A", "step_needs_confirmation", step_id="s1")
        make_task(store, "task_B")
        store.add_event("task_B", "task_started", status="RUNNING")
        eq("I-9a B 开工不覆盖 A 等待", runtime.manager.current().state,
           CharacterState.WAITING_CONFIRMATION)
        store.add_event("task_B", "step_needs_confirmation", step_id="s2")
        store.add_event("task_A", "task_confirmed", status="RUNNING")
        eq("I-9b A 确认但 B 仍等待 → 维持", runtime.manager.current().state,
           CharacterState.WAITING_CONFIRMATION)
        store.add_event("task_B", "task_failed", status="FAILED")
        eq("I-9c B 失败（最后等待者离开）→ ERROR",
           runtime.manager.current().state, CharacterState.ERROR)
    finally:
        runtime.shutdown()


# ── I-10 Workbench Adapter 快照联动（nav/notifications 真实值）──
def test_i10_workbench_adapter_snapshot() -> None:
    store, _ = new_store()
    adapter = WorkbenchCharacterAdapter()
    runtime = attach_character_runtime(store, adapters=[adapter])
    try:
        make_task(store, "task_A")
        store.add_event("task_A", "task_started", status="RUNNING")
        snap = adapter.snapshot()
        eq("I-10a Adapter 快照状态 EXECUTING", snap["state"], "EXECUTING")
        eq("I-10b nav 深链携带 task_id", snap["nav"],
           "/v5/pages/workbench.html?task=task_A")
        eq("I-10c 快照任务绑定", snap["task_id"], "task_A")
    finally:
        runtime.shutdown()


# ── I-11 重启恢复：attach 自动 resync（Phase 6 链路 10）─────────
def test_i11_resync_on_attach() -> None:
    store, _ = new_store()
    # 预置真实任务事实源：1 等待确认 + 1 运行中 + 1 已完成（终态不重演）
    make_task(store, "task_W")
    store.add_event("task_W", "task_started", status="RUNNING")
    store.update("task_W", status="WAITING_FOR_CONFIRMATION")
    make_task(store, "task_R")
    store.add_event("task_R", "task_started", status="RUNNING")
    make_task(store, "task_D")
    store.update("task_D", status="COMPLETED")

    # 模拟进程重启：全新 runtime 挂接既有事实源
    runtime = CharacterRuntime()
    runtime.attach(store)          # 默认 resync=True
    try:
        snap = runtime.snapshot()
        eq("I-11a 重启后聚合态=等待确认（等待任务主导）",
           snap["state"], "WAITING_CONFIRMATION")
        eq("I-11b 等待集合含 task_W", "task_W" in
           [str(t) for t in _waiting_ids(runtime)], True)
        # 幂等：重复 resync 不重复推进（稳定 event_id 去重）
        before = runtime.manager.counters["consumed"]
        runtime.resync(store)
        eq("I-11c 重复 resync 幂等（dedup 生效）",
           runtime.manager.counters["consumed"], before)
        # 收敛：等待任务确认后回到运行任务执行态
        store.add_event("task_W", "task_confirmed", status="RUNNING")
        eq("I-11d 权威事件可正常收敛", runtime.manager.current().state,
           CharacterState.EXECUTING)
    finally:
        runtime.shutdown()


def _waiting_ids(runtime) -> set:
    """读取 manager 私有等待集合（测试观测用）。"""
    with runtime.manager._lock:
        return set(runtime.manager._waiting)


# ── I-12 resync 覆盖 WAITING_FOR_INPUT（审查 F-N1 阻塞项回归）──
def test_i12_resync_waiting_for_input() -> None:
    store, _ = new_store()
    make_task(store, "task_I")
    store.update("task_I", status="WAITING_FOR_INPUT")  # service 真实落库状态词
    runtime = CharacterRuntime()
    runtime.attach(store)
    try:
        eq("I-12a 重启后 WAITING_FOR_INPUT 任务恢复等待态",
           runtime.manager.current().state, CharacterState.WAITING_CONFIRMATION)
        eq("I-12b task_status 显示与 DB 一致（F-N11）",
           runtime.manager.current().task_status, "WAITING_FOR_CONFIRMATION")
        replayed = runtime.resync(store)
        eq("I-12c 重复 resync 返回 0（F-N3：dedup 不计重演）", replayed, 0)
    finally:
        runtime.shutdown()


# ── I-13 换 store 重挂：旧等待登记作废（审查 F-N8）──────────────
def test_i13_store_switch_resets() -> None:
    store1, _ = new_store()
    make_task(store1, "task_X")
    store1.add_event("task_X", "task_started", status="RUNNING")
    store1.update("task_X", status="RUNNING")
    store1.add_event("task_X", "step_needs_confirmation", step_id="s1")
    store1.update("task_X", status="WAITING_FOR_CONFIRMATION")
    runtime = CharacterRuntime()
    runtime.attach(store1)           # 首次 attach 即 resync → 等待态成立
    eq("I-13a store1 上进入等待（resync 重演 WAITING）",
       runtime.manager.current().state, CharacterState.WAITING_CONFIRMATION)
    store2, _ = new_store()          # 干净事实源，无任何等待任务
    runtime.attach(store2)           # 跨源重挂 → manager.reset + resync
    try:
        make_task(store2, "task_Y")
        eq("I-13b 换源后 reset，旧等待不再锁死", runtime.manager.current().state,
           CharacterState.THINKING)
        store2.add_event("task_Y", "task_confirmed", status="RUNNING")
        eq("I-13c store2 权威事件正常生效（不被幽灵等待吸收）",
           runtime.manager.current().state, CharacterState.EXECUTING)
    finally:
        runtime.shutdown()


# ── I-14 多任务吸收权威事件时展示绑定切到剩余等待者（审查 F-N10）─
def test_i14_display_rebind() -> None:
    m = CharacterManager()
    m.consume(CharacterEvent(event_type="task_created", timestamp="t",
                             event_id="e1", task_id="task_A"))
    m.consume(CharacterEvent(event_type="step_needs_confirmation", timestamp="t",
                             event_id="e2", task_id="task_A", step_id="s1"))
    m.consume(CharacterEvent(event_type="task_created", timestamp="t",
                             event_id="e3", task_id="task_B"))
    m.consume(CharacterEvent(event_type="step_needs_confirmation", timestamp="t",
                             event_id="e4", task_id="task_B", step_id="s2"))
    m.consume(CharacterEvent(event_type="task_confirmed", timestamp="t",
                             event_id="e5", task_id="task_A"))
    st = m.current()
    eq("I-14a A 确认被吸收（B 仍等待）", st.state, CharacterState.WAITING_CONFIRMATION)
    eq("I-14b 展示绑定切到剩余等待者 B（nav 深链不指向旧任务）",
       st.task_id, "task_B")
    eq("I-14c 绑定状态词与等待语义一致", st.task_status, "WAITING_FOR_CONFIRMATION")


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("test_i"):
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
