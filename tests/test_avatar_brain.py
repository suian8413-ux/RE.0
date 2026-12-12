# -*- coding: utf-8 -*-
"""M3 单元测试：AvatarBrain 决策契约（FakeVLM 固定 JSON 模式，计划 §7.1 允许）。

运行：python tests/test_avatar_brain.py
真实模型闭环在 evals/avatar/m3_scenarios.py（单独执行，产证据文件）。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from src.character.avatar import (  # noqa: E402
    AvatarBrain, AvatarCharacterAdapter, FakeVLM, load_bundled_manifest, make_acp,
)
from src.character.avatar.brain import validate_avatar_decision  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  PASS " if cond else "  FAIL ") + name + ((" | " + detail) if detail else ""))
    _PASSED.append(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


class FastClock:
    def __init__(self, t0=1000.0):
        self.t = t0

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


M = load_bundled_manifest("ruic2d_p01_kujira.json")


def main() -> None:
    print("== M3 AvatarBrain 决策契约（fake 单元模式） ==")
    # 1. 合法决策
    ok, errs, n = validate_avatar_decision(
        {"state": None, "emotion": "happy", "motion": "nod", "priority": 2,
         "duration_ms": 1500, "reason": "用户问候"})
    check("brain.valid-decision", ok and n["emotion"] == "happy" and n["motion"] == "nod", str(errs))
    # 2. manifest 能力协商
    ok, errs, n = validate_avatar_decision({"emotion": "happy", "motion": "wave"}, M)
    check("brain.motion-negotiated", not ok and n["motion"] is None and any("motion-not-in-manifest" in e for e in errs),
          ";".join(errs))
    # 3. 越界钳制
    ok, errs, n = validate_avatar_decision({"emotion": "sad", "motion": "shake", "priority": 9, "duration_ms": 99999}, M)
    check("brain.range-clamped", ok and n["priority"] == 4 and n["duration_ms"] == 10000, str(n))
    # 4. 非法状态词（权威状态不由模型决定，C1）
    ok, errs, n = validate_avatar_decision({"state": "executing", "emotion": "serious"}, M)
    check("brain.state-override-only", not ok and n["state"] is None, "executing 属权威状态，模型仅可输出对话覆盖层")
    ok, _, n = validate_avatar_decision({"state": "interrupted", "emotion": "surprised"}, M)
    check("brain.override-state-ok", ok and n["state"] == "interrupted")
    # 4b. 宽容解析：模型把 JSON null 写成字符串 "null"（Qwen json_mode 瑕疵）
    ok, errs, n = validate_avatar_decision({"state": "null", "emotion": "serious", "motion": "nod"}, M)
    check("brain.lenient-string-null", ok and n["state"] is None and n["emotion"] == "serious", ";".join(errs))
    # 5. 全空输出 → 标记无效 + 安全默认 neutral（计划 §7.2：不执行、记录、安全默认）
    ok, errs, n = validate_avatar_decision({}, M)
    check("brain.empty-falls-neutral", (not ok) and n["emotion"] == "neutral"
          and any("no-actionable-field" in e for e in errs), ";".join(errs))

    # 6. 大脑端到端（FakeVLM）：决策 → 适配器 → ACP
    ck = FastClock()
    vlm = FakeVLM({"emotion": "happy", "motion": "nod", "priority": 2, "duration_ms": 1500, "reason": "问候"})
    brain = AvatarBrain(vlm, M, clock=ck, min_interval_s=0.0)
    outbox = None
    ad = AvatarCharacterAdapter(clock=ck, outbox=outbox)
    ad.initialize(__import__("src.character.models", fromlist=["CharacterProfile"]).CharacterProfile(
        character_id="ruic2d_p01_kujira_test", display_name="Kujira", renderer="ruic2d"))
    r = brain.decide("chat-user-input", {"user_input": "你好", "state": "IDLE"})
    check("brain.fake-decide-ok", r["ok"] and r["decision"]["emotion"] == "happy" and r["mode"] == "fake",
          str(r.get("decision")))
    # 决策注入适配器（M3 运行形态）
    d = r["decision"]
    acp = make_acp(state=d["state"], emotion=d["emotion"], motion=d["motion"],
                   priority=d["priority"], duration_ms=d["duration_ms"], reason=d["reason"])
    ir = ad.interact(acp)
    check("brain.decide-to-adapter", ir.get("ok") is True, str(ir)[:80])
    cmds = [it["command"] for it in ad.outbox.drain()]
    ops = [c.get("op") for c in cmds]
    check("brain.adapter-emits-bridge-cmds", "setExpression" in ops and "act" in ops, str(ops))

    # 7. 防洪：在制合并 + 最小间隔
    ck2 = FastClock()
    slow = FakeVLM({"emotion": "neutral"})
    b2 = AvatarBrain(slow, M, clock=ck2, min_interval_s=10.0)
    r1 = b2.decide("e1", {})
    r2 = b2.decide("e2", {})
    check("brain.min-interval-skip", r1.get("ok") and r2.get("skipped") == "min-interval", str(r2))
    check("brain.pending-coalesced", b2.drain_pending()["trigger"] == "e2", "最新事件占单槽")

    # 8. 模型不可用 → neutral 安全降级（计划 §7.1/§7.2）
    class DownVLM:
        base_url = "http://127.0.0.1:8010"

        def generate_json(self, messages, max_new_tokens=512, max_pixels=None):
            raise RuntimeError("connection refused")

    b3 = AvatarBrain(DownVLM(), M, clock=FastClock(), min_interval_s=0.0)
    r3 = b3.decide("chat-user-input", {})
    check("brain.unavailable-fallback", r3.get("fallback") is True
          and r3["decision"]["emotion"] == "neutral", str(r3.get("error")))

    # 9. 决策历史留证
    h = b3.history()
    check("brain.history-recorded", len(h) == 1 and h[0]["mode"] == "real", "DownVLM 有 base_url → real 模式标记")

    fails = [x for x in _PASSED if x.startswith("[FAIL]")]
    print(f"\n[avatar-m3-unit] checks={len(_PASSED)} FAIL={len(fails)}")
    for f in fails:
        print("  FAILED:", f)
    sys.exit(2 if fails else 0)


if __name__ == "__main__":
    main()
