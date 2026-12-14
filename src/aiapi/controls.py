# -*- coding: utf-8 -*-
"""调用可靠性控制：限流 / 并发 / 成本保护 / 错误分类。

设计原则：宁可明确拒绝，也不无限重试或重复扣费。
- 限流：每 provider 令牌桶（默认 60 次/分钟，可用 RE0_AI_RPM 调整）；
- 并发：每 provider 信号量（默认 4，RE0_AI_MAX_CONCURRENCY）；
- 成本：单次调用与当日累计上限（需配置单价才生效，未知单价不编造）；
- 错误分类：认证/参数错误不可重试；超时/网络/5xx/429 可重试但有上限。
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any

from .errors import AIAPIError, AIUnavailable


class RateLimiter:
    def __init__(self, rpm: int) -> None:
        self.capacity = max(1, int(rpm))
        self._tokens = float(self.capacity)
        self._updated = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, timeout_s: float = 10.0) -> bool:
        """取一个令牌；不足时短等，超时明确拒绝（不无限等待）。"""
        deadline = time.monotonic() + max(0.0, timeout_s)
        with self._lock:
            while True:
                now = time.monotonic()
                self._tokens = min(
                    self.capacity,
                    self._tokens + (now - self._updated) * self.capacity / 60.0)
                self._updated = now
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return True
                if now >= deadline:
                    return False
                time.sleep(min(0.2, deadline - now))


class ConcurrencyGate:
    def __init__(self, limit: int) -> None:
        self._sem = threading.BoundedSemaphore(max(1, int(limit)))

    def acquire(self, timeout_s: float = 30.0) -> bool:
        return self._sem.acquire(timeout=max(0.0, timeout_s))

    def release(self) -> None:
        try:
            self._sem.release()
        except ValueError:
            pass


class CostGuard:
    """成本保护：单价已知时才生效；未知则记录 NOT_VERIFIED 不拦截。"""

    def __init__(self, per_call_usd: float | None,
                 daily_usd: float | None) -> None:
        self.per_call = per_call_usd
        self.daily = daily_usd
        self._spent_today = 0.0
        self._day = time.strftime("%Y-%m-%d")
        self._lock = threading.Lock()

    def check(self, *, input_tokens: int, output_tokens: int,
              price_in: float | None, price_out: float | None) -> None:
        if price_in is None and price_out is None:
            return
        estimate = ((input_tokens / 1_000_000) * (price_in or 0.0)
                    + (output_tokens / 1_000_000) * (price_out or 0.0))
        if self.per_call is not None and estimate > self.per_call:
            raise AIAPIError(
                f"预计费用 ${estimate:.4f} 超过单次上限 ${self.per_call:.4f}，已拒绝")
        with self._lock:
            day = time.strftime("%Y-%m-%d")
            if day != self._day:
                self._day, self._spent_today = day, 0.0
            if self.daily is not None and self._spent_today + estimate > self.daily:
                raise AIAPIError(
                    f"当日累计预计费用将超过上限 ${self.daily:.4f}，已拒绝")
            self._spent_today += estimate

    def record(self, cost: float | None) -> None:
        if cost is None:
            return
        with self._lock:
            self._spent_today += cost


def retryable(exc: BaseException) -> bool:
    """是否可重试：仅网络/超时/429/5xx 可重试；认证/参数错误绝不重试。"""
    text = str(exc)
    if not isinstance(exc, AIUnavailable):
        return False
    low = text.lower()
    if any(k in low for k in ("401", "403", "unauthorized", "invalid api key",
                              "400", "invalid_request")):
        return False
    return True


def env_float(name: str, default: float | None) -> float | None:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default
