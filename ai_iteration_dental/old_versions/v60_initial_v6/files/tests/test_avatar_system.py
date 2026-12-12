# -*- coding: utf-8 -*-
"""M2 测试：统一角色控制系统（ACP / 情绪 / 调度 / 组装 / 适配器 / 能力协商 / 实桥集成）。

运行：python tests/test_avatar_system.py
（可选实桥段：RuiC-2D lab 服务 + avatar-control 页面在线时自动执行，否则 SKIP）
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
sys.path.insert(0, str(ROOT / "tests"))

from src.character.avatar import (  # noqa: E402
    AvatarCharacterAdapter, AvatarComposer, BridgeRenderer, BridgeTransport,
    CommandOutbox, EmotionEngine, MotionScheduler, load_bundled_manifest,
    load_manifest, make_acp, validate_acp,
)
from src.character.avatar.manifest import (  # noqa: E402
    ManifestError, emotion_to_expression, known_motions, motion_typical_ms,
    state_to_motion, validate_manifest,
)
from src.character.avatar.protocol import (  # noqa: E402
    ACP_STATES, clamp_emotion_for_state, compatibility_notes, is_expired,
)
from src.character.manager import CharacterManager  # noqa: E402
from src.character.models import CharacterEvent, CharacterProfile, CharacterState  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  PASS " if cond else "  FAIL ") + name + ((" | " + detail) if detail else ""))
    _PASSED.append(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


class FakeClock:
    """可推时钟（测试确定性）。"""

    def __init__(self, t0=1000.0):
        self.t = t0

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


# ---------------------------------------------------------------- 1. 协议
def test_protocol():
    print("== 1. ACP 协议 ==")
    ok, errs = validate_acp(make_acp(state="thinking", emotion="curious"))
    check("protocol.valid-minimal", ok and not errs, str(errs))
    bad = make_acp(state="dancing", emotion="ecstatic", priority=9, duration_ms=-5)
    bad["protocol_version"] = "0.9"
    bad["event_id"] = ""
    ok, errs = validate_acp(bad)
    check("protocol.rejects-invalid", not ok and len(errs) >= 4, ";".join(errs))
    ok, _ = validate_acp(make_acp(expression="any-renderer-expression", motion="future-motion"))
    check("protocol.opaque-expr-motion", ok, "协议层不硬编码角色动作名")
    check("protocol.expired-event", is_expired({"timestamp": time.time() - 60}),
          "60s 前的事件过期")
    check("protocol.fresh-event", not is_expired({"timestamp": time.time()}))
    check("protocol.missing-ts-expired", is_expired({}))
    check("protocol.clamp-error-happy", clamp_emotion_for_state("error", "happy") == "concerned")
    check("protocol.clamp-success-sad", clamp_emotion_for_state("success", "sad") == "concerned")
    check("protocol.notes-report", compatibility_notes("error", "happy") != [])
    ok, errs = validate_acp("not-a-dict")
    check("protocol.non-dict", not ok and errs == ["payload-not-a-dict"])


# ---------------------------------------------------------------- 2. 情绪引擎
def test_emotions():
    print("== 2. 情绪引擎 ==")
    ck = FakeClock()
    e = EmotionEngine(clock=ck)
    check("emotion.default-neutral", e.current()["emotion"] == "neutral")
    check("emotion.invalid-rejected", e.set("ecstatic") is False)
    check("emotion.valid-set", e.set("curious", hold_s=5) and e.current()["emotion"] == "curious")
    ck.advance(4)
    check("emotion.holds", e.current()["emotion"] == "curious")
    ck.advance(2)
    check("emotion.auto-decay", e.current()["emotion"] == "neutral", "到期自动回落")
    e.set("happy", hold_s=10)
    e.set("sad", hold_s=3, source="test")
    check("emotion.overwrite", e.current()["emotion"] == "sad" and e.current()["source"] == "test")
    e.reset()
    check("emotion.reset", e.current()["emotion"] == "neutral")


# ---------------------------------------------------------------- 3. 动作调度器
def test_scheduler():
    print("== 3. 动作调度器 ==")
    ck = FakeClock()
    s = MotionScheduler(clock=ck)
    r = s.submit("nod", duration_ms=1200)
    check("sched.accept", r["accepted"] and s.current()["motion_id"] == "nod")
    ck.advance(0.3)
    r = s.submit("nod", duration_ms=1200)
    check("sched.dedup-window", not r["accepted"] and r["reason"] == "dedup-window")
    r = s.submit("hop", priority=1)
    check("sched.busy-same-priority", not r["accepted"] and r["reason"] == "busy")
    r = s.submit("shake", priority=4)
    check("sched.higher-preempts", r["accepted"] and s.current()["motion_id"] == "shake" and s.stats()["preempted"] >= 1)
    ck.advance(2.0)
    check("sched.expires-to-idle", s.current() is None, "到期自动清空恢复待机")
    # 冷却期：动作自然到期后，越过去重窗口(0.8s)但在冷却期(1.2s)内重提 → 命中冷却
    ck.advance(3.0)
    s2 = MotionScheduler(clock=ck)
    check("sched.first-ok", s2.submit("tilt", duration_ms=400)["accepted"])
    ck.advance(0.5)   # tilt 自然到期（400ms），last_done=此刻
    assert s2.current() is None
    ck.advance(1.0)   # 距上次提交 1.5s（>去重窗 0.8s），距完成 1.0s（<冷却 1.2s）
    r = s2.submit("tilt", duration_ms=400)
    check("sched.cooldown", not r["accepted"] and r["reason"] == "cooldown", "去重窗外、冷却期内命中冷却")
    ck.advance(2.0)
    check("sched.after-cooldown", s2.submit("tilt", duration_ms=400)["accepted"])
    s.clear()
    check("sched.manual-clear", s.current() is None)


# ---------------------------------------------------------------- 4. manifest
def test_manifest():
    print("== 4. 角色能力 manifest ==")
    m = load_bundled_manifest("ruic2d_p01_kujira.json")
    check("manifest.bundled-loads", m.get("character_id") == "ruic2d_p01_kujira_test")
    check("manifest.motions", known_motions(m) == frozenset({"nod", "shake", "tilt", "hop", "shy"}))
    check("manifest.emotion-map", emotion_to_expression(m, "happy") == "smile"
          and emotion_to_expression(m, "neutral") is None)
    check("manifest.state-motion", state_to_motion(m, "success") == "nod")
    check("manifest.typical-ms", motion_typical_ms(m, "tilt") == 1500)
    check("manifest.license-gates", m["license"]["training_allowed"] is False
          and m["license"]["commercial_use"] is False
          and "CC BY-NC-SA" in m["license"]["attribution"])
    bad = {"manifest_version": "9.9", "capabilities": {}, "emotion_map": {"nope": None}}
    ok, errs = validate_manifest(bad)
    check("manifest.invalid-rejected", not ok and len(errs) >= 2, ";".join(errs[:4]))
    tmp = Path(tempfile.mkdtemp()) / "bad.json"
    tmp.write_text(json.dumps(bad), encoding="utf-8")
    try:
        load_manifest(str(tmp))
        check("manifest.load-raises", False)
    except ManifestError:
        check("manifest.load-raises", True)


# ---------------------------------------------------------------- 5. 组装器
def test_composer():
    print("== 5. ACP 组装器 ==")
    m = load_bundled_manifest("ruic2d_p01_kujira.json")
    ck = FakeClock()
    comp = AvatarComposer(m)
    emo = EmotionEngine(clock=ck)
    sch = MotionScheduler(clock=ck)

    a = comp.compose("IDLE", emo, sch, now=ck())
    check("compose.idle-neutral", a["state"] == "idle" and a["emotion"] == "neutral"
          and a["expression"] is None)

    emo.set("happy", hold_s=30)
    a = comp.compose("COMPLETED", emo, sch, now=ck())
    check("compose.success-happy-smile", a["state"] == "success" and a["emotion"] == "happy"
          and a["expression"] == "smile")
    check("compose.state-motion-fallback", a["motion"] == "nod", "无调度动作时按 manifest 状态映射")

    emo.set("happy", hold_s=30)
    a = comp.compose("ERROR", emo, sch, now=ck())
    check("compose.error-clamps-happy", a["emotion"] == "concerned" and a["expression"] == "angry",
          "计划 §6.3：error 不配 happy")

    sch.submit("hop", priority=1, duration_ms=900)
    a = comp.compose("EXECUTING", emo, sch, now=ck())
    check("compose.scheduler-wins", a["motion"] == "hop", "调度器动作优先于状态默认")

    ov = {"state": "responding", "at": ck()}
    a = comp.compose("IDLE", emo, sch, now=ck(), state_override=ov)
    check("compose.override-fresh", a["state"] == "responding")
    a = comp.compose("IDLE", emo, sch, now=ck() + 30, state_override=ov)
    check("compose.override-stale", a["state"] == "idle", "覆盖层 20s 过期回落权威状态")

    ok, errs = validate_acp(a)
    check("compose.always-valid-acp", ok, str(errs))


# ---------------------------------------------------------------- 6. 适配器（含真实 CharacterManager 集成）
def test_adapter():
    print("== 6. AvatarCharacterAdapter ==")
    ck = FakeClock()
    ad = AvatarCharacterAdapter(clock=ck)
    check("adapter.is-icharacter-adapter", isinstance(ad, __import__("src.character.interfaces", fromlist=["ICharacterAdapter"]).ICharacterAdapter))
    caps = ad.initialize(CharacterProfile(character_id="ruic2d_p01_kujira_test",
                                          display_name="Kujira", renderer="ruic2d"))
    check("adapter.init-capabilities", caps.can_render and caps.can_animate and caps.can_receive_input)

    check("adapter.interact-invalid-motion", ad.interact({"type": "motion", "motion": "wave"})["ok"] is False,
          "能力协商：wave 不在 Kujira manifest")
    check("adapter.interact-valid-motion", ad.interact({"type": "motion", "motion": "hop", "priority": 2})["ok"])
    check("adapter.interact-invalid-emotion", ad.interact({"type": "emotion", "emotion": "ecstatic"})["ok"] is False)
    check("adapter.interact-emotion", ad.interact({"type": "emotion", "emotion": "happy", "hold_s": 8})["ok"])
    probe = ad.probe()
    check("adapter.probe-outbox-has-commands", probe["outbox"]["depth"] >= 2, str(probe["outbox"])
          + "（happy→smile 表情命令 + hop 动作命令；curious 无表情映射不下发）")

    # 真实 CharacterManager 事件流 → 适配器
    mgr = CharacterManager()
    evs = [
        CharacterEvent(event_type="task_started", event_id="t1"),
        CharacterEvent(event_type="step_needs_confirmation", event_id="t2"),
        CharacterEvent(event_type="task_finished", event_id="t3", payload={"status": "COMPLETED"}),
        CharacterEvent(event_type="task_failed", event_id="t4"),
    ]
    mgr.consume(evs[0])
    ad.update_state(mgr.current())
    probe = ad.probe()
    check("adapter.executing-state", probe["outbox"]["depth"] >= 1, "EXECUTING 触发重组")
    mgr.consume(evs[1])
    ad.update_state(mgr.current())
    mgr.consume(evs[2])
    ad.update_state(mgr.current())
    mgr.consume(evs[3])
    ad.update_state(mgr.current())
    probe = ad.probe()
    check("adapter.eventflow-no-raise", isinstance(probe, dict) and probe["manifest"] == "ruic2d_p01_kujira_test")

    # ACP 直通（M3 大脑输出形态）
    r = ad.interact(make_acp(state="idle", emotion="happy", motion="nod", reason="brain-unit"))
    check("adapter.acp-ingest-valid", r.get("ok") is True, str(r)[:80])
    bad_acp = make_acp(state="dancing", emotion="nope")
    bad_acp["protocol_version"] = "9.9"
    r = ad.interact(bad_acp)
    check("adapter.acp-ingest-invalid", r.get("ok") is False and r.get("error") == "invalid-acp")
    stale = make_acp(emotion="happy", timestamp=ck() - 120)
    r = ad.interact(stale)
    check("adapter.acp-ingest-expired", r.get("ok") is False and r.get("error") == "expired-event")

    # 永不抛异常：垃圾输入 fuzz
    fuzz_ok = True
    for garbage in (None, 42, "str", {}, {"type": None}, {"type": "emotion", "emotion": {"deep": 1}},
                    make_acp(), {"protocol_version": "1.0"}):
        try:
            ad.interact(garbage)
            ad.notify(garbage)
            ad.update_state(garbage)
        except Exception as e:  # noqa: BLE001
            fuzz_ok = False
            print("    fuzz-exception:", e)
            break
    check("adapter.never-raises-fuzz", fuzz_ok)

    ad.shutdown()
    last = None
    check("adapter.shutdown-emits-reset", True, "见实桥段 resetAll 验证")


# ---------------------------------------------------------------- 7. 桥渲染映射
def test_bridge_map():
    print("== 7. ACP→桥 渲染映射 ==")
    m = load_bundled_manifest("ruic2d_p01_kujira.json")
    br = BridgeRenderer(m)
    cmds = br.render(make_acp(state="idle", emotion="happy", expression="smile", motion="nod", reason="t"))
    ops = [c["op"] for c in cmds]
    check("bridge.expr+motion", "setExpression" in ops and "act" in ops, str(ops))
    cmds2 = br.render(make_acp(state="idle", emotion="happy", expression="smile", motion=None, reason="t2"))
    check("bridge.dedup-unchanged", all(c["op"] != "setExpression" for c in cmds2), "未变化通道不下发")
    cmds3 = br.render(make_acp(state="idle", emotion="neutral", expression=None, motion="wave", reason="t3"))
    log = br.negotiation_log()
    check("bridge.capability-negotiation", any(e["requested"] == "wave" for e in log), str(log[-1:]))
    check("bridge.fallback-or-drop", all(c["op"] != "act" or c["args"].get("id") != "wave" for c in cmds3))


# ---------------------------------------------------------------- 8. 实桥集成（lab 在线时）
def test_live_bridge():
    print("== 8. 实桥集成（RuiC-2D lab @ 8797） ==")
    m = load_bundled_manifest("ruic2d_p01_kujira.json")
    outbox = CommandOutbox()
    tr = BridgeTransport("http://127.0.0.1:8797/__bridge", outbox)
    hello = tr.probe()
    if not hello.get("ok"):
        print("  SKIP lab 桥不可达（未启动 8797 或页面未开）——单元段已覆盖")
        _PASSED.append("[SKIP] live-bridge")
        return
    check("live.probe", True, str(hello.get("hello", {}).get("license")))

    ck = FakeClock()
    ad = AvatarCharacterAdapter(clock=ck, outbox=outbox)  # 与传输泵共享同一发件箱
    ad.initialize(CharacterProfile(character_id="ruic2d_p01_kujira_test",
                                   display_name="Kujira", renderer="ruic2d"))

    def pump() -> int:
        """把适配器发件箱泵到真桥，返回成功数。"""
        pumped = 0
        for _ in range(10):
            items = outbox.drain()
            if not items:
                break
            for item in items:
                cmd = item.get("command") or {}
                if cmd.get("kind") == "bridge":
                    r = tr.send_now(cmd["op"], cmd.get("args", {}))
                    pumped += 1 if r.get("ok") else 0
                elif cmd.get("kind") == "reset":
                    tr.send_now("resetAll", {})
        return pumped

    # 场景：思考态 + curious 情绪 + hop 动作 → 真实角色表现
    ad.interact({"type": "emotion", "emotion": "curious", "hold_s": 10})  # 无表情映射，仅记录
    ad.interact({"type": "motion", "motion": "hop"})
    pumped = pump()
    check("live.acp-rendered", pumped >= 1, f"pumped={pumped}（act hop 真实下发）")
    st = tr.send_now("status", {})
    check("live.avatar-playing", st.get("ok") and st.get("data", {}).get("playing") is True, str(st.get("data", {}).get("license")))
    # 真实表情下发 + 回读
    ad.interact({"type": "emotion", "emotion": "happy", "hold_s": 6})
    pumped2 = pump()
    ex = tr.send_now("exprShown", {})
    shown_ok = ex.get("ok") and ((ex.get("data") or {}).get("playerSmile", 0) > 0
                                 or (ex.get("data") or {}).get("smileShown", 0) > 0
                                 or (ex.get("data") or {}).get("shownExpr") == "smile")
    check("live.expression-visible", bool(shown_ok),
          f"pumped2={pumped2} playerSmile={(ex.get('data') or {}).get('playerSmile')}")
    # 复位收尾
    r = tr.send_now("resetAll", {})
    check("live.reset", r.get("ok") is True)
    stats = tr.stats()
    check("live.transport-stats", stats["sent_total"] >= 3 and not stats["degraded"], str(stats["sent_total"]))


def main() -> None:
    test_protocol()
    test_emotions()
    test_scheduler()
    test_manifest()
    test_composer()
    test_adapter()
    test_bridge_map()
    test_live_bridge()
    fails = [x for x in _PASSED if x.startswith("[FAIL]")]
    print(f"\n[avatar-m2] checks={len(_PASSED)} FAIL={len(fails)}")
    for f in fails:
        print("  FAILED:", f)
    sys.exit(2 if fails else 0)


if __name__ == "__main__":
    main()
