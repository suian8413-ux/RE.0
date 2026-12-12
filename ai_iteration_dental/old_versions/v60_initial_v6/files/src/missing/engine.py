# -*- coding: utf-8 -*-
"""缺牙识别决策引擎（07 设计书 §4 证据规则 + §5 状态决策表）。

纯函数核心：输入证据包与牙位上下文，输出 ToothFinding。
不读数据库、不做 IO、不依赖分割模块——证据由上层适配器供给
（网格几何 / 体数据 / 分割产物只读引用）。

置信度：conf = clamp(Σwᵢvᵢ / Σwᵢ × 惩罚(矛盾证据对), 0.05, 0.97)
矛盾惩罚：任一"支持有牙"强证据(≥0.6) 与任一"支持缺牙"强证据(≤0.4)
并存时，每对 -15%（v1 标定值，§8 真实数据评审后修订）。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .states import (
    SUPPORTED_FDI,
    WISDOM_FDI,
    ToothEvidence,
    ToothFinding,
    ToothState,
)

__all__ = [
    "EVIDENCE_WEIGHTS",
    "SlotContext",
    "DecideResult",
    "decide_fdi",
    "confidence_from",
]

# 07 设计书 §5 权重 v1（标定任务修订）
EVIDENCE_WEIGHTS: dict[str, float] = {
    "instance": 0.30,
    "bone": 0.25,
    "arch_residual": 0.15,
    "restoration": 0.15,
    "impacted": 0.10,
    "fov": 0.05,
    "sequence": 0.05,
    "symmetry": 0.05,
}

# 末端牙位（14 类体系内远中端点）与连续缺牙降级规则（决策 D4）
TERMINAL_FDI_LOWER = (37, 47)
TERMINAL_FDI_UPPER = (17, 27)


def _terminal_fdi(jaw: str) -> tuple[int, ...]:
    return TERMINAL_FDI_UPPER if str(jaw).lower() == "upper" else TERMINAL_FDI_LOWER


@dataclass(frozen=True)
class SlotContext:
    """单个牙位的上下文（由流水线步 6-8 填充）。"""

    fdi: int
    jaw: str                        # "lower" / "upper"
    matched_candidate: object | None = None   # 匹配到的牙候选（None=未匹配）
    out_of_scan: bool = False       # 弓弧长位置在扫描边界外
    neighbor_gaps: tuple[int, ...] = ()       # 相邻缺位（连续缺牙判定）
    symmetric_state: str = ""       # 对侧同名位状态词（""=未知）
    arch_t: float | None = None     # 该位在弓参数上的位置（估计定位用）
    standard_gap_ratio: float = 1.0  # 实测邻间隙/标准间距（E3 弓残差原始量）
    # E6 实测扫描覆盖：True=该位在扫描覆盖内（缺位到原始网格 ≤ GAP_COVER_MM），
    # False=覆盖外，None=未测量（无原始网格）。仅用于区分「游离端真缺牙」
    # 与「扫描没拍到」，不给未测量场景任何新结论（保守优先）。
    in_scan_coverage: bool | None = None


@dataclass(frozen=True)
class DecideResult:
    finding: ToothFinding
    rule: str                       # 命中的决策表规则号（报告用）


def confidence_from(evidence: list[ToothEvidence],
                    base: float | None = None) -> float:
    """按权重融合证据 → 置信度（支持"有牙"方向）。"""
    if not evidence:
        return 0.5
    num = sum(EVIDENCE_WEIGHTS.get(e.kind, 0.05) * e.value for e in evidence)
    den = sum(EVIDENCE_WEIGHTS.get(e.kind, 0.05) for e in evidence)
    conf = num / den if den > 0 else 0.5
    strong_pro = sum(1 for e in evidence if e.value >= 0.6)
    strong_con = sum(1 for e in evidence if e.value <= 0.4)
    conf *= max(0.4, 1.0 - 0.15 * min(strong_pro, strong_con))
    if base is not None:
        conf = min(conf, base)
    return round(max(0.05, min(0.97, conf)), 3)


def _ev(kind: str, value: float, source: str, detail: str = "") -> ToothEvidence:
    return ToothEvidence(kind=kind, value=value, source=source, detail=detail)


def decide_fdi(ctx: SlotContext,
               evidence: list[ToothEvidence]) -> DecideResult:
    """07 设计书 §5 八规则决策表。规则顺序即语义优先级。"""
    fdi = ctx.fdi

    # R0 智齿：体系不支持（阻生命中走 R2）
    if fdi in WISDOM_FDI and not any(
            e.kind == "impacted" and e.value >= 0.6 for e in evidence):
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.UNSUPPORTED, confidence=1.0,
            evidence=tuple(evidence),
            rationale="智齿牙位：自研 14 类体系不支持，文献主流同样排除；"
                      "不默认判为缺失"), "R0")

    # R1 扫描范围外（D6：规则法，边界外一律 OUT_OF_SCAN）
    if ctx.out_of_scan:
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.OUT_OF_SCAN, confidence=0.9,
            evidence=tuple(evidence),
            rationale="牙位位于扫描范围边界之外，几何信息不足，不判缺失"), "R1")

    # R2 阻生/未萌出：牙冠存在但偏离弓线且埋于骨内
    impacted = next((e for e in evidence
                     if e.kind == "impacted" and e.value >= 0.6), None)
    if impacted is not None:
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.IMPACTED_OR_UNERUPTED,
            confidence=max(0.6, impacted.value),
            evidence=tuple(evidence),
            rationale="检出偏离牙弓线的骨内牙冠证据，判阻生/未萌出而非缺失"),
            "R2")

    # R3 已匹配候选：确认存在
    if ctx.matched_candidate is not None:
        inst = next((e for e in evidence if e.kind == "instance"), None)
        conf = confidence_from(evidence)
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.PRESENT, confidence=conf,
            evidence=tuple(evidence),
            rationale="牙弓槽位匹配到牙实例"
                      + (f"（{inst.detail}）" if inst and inst.detail else ""),
            segmentation_ref=getattr(ctx.matched_candidate, "segmentation_ref", None)
            or getattr(ctx.matched_candidate, "source", None)), "R3")

    # R4 修复体：缺位但检出修复体证据 → 不判 MISSING（D5）
    restoration = next((e for e in evidence
                        if e.kind == "restoration" and e.value >= 0.6), None)
    if restoration is not None:
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.PRESENT, confidence=restoration.value,
            evidence=tuple(evidence),
            rationale="该牙位检出修复体/种植体证据（冠桥替代），不判缺牙"),
            "R4")

    # R5-R7 未匹配：看骨证据与序列一致性
    bone = next((e for e in evidence if e.kind == "bone"), None)
    bone_missing = bone is not None and bone.value <= 0.35  # 嵴低平/无牙根残留
    seq = next((e for e in evidence if e.kind == "arch_residual"), None)
    seq_ok = seq is not None and seq.value >= 0.6     # 邻间隙符合该位标准
    # R5 要求对侧同名位在位（单侧缺失更像获得性拔牙）；对侧同缺 → R7 先天倾向
    sym_ok = ctx.symmetric_state in ("", "PRESENT")

    continuous = len(ctx.neighbor_gaps) > 0
    terminal = fdi in _terminal_fdi(ctx.jaw)

    # R5T 游离端（末端磨牙）缺牙：
    # D4 把末端位一律降级 UNDETERMINED 的唯一理由是「无法排除扫描没拍到该区」。
    # 当 E6 原始网格覆盖测量**实测确认**该位在扫描覆盖内
    # （ctx.in_scan_coverage is True；缺位到网格最近顶点 ≤ GAP_COVER_MM），
    # 该保守前提已不成立；配合嵴顶低平（bone ≤0.35）、邻间隙正常、非连续缺位，
    # 判 MISSING。未测量（None）/覆盖外（False，已由 R1 拦截）保持原降级逻辑，
    # 因此无原始网格的调用方不会获得任何新结论。
    if (bone_missing and seq_ok and terminal and not continuous
            and ctx.in_scan_coverage is True):
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.MISSING,
            confidence=max(0.75, confidence_from(evidence, base=0.82)),
            evidence=tuple(evidence),
            rationale="末端磨牙位无牙实例、牙槽嵴低平、邻间隙正常，且该位经"
                      "原始网格覆盖测量确认在扫描范围内（非视野缺失）——"
                      "判游离端缺牙；仍建议临床复核",
            position_estimate=_position_estimate(ctx)), "R5T")

    if bone_missing and seq_ok and sym_ok:
        # D4：连续缺牙 / 末端磨牙 → 不硬判 MISSING
        if not (continuous or terminal):
            return DecideResult(ToothFinding(
                fdi=fdi, state=ToothState.MISSING,
                confidence=max(0.75, confidence_from(evidence, base=0.9)),
                evidence=tuple(evidence),
                rationale="无牙实例，牙槽嵴呈缺牙形态，邻间隙与该位标准一致，"
                          "对称位无冲突",
                position_estimate=_position_estimate(ctx)), "R5")
        reason = ("末端磨牙位缺牙证据的邻牙引导不足" if terminal
                  else "存在相邻缺位（连续缺牙），邻牙推断不可靠")
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.UNDETERMINED,
            confidence=confidence_from(evidence, base=0.6),
            evidence=tuple(evidence),
            rationale=f"{reason}（Bayrakdar 2021/Park 2022 已证此场景失效），"
                      f"保守降级，建议人工复核",
            position_estimate=_position_estimate(ctx)), "R6")

    # R7 先天缺牙倾向：嵴低平 + 对称位一致 + 无修复体/阻生反证
    if bone_missing and ctx.symmetric_state == "MISSING":
        return DecideResult(ToothFinding(
            fdi=fdi, state=ToothState.SUSPECTED_MISSING,
            confidence=min(0.6, confidence_from(evidence)),
            evidence=tuple(evidence),
            rationale="牙槽嵴低平且对侧同名位亦缺——先天缺牙倾向线索；"
                      "文献该判定敏感性低（0.635），置信度强制上限 0.6",
            position_estimate=_position_estimate(ctx)), "R7")

    # R8 其余：证据不足或互相矛盾
    return DecideResult(ToothFinding(
        fdi=fdi, state=ToothState.UNDETERMINED,
        confidence=confidence_from(evidence),
        evidence=tuple(evidence),
        rationale="证据不足或互相矛盾（分割漏检/骨证据不一致等），"
                  "不强行判定", position_estimate=_position_estimate(ctx)), "R8")


def _position_estimate(ctx: SlotContext) -> dict | None:
    """缺牙位空间估计（§7.2：弓插值，不等于真实缺牙中心）。"""
    if ctx.arch_t is None:
        return None
    return {
        "arch_t": round(ctx.arch_t, 4),
        "method": "arch_interpolation_v1",
        "confidence": 0.5 if not ctx.neighbor_gaps else 0.35,
        "note": "牙弓插值估计位，非真实缺牙中心",
    }


def all_supported_fdi() -> tuple[int, ...]:
    return SUPPORTED_FDI
