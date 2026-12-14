# -*- coding: utf-8 -*-
"""配置存储/热生效/可靠性控制测试（离线，不用 Mock 冒充真实 API）。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from aiapi import controls  # noqa: E402
from aiapi.client import CloudModelClient  # noqa: E402
from aiapi.errors import AIAPIError, AIUnavailable  # noqa: E402
from aiapi.store import ConfigStore, SecureKeyStore  # noqa: E402


def test_secure_key_store_encrypted(tmp_path):
    ks = SecureKeyStore(tmp_path)
    ks.set("demo", "sk-super-secret-value")
    raw = (tmp_path / "configs" / ".ai_keys.enc").read_bytes()
    assert b"sk-super-secret" not in raw
    assert ks.get("demo") == "sk-super-secret-value"
    ks.delete("demo")
    assert ks.get("demo") is None


def test_config_crud_and_masked_view(tmp_path):
    s = ConfigStore(tmp_path)
    s.upsert_provider("p", kind="openai_compatible", base_url="https://x.test/v1",
                      api_key="sk-hidden")
    s.upsert_model("m", provider="p", model_id="mid")
    s.set_routes({"default": ["m"]})
    view = s.masked_view()
    assert view["providers"][0]["key_set"] is True
    assert "sk-hidden" not in str(view)
    assert s.load().api_key("p") == "sk-hidden"
    s.delete_provider("p")
    assert not s.load().models


def test_hot_reload_without_restart(tmp_path):
    s = ConfigStore(tmp_path)
    client = CloudModelClient(root=tmp_path)
    assert not client._candidates()
    s.upsert_provider("p", kind="openai_compatible", base_url="https://x.test/v1",
                      api_key="k")
    s.upsert_model("m", provider="p", model_id="mid")
    s.set_routes({"default": ["m"]})
    assert client._candidates()[0][0] == "m"
    s.toggle_provider("p", False)
    assert not client._candidates()


def test_rate_limiter_rejects_bounded():
    limiter = controls.RateLimiter(1)
    assert limiter.acquire() is True
    assert limiter.acquire(timeout_s=0.05) is False


def test_cost_guard_blocks_unknown_prices_only_when_known():
    guard = controls.CostGuard(per_call_usd=0.001, daily_usd=None)
    # 未知单价：不拦截（不编造费用）
    guard.check(input_tokens=10, output_tokens=10, price_in=None, price_out=None)
    with pytest.raises(AIAPIError):
        guard.check(input_tokens=1_000_000, output_tokens=0,
                    price_in=1.0, price_out=1.0)


def test_retryable_classification():
    assert controls.retryable(AIUnavailable("HTTP 503")) is True
    assert controls.retryable(AIUnavailable("401 unauthorized")) is False
    assert controls.retryable(AIAPIError("bad request")) is False


def test_cancellation_before_call(monkeypatch, tmp_path):
    s = ConfigStore(tmp_path)
    s.upsert_provider("p", kind="openai_compatible", base_url="https://x.test/v1",
                      api_key="k")
    s.upsert_model("m", provider="p", model_id="mid")
    s.set_routes({"default": ["m"]})
    client = CloudModelClient(root=tmp_path, should_cancel=lambda: True)
    with pytest.raises(AIAPIError, match="取消"):
        client.generate([{"role": "user", "content": "hi"}])
