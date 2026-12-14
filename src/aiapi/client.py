# -*- coding: utf-8 -*-
"""统一模型客户端：按任务路由 → 多 provider 故障切换 → 统计 → 隐私闸门。

实现 ``generate`` / ``generate_json`` / ``health``，可直接替换 HttpVLMClient
注入 VLMRouter / BrainClient / VLMResponder，业务侧零供应商耦合。
"""
from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Any, Callable

from .config import AIConfig, load_config
from .errors import (
    AIAllProvidersFailed,
    AIAPIError,
    AINotConfigured,
    AIUnavailable,
)
from .privacy import enforce as enforce_privacy
from .providers import BaseProvider, Transport, make_provider
from .usage import UsageTracker, get_usage_tracker
from . import controls

RequestCancel = Callable[[], bool]


class CloudModelClient:
    def __init__(self, config: AIConfig | None = None, *,
                 root: str | Path | None = None,
                 task: str = "default",
                 transport: Transport | None = None,
                 usage: UsageTracker | None = None,
                 should_cancel: RequestCancel | None = None) -> None:
        self._base = Path(root) if root else Path(__file__).resolve().parents[2]
        self.config = config or load_config(self._base)
        self.task = task
        self._transport = transport
        self._usage = usage or get_usage_tracker(self._base)
        self._should_cancel = should_cancel
        self._providers: dict[str, BaseProvider] = {}
        self._store = None
        if config is None:
            from .store import ConfigStore
            self._store = ConfigStore(self._base)
            self.config = self._store.load()
        self._sig = self._store.signature() if self._store is not None else None
        # 可靠性控制（环境变量可调；默认宁可拒绝也不无限重试/重复扣费）
        self._limiters: dict[str, controls.RateLimiter] = {}
        self._gates: dict[str, controls.ConcurrencyGate] = {}
        self._rpm = controls.env_int("RE0_AI_RPM", 60)
        self._concurrency = controls.env_int("RE0_AI_MAX_CONCURRENCY", 4)
        self._cost_guard = controls.CostGuard(
            controls.env_float("RE0_AI_MAX_COST_PER_CALL_USD", None),
            controls.env_float("RE0_AI_DAILY_COST_USD", None))

    def reload_if_changed(self) -> bool:
        """配置 revision/mtime 变化即重载并清空 provider 缓存（无需重启）。"""
        if self._store is None:
            return False
        sig = self._store.signature()
        if sig == self._sig:
            return False
        self.config = self._store.load()
        self._sig = sig
        self._providers.clear()
        return True

    # ── 候选模型 ───────────────────────────────────────────
    def _candidates(self, task: str | None = None) -> list[tuple[str, Any, Any]]:
        self.reload_if_changed()
        names = self.config.route_for(task or self.task)
        if not names:
            return []
        out = []
        for name in names:
            model = self.config.models.get(name)
            if model is None or not model.enabled:
                continue
            provider = self.config.providers.get(model.provider)
            if provider is None or not provider.enabled:
                continue
            if not (self.config.api_key(model.provider)):
                continue    # 无凭证 = 该模型未配置，静默跳过
            out.append((name, model, provider))
        return out

    def _provider(self, spec):  # noqa: ANN001
        if spec.name not in self._providers:
            self._providers[spec.name] = make_provider(
                spec, self.config.api_key(spec.name) or "", self._transport)
        return self._providers[spec.name]

    # ── 核心调用 ───────────────────────────────────────────
    def _call(self, messages: list[dict[str, Any]], *,
              max_new_tokens: int, temperature: float | None = None,
              top_p: float | None = None, json_mode: bool = False,
              task: str | None = None) -> tuple[str, dict[str, Any]]:
        enforce_privacy(self._base, task or self.task, messages,
                        self.config.allow_external_patient_images)
        candidates = self._candidates(task)
        if not candidates:
            raise AINotConfigured(
                "没有可用的云端模型：请配置 configs/ai_models.json（或 RE0_AI_CONFIG）"
                " 并设置对应 API Key 环境变量，或启用 provider/model。")

        # 成本预检（按最大 token 估算；单价未知则不拦截）
        for _, model, _ in candidates:
            self._cost_guard.check(
                input_tokens=0, output_tokens=model.max_new_tokens,
                price_in=model.price_in_per_mtok,
                price_out=model.price_out_per_mtok)

        attempts: list[str] = []
        for logical_name, model, provider_spec in candidates:
            if self._should_cancel and self._should_cancel():
                raise AIAPIError("请求已取消")
            name = provider_spec.name
            limiter = self._limiters.setdefault(name, controls.RateLimiter(self._rpm))
            gate = self._gates.setdefault(
                name, controls.ConcurrencyGate(self._concurrency))
            if not limiter.acquire():
                attempts.append(f"{name}/{logical_name}: rate_limited（已拒绝，不排队扣费）")
                continue
            if not gate.acquire(timeout_s=30.0):
                attempts.append(f"{name}/{logical_name}: concurrency_full（已拒绝）")
                continue
            try:
                provider = self._provider(provider_spec)
                for attempt in range(provider_spec.max_retries + 1):
                    if self._should_cancel and self._should_cancel():
                        raise AIAPIError("请求已取消")
                    started = time.perf_counter()
                    try:
                        resp = provider.chat(
                            messages, model.model_id,
                            max_new_tokens=min(max_new_tokens, model.max_new_tokens),
                            temperature=temperature, top_p=top_p, json_mode=json_mode)
                        self._usage.record(
                            task=task or self.task, provider=name, model=logical_name,
                            input_tokens=resp.input_tokens,
                            output_tokens=resp.output_tokens,
                            latency_ms=(time.perf_counter() - started) * 1000,
                            ok=True, price_in=model.price_in_per_mtok,
                            price_out=model.price_out_per_mtok)
                        return resp.text, {"provider": name, "model": logical_name,
                                           "input_tokens": resp.input_tokens,
                                           "output_tokens": resp.output_tokens}
                    except AIAPIError as exc:
                        elapsed = (time.perf_counter() - started) * 1000
                        attempts.append(f"{name}/{logical_name}#{attempt}: "
                                        f"{type(exc).__name__}: {str(exc)[:200]}")
                        self._usage.record(
                            task=task or self.task, provider=name, model=logical_name,
                            latency_ms=elapsed, ok=False, error_type=type(exc).__name__,
                            price_in=model.price_in_per_mtok,
                            price_out=model.price_out_per_mtok)
                        if controls.retryable(exc) and attempt < provider_spec.max_retries:
                            if self._should_cancel and self._should_cancel():
                                raise AIAPIError("请求已取消")
                            delay = min(8.0, (2 ** attempt) + random.uniform(0, 0.3))
                            time.sleep(delay)
                            continue
                        break    # 不可重试/重试耗尽 → 切下一个模型
            finally:
                gate.release()
        raise AIAllProvidersFailed(
            "所有候选云端模型均失败（未使用 Mock，如实报错）", attempts)

    # ── VLMClient 兼容接口 ─────────────────────────────────
    def generate(self, messages: list[dict[str, Any]],
                 max_new_tokens: int = 512,
                 do_sample: bool = False,
                 temperature: float | None = None,
                 top_p: float | None = None,
                 max_pixels: int | None = None,
                 repetition_penalty: float | None = None,
                 no_repeat_ngram_size: int | None = None,
                 task: str | None = None) -> str:
        temp = temperature if temperature is not None else (0.7 if do_sample else 0.0)
        text, _ = self._call(messages, max_new_tokens=max_new_tokens,
                             temperature=temp, top_p=top_p,
                             json_mode=False, task=task)
        return text

    def generate_json(self, messages: list[dict[str, Any]],
                      max_new_tokens: int = 512,
                      max_pixels: int | None = None,
                      task: str | None = None) -> dict[str, Any]:
        from src.agent.vlm.validators import extract_json
        text, _ = self._call(messages, max_new_tokens=max_new_tokens,
                             json_mode=True, task=task)
        return extract_json(text)

    def health(self) -> dict[str, Any]:
        candidates = self._candidates()
        rows = []
        for _, _, spec in candidates:
            try:
                rows.append(self._provider(spec).health())
            except Exception as exc:  # noqa: BLE001
                rows.append({"ok": False, "provider": spec.name,
                             "error": f"{type(exc).__name__}: {str(exc)[:160]}"})
        return {"ok": any(r.get("ok") for r in rows) if rows else False,
                "configured": bool(candidates), "providers": rows,
                "stats": self._usage.stats()}


def build_client(task: str = "default", *, root: str | Path | None = None,
                 transport: Transport | None = None,
                 should_cancel: RequestCancel | None = None) -> CloudModelClient:
    return CloudModelClient(root=root, task=task, transport=transport,
                            should_cancel=should_cancel)
