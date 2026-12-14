# -*- coding: utf-8 -*-
"""统一云端 API 基础设施单元测试（注入假传输，仅验证协议/容错/统计）。

重要：本测试**不是**真实 API 验收，不构成"云端 API 已通过"的证据。
真实验收须在配置真实 Key 后单独执行并记录。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from aiapi.client import CloudModelClient  # noqa: E402
from aiapi.config import AIConfig, ModelSpec, ProviderSpec  # noqa: E402
from aiapi.errors import (  # noqa: E402
    AIAllProvidersFailed,
    AINotConfigured,
    AIPrivacyError,
    AIUnavailable,
)
from aiapi.usage import UsageTracker  # noqa: E402


def _config(*, allow_images: bool = False) -> AIConfig:
    return AIConfig(
        providers={
            "p1": ProviderSpec("p1", "openai_compatible", "https://p1.test/v1",
                               "RE0_TEST_P1_KEY", timeout_s=2, max_retries=0),
            "p2": ProviderSpec("p2", "openai_compatible", "https://p2.test/v1",
                               "RE0_TEST_P2_KEY", timeout_s=2, max_retries=0),
        },
        models={
            "m1": ModelSpec("m1", "p1", "model-one"),
            "m2": ModelSpec("m2", "p2", "model-two"),
        },
        routes={"default": ("m1", "m2")},
        allow_external_patient_images=allow_images,
    )


def _ok_transport(url, payload, headers, timeout):
    return {"choices": [{"message": {"content": "hello"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


def _fail_transport(url, payload, headers, timeout):
    raise AIUnavailable("simulated 503")


def test_no_keys_is_not_configured(monkeypatch):
    monkeypatch.delenv("RE0_TEST_P1_KEY", raising=False)
    monkeypatch.delenv("RE0_TEST_P2_KEY", raising=False)
    client = CloudModelClient(_config(), root=str(REPO_ROOT),
                              transport=_ok_transport)
    with pytest.raises(AINotConfigured):
        client.generate([{"role": "user", "content": "hi"}])


def test_generate_with_injected_transport(monkeypatch):
    monkeypatch.setenv("RE0_TEST_P1_KEY", "unit-test-key")
    client = CloudModelClient(_config(), root=str(REPO_ROOT),
                              transport=_ok_transport,
                              usage=UsageTracker())
    out = client.generate([{"role": "user", "content": "hi"}])
    assert out == "hello"
    stats = client._usage.stats()
    assert stats["total_calls"] == 1
    assert stats["providers"]["p1"]["input_tokens"] == 10
    assert "cost_usd" not in stats["providers"]["p1"]  # 未知单价不编造费用


def test_failover_to_second_provider(monkeypatch):
    monkeypatch.setenv("RE0_TEST_P1_KEY", "k1")
    monkeypatch.setenv("RE0_TEST_P2_KEY", "k2")

    def transport(url, payload, headers, timeout):
        if "p1.test" in url:
            raise AIUnavailable("down")
        return _ok_transport(url, payload, headers, timeout)

    client = CloudModelClient(_config(), root=str(REPO_ROOT),
                              transport=transport, usage=UsageTracker())
    assert client.generate([{"role": "user", "content": "hi"}]) == "hello"
    stats = client._usage.stats()
    assert stats["providers"]["p1"]["ok"] == 0
    assert stats["providers"]["p2"]["ok"] == 1


def test_all_providers_fail_reports_honestly(monkeypatch):
    monkeypatch.setenv("RE0_TEST_P1_KEY", "k1")
    monkeypatch.setenv("RE0_TEST_P2_KEY", "k2")
    client = CloudModelClient(_config(), root=str(REPO_ROOT),
                              transport=_fail_transport, usage=UsageTracker())
    with pytest.raises(AIAllProvidersFailed) as exc:
        client.generate([{"role": "user", "content": "hi"}])
    assert len(exc.value.attempts) == 2


def test_privacy_gate_blocks_image_by_default(monkeypatch):
    monkeypatch.setenv("RE0_TEST_P1_KEY", "k1")
    client = CloudModelClient(_config(), root=str(REPO_ROOT),
                              transport=_ok_transport, usage=UsageTracker())
    messages = [{"role": "user", "content": [
        {"type": "image", "image": "data:image/png;base64,AAAA"},
        {"type": "text", "text": "qc"},
    ]}]
    with pytest.raises(AIPrivacyError):
        client.generate(messages)


def test_privacy_gate_allows_image_when_authorized(monkeypatch):
    monkeypatch.setenv("RE0_TEST_P1_KEY", "k1")
    client = CloudModelClient(_config(allow_images=True), root=str(REPO_ROOT),
                              transport=_ok_transport, usage=UsageTracker())
    messages = [{"role": "user", "content": [
        {"type": "image", "image": "data:image/png;base64,AAAA"},
    ]}]
    assert client.generate(messages) == "hello"


def test_anthropic_wire_format(monkeypatch):
    from aiapi.providers import AnthropicProvider
    spec = ProviderSpec("a", "anthropic", "https://a.test/v1", "RE0_TEST_A_KEY")
    captured = {}

    def transport(url, payload, headers, timeout):
        captured.update(url=url, payload=payload, headers=headers)
        return {"content": [{"type": "text", "text": "ok"}],
                "usage": {"input_tokens": 3, "output_tokens": 2}}

    provider = AnthropicProvider(spec, "k", transport)
    resp = provider.chat([
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "hey"},
    ], "claude-test")
    assert resp.text == "ok"
    assert captured["payload"]["system"] == "sys"
    assert captured["url"].endswith("/messages")
    assert "x-api-key" in captured["headers"]
