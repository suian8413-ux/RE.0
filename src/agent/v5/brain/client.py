# -*- coding: utf-8 -*-
"""V5Brain 模型客户端：HttpVLMClient 的决策专用薄封装。

- 复用既有独立 VLM 服务（Qwen3-VL-4B，127.0.0.1:8010）；
- 贪婪解码（确定性决策）；
- 每次调用记录延迟与原始输出（可追溯）；
- 服务不可用/输出不合法 → 抛 BrainUnavailable / 返回 None，由调用方
  回退规则规划器（fail-closed，绝不静默降级成假决策）。
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

DEFAULT_VLM_URL = "http://127.0.0.1:8010"


class BrainUnavailable(RuntimeError):
    """模型服务不可达或连续输出不合法——调用方应回退规则层。"""


@dataclass
class BrainCallMeta:
    latency_ms: float = 0.0
    raw_text: str = ""
    retries: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


class BrainClient:
    def __init__(self, base_url: str | None = None,
                 timeout: float = 180.0,
                 max_new_tokens: int = 512) -> None:
        self.base_url = (base_url
                         or os.environ.get("RE0_VLM_URL")
                         or DEFAULT_VLM_URL).rstrip("/")
        self.timeout = float(timeout)
        self.max_new_tokens = int(
            os.environ.get("RE0_BRAIN_MAX_NEW_TOKENS", max_new_tokens))
        self._client: Any | None = None

    # ── 惰性客户端 ───────────────────────────────────────

    def _http(self) -> Any:
        if self._client is None:
            from src.agent.vlm.http_client import HttpVLMClient
            self._client = HttpVLMClient(self.base_url, timeout=self.timeout)
        return self._client

    def health(self) -> dict[str, Any] | None:
        try:
            return self._http().health()
        except Exception:  # noqa: BLE001
            return None

    # ── 决策调用 ─────────────────────────────────────────

    def decide_raw(self, system_prompt: str,
                   user_message: str) -> tuple[dict[str, Any] | None, BrainCallMeta]:
        """调用模型拿原始 JSON dict；失败返回 (None, meta)。"""
        meta = BrainCallMeta()
        start = time.perf_counter()
        try:
            raw_text = self._http().generate(
                [{"role": "system", "content": system_prompt},
                 {"role": "user", "content": [
                     {"type": "text", "text": user_message}]}],
                max_new_tokens=self.max_new_tokens,
                do_sample=False)
        except Exception as exc:  # noqa: BLE001
            meta.extra["error"] = f"{type(exc).__name__}: {exc}"[:300]
            meta.latency_ms = (time.perf_counter() - start) * 1000
            return None, meta
        meta.latency_ms = (time.perf_counter() - start) * 1000
        meta.raw_text = raw_text
        from src.agent.vlm.validators import extract_json
        try:
            payload = extract_json(raw_text)
        except Exception:  # noqa: BLE001
            meta.extra["parse_error"] = "extract_json 失败"
            return None, meta
        if isinstance(payload, dict):
            return payload, meta
        meta.extra["parse_error"] = "载荷不是对象"
        return None, meta

    def decide(self, system_prompt: str, user_message: str, *,
               max_attempts: int = 2) -> tuple[dict[str, Any] | None, BrainCallMeta]:
        """带一次重试的决策调用（两轮都不合法 → None，调用方回退）。"""
        aggregated: BrainCallMeta | None = None
        for attempt in range(1, max_attempts + 1):
            payload, meta = self.decide_raw(system_prompt, user_message)
            meta.retries = attempt - 1
            if aggregated is None:
                aggregated = meta
            else:
                aggregated.retries = meta.retries
                aggregated.extra.update(
                    {f"attempt{attempt}_{k}": v
                     for k, v in meta.extra.items()})
                aggregated.latency_ms += meta.latency_ms
                if meta.raw_text:
                    aggregated.raw_text = meta.raw_text
            if payload is not None:
                return payload, aggregated
        return None, aggregated or BrainCallMeta()
