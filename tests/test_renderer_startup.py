# -*- coding: utf-8 -*-
"""看板娘渲染器自启链路测试（P0 根因修复）。

根因：`run.py` 旧版只启动 VLM+Flask，从不拉起前端 iframe 依赖的
127.0.0.1:8797 RuiC-2D 渲染器 → 按 README 用 `python run.py` 启动必然空白。

测试原则：**不启动真实渲染器进程**。用 monkeypatch 替换健康探活与
subprocess.Popen，验证：
1. 配置集中管理且环境变量可覆盖；
2. 已有健康渲染器时复用，不重复拉起；
3. 外部目录/脚本缺失时静默降级（返回 None，不抛异常）；
4. RE0_RENDERER_AUTOSTART=0 时跳过；
5. 能拉起时用带 bridge-preload 的正确 argv，且健康后返回进程；
6. 启动超时会 terminate 子进程，不留孤儿。
"""
from __future__ import annotations

import io
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import run as run_mod  # noqa: E402


# --------------------------------------------------------------------------- #
# 配置
# --------------------------------------------------------------------------- #
def test_config_renderer_defaults():
    from config import settings
    assert settings.renderer_port == 8797
    assert settings.renderer_root
    assert settings.renderer_autostart is True


def test_config_secure_host_default():
    """安全默认：无认证服务只绑定回环。"""
    from config import settings
    assert settings.host == "127.0.0.1"


def test_config_host_env_override(monkeypatch):
    import config as config_mod
    monkeypatch.setenv("RE0_HOST", "0.0.0.0")
    assert config_mod._build_settings().host == "0.0.0.0"


def test_config_renderer_env_override(monkeypatch):
    import config as config_mod
    monkeypatch.setenv("RE0_RENDERER_PORT", "8899")
    monkeypatch.setenv("RE0_RENDERER_ROOT", r"D:\fake\renderer")
    monkeypatch.setenv("RE0_RENDERER_AUTOSTART", "0")
    rebuilt = config_mod._build_settings()
    assert rebuilt.renderer_port == 8899
    assert rebuilt.renderer_root == r"D:\fake\renderer"
    assert rebuilt.renderer_autostart is False


# --------------------------------------------------------------------------- #
# 健康探活
# --------------------------------------------------------------------------- #
class _FakeResponse:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_renderer_health_ok(monkeypatch):
    class _Opener:
        def open(self, url, timeout):
            assert url.endswith("/__bridge/hello")
            return _FakeResponse(b'{"ok": true}')

    monkeypatch.setattr(run_mod, "_LOCAL_OPENER", _Opener())
    assert run_mod._renderer_health() is True


def test_renderer_health_not_ok(monkeypatch):
    class _Opener:
        def open(self, url, timeout):
            return _FakeResponse(b'{"ok": false}')

    monkeypatch.setattr(run_mod, "_LOCAL_OPENER", _Opener())
    assert run_mod._renderer_health() is False


def test_renderer_health_exception_is_safe(monkeypatch):
    class _Opener:
        def open(self, url, timeout):
            raise OSError("connection refused")

    monkeypatch.setattr(run_mod, "_LOCAL_OPENER", _Opener())
    assert run_mod._renderer_health() is False


# --------------------------------------------------------------------------- #
# 启动决策
# --------------------------------------------------------------------------- #
def test_autostart_off_skips(monkeypatch):
    # Settings 是 frozen dataclass——替换模块级 settings 引用而非就地改字段
    import types as _types
    monkeypatch.setattr(run_mod, "settings", _types.SimpleNamespace(
        renderer_autostart=False, renderer_port=8797,
        renderer_root=r"D:\fake"))
    called = []

    class _Opener:
        def open(self, url, timeout):
            called.append(url)
            raise AssertionError("不应探活")

    monkeypatch.setattr(run_mod, "_LOCAL_OPENER", _Opener())
    assert run_mod.start_renderer_service() is None
    assert not called


def test_existing_url_skips(monkeypatch):
    monkeypatch.setenv("RE0_RENDERER_URL", "http://127.0.0.1:9999")
    assert run_mod.start_renderer_service() is None


