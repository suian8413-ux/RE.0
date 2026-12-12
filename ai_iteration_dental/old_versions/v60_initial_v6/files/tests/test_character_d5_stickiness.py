# -*- coding: utf-8 -*-
"""D5 粘性规则测试矩阵（RE0-CHARACTER-MIGRATION-001 M2）。

运行：
    cd <迁移 worktree> && "D:/RE.0/.venv/Scripts/python.exe" tests/test_character_d5_stickiness.py

覆盖 mission M2 要求的 15 类场景（含多任务隔离与并发），全部基于真实 15 事件词，
不伪造协议外事件。自执行脚本，风格与 test_character_system.py 一致：
全部用例跑完再汇总，退出码 0=全通过 / 1=有失败。

与真实协议的两处对齐说明（mission M2 允许"场景与真实协议不相容时说明原因"）：
- "等待确认后收到 idle 不能覆盖"：15 词协议中产生 IDLE 的唯一事件是 task_rejected，
  它本身就是权威离开事件（mission §5.3 表中 confirmation_rejected 的真实词）。
  不存在"普通 idle 事件"，故本矩阵以 D5-06（合法拒绝退出）承载该语义，
  不伪造 idle 事件。
- "等待确认后收到 keepalive 不能改变"：keepalive 属未来 P3 Writer/Adapter 层
  机制（P1 已裁定），不进入 CharacterManager 事件协议，故无对应用例；
  Manager 对协议外未知词的行为由 D5-04（vendor_custom_event 保持等待）覆盖。
"""
from __future__ import annotations

import itertools
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.character.manager import CharacterManager  # noqa: E402
from src.character.models import CharacterEvent, CharacterState  # noqa: E402

_results: list[tuple[str, bool, str]] = []


def eq(name: str, actual, expected) -> None:
    ok = actual == expected
    _results.append((name, ok, "" if ok else f"actual={actual!r} expected={expected!r}"))


# 事件序号：itertools.count 原子递增（F12 修复：4 线程并发下 += 1 存在丢失更新）
_event_seq = itertools.count(1)


def ev(event_type: str, task_id: str = "task_A", *, step_id: str = "",
       status: str = "", detail: str = "") -> CharacterEvent:
    return CharacterEvent(
        event_type=event_type, timestamp="2026-11-08 00:00:00",
        event_id=f"evt_{next(_event_seq):05d}_{event_type}_{task_id}",
        task_id=task_id, step_id=step_id, payload={"status": status} if status else {},
    )


def enter_waiting(mgr: CharacterManager, task_id: str = "task_A") -> None:
    """标准进入等待态：task_created → task_started → step_needs_confirmation。"""
    mgr.consume(ev("task_created", task_id))
    mgr.consume(ev("task_started", task_id, status="RUNNING"))
    mgr.consume(ev("step_needs_confirmation", task_id, step_id="step_seg"))


# ── D5-01 正常进入 WAITING_CONFIRMATION ─────────────────────────
def test_d5_01_enter() -> None:
    m = CharacterManager()
    enter_waiting(m)
    eq("D5-01 进入等待态", m.current().state, CharacterState.WAITING_CONFIRMATION)
    eq("D5-01 protected 未计数（进入路径正常映射）", m.counters["protected"], 0)
    eq("D5-01 task_id 已绑定为等待任务", m.current().task_id, "task_A")
    eq("D5-01 task_status 保留原词", m.current().task_status, "RUNNING")


# ── D5-02 thinking（task_created，他任务）不覆盖 ────────────────
def test_d5_02_thinking_not_override() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("task_created", "task_B"))
    eq("D5-02 他任务 task_created 不覆盖等待", m.current().state,
       CharacterState.WAITING_CONFIRMATION)
    eq("D5-02 protected 计数 1", m.counters["protected"], 1)
    eq("D5-02 展示任务不被噪声改绑", m.current().task_id, "task_A")


# ── D5-03 working（同任务迟到 step_started / 他任务 step_started）不覆盖 ──
def test_d5_03_working_not_override() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("step_started", "task_A", step_id="step_render"))
    m.consume(ev("step_started", "task_B", step_id="step_x"))
    eq("D5-03 step_started 不覆盖等待", m.current().state,
       CharacterState.WAITING_CONFIRMATION)
    eq("D5-03 protected 计数 2", m.counters["protected"], 2)


# ── D5-04 其余过程事件与未知词不覆盖 ────────────────────────────
def test_d5_04_misc_not_override() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("step_succeeded", "task_A", step_id="step_seg"))
    m.consume(ev("step_skipped", "task_A", step_id="step_s2"))
    m.consume(ev("task_started", "task_B", status="RUNNING"))
    m.consume(CharacterEvent(event_type="vendor_custom_event", timestamp="t",
                             event_id="evt_vendor", task_id="task_B"))
    eq("D5-04 过程/未知事件不覆盖等待", m.current().state,
       CharacterState.WAITING_CONFIRMATION)
    eq("D5-04 protected 计数 4", m.counters["protected"], 4)
    eq("D5-04 unknown 计数 1（vendor 词）", m.counters["unknown"], 1)


