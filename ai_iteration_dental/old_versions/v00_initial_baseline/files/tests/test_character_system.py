# -*- coding: utf-8 -*-
"""Character System 第一批：模型 / 协议 / 映射 / Manager 单元测试。

运行：
    cd D:/RE.0_v5_impl && "D:/RE.0/.venv/Scripts/python.exe" tests/test_character_system.py

设计：
  - 自执行脚本（仓库无 pytest / unittest discover 发现 0 用例，见 B006R2-R08）；
  - **全部用例跑完再汇总**，单条失败不中断后续用例；
  - 零数据库、零文件写入、零网络；纯内存；
  - 退出码是唯一机器可判读信号：0=全通过，1=有失败。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.character.event_protocol import (  # noqa: E402
    ALL_EVENTS,
    STEP_EVENTS,
    TASK_EVENTS,
    OTHER_EVENTS,
    dedup_key,
    normalize,
)
from src.character.manager import CharacterManager  # noqa: E402
from src.character.models import (  # noqa: E402
    CharacterCapabilities,
    CharacterEvent,
    CharacterProfile,
    CharacterState,
    CharacterStatus,
)
from src.character.state_mapper import map_event  # noqa: E402
from src.character.adapters.desktop import DesktopCompanionAdapter  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASSED.append(name)
        print(f"  [ok]   {name}")
    else:
        FAILED.append(name)
        print(f"  [FAIL] {name}" + (f"  → {detail}" if detail else ""))


def eq(name: str, actual, expected) -> None:
    check(name, actual == expected, f"实际 {actual!r}，期望 {expected!r}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def ev(event_type: str, **kwargs) -> CharacterEvent:
    base = {"timestamp": "2026-11-07 12:00:00"}
    base.update(kwargs)
    return CharacterEvent(event_type=event_type, **base)


# ══════════════════════════════════════════════════════════════
# T0 独立导入：不得连带重量级依赖
# ══════════════════════════════════════════════════════════════
def test_import_isolation() -> None:
    section("T0 独立导入（纯标准库）")
    heavy_prefix = ("torch", "numpy", "flask", "cv2", "scipy", "requests", "sqlite3")
    loaded = [m for m in sys.modules if m.split(".")[0] in heavy_prefix]
    check("导入 src.character.* 未引入重量级依赖", not loaded, str(loaded[:8]))
    check("ALL_EVENTS 恰好 15 词", len(ALL_EVENTS) == 15, str(len(ALL_EVENTS)))
    eq("TASK_EVENTS 8 词", len(TASK_EVENTS), 8)
    eq("STEP_EVENTS 5 词", len(STEP_EVENTS), 5)
    eq("OTHER_EVENTS 2 词", len(OTHER_EVENTS), 2)


# ══════════════════════════════════════════════════════════════
# T0b 模型
# ══════════════════════════════════════════════════════════════
def test_models() -> None:
    section("T0b 状态模型")
    eq("CharacterState 恰好 10 态", len(list(CharacterState)), 10)
    expected = {
        "IDLE", "LISTENING", "THINKING", "PLANNING", "EXECUTING",
        "WAITING_CONFIRMATION", "COMPLETED", "WARNING", "ERROR", "OFFLINE",
    }
    eq("10 态取值与需求一致", {s.value for s in CharacterState}, expected)

    check("CharacterEvent 不可变（frozen）",
          getattr(CharacterEvent, "__dataclass_params__").frozen, "frozen=False")
    check("CharacterStatus 不可变（frozen）",
          getattr(CharacterStatus, "__dataclass_params__").frozen, "frozen=False")

    status = CharacterStatus()
    eq("默认状态 IDLE", status.state, CharacterState.IDLE)
    eq("默认无任务绑定", status.task_id, "")
    eq("默认未降级", status.is_degraded, False)

    try:
        status.state = CharacterState.ERROR  # type: ignore[misc]
        check("CharacterStatus 拒绝就地修改", False, "赋值成功，说明不是 frozen")
    except Exception:
        check("CharacterStatus 拒绝就地修改", True)

    profile = CharacterProfile()
    eq("默认 profile renderer=workbench", profile.renderer, "workbench")

    caps = CharacterCapabilities()
    eq("默认 probe_result=NONE", caps.probe_result, "NONE")


# ══════════════════════════════════════════════════════════════
# T1~T14 用户指定用例
# ══════════════════════════════════════════════════════════════
def test_manager_user_cases() -> None:
    section("T1 默认待机")
    mgr = CharacterManager()
    eq("T1 新建 manager 状态 IDLE", mgr.current().state, CharacterState.IDLE)
    eq("T1 新建 manager 无任务", mgr.current().task_id, "")
    eq("T1 新建 manager 未降级", mgr.current().is_degraded, False)

    section("T2 / T4 / T5 事件驱动状态")
    mgr.consume(ev("task_created", task_id="t1", event_id="1"))
    eq("T2 task_created → THINKING", mgr.current().state, CharacterState.THINKING)

    mgr.consume(ev("task_started", task_id="t1", event_id="2"))
    eq("T4 task_started → EXECUTING", mgr.current().state, CharacterState.EXECUTING)

    mgr.consume(ev("step_started", task_id="t1", step_id="s1", event_id="3"))
    eq("T5 step_started → EXECUTING", mgr.current().state, CharacterState.EXECUTING)

    mgr.consume(ev("step_succeeded", task_id="t1", step_id="s1", event_id="4"))
    eq("T5 step_succeeded → 保持 EXECUTING", mgr.current().state,
       CharacterState.EXECUTING)

    section("T6 / T7 / T8 终态与等待确认")
    m2 = CharacterManager()
    m2.consume(ev("task_finished", task_id="t2", event_id="1",
                  payload={"status": "COMPLETED"}))
    eq("T6 task_finished(COMPLETED) → COMPLETED", m2.current().state,
       CharacterState.COMPLETED)
    eq("T6 task_status 保留原始词", m2.current().task_status, "COMPLETED")

    m3 = CharacterManager()
    m3.consume(ev("task_failed", task_id="t3", event_id="1",
                  payload={"status": "FAILED"}))
    eq("T7 task_failed → ERROR", m3.current().state, CharacterState.ERROR)

    m4 = CharacterManager()
    m4.consume(ev("task_finished", task_id="t4", event_id="1",
                  payload={"status": "WAITING_FOR_CONFIRMATION"}))
    eq("T8 task_finished(WAITING_FOR_CONFIRMATION) → WAITING_CONFIRMATION",
       m4.current().state, CharacterState.WAITING_CONFIRMATION)
    eq("T8 角色状态与任务状态分离（任务词原样保留）",
       m4.current().task_status, "WAITING_FOR_CONFIRMATION")
    check("T8 角色状态词不等于任务状态词",
          m4.current().state.value != m4.current().task_status,
          f"{m4.current().state.value} vs {m4.current().task_status}")

    section("T9 重复事件幂等")
    m5 = CharacterManager()
    e = ev("task_started", task_id="t5", event_id="dup-1")
    m5.consume(e)
    state_after_first = m5.current().state
    seen_after_first = m5.counters["seen"]
    for _ in range(2):
        m5.consume(e)
    eq("T9 重复 3 次状态不变", m5.current().state, state_after_first)
    eq("T9 _seen 长度不增", m5.counters["seen"], seen_after_first)
    eq("T9 duplicates 计数为 2", m5.counters["duplicates"], 2)
    eq("T9 consumed 计数为 1", m5.counters["consumed"], 1)

    section("T10 未知事件不改变状态、不抛异常")
    m6 = CharacterManager()
    m6.consume(ev("task_started", task_id="t6", event_id="1"))
    before = m6.current().state
    # T10a：diagnostic_write 属于 15 词集合（OTHER_EVENTS），但无映射规则
    try:
        m6.consume(ev("diagnostic_write", task_id="t6", event_id="2",
                      payload={"detail": "手工写入"}))
        raised = False
    except Exception as exc:                      # noqa: BLE001
        raised = True
        print(f"        异常: {exc}")
    check("T10a 集合内无规则事件（diagnostic_write）不抛异常", not raised)
    eq("T10a diagnostic_write 保持状态", m6.current().state, before)
    eq("T10a 集合内事件不计入 unknown", m6.counters["unknown"], 0)

    # T10b：真正集合外的词（模拟第三方/未来事件）
    try:
        m6.consume(ev("vendor_custom_event", task_id="t6", event_id="3"))
        raised = False
    except Exception as exc:                      # noqa: BLE001
        raised = True
        print(f"        异常: {exc}")
    check("T10b 集合外事件不抛异常", not raised)
    eq("T10b 集合外事件保持状态", m6.current().state, before)
    eq("T10b 集合外事件计入 unknown 为 1", m6.counters["unknown"], 1)

    section("T11 缺失 task_id 允许降级")
    m7 = CharacterManager()
    try:
        m7.consume(ev("task_started", task_id="", event_id="1"))
        raised = False
    except Exception:                             # noqa: BLE001
        raised = True
    check("T11 空 task_id 不抛异常", not raised)
    eq("T11 空 task_id 状态仍更新", m7.current().state, CharacterState.EXECUTING)
    eq("T11 空 task_id 保持为空", m7.current().task_id, "")

    section("T12 Desktop Adapter 不可用")
    desktop = DesktopCompanionAdapter()
    caps = desktop.probe()
    eq("T12 probe_result == NONE", caps.probe_result, "NONE")
    eq("T12 can_render=False", caps.can_render, False)
    eq("T12 available 属性为 False", desktop.available, False)
    try:
        desktop.update_state(m7.current())
        desktop.notify("hello")
        desktop.shutdown()
        desktop.shutdown()          # 幂等
        desktop.interact()
        check("T12 全部方法不抛异常（shutdown 可重复调用）", True)
    except Exception as exc:                      # noqa: BLE001
        check("T12 全部方法不抛异常（shutdown 可重复调用）", False, str(exc))

    section("T13 Manager 内部异常隔离")
    import src.character.manager as manager_mod

    original = manager_mod.map_event

    def boom(_event, _current):
        raise RuntimeError("注入的 mapper 故障")

    manager_mod.map_event = boom
    try:
        m8 = CharacterManager()
        try:
            m8.consume(ev("task_started", task_id="t8", event_id="1"))
            raised = False
        except Exception:                         # noqa: BLE001
            raised = True
        check("T13 内部异常不向外抛", not raised)
        eq("T13 降级为 WARNING", m8.current().state, CharacterState.WARNING)
        eq("T13 is_degraded=True", m8.current().is_degraded, True)
        check("T13 记录降级原因",
              "注入的 mapper 故障" in m8.degrade_reason, m8.degrade_reason)
        eq("T13 errors 计数为 1", m8.counters["errors"], 1)
    finally:
        manager_mod.map_event = original

    section("T14 task_rejected → IDLE")
    m9 = CharacterManager()
    m9.consume(ev("task_started", task_id="t9", event_id="1"))
    m9.consume(ev("task_rejected", task_id="t9", event_id="2"))
    eq("T14 task_rejected → IDLE", m9.current().state, CharacterState.IDLE)


# ══════════════════════════════════════════════════════════════
# 表驱动：15 个真实事件词全覆盖
# ══════════════════════════════════════════════════════════════
def test_mapping_table() -> None:
    section("映射表：15 个真实事件词")
    cases = [
        ("task_created", {}, CharacterState.THINKING),
        ("task_started", {}, CharacterState.EXECUTING),
        ("task_confirmed", {}, CharacterState.EXECUTING),
        ("task_finished", {"status": "COMPLETED"}, CharacterState.COMPLETED),
        ("task_failed", {}, CharacterState.ERROR),
        ("task_interrupted", {}, CharacterState.WARNING),
        ("task_cancelled", {}, CharacterState.WARNING),
        ("task_rejected", {}, CharacterState.IDLE),
        ("step_started", {}, CharacterState.EXECUTING),
        ("step_succeeded", {}, CharacterState.EXECUTING),
        ("step_needs_confirmation", {}, CharacterState.WAITING_CONFIRMATION),
        ("step_skipped", {}, CharacterState.EXECUTING),      # 保持当前
        ("step_failed", {}, CharacterState.ERROR),
        ("cancel_requested", {}, CharacterState.WARNING),
        ("diagnostic_write", {}, CharacterState.EXECUTING),  # 未知词保持当前
    ]
    check("覆盖全部 15 个事件词", len(cases) == 15, str(len(cases)))
    check("用例事件词集合 == ALL_EVENTS",
          {c[0] for c in cases} == ALL_EVENTS,
          str({c[0] for c in cases} ^ ALL_EVENTS))

    for event_type, payload, expected in cases:
        current = CharacterState.EXECUTING
        got = map_event(CharacterEvent(event_type=event_type, payload=payload),
                        current)
        eq(f"map_event({event_type}, payload={payload}) → {expected}",
           got, expected)

    section("映射表：task_finished 多义性（本设计最大陷阱）")
    multi = [
        ("COMPLETED", CharacterState.COMPLETED),
        ("WAITING_FOR_CONFIRMATION", CharacterState.WAITING_CONFIRMATION),
        ("FAILED", CharacterState.ERROR),
        ("CANCELLED", CharacterState.WARNING),
        ("INTERRUPTED", CharacterState.WARNING),
        ("RUNNING", CharacterState.EXECUTING),
        ("", CharacterState.EXECUTING),          # status 缺失 → 保持当前
        ("TOTALLY_UNKNOWN", CharacterState.EXECUTING),  # 未知 status → 保持当前
    ]
    for status, expected in multi:
        got = map_event(
            CharacterEvent(event_type="task_finished", payload={"status": status}),
            CharacterState.EXECUTING,
        )
        eq(f"task_finished(status={status!r}) → {expected.value}", got, expected)

    section("映射表：PLANNING 不伪造")
    produced = set()
    for event_type in ALL_EVENTS:
        for status in ("", "COMPLETED", "WAITING_FOR_CONFIRMATION"):
            produced.add(map_event(
                CharacterEvent(event_type=event_type, payload={"status": status}),
                CharacterState.IDLE))
    check("T3 没有任何真实事件产生 PLANNING（如实保留为未实现，B006R2-R09）",
          CharacterState.PLANNING not in produced,
          str([s.value for s in produced if s == CharacterState.PLANNING]))

    section("map_event 入参类型保护")
    try:
        map_event({"event_type": "task_started"}, CharacterState.IDLE)  # type: ignore[arg-type]
        check("map_event 拒绝非 CharacterEvent", False, "未抛 TypeError")
    except TypeError:
        check("map_event 拒绝非 CharacterEvent", True)
    except Exception as exc:                      # noqa: BLE001
        check("map_event 拒绝非 CharacterEvent", False, f"抛了 {type(exc).__name__}")


# ══════════════════════════════════════════════════════════════
# 事件协议：normalize / dedup_key
# ══════════════════════════════════════════════════════════════
def test_event_protocol() -> None:
    section("normalize：task_events 行格式")
    row = {
        "event_id": 42, "task_id": "t1", "ts": "2026-11-07 10:00:00",
        "event_type": "task_finished", "step_id": "", "status": "COMPLETED",
        "detail": "done",
    }
    parsed = normalize(row)
    check("行格式可解析", parsed is not None)
    if parsed:
        eq("event_id 转字符串", parsed.event_id, "42")
        eq("event_type 保留", parsed.event_type, "task_finished")
        eq("payload.status 取自 status 列", parsed.payload.get("status"), "COMPLETED")
        eq("payload.detail 保留", parsed.payload.get("detail"), "done")
        eq("source 默认 task_events", parsed.source, "task_events")

    section("normalize：emit 回调格式（无 event_id）")
    emitted = normalize({"type": "step_started", "step": "s1", "tool": "detect_jaw"})
    check("emit 格式可解析", emitted is not None)
    if emitted:
        eq("type → event_type", emitted.event_type, "step_started")
        eq("step → step_id", emitted.step_id, "s1")
        eq("tool 进入 payload", emitted.payload.get("tool"), "detect_jaw")
        eq("emit 路径无 event_id", emitted.event_id, "")
        check("emit 路径有时间戳兜底", bool(emitted.timestamp), emitted.timestamp)

    section("normalize：结构不可解析才返回 None")
    eq("非 dict → None", normalize("not a dict"), None)      # type: ignore[arg-type]
    eq("None → None", normalize(None), None)                 # type: ignore[arg-type]
    eq("缺 event_type → None", normalize({"task_id": "t1"}), None)
    eq("空 event_type → None", normalize({"event_type": "   "}), None)

    section("normalize：未知事件词不丢弃（裁定见模块 docstring）")
    unknown = normalize({"event_id": 7, "task_id": "t1",
                         "event_type": "diagnostic_write", "status": ""})
    check("diagnostic_write 不返回 None", unknown is not None)
    if unknown:
        eq("未知词原样保留", unknown.event_type, "diagnostic_write")

    section("dedup_key：3 种场景")
    with_id = CharacterEvent(event_type="a", event_id="100", task_id="t")
    eq("场景1 有 event_id 时直接使用", dedup_key(with_id), "100")

    no_id_1 = CharacterEvent(event_type="step_started", task_id="t1",
                             step_id="s1", timestamp="2026-11-07 10:00:00")
    no_id_2 = CharacterEvent(event_type="step_started", task_id="t1",
                             step_id="s1", timestamp="2026-11-07 10:00:00")
    eq("场景2 无 event_id 时内容哈希稳定", dedup_key(no_id_1), dedup_key(no_id_2))
    check("场景2 哈希带 h: 前缀", dedup_key(no_id_1).startswith("h:"),
          dedup_key(no_id_1))

    no_id_3 = CharacterEvent(event_type="step_started", task_id="t1",
                             step_id="s2", timestamp="2026-11-07 10:00:00")
    check("场景3 内容不同则键不同", dedup_key(no_id_1) != dedup_key(no_id_3),
          f"{dedup_key(no_id_1)} vs {dedup_key(no_id_3)}")

    section("dedup_key：emit 路径重复投递可去重（端到端）")
    mgr = CharacterManager()
    raw = {"type": "step_started", "step": "s9", "task_id": "t9"}
    first = normalize(raw, source="agent_emit")
    second = normalize(raw, source="agent_emit")
    check("两次 normalize 均成功", first is not None and second is not None)
    if first and second:
        mgr.consume(first)
        before_state = mgr.current().state
        mgr.consume(second)
        eq("同内容 emit 事件被去重（状态不变）", mgr.current().state, before_state)
        eq("duplicates 计数为 1", mgr.counters["duplicates"], 1)


# ══════════════════════════════════════════════════════════════
# Manager 其他契约
# ══════════════════════════════════════════════════════════════
def test_manager_contracts() -> None:
    section("Manager：max_events 有界 FIFO")
    mgr = CharacterManager(max_events=3)
    for i in range(5):
        mgr.consume(ev("step_started", task_id="t", event_id=str(i + 1)))
    eq("seen 长度被限制在 max_events", mgr.counters["seen"], 3)

    section("Manager：bind / unbind / offline / reset")
    mgr2 = CharacterManager()
    mgr2.bind_task("task-abc", "RUNNING")
    eq("bind_task 写入 task_id", mgr2.current().task_id, "task-abc")
    eq("bind_task 写入 task_status", mgr2.current().task_status, "RUNNING")
    mgr2.unbind()
    eq("unbind 清空 task_id", mgr2.current().task_id, "")
    eq("unbind 不回退角色状态", mgr2.current().state, CharacterState.IDLE)

    mgr2.offline("数据源不可用")
    eq("offline → OFFLINE", mgr2.current().state, CharacterState.OFFLINE)
    eq("offline 置 is_degraded", mgr2.current().is_degraded, True)

    mgr2.consume(ev("task_started", task_id="t", event_id="1"))
    mgr2.reset()
    eq("reset 回到 IDLE", mgr2.current().state, CharacterState.IDLE)
    eq("reset 清空 counters", mgr2.counters["consumed"], 0)
    eq("reset 清空 seen", mgr2.counters["seen"], 0)

    section("Manager：snapshot 结构")
    mgr3 = CharacterManager()
    mgr3.consume(ev("task_started", task_id="tk", event_id="1",
                    payload={"status": "RUNNING"}))
    snap = mgr3.snapshot()
    for key in ("state", "task_id", "task_status", "updated_at",
                "last_event_id", "is_degraded", "degrade_reason",
                "profile", "counters"):
        check(f"snapshot 含键 {key}", key in snap, str(list(snap)))
    eq("snapshot.state 为字符串", snap["state"], "EXECUTING")
    eq("snapshot.profile 是 dict", isinstance(snap["profile"], dict), True)

    section("Manager：consume_many")
    mgr4 = CharacterManager()
    events = [
        normalize({"event_id": i, "task_id": "t", "ts": "2026-11-07 10:00:00",
                   "event_type": et, "status": st})
        for i, (et, st) in enumerate([
            ("task_created", "CREATED"),
            ("task_started", "RUNNING"),
            ("task_finished", "WAITING_FOR_CONFIRMATION"),
        ], start=1)
    ]
    events = [e for e in events if e is not None]
    eq("consume_many 输入 3 条", len(events), 3)
    final = mgr4.consume_many(events)
    eq("consume_many 终态 WAITING_CONFIRMATION", final.state,
       CharacterState.WAITING_CONFIRMATION)
    eq("consume_many 消费计数为 3", mgr4.counters["consumed"], 3)

    section("Manager：consume_many 遇 None 不崩")
    try:
        mgr4.consume_many([])
        mgr4.consume_many(None)               # type: ignore[arg-type]
        check("空列表 / None 不抛异常", True)
    except Exception as exc:                  # noqa: BLE001
        check("空列表 / None 不抛异常", False, str(exc))


# ══════════════════════════════════════════════════════════════
def main() -> int:
    print("=" * 66)
    print("Character System 第一批单元测试")
    print("worktree:", ROOT)
    print("python  :", sys.version.split()[0])
    print("=" * 66)

    test_import_isolation()
    test_models()
    test_manager_user_cases()
    test_mapping_table()
    test_event_protocol()
    test_manager_contracts()

    total = len(PASSED) + len(FAILED)
    print("\n" + "=" * 66)
    print(f"passed: {len(PASSED)}   failed: {len(FAILED)}   total: {total}")
    if FAILED:
        print("失败用例：")
        for name in FAILED:
            print("  -", name)
    print("=" * 66)
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
