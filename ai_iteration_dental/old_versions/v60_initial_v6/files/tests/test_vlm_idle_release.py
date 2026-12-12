# -*- coding: utf-8 -*-
"""P0-B 空闲释放 tick 单元测试（stub torch / gate，不碰真实 GPU）。"""
from __future__ import annotations

import sys
import time
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class _FakeTorch:
    def __init__(self, reserved_mb: float):
        self._reserved = reserved_mb        # 单位 MB
        self.empty_calls = 0
        outer = self

        class _C:
            @staticmethod
            def is_available():
                return True

            @staticmethod
            def memory_reserved():
                return outer._reserved * 1048576

            @staticmethod
            def empty_cache():
                outer.empty_calls += 1
                outer._reserved = 1500.0    # 释放后仅剩权重级驻留

        self.cuda = _C()


@pytest.fixture()
def svc(monkeypatch):
    import scripts.vlm_service as vlm
    monkeypatch.setattr(vlm, "time", time)
    return vlm


def _setup(svc, monkeypatch, torch_stub, gate_stats, last_generate_s_ago):
    monkeypatch.setattr(svc.Handler, "gate",
                        types.SimpleNamespace(stats=lambda: gate_stats),
                        raising=False)
    svc.Handler.last_generate_ts = time.time() - last_generate_s_ago
    svc.Handler._idle_released = False
    svc.Handler.idle_release_stats = {"count": 0, "last_freed_mb": 0,
                                      "last_at": 0.0}
    monkeypatch.setitem(sys.modules, "torch", torch_stub)


def test_idle_release_triggers_after_threshold(svc, monkeypatch):
    torch_stub = _FakeTorch(reserved_mb=13220)
    _setup(svc, monkeypatch, torch_stub, {"busy": False, "waiting": 0}, 200)
    freed = svc._idle_release_tick(idle_s=120)
    assert freed is not None and freed > 11000   # 13220→~1500
    assert torch_stub.empty_calls == 1
    assert svc.Handler.idle_release_stats["count"] == 1
    assert svc.Handler._idle_released is True


def test_idle_release_skips_when_busy(svc, monkeypatch):
    torch_stub = _FakeTorch(reserved_mb=13220)
    _setup(svc, monkeypatch, torch_stub, {"busy": True, "waiting": 0}, 200)
    assert svc._idle_release_tick(120) is None
    assert torch_stub.empty_calls == 0


def test_idle_release_skips_when_recent_request(svc, monkeypatch):
    torch_stub = _FakeTorch(reserved_mb=13220)
    _setup(svc, monkeypatch, torch_stub, {"busy": False, "waiting": 0}, 30)
    assert svc._idle_release_tick(120) is None
    assert torch_stub.empty_calls == 0


def test_idle_release_only_once_per_idle_period(svc, monkeypatch):
    torch_stub = _FakeTorch(reserved_mb=13220)
    _setup(svc, monkeypatch, torch_stub, {"busy": False, "waiting": 0}, 200)
    assert svc._idle_release_tick(120) is not None
    # 同一空闲段第二次 tick 不再释放（等待新请求复位）
    assert svc._idle_release_tick(120) is None
    assert torch_stub.empty_calls == 1


def test_idle_release_failure_is_contained(svc, monkeypatch):
    torch_stub = _FakeTorch(reserved_mb=13220)

    class _BoomC:
        @staticmethod
        def is_available():
            return True

        @staticmethod
        def memory_reserved():
            return 13220 * 1048576

        @staticmethod
        def empty_cache():
            raise RuntimeError("cuda gone")

    torch_stub.cuda = _BoomC()
    _setup(svc, monkeypatch, torch_stub, {"busy": False, "waiting": 0}, 200)
    # 异常被吞掉、标记置位防高频重试，服务不受影响
    assert svc._idle_release_tick(120) is None
    assert svc.Handler._idle_released is True