# ── D5-05 合法确认退出（confirmation_approved 的真实词）─────────
def test_d5_05_confirmed_leave() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("task_confirmed", "task_A"))
    eq("D5-05 task_confirmed → EXECUTING", m.current().state,
       CharacterState.EXECUTING)
    # task_status 保留最后已知状态词（既有 T8 语义：task_status 与 state 分离，
    # 确认事件本身不携带新 status 时不清洗旧词——与真实 service.add_event 一致，
    # 真实确认事件会携带 status，由 _apply 正常更新）。
    eq("D5-05 task_status 保留原词（既有语义）", m.current().task_status, "RUNNING")


# ── D5-06 合法拒绝退出（confirmation_rejected 的真实词；即"普通 idle"的唯一来源）──
def test_d5_06_rejected_leave() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("task_rejected", "task_A"))
    eq("D5-06 task_rejected → IDLE", m.current().state, CharacterState.IDLE)


# ── D5-07 失败退出 ──────────────────────────────────────────────
def test_d5_07_failed_leave() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("task_failed", "task_A", status="FAILED", detail="boom"))
    eq("D5-07 task_failed → ERROR", m.current().state, CharacterState.ERROR)


# ── D5-08 取消：请求不离开、终态离开 ────────────────────────────
def test_d5_08_cancel_semantics() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("cancel_requested", "task_A"))
    eq("D5-08a cancel_requested 只是请求，保持等待", m.current().state,
       CharacterState.WAITING_CONFIRMATION)
    m.consume(ev("task_cancelled", "task_A", status="CANCELLED"))
    eq("D5-08b task_cancelled → WARNING", m.current().state, CharacterState.WARNING)


# ── D5-09 中断退出 ──────────────────────────────────────────────
def test_d5_09_interrupted_leave() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("task_interrupted", "task_A", status="INTERRUPTED"))
    eq("D5-09 task_interrupted → WARNING", m.current().state, CharacterState.WARNING)


# ── D5-10 完成语义：终态离开 / 非终态保持 ───────────────────────
def test_d5_10_finished_status_matrix() -> None:
    m1 = CharacterManager()
    enter_waiting(m1)
    m1.consume(ev("task_finished", "task_A", status="COMPLETED"))
    eq("D5-10a task_finished(COMPLETED) → COMPLETED", m1.current().state,
       CharacterState.COMPLETED)

    m2 = CharacterManager()
    enter_waiting(m2)
    m2.consume(ev("task_finished", "task_A", status="WAITING_FOR_CONFIRMATION"))
    eq("D5-10b task_finished(WAITING_*) 保持等待", m2.current().state,
       CharacterState.WAITING_CONFIRMATION)

    m3 = CharacterManager()
    enter_waiting(m3)
    m3.consume(ev("task_finished", "task_A", status="RUNNING"))
    eq("D5-10c task_finished(RUNNING) 不构成离开", m3.current().state,
       CharacterState.WAITING_CONFIRMATION)

    m4 = CharacterManager()
    enter_waiting(m4)
    m4.consume(ev("task_finished", "task_A", status=""))
    eq("D5-10d task_finished(status 缺失) 不构成离开（不猜测）",
       m4.current().state, CharacterState.WAITING_CONFIRMATION)

    # F1 修复的端到端复现（对抗审查给出的事件序列）：REJECTED 必须真正离开
    m5 = CharacterManager()
    enter_waiting(m5)
    m5.consume(ev("task_finished", "task_A", status="REJECTED"))
    eq("D5-10e task_finished(REJECTED) → IDLE（拒绝不得被静默吞掉）",
       m5.current().state, CharacterState.IDLE)


# ── D5-11 重复事件处理 ──────────────────────────────────────────
def test_d5_11_duplicates() -> None:
    m = CharacterManager()
    enter_waiting(m)
    before = m.counters["consumed"]
    same_event = ev("step_needs_confirmation", "task_A", step_id="step_seg")
    m.consume(same_event)          # 第 1 次：新 event_id → 被等待态吸收（protected，非重复）
    m.consume(same_event)          # 第 2 次：同一 event_id → 去重命中
    eq("D5-11 consumed 不增（吸收与去重都不推进）", m.counters["consumed"], before)
    eq("D5-11 duplicates 计数 1", m.counters["duplicates"], 1)
    eq("D5-11 吸收路径 protected 恰 +1（enter_waiting 时为 0）",
       m.counters["protected"], 1)
    eq("D5-11 状态保持等待", m.current().state, CharacterState.WAITING_CONFIRMATION)


