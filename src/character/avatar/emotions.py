# -*- coding: utf-8 -*-
"""情绪引擎 —— 情绪与状态分离（计划 §6.3）。

规则：
  - 情绪必须是 ACP_EMOTIONS 之一，非法输入被拒绝（不抛异常）；
  - 情绪必须可恢复：每个情绪带 hold 时长，到期自动回落 neutral，
    不得让一次情绪判断永久影响后续对话；
  - 时钟可注入（测试确定性）。

依赖：仅 Python 标准库。
"""
from __future__ import annotations

import time

from .protocol import ACP_EMOTIONS

__all__ = ["EmotionEngine"]

DEFAULT_HOLD_S = 12.0


class EmotionEngine:
    """当前情绪 + 到期自动回落。所有方法不抛异常。"""

    def __init__(self, clock=time.time, default_hold_s: float = DEFAULT_HOLD_S):
        self._clock = clock
        self._default_hold_s = max(0.5, float(default_hold_s))
        self._emotion = "neutral"
        self._source = "default"
        self._expires_at = 0.0  # 0 = neutral 常驻

    def set(self, emotion, hold_s=None, source="model") -> bool:
        """设置情绪。非法情绪返回 False（拒绝，不抛异常）。"""
        if emotion not in ACP_EMOTIONS:
            return False
        if hold_s is None:
            hold_s = self._default_hold_s
        try:
            hold_s = max(0.5, float(hold_s))
        except (TypeError, ValueError):
            hold_s = self._default_hold_s
        self._emotion = emotion
        self._source = str(source or "model")[:64]
        self._expires_at = 0.0 if emotion == "neutral" else self._clock() + hold_s
        return True

    def current(self, now=None) -> dict:
        """返回 {'emotion', 'remaining_s', 'source'}；到期自动回落 neutral。"""
        now = self._clock() if now is None else now
        if self._emotion != "neutral" and self._expires_at and now >= self._expires_at:
            self._emotion = "neutral"
            self._source = "decay"
            self._expires_at = 0.0
        remaining = 0.0
        if self._expires_at:
            remaining = max(0.0, self._expires_at - now)
        return {"emotion": self._emotion, "remaining_s": round(remaining, 3), "source": self._source}

    def reset(self, source="reset") -> None:
        self._emotion = "neutral"
        self._source = source
        self._expires_at = 0.0
