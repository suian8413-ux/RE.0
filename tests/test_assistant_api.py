# -*- coding: utf-8 -*-
"""RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001 — 助手服务端契约测试。

覆盖：
  1) avatar_state_override 白名单 / avatar-disabled 降级 / 永不抛异常；
  2) /api/v5/character/avatar/state 路由注册与静默降级；
  3) 路由面纯增量（不改动既有 reset/switch 语义）。
运行：pytest tests/test_assistant_api.py -q
"""
from __future__ import annotations

import threading

import pytest

from src.character.avatar import integration as ai


# ── 1) avatar_state_override 契约 ────────────────────────────────

class FakeAdapter:
    """仅实现 interact/probe 的最小假适配器（记录调用）。"""
    def __init__(self):
        self.calls = []

    def interact(self, request):
        self.calls.append(dict(request) if isinstance(request, dict) else request)
        return {"ok": True}

    def probe(self):
        return {"ok": True}


@pytest.fixture()
def avatar_enabled(monkeypatch):
    """把假适配器注入 integration 模块态（真实 attach 依赖 8797 桥，单测不触网）。"""
    fake = FakeAdapter()
    with ai._lock:
        ai._state.update({"adapter": fake, "enabled": True, "transport": None, "brain": None})
    yield fake
    with ai._lock:
        ai._state.update({"adapter": None, "enabled": False})


def test_state_override_speaking_whitelisted(avatar_enabled):
    r = ai.avatar_state_override("speaking")
    assert r["ok"] is True and r["state"] == "speaking"
    assert avatar_enabled.calls == [{"type": "state_override", "state": "speaking"}]


def test_state_override_all_composer_states(avatar_enabled):
    for st in ("responding", "speaking", "interrupted", "thinking", "listening"):
        assert ai.avatar_state_override(st)["ok"] is True


def test_state_override_rejects_unknown_state(avatar_enabled):
    assert ai.avatar_state_override("dancing")["ok"] is False
    assert ai.avatar_state_override("")["ok"] is False
    assert ai.avatar_state_override(None)["ok"] is False
    assert avatar_enabled.calls == []  # 白名单外不下发


def test_state_override_avatar_disabled_no_throw():
    """avatar 未启用（RE0_AVATAR_DISABLE / 桥断）：ok=False 且不抛异常。"""
    with ai._lock:
        ai._state.update({"adapter": None, "enabled": False})
    assert ai.avatar_state_override("speaking") == {"ok": False, "error": "avatar-disabled"}


def test_state_override_adapter_boom_no_throw(monkeypatch):
    """适配器 interact 抛异常：函数吞掉并返回 ok=False（组合根永不抛契约）。"""
    class Boom:
        def interact(self, _):
            raise RuntimeError("boom")
    with ai._lock:
        ai._state.update({"adapter": Boom(), "enabled": True})
    r = ai.avatar_state_override("speaking")
    assert r["ok"] is False and "boom" in str(r.get("error", ""))


# ── 2) Flask 路由注册与静默降级 ─────────────────────────────────

@pytest.fixture()
def flask_app():
    """导入组合根（路由装饰在 import 时生效；avatar attach 为惰性不受影响）。"""
    from src.server import app as appmod
    return appmod.app


def test_route_registered(flask_app):
    rules = {r.rule for r in flask_app.url_map.iter_rules()}
    assert "/api/v5/character/avatar/state" in rules
    # 纯增量：既有路由语义原样保留
    assert "/api/v5/character/avatar/reset" in rules
    assert "/api/v5/character/avatar/switch" in rules


def test_route_disabled_avatar_returns_ok_false(flask_app, monkeypatch):
    """avatar 未启用时路由静默降级（HTTP 200 + ok:false），不 500。"""
    with ai._lock:
        ai._state.update({"adapter": None, "enabled": False})
    client = flask_app.test_client()
    resp = client.post("/api/v5/character/avatar/state", json={"state": "speaking"})
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is False


def test_route_enabled_forwards_state(flask_app, avatar_enabled):
    client = flask_app.test_client()
    resp = client.post("/api/v5/character/avatar/state", json={"state": "speaking"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ok"] is True and body["state"] == "speaking"
    assert avatar_enabled.calls[-1]["state"] == "speaking"
