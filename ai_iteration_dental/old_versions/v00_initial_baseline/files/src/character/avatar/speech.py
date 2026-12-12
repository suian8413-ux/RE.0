# -*- coding: utf-8 -*-
"""口型序列生成（M4 · 计划 §8）。

诚实声明（计划 §8.3 原文："不能将简单音量驱动宣称为准确音素同步"）：
  - RE.0 当前**没有** TTS / 语音系统（M4 审计实证：src/ 全树零命中）；
  - 本模块提供的 text_to_visemes() 是**文本节拍近似**——按字符元音启发式映射
    viseme + 固定节拍，不是音素级同步；
  - 当 RE.0 未来接入真实 TTS 音频时，应改用振幅驱动（渲染端 AnalyserNode RMS →
    mouthOpen）或 TTS 的音素/viseme 时间信息，届时本函数降级为兜底；
  - 渲染端（avatar-control 页）另支持浏览器 speechSynthesis 词边界驱动（同为近似）。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

__all__ = ["text_to_visemes", "VISEME_TIMING"]

# 与 manifests/ruic2d_p01_kujira.json capabilities.visemes 一致
VISEME_IDS = ("silent", "small_open", "mid_open", "wide_open", "round")

# 中文/拼音元音启发式 → viseme（近似，非音素）
_CJK_VOWEL_MAP = {
    "a": "wide_open", "o": "round", "e": "mid_open",
    "i": "small_open", "u": "round", "v": "round", "ü": "round",
}
_LATIN_VOWEL_MAP = {"a": "wide_open", "o": "round", "e": "mid_open", "i": "small_open", "u": "round"}

CJK_CHAR_MS = 130     # 中文字符节拍
LATIN_CHAR_MS = 60    # 拉丁字符节拍
PAUSE_MS = 200        # 标点停顿（口型回到 silent）
MAX_TOTAL_MS = 30000  # 单次口型序列上限（防超长文本刷爆时间线）
MAX_ITEMS = 400


def text_to_visemes(text: str) -> list:
    """回复文本 → viseme 时间线 [{id, dur_ms}]（节拍近似，非音素同步）。

    规则：中文按元音成分映射；拉丁词按元音字母映射；标点/空白 → 静音停顿；
    同 id 相邻合并；总时长与条数双重上限。
    永不抛异常；空输入返回 []。
    """
    if not isinstance(text, str) or not text:
        return []
    timeline: list = []
    total = 0
    try:
        for ch in text:
            if total >= MAX_TOTAL_MS or len(timeline) >= MAX_ITEMS:
                break
            low = ch.lower()
            if ch.isspace() or ch in "，。！？；：、,.!?;:~—…\"'()[]{}<>《》":
                dur = PAUSE_MS if ch in "，。！？；：,.!?;:" else 80
                timeline.append({"id": "silent", "dur_ms": dur})
                total += dur
                continue
            vid = None
            if "\u4e00" <= ch <= "\u9fff":
                # 中文：整字按 CJK 节拍；元音成分近似查表中不含汉字——
                # 汉字本身不是元音字母，这里用固定交替节拍模拟开合（诚实标注为近似）
                vid = _CJK_VOWEL_MAP.get(low)
                if vid is None:
                    # 按位置交替：奇偶字轮换 mid_open/small_open，制造开合节拍
                    vid = "mid_open" if (len(timeline) % 2 == 0) else "small_open"
                dur = CJK_CHAR_MS
            elif low in _LATIN_VOWEL_MAP:
                vid = _LATIN_VOWEL_MAP[low]
                dur = LATIN_CHAR_MS
            else:
                # 辅音/数字：轻微开合
                vid = "small_open"
                dur = LATIN_CHAR_MS
            if vid and dur:
                timeline.append({"id": vid, "dur_ms": dur})
                total += dur
    except Exception:  # noqa: BLE001 —— 永不抛
        return timeline if timeline else []
    # 相邻同 id 合并（含 silent 连续停顿）
    merged: list = []
    for item in timeline:
        if merged and merged[-1]["id"] == item["id"]:
            merged[-1]["dur_ms"] += item["dur_ms"]
        else:
            merged.append(item)
    return merged[:MAX_ITEMS]


def sequence_total_ms(timeline: list) -> int:
    """时间线总时长（校验用）。"""
    try:
        return sum(int(x.get("dur_ms", 0)) for x in timeline if isinstance(x, dict))
    except Exception:  # noqa: BLE001
        return 0
