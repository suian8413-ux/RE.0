# -*- coding: utf-8 -*-
"""M4 单元测试：口型序列（文本节拍近似）+ 适配器 speech/interrupt 通道。

运行：python tests/test_avatar_speech.py
实桥阶段门在 evals/avatar/m4_gate.py（单独执行）。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from src.character.avatar import AvatarCharacterAdapter, load_bundled_manifest  # noqa: E402
from src.character.avatar.speech import sequence_total_ms, text_to_visemes  # noqa: E402
from src.character.models import CharacterProfile  # noqa: E402

_PASSED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  PASS " if cond else "  FAIL ") + name + ((" | " + detail) if detail else ""))
    _PASSED.append(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


M = load_bundled_manifest("ruic2d_p01_kujira.json")


def main() -> None:
    print("== M4 口型序列（诚实标注：文本节拍近似，非音素同步） ==")
    # 1. 基础映射
    tl = text_to_visemes("你好")
    check("speech.cjk-timeline", len(tl) >= 2 and all(x.get("id") for x in tl), str(tl[:3]))
    check("speech.cjk-pacing", 200 <= sequence_total_ms(tl) <= 400, f"total={sequence_total_ms(tl)}ms")
    en = text_to_visemes("hello aoo")
    ids = [x["id"] for x in en]
    check("speech.latin-vowel-map", "wide_open" in ids, str(ids))
    # 2. 标点停顿
    tl2 = text_to_visemes("你好。")
    check("speech.punct-pause", tl2[-1]["id"] == "silent" and tl2[-1]["dur_ms"] >= 150, str(tl2[-1]))
    # 3. 相邻合并
    tl3 = text_to_visemes("。。。")
    check("speech.adjacent-merge", len(tl3) == 1 and tl3[0]["id"] == "silent", str(tl3))
    # 4. 空与垃圾
    check("speech.empty-safe", text_to_visemes("") == [] and text_to_visemes(None) == [])
    check("speech.garbage-safe", isinstance(text_to_visemes(12345), list))
    # 5. 超长截断（30s / 400 条上限）
    long_tl = text_to_visemes("这是一个很长的测试文本。" * 300)
    check("speech.long-capped", sequence_total_ms(long_tl) <= 30500 and len(long_tl) <= 400,
          f"total={sequence_total_ms(long_tl)}ms items={len(long_tl)}")

    print("== M4 适配器 speech/interrupt 通道 ==")
    ad = AvatarCharacterAdapter(clock=time.time)
    ad.initialize(CharacterProfile(character_id="ruic2d_p01_kujira_test",
                                   display_name="Kujira", renderer="ruic2d"))
    # 6. 合法时间线 → speak 桥命令
    tl4 = text_to_visemes("你好，我是 RE.0 的 AI 助手。")
    r = ad.interact({"type": "speech", "visemes": tl4, "reason": "m4-unit"})
    check("speech.adapter-timeline-ok", r.get("ok") and r.get("speaking") is True and r.get("steps") == len(tl4), str(r)[:80])
    ops = [it["command"].get("op") for it in ad.outbox.drain()]
    check("speech.speak-op-emitted", "speak" in ops, str(ops))
    # 7. 非法 viseme 拒绝
    r = ad.interact({"type": "speech", "visemes": [{"id": "tongue_roll", "dur_ms": 100}]})
    check("speech.unknown-viseme-rejected", r.get("ok") is False, str(r))
    # 8. 超限时间线拒绝
    r = ad.interact({"type": "speech", "visemes": [{"id": "silent", "dur_ms": 100}] * 401})
    check("speech.timeline-cap-rejected", r.get("ok") is False)
    # 9. 停止 → speak-stop 命令
    ad.interact({"type": "speech", "stop": True})
    ops = [it["command"].get("op") for it in ad.outbox.drain()]
    check("speech.stop-op-emitted", "speak-stop" in ops, str(ops))
    # 10. interrupt 联动 speak-stop（计划 §8.4：打断后不允许延迟口型继续）
    ad.interact({"type": "speech", "visemes": tl4})
    ad.outbox.drain()
    ad.interact({"type": "interrupt"})
    ops = [it["command"].get("op") for it in ad.outbox.drain()]
    check("speech.interrupt-stops-mouth", "speak-stop" in ops, str(ops))
    # 11. 永不抛
    fuzz_ok = True
    for g in ({"type": "speech"}, {"type": "speech", "visemes": "bad"}, {"type": "speech", "visemes": [None]},
              {"type": "speech", "viseme": {"deep": 1}}, None):
        try:
            ad.interact(g)
        except Exception as e:  # noqa: BLE001
            fuzz_ok = False
            print("    fuzz:", e)
    check("speech.never-raises-fuzz", fuzz_ok)

    fails = [x for x in _PASSED if x.startswith("[FAIL]")]
    print(f"\n[avatar-m4-unit] checks={len(_PASSED)} FAIL={len(fails)}")
    for f in fails:
        print("  FAILED:", f)
    sys.exit(2 if fails else 0)


if __name__ == "__main__":
    main()
