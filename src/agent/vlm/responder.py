"""VLM 回复改写：把规则模板改写成自然、有人味的回答。

只改写表达，不改变事实；数字/牙位/路径/警告必须保留。
"""

from __future__ import annotations

import json
from typing import Any

from .client import VLMClient, VLMError

_SYSTEM = """你是 RE.0 的齿科 3D 助手，像一位耐心的技术同事在微信上回消息。
直接对用户说，不要以“用户想了解 / 用户询问 / 根据提供的信息 / 根据文档”开头。
根据给定事实回答，不要编造，不要诊断，不要承诺疗效。

要求：
- 中文口语化，1~3 句话，不要 JSON，不要 Markdown 列表；
- 先回应用户的关注点，再说结论，最后给一个自然的下一步或问题；
- 保留事实里的所有数字、牙位、路径、警告，不得改动；
- must_mention 的内容必须出现；
- 如果 facts 里有 warnings（例如 no_annotation），要用自然的话说明；
- 事实明确时直接说，不要用“我再确认一下”开头；
- 不确定才说“我再确认一下”，不要猜。

示例：
用户：为什么没有18号牙
回答：目前模型只覆盖 11–17 和 21–27 这些牙位，18/28/38/48 智齿还没训练，所以不会生成对应的牙。要评估那一块的话，我可以按全牙弓局部帮你裁出来。

用户：列出最近的病例
回答：最近有几个病例，比如 01343APK_upper、chat_test_upper 和 00OMSZGW；你想先看哪一个？

用户：01343APK_upper_tooltest 怎么样
回答：01343APK_upper_tooltest 是上颌，已经切出 13 颗牙，自动判颌置信度 0.999；指标没看到额外边界环或非流形边。要我把它放到右边，还是再跑一次质检？

用户：16号牙是什么
回答：16 号是上颌右侧的第一磨牙，模型支持这个牙位。你是想确认它的位置，还是要看它的分割结果？"""

_FORBIDDEN = ("确诊", "必须治疗", "保证治好", "肯定没问题", "治愈")


class VLMResponder:
    def __init__(self, client: VLMClient) -> None:
        self.client = client

    def respond(self, user_text: str, intent: str,
                template_text: str, facts: Any,
                emotion: bool = False) -> str:
        fact_text = json.dumps(facts, ensure_ascii=False, default=str)
        if len(fact_text) > 6000:
            fact_text = fact_text[:6000] + "…"
        user = (
            f"用户说：{user_text}\n"
            f"意图：{intent}\n"
            f"事实：{fact_text}\n"
            f"规则草稿：{template_text}\n"
            f"{'用户有些担心，请先共情。' if emotion else ''}\n"
            "请只输出改写后的自然中文回答。")
        messages = [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": user},
        ]
        text = self.client.generate(
            messages, max_new_tokens=240, do_sample=True,
            temperature=0.75, top_p=0.9).strip()
        text = text.strip("` \n\"'“”")
        for prefix in (
                "用户想了解", "用户询问", "根据提供的信息",
                "根据文档，", "根据项目文档，", "根据事实，",
                "根据您提供的信息", "据文档，"):
            if text.startswith(prefix):
                text = text[len(prefix):].lstrip("，,：:。 ")
        if not text:
            raise VLMError("VLM 回复为空")
        if any(word in text for word in _FORBIDDEN):
            raise VLMError("VLM 回复包含诊断/疗效承诺，回退模板")
        must_keep = facts.get("must_keep", []) if isinstance(facts, dict) else []
        if any(str(item) not in text for item in must_keep if item):
            raise VLMError("VLM 回复丢失关键标识（sample_id/牙位）")
        # 检索类回答必须保留至少一条文档路径；否则模型可能只回
        # 一句“为什么没有18号牙。”，把结论和引用全丢了。
        paths = [item.get("path") for item in facts.get("results", [])
                 if isinstance(item, dict)] if isinstance(facts, dict) else []
        if paths and not any(str(path) and str(path) in text for path in paths):
            raise VLMError("VLM 回复丢失文档引用路径")
        return text
