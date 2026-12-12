"""任务分类器：把用户输入映射到 Skill 或回退策略。

设计（任务书阶段五）：
  - 复用 SkillRegistry.match_query 的关键词命中（阶段三声明的触发词）；
  - 歧义消解规则显式声明（DISAMBIGUATION），不依赖隐式优先级；
  - 三种分类结果：skill（明确）/ ambiguous（并列命中，需用户选）/ unknown（回退检索）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# 歧义消解：当多个 Skill 并列命中时，若查询包含左列关键词，则优先右列。
# 依据（阶段三遗留项）：「训练失败」这类查询，用户意图是排查问题（debugging），
# 不是跑训练预检（model-training）。
DISAMBIGUATION: tuple[tuple[tuple[str, ...], str], ...] = (
    (("报错", "错误", "失败", "异常", "排查", "error", "traceback", "为什么"), "debugging"),
    (("在哪", "怎么实现", "如何实现", "定义在", "源码"), "codebase-exploration"),
    (("怎么跑", "帮我跑", "执行", "运行分割"), "segmentation-workflow"),
    # 「分割结果质检」这类查询意图是检查已有结果，不是重新跑分割。
    (("质检", "质量", "检查结果", "评估结果", "问题牙"), "segmentation-quality-check"),
)

# 查询里出现这些词时明确要求执行动作，宁可选 workflow 也不要只做预检。
ACTION_HINTS = ("帮我", "请", "跑一下", "跑一个", "执行", "开始")


@dataclass
class Classification:
    """分类结果。

    kind     : skill / ambiguous / unknown
    skill    : kind=skill 时选中的 Skill 名
    candidates: match_query 的原始候选（含 score/hits）
    reason   : 人类可读的判定依据（供审计与展示）
    """

    kind: str
    skill: str = ""
    candidates: list[dict[str, Any]] = field(default_factory=list)
    reason: str = ""


def classify(query: str, match_fn) -> Classification:
    """对查询做分类。

    match_fn : SkillRegistry.match_query（注入以便测试）；
    返回 Classification，不打分黑箱——候选与理由全部透出。
    """
    text = (query or "").strip()
    if not text:
        return Classification(kind="unknown", reason="空查询")
    candidates = match_fn(text)
    if not candidates:
        return Classification(kind="unknown", reason="无触发词命中",
                              candidates=[])
    if len(candidates) == 1:
        top = candidates[0]
        return Classification(
            kind="skill", skill=top["skill"], candidates=candidates,
            reason=f"唯一命中：{top['hits']}")

    top_score = candidates[0]["score"]
    tied = [c for c in candidates if c["score"] == top_score]
    if len(tied) == 1:
        top = candidates[0]
        return Classification(
            kind="skill", skill=top["skill"], candidates=candidates,
            reason=f"最高分唯一：{top['hits']}")

    # 并列：先查显式消解表。
    lowered = text.lower()
    for needles, preferred in DISAMBIGUATION:
        if any(n in lowered for n in needles) and any(
                c["skill"] == preferred for c in tied):
            others = [c["skill"] for c in tied if c["skill"] != preferred]
            return Classification(
                kind="skill", skill=preferred, candidates=candidates,
                reason=f"并列命中 {', '.join(c['skill'] for c in tied)}；"
                       f"按消解规则（含消解词）选 {preferred}"
                       f"（其余候选：{', '.join(others)}）")
    # 动作类措辞优先给 P0 工作流，其次按 tier 排。
    if any(a in text for a in ACTION_HINTS):
        p0 = [c for c in tied if c["tier"] == "P0"]
        if len(p0) == 1:
            chosen = p0[0]
            return Classification(
                kind="skill", skill=chosen["skill"], candidates=candidates,
                reason=f"并列命中且含动作措辞，取 P0 工作流 {chosen['skill']}")
    return Classification(
        kind="ambiguous", candidates=candidates,
        reason=f"并列命中且无消解规则：{', '.join(c['skill'] for c in tied)}")
