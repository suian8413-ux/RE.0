# -*- coding: utf-8 -*-
"""缺牙决策引擎测试：八规则决策表全分支 + 匹配器 + 机械模体场景。

不依赖运行时数据/权重/网络，任何 worktree 可跑。
运行：python tests/test_missing_engine.py
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.missing.arch import SLOT_T, ToothCandidate, match_slots  # noqa: E402
from src.missing.engine import SlotContext, confidence_from, decide_fdi  # noqa: E402
from src.missing.states import ToothEvidence, ToothState  # noqa: E402

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


def E(kind: str, v: float, detail: str = "") -> ToothEvidence:
    return ToothEvidence(kind=kind, value=v, source="test", detail=detail)


def main() -> int:
    # ── R0 智齿 → UNSUPPORTED ──
    r = decide_fdi(SlotContext(fdi=38, jaw="lower"), [E("bone", 0.2)])
    check("R0 智齿=UNSUPPORTED（不默认判缺失）", r.rule == "R0")
    r = decide_fdi(SlotContext(fdi=38, jaw="lower"),
                   [E("impacted", 0.8, "骨内高密度块偏离弓线")])
    check("R0b 智齿+阻生证据 → IMPACTED（只给线索）", r.rule == "R2")

    # ── R1 扫描范围外 ──
    r = decide_fdi(SlotContext(fdi=37, jaw="lower", out_of_scan=True),
                   [E("bone", 0.3)])
    check("R1 视野外=OUT_OF_SCAN", r.rule == "R1")

    # ── R2 阻生 ──
    r = decide_fdi(SlotContext(fdi=33, jaw="lower"),
                   [E("impacted", 0.7, "冠偏弓线>1.5×半宽且骨包裹")])
    check("R2 阻生=IMPACTED_OR_UNERUPTED", r.rule == "R2")

    # ── R3 已匹配 → PRESENT ──
    cand = ToothCandidate(arch_t=SLOT_T[36], size=1.0, source="test")
    r = decide_fdi(
        SlotContext(fdi=36, jaw="lower", matched_candidate=cand),
        [E("instance", 0.95, "匹配候选体积正常"), E("bone", 0.9)])
    check("R3 匹配=PRESENT", r.rule == "R3" and r.finding.state == ToothState.PRESENT)

    # ── R4 修复体 → PRESENT（否决 MISSING）──
    r = decide_fdi(
        SlotContext(fdi=46, jaw="lower"),
        [E("bone", 0.2), E("restoration", 0.85, "种植体冠高密度规则形态")])
    check("R4 修复体=PRESENT（不判 MISSING）",
          r.rule == "R4" and r.finding.state == ToothState.PRESENT)

    # ── R5 充分证据 → MISSING（conf ≥ 0.75）──
    r = decide_fdi(
        SlotContext(fdi=36, jaw="lower", symmetric_state="PRESENT"),
        [E("instance", 0.0), E("bone", 0.2, "嵴低平圆钝"),
         E("arch_residual", 0.8, "邻间隙=该位标准"), E("sequence", 0.8)])
    check("R5 缺牙=MISSING 且 conf≥0.75",
          r.rule == "R5" and r.finding.state == ToothState.MISSING
          and r.finding.confidence >= 0.75,
          f"rule={r.rule} state={r.finding.state} conf={r.finding.confidence}")

    # ── R6a 连续缺牙 → UNDETERMINED（D4）──
    r = decide_fdi(
        SlotContext(fdi=36, jaw="lower", neighbor_gaps=(37,),
                    symmetric_state="PRESENT"),
        [E("instance", 0.0), E("bone", 0.2), E("arch_residual", 0.8)])
    check("R6a 连续缺牙=UNDETERMINED（不硬判）",
          r.rule == "R6" and r.finding.state == ToothState.UNDETERMINED)

    # ── R6b 末端磨牙 → UNDETERMINED（D4）──
    r = decide_fdi(
        SlotContext(fdi=37, jaw="lower", symmetric_state="PRESENT"),
        [E("instance", 0.0), E("bone", 0.15), E("arch_residual", 0.85)])
    check("R6b 末端磨牙=UNDETERMINED（邻牙引导不足）",
          r.rule == "R6" and r.finding.state == ToothState.UNDETERMINED)

    # ── R7 先天缺牙倾向：嵴低平 + 对称位同缺 → SUSPECTED（conf ≤ 0.6）──
    r = decide_fdi(
        SlotContext(fdi=35, jaw="lower", symmetric_state="MISSING"),
        [E("instance", 0.0), E("bone", 0.2, "嵴低平窄缩"),
         E("arch_residual", 0.7)])
    check("R7 先天倾向=SUSPECTED_MISSING 且 conf≤0.6",
          r.rule == "R7" and r.finding.state == ToothState.SUSPECTED_MISSING
          and r.finding.confidence <= 0.6)

    # ── R8 证据矛盾 → UNDETERMINED（含矛盾惩罚）──
    r = decide_fdi(
        SlotContext(fdi=34, jaw="lower", symmetric_state="PRESENT"),
        [E("instance", 0.0), E("bone", 0.85, "骨内高密度（证据冲突）"),
         E("arch_residual", 0.75)])
    check("R8 矛盾=UNDETERMINED", r.rule == "R8")

    # ── 置信度：空证据=0.5；矛盾惩罚生效（强"有牙"+"缺牙"证据并存时下降）──
    check("空证据置信度=0.5", confidence_from([]) == 0.5)
    c_base = confidence_from([E("instance", 0.9), E("bone", 0.9)])
    c_conflict = confidence_from([E("instance", 0.9), E("bone", 0.9),
                                  E("impacted", 0.1, "骨内无牙根迹象")])
    check("矛盾证据降低置信度（惩罚项生效）", c_conflict < c_base,
          f"{c_conflict} !< {c_base}")

    # ── 机械模体场景（12 候选=14 槽位−36/46 缺失）→ 差集 = {36, 46} ──
    cands = [ToothCandidate(arch_t=SLOT_T[f], size=1.0, source="phantom")
             for f in SLOT_T if f not in (36, 46)]
    matched, unmatched = match_slots(cands)
    check("匹配：12 候选全配对", len(matched) == 12 and not unmatched)
    gap_slots = sorted(set(SLOT_T) - set(matched))
    check("缺位差集 = {36, 46}", gap_slots == [36, 46], str(gap_slots))
    # 拥挤扰动：±0.02 位置抖动下核心不变量保持（缺位差集 = {36,46}；
    # 个别候选保守落空（unmatched→多生/阻生嫌疑）优于错误配对）
    rng = random.Random(42)
    cands2 = [ToothCandidate(arch_t=SLOT_T[f] + rng.uniform(-0.02, 0.02),
                             size=rng.uniform(0.9, 1.1), source="phantom")
              for f in SLOT_T if f not in (36, 46)]
    matched2, unmatched2 = match_slots(cands2)
    check("拥挤扰动下缺位差集仍 = {36,46}",
          sorted(set(SLOT_T) - set(matched2)) == [36, 46],
          str(sorted(set(SLOT_T) - set(matched2))))
    check("拥挤扰动下误配不超过 1（保守 unmatched）",
          len(unmatched2) <= 1, str(len(unmatched2)))

    # ── 证据 value 边界 ──
    try:
        E("bone", 1.5)
        check("证据越界应抛 ValueError", False)
    except ValueError:
        check("证据越界抛 ValueError", True)

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
