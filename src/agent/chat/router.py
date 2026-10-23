"""规则意图路由：不依赖模型，Day 8 作为 VLM 的兜底。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_SAMPLE_ID_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?=[A-Za-z0-9._-]*\d)"
    r"[A-Za-z0-9][A-Za-z0-9._-]{4,}"
    r"(?:_(?:upper|lower))?"
    r"(?![A-Za-z0-9])"
)
_FDI_RE = re.compile(r"(\d{2})\s*号(?:牙)?")
_QUOTED_PATH_RE = re.compile(
    r"[\"']([^\"']+\.(?:obj|stl|ply))[\"']", re.IGNORECASE)
_WIN_PATH_RE = re.compile(
    r"([A-Za-z]:[\\/][^\s\"']+\.(?:obj|stl|ply))", re.IGNORECASE)
_POSIX_PATH_RE = re.compile(
    r"(/[^\s\"']+\.(?:obj|stl|ply))", re.IGNORECASE)
_REL_PATH_RE = re.compile(
    r"([^\s\"']+[\\/][^\s\"']+\.(?:obj|stl|ply))", re.IGNORECASE)

_SEGMENT_WORDS = ("分割", "切分", "跑一下", "跑这个", "处理一下", "重新跑")
_RENDER_WORDS = ("渲染", "出图", "拼图", "生成图", "重新渲染")
_EXPORT_WORDS = ("导出", "打包", "zip")
_METRIC_WORDS = ("指标", "质检", "质量", "问题", "破面", "非流形", "漏洞",
                 "边缘", "报告", "怎么样")
_KNOWLEDGE_WORDS = ("为什么", "是什么", "怎么", "如何", "在哪", "哪里",
                    "区别", "支持", "限制", "文档", "意思", "原理", "可用",
                    "能不能", "可以吗")
_EMOTION_WORDS = ("担心", "害怕", "焦虑", "紧张", "难受", "不安", "怕",
                  "放心")
_PRONOUNS = ("这个", "该", "它", "这颗", "这个病例", "刚才那个")


@dataclass
class Route:
    intent: str
    arguments: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.9
    reason: str = ""
    emotion: bool = False
    raw_text: str = ""


def _extract_sample_id(text: str, current_sample: str | None) -> str | None:
    matches = _SAMPLE_ID_RE.findall(text)
    if matches:
        return matches[0]
    if current_sample and any(word in text for word in _PRONOUNS):
        return current_sample
    return None


def _extract_fdi(text: str) -> int | None:
    match = _FDI_RE.search(text)
    if not match:
        return None
    value = int(match.group(1))
    return value if 11 <= value <= 48 else None


def _extract_path(text: str) -> str | None:
    for pattern in (_QUOTED_PATH_RE, _WIN_PATH_RE, _POSIX_PATH_RE,
                    _REL_PATH_RE):
        match = pattern.search(text)
        if match:
            return match.group(1)
    return None


def _jaw(text: str) -> str:
    if "上颌" in text or "上颚" in text:
        return "upper"
    if "下颌" in text or "下颚" in text:
        return "lower"
    return "auto"


def _mode(text: str) -> str:
    if "不切" in text or "不切割" in text or "no_cut" in text:
        return "no_cut"
    if "切冠" in text or "切割" in text or "cut" in text:
        return "cut"
    return "auto"


def route_rule(text: str, current_sample: str | None = None) -> Route:
    raw = text.strip()
    if not raw:
        return Route("unknown", raw_text=raw, confidence=0.0)
    lowered = raw.lower()
    emotion = any(word in lowered for word in _EMOTION_WORDS)

    if any(word in lowered for word in
           ("删除", "删掉", "清空", "重训", "重新训练", "改配置",
            "执行命令", "运行命令")):
        return Route("dangerous", emotion=emotion, raw_text=raw,
                     confidence=1.0, reason="危险操作关键词")

    sample_id = _extract_sample_id(raw, current_sample)
    path = _extract_path(raw)

    # 跑分割：有路径，或明确说“分割/跑一下”但没有路径 → 追问路径
    if path and any(word in lowered for word in _SEGMENT_WORDS):
        return Route("run_segmentation", {
            "input_path": path,
            "jaw": _jaw(raw),
            "mode": _mode(raw),
            "overwrite": False,
        }, confidence=0.96, emotion=emotion, raw_text=raw,
            reason="文件路径 + 分割意图")
    if any(word in lowered for word in _SEGMENT_WORDS) and not path:
        return Route("clarify", {
            "question": "请给我网格文件路径（.obj/.stl/.ply），"
                        "并说明上颌/下颌；不说明就用自动判颌。"
        }, confidence=0.5, emotion=emotion, raw_text=raw)

    # 渲染 / 导出
    if any(word in lowered for word in _RENDER_WORDS):
        if sample_id:
            return Route("render_sample", {
                "sample_id": sample_id, "force": False, "size": 512,
            }, confidence=0.93, emotion=emotion, raw_text=raw)
        return Route("clarify", {
            "question": "要渲染哪个病例？给我 sample_id，例如 01343APK_upper。"
        }, confidence=0.5, emotion=emotion, raw_text=raw)

    if any(word in lowered for word in _EXPORT_WORDS):
        if sample_id:
            return Route("export_report", {
                "sample_id": sample_id, "include_renders": False,
            }, confidence=0.92, emotion=emotion, raw_text=raw)
        return Route("clarify", {
            "question": "要导出哪个病例？给我 sample_id。"
        }, confidence=0.5, emotion=emotion, raw_text=raw)

    # 列病例
    if any(word in lowered for word in
           ("列出", "有哪些病例", "病例列表", "历史记录", "样本列表",
            "最近.*病例")):
        return Route("list_samples", {"limit": 10},
                     confidence=0.95, emotion=emotion, raw_text=raw)

    # FDI 牙位：问“是什么/哪颗/位置” → explain；问“为什么/支持/限制” → 文档
    fdi = _extract_fdi(raw)
    if fdi is not None:
        if any(word in lowered for word in ("为什么", "支持", "限制", "没有",
                                            "缺失", "未分割")):
            return Route("search_docs", {"query": raw, "top_k": 5},
                         confidence=0.85, emotion=emotion, raw_text=raw)
        return Route("explain_fdi", {"tooth_id": fdi},
                     confidence=0.95, emotion=emotion, raw_text=raw)
    if "智齿" in raw and any(word in lowered for word in _KNOWLEDGE_WORDS):
        return Route("search_docs", {"query": raw, "top_k": 5},
                     confidence=0.85, emotion=emotion, raw_text=raw)

    # 查病例 / 看指标
    if sample_id and any(word in lowered for word in
                         ("怎么样", "信息", "什么颌", "多少颗", "牙数",
                          "报告", "指标", "质检", "质量", "问题", "破面",
                          "非流形", "边缘", "图")):
        include_metrics = any(word in lowered for word in _METRIC_WORDS)
        include_render = any(word in lowered for word in ("渲染", "图", "拼图"))
        return Route("sample_report", {
            "sample_id": sample_id,
            "include_metrics": include_metrics,
            "include_render": include_render,
        }, confidence=0.93, emotion=emotion, raw_text=raw)

    # 项目知识
    if any(word in lowered for word in _KNOWLEDGE_WORDS):
        return Route("search_docs", {"query": raw, "top_k": 5},
                     confidence=0.85, emotion=emotion, raw_text=raw)

    # 只给了一个 sample_id：默认看病例概况
    if sample_id:
        return Route("sample_report", {
            "sample_id": sample_id,
            "include_metrics": True,
            "include_render": False,
        }, confidence=0.8, emotion=emotion, raw_text=raw)

    # 帮助 / 寒暄
    if any(word in lowered for word in ("帮助", "能做什么", "功能", "工具")):
        return Route("help", emotion=emotion, raw_text=raw)
    if any(word in lowered for word in ("你好", "您好", "hello", "hi", "在吗")):
        return Route("greeting", emotion=emotion, raw_text=raw)
    if any(word in lowered for word in ("谢谢", "感谢", "thanks")):
        return Route("thanks", emotion=emotion, raw_text=raw)
    if any(word in lowered for word in ("再见", "拜拜", "bye")):
        return Route("bye", emotion=emotion, raw_text=raw)

    if emotion:
        return Route("emotional_support", emotion=True, raw_text=raw)

    return Route("unknown", emotion=emotion, raw_text=raw, confidence=0.2)