# ── D5-12 乱序：迟到旧事件不改变权威状态 ────────────────────────
def test_d5_12_out_of_order() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("task_confirmed", "task_A"))
    eq("D5-12a 确认后进入 EXECUTING", m.current().state, CharacterState.EXECUTING)
    # 迟到的旧 task_created（确认前的历史事件重复到达，event_id 不同 → 非重复）
    m.consume(ev("task_created", "task_A"))
    eq("D5-12b 迟到旧事件在非等待态按正常映射（THINKING）", m.current().state,
       CharacterState.THINKING)
    # 说明：若迟到的旧 waiting 事件（step_needs_confirmation）在确认后到达，
    # 会重新进入等待——这是"无时钟层"协议的固有语义；事件级过期过滤由
    # P3 Aggregator 的 seq 机制承担，Manager 不引入时钟（保持纯事件驱动）。
    # 该边界已在 character_state_transition.md 登记为已知边界 B-M2-01。


# ── D5-13 多任务隔离与聚合 ──────────────────────────────────────
def test_d5_13_multi_task() -> None:
    m = CharacterManager()
    enter_waiting(m, "task_A")
    m.consume(ev("task_started", "task_B", status="RUNNING"))
    eq("D5-13a B 开工不覆盖 A 的等待", m.current().state,
       CharacterState.WAITING_CONFIRMATION)
    m.consume(ev("step_needs_confirmation", "task_B", step_id="step_b1"))
    eq("D5-13b B 也进入等待", m.current().state, CharacterState.WAITING_CONFIRMATION)
    m.consume(ev("task_confirmed", "task_A"))
    eq("D5-13c A 确认但 B 仍在等待 → 维持等待", m.current().state,
       CharacterState.WAITING_CONFIRMATION)
    m.consume(ev("task_failed", "task_B", status="FAILED"))
    eq("D5-13d B 失败（最后等待者离开）→ ERROR", m.current().state,
       CharacterState.ERROR)


# ── D5-14 并发安全 ──────────────────────────────────────────────
def test_d5_14_concurrency() -> None:
    m = CharacterManager()
    errors: list[str] = []

    def worker(worker_id: int) -> None:
        try:
            for i in range(50):
                tid = f"task_{worker_id}"
                m.consume(ev("task_created", tid))
                m.consume(ev("step_needs_confirmation", tid, step_id=f"s{i}"))
                m.consume(ev("task_confirmed", tid))
                m.consume(ev("task_finished", tid, status="COMPLETED"))
        except Exception as exc:  # pragma: no cover - 断言用
            errors.append(repr(exc))

    threads = [threading.Thread(target=worker, args=(w,)) for w in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    eq("D5-14 并发消费零异常", errors, [])
    eq("D5-14 并发零降级", m.current().is_degraded, False)
    eq("D5-14 并发零内部错误", m.counters["errors"], 0)
    # 并发交错下各任务可能处于不同进度（终态断言不确定，属协议固有）；
    # 确定性不变式：并发结束后，用权威事件逐任务收敛，系统必须到达一致终态。
    for w in range(4):
        m.consume(ev("task_confirmed", f"task_{w}"))
        m.consume(ev("task_finished", f"task_{w}", status="COMPLETED"))
    eq("D5-14 权威收敛后到达 COMPLETED", m.current().state,
       CharacterState.COMPLETED)


# ── D5-15 offline / reset 清空等待登记 ──────────────────────────
def test_d5_15_offline_reset() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.offline("probe failed")
    eq("D5-15a offline → OFFLINE", m.current().state, CharacterState.OFFLINE)
    m.reset()
    m.consume(ev("task_created", "task_C"))
    eq("D5-15b reset 后正常映射（不被残留等待保护）", m.current().state,
       CharacterState.THINKING)


# ── D5-16 无 task_id 事件的全局语义 ─────────────────────────────
def test_d5_16_no_task_id() -> None:
    m = CharacterManager()
    enter_waiting(m)
    m.consume(ev("task_created", ""))               # 无归属过程事件：受保护
    eq("D5-16a 无 task_id 过程事件不覆盖等待", m.current().state,
       CharacterState.WAITING_CONFIRMATION)
    m.consume(ev("task_confirmed", ""))             # 无归属权威事件：保守清空并放行
    eq("D5-16b 无 task_id 权威事件放行", m.current().state, CharacterState.EXECUTING)


# ── D5-17 协议双表一致性守卫（F1 修复的永久护栏）────────────────
def test_d5_17_protocol_consistency() -> None:
    from src.character.state_mapper import TASK_FINISHED_STATUS_MAP
    # manager 认定的"权威终态离开"必须在 state_mapper 里有落点，
    # 否则粘性放行后 map_event 落回 current，被 _apply 重新登记——拒绝被吞。
    missing = [s for s in CharacterManager._WAITING_TERMINAL_STATUS
               if s not in TASK_FINISHED_STATUS_MAP]
    eq("D5-17 等待终态集合 ⊆ task_finished 状态映射表", missing, [])
    # 单点复核（F1 的具体案例）：REJECTED 必须落到 IDLE
    eq("D5-17b task_finished(REJECTED) → IDLE（与 task_rejected 同语义）",
       TASK_FINISHED_STATUS_MAP.get("REJECTED"), CharacterState.IDLE)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("test_d5_"):
            try:
                fn()
            except Exception as exc:  # 用例自身崩溃=失败，不中断后续用例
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