def test_healthy_existing_reuses(monkeypatch):
    monkeypatch.delenv("RE0_RENDERER_URL", raising=False)
    monkeypatch.setattr(run_mod, "_renderer_health", lambda: True)

    def _no_spawn(*a, **kw):
        raise AssertionError("已有健康渲染器时不应重复拉起")

    monkeypatch.setattr(run_mod.subprocess, "Popen", _no_spawn)
    assert run_mod.start_renderer_service() is None


def test_missing_renderer_dir_degrades(monkeypatch, tmp_path):
    monkeypatch.delenv("RE0_RENDERER_URL", raising=False)
    monkeypatch.setattr(run_mod, "_renderer_health", lambda: False)
    monkeypatch.setattr(run_mod, "RENDERER_ROOT", str(tmp_path / "nonexistent"))

    def _no_spawn(*a, **kw):
        raise AssertionError("目录缺失时不应拉起")

    monkeypatch.setattr(run_mod.subprocess, "Popen", _no_spawn)
    assert run_mod.start_renderer_service() is None


def test_spawn_uses_bridge_preload(monkeypatch, tmp_path):
    """拉起时必须使用 --import ./bridge-preload.mjs（历史 404 事故防线）。"""
    monkeypatch.delenv("RE0_RENDERER_URL", raising=False)
    monkeypatch.setattr(run_mod, "_renderer_health", lambda: False)
    (tmp_path / "server.mjs").write_text("// stub", encoding="utf-8")
    (tmp_path / "bridge-preload.mjs").write_text("// stub", encoding="utf-8")
    monkeypatch.setattr(run_mod, "RENDERER_ROOT", str(tmp_path))
    monkeypatch.setattr(run_mod.shutil, "which", lambda name: "/usr/bin/node")

    captured = {}

    class _Proc:
        returncode = None

        def poll(self):
            return None

    def _fake_popen(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return _Proc()

    monkeypatch.setattr(run_mod.subprocess, "Popen", _fake_popen)
    # 第一次健康探活已在 start 顶部调用（False），循环里让第二次返回 True
    health_calls = []

    def _health_seq():
        health_calls.append(1)
        return len(health_calls) >= 2

    monkeypatch.setattr(run_mod, "_renderer_health", _health_seq)
    proc = run_mod.start_renderer_service()
    assert proc is not None
    argv = captured["argv"]
    assert argv[0] == "node"
    assert "--import" in argv
    assert "./bridge-preload.mjs" in argv
    assert "server.mjs" in argv
    env = captured["kwargs"]["env"]
    assert env["YOUXING_PORT"] == str(run_mod.RENDERER_PORT)
    assert captured["kwargs"]["cwd"] == str(tmp_path)


def test_spawn_timeout_terminates(monkeypatch, tmp_path):
    monkeypatch.delenv("RE0_RENDERER_URL", raising=False)
    monkeypatch.setattr(run_mod, "_renderer_health", lambda: False)
    (tmp_path / "server.mjs").write_text("// stub", encoding="utf-8")
    (tmp_path / "bridge-preload.mjs").write_text("// stub", encoding="utf-8")
    monkeypatch.setattr(run_mod, "RENDERER_ROOT", str(tmp_path))
    monkeypatch.setattr(run_mod.shutil, "which", lambda name: "/usr/bin/node")

    terminated = []

    class _Proc:
        returncode = None

        def poll(self):
            return None

        def terminate(self):
            terminated.append(True)

    monkeypatch.setattr(run_mod.subprocess, "Popen", lambda *a, **kw: _Proc())
    monkeypatch.setattr(run_mod.time, "time", _Countdown())
    monkeypatch.setattr(run_mod.time, "sleep", lambda s: None)
    assert run_mod.start_renderer_service() is None
    assert terminated == [True]


class _Countdown:
    """让 deadline 立即到期，避免测试真实等待 45 秒。"""
    def __init__(self):
        self._n = 0

    def __call__(self):
        self._n += 1
        return 0.0 if self._n == 1 else 1000.0
