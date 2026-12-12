# -*- coding: utf-8 -*-
"""牙弓槽位模板与 候选↔预期位 匹配（07 设计书 步 5-7）。

牙弓参数化：t ∈ [-1, 1]（-1=右侧远中 37/47 端，+1=左侧远中 36/46 端；
以中线的对称结构为 t=0 邻域）。FDI 槽位 t 由"位宽非均匀模板"给出
（中切牙窄、磨牙宽，引用 L31/L32 牙弓几何先例）。

匹配：匈牙利算法（scipy），代价 = 弧参数距离 ×(1+尺寸惩罚)。
引最小代价二分图匹配思想（L4 文献），吸收分割噪声、产出缺位清单。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

__all__ = ["SLOT_T", "UPPER_SLOT_T", "slot_table", "ToothCandidate", "match_slots"]

# 14 槽位模板（|t| 值，镜像对称；按临床位宽比例归一化：中切牙窄、磨牙宽）。
# 右半（41-47）t<0，左半（31-37）t>0；37/47 为远中端（|t| 最大）。
SLOT_T: dict[int, float] = {
    47: -0.9286, 46: -0.7571, 45: -0.5143, 44: -0.3286, 43: -0.1429,
    42: -0.0357, 41: -0.0071,
    31: 0.0071, 32: 0.0357, 33: 0.1429, 34: 0.3286, 35: 0.5143,
    36: 0.7571, 37: 0.9286,
}

# 上颌槽位模板（v1.1）：象限 1（11-17，右上）t<0、象限 2（21-27，左上）t>0，
# |t| 复用下颌位宽模板（上下颌位宽差异 v2 再细分；当前保证两颌同构可分析）。
UPPER_SLOT_T: dict[int, float] = {
    17: -0.9286, 16: -0.7571, 15: -0.5143, 14: -0.3286, 13: -0.1429,
    12: -0.0357, 11: -0.0071,
    21: 0.0071, 22: 0.0357, 23: 0.1429, 24: 0.3286, 25: 0.5143,
    26: 0.7571, 27: 0.9286,
}


def slot_table(jaw: str) -> dict[int, float]:
    """按颌位返回槽位模板（lower→SLOT_T；upper→UPPER_SLOT_T）。"""
    return UPPER_SLOT_T if str(jaw).lower() == "upper" else SLOT_T


@dataclass(frozen=True)
class ToothCandidate:
    """由几何/分割得到的牙候选（弧参数由上层弓拟合归一化后填入）。"""

    arch_t: float                  # 归一化弓参数位置
    size: float                    # 尺寸先验（体积/冠宽，相对值）
    source: str = "mesh_cc"        # 产生者（RE0-MODEL-PRIORITY-001 溯源）
    segmentation_ref: str | None = None


def match_slots(candidates: list[ToothCandidate],
                slots: dict[int, float] | None = None,
                max_dist: float = 0.35,
                ) -> tuple[dict[int, ToothCandidate], list[ToothCandidate]]:
    """候选 ↔ 槽位 最小代价匹配。

    返回 (matched: fdi→candidate, unmatched_candidates)。
    代价 = |t_cand - t_slot| × (1 + 0.5×|log(size/中位尺寸)|)；
    距离超过 max_dist 的配对被禁止（避免远端乱配）。
    """
    if slots is None:
        slots = SLOT_T
    if not candidates:
        return {}, []
    try:
        from scipy.optimize import linear_sum_assignment
    except ImportError as exc:         # scipy 为生产依赖——不再留悬空回退
        raise ImportError(
            "缺牙槽位匹配依赖 scipy（requirements 生产依赖）；"
            "旧版 greedy 回退已移除（原引用不存在 greedy.py，属审计 G8 断链）") from exc
    fdis = sorted(slots)
    sizes = np.array([c.size for c in candidates], dtype=float)
    med = float(np.median(sizes)) if len(sizes) else 1.0
    cost = np.full((len(candidates), len(fdis)), 1e3)
    for i, cand in enumerate(candidates):
        for j, fdi in enumerate(fdis):
            dist = abs(cand.arch_t - slots[fdi])
            if dist <= max_dist:
                size_pen = abs(np.log(max(cand.size, 1e-6) / max(med, 1e-6)))
                # 1e-6×列序 作确定性平局打破：中线两侧距离几乎相等的配对
                # 稳定偏向各自的规范槽位，避免 Hungarian 任意解摇摆
                cost[i, j] = dist * (1.0 + 0.5 * size_pen) + 1e-6 * j
    rows, cols = linear_sum_assignment(cost)
    matched: dict[int, ToothCandidate] = {}
    used: set[int] = set()
    for i, j in zip(rows, cols):
        if cost[i, j] < 100.0:         # 1e3 = 不可配
            matched[fdis[j]] = candidates[i]
            used.add(i)
    _ = fdis  # 顺序即打破平局的次序（scipy 稳定取最小列序）
    unmatched = [c for k, c in enumerate(candidates) if k not in used]
    return matched, unmatched
