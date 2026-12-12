# -*- coding: utf-8 -*-
"""多病例验证发现的真实缺陷回归：_detect_jaw 对「上下颌」合并指称误判 lower。

缺陷链（2026-11-17，task_20261117_124426_6ce97170 等四例 FAILED）：
用户消息「自动判断上下颌」含子串「下颌」→ intent.jaw="lower" → planner
把 jaw=lower 写进 segment 步骤 → upper 网格用 lower 模型+lower 标注 →
CrownInputError: 标注数 != 顶点数。

修复：合并指称（上下颌/上下牙/上、下颌 等）返回 None（不猜），
planner 回退 jaw=auto，由判颌分类器决定（实测 upper 置信度 0.979）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent.v5.intent import SEGMENTATION, _detect_jaw, classify  # noqa: E402


@pytest.mark.parametrize("text,expected", [
    # 合并指称 → None（不猜，走 auto）
    ("自动判断上下颌", None),
    ("上下牙都要分割", None),
    ("把上、下颌都分割出来", None),
    ("上/下颌分割", None),
    # 单侧指称保持原语义
    ("做下颌分割", "lower"),
    ("下牙", "lower"),
    ("下半口", "lower"),
    ("lower case", "lower"),
    ("上颌分割", "upper"),
    ("上半口", "upper"),
    ("UPPER", "upper"),
    # 自动
    ("自动判断", "auto"),
    ("全自动判断处理", "auto"),
    # 未提及 → None
    ("帮我分割牙齿", None),
])
def test_detect_jaw_combined_reference_not_lower(text, expected):
    assert _detect_jaw(text) == expected


def test_classify_upper_path_message_yields_no_jaw():
    """真实失败消息复现：文件路径含 upper + 消息含「自动判断上下颌」。

    修复前：jaw="lower"（子串误匹配）→ 上颌病例按 lower 跑 → 任务 FAILED。
    修复后：jaw=None → planner_v5 L269 fallback "auto" → 判颌分类器决策。
    """
    msg = ("请对文件 D:\\RE.0\\data\\raw\\train\\upper\\013FHA7K_upper.obj "
           "做牙齿分割（自动判断上下颌），病例名 013FHA7K，"
           "并把结果整理成产物。")
    intent = classify(msg, str(ROOT))
    assert intent.kind == SEGMENTATION
    assert intent.jaw is None


def test_classify_explicit_lower_still_lower():
    """显式说下颌的既有行为不得回归。"""
    msg = "帮我把病例 00OMSZGW 的下颌分割出来，文件 D:\\RE.0\\x.obj"
    intent = classify(msg, str(ROOT))
    assert intent.kind == SEGMENTATION
    assert intent.jaw == "lower"
