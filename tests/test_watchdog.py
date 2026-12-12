# -*- coding: utf-8 -*-
"""RE.0 工作站进程守护测试（T6 遗留项：四服务无自动重启 / 无健康看门狗）。

测试原则：不依赖真实四服务是否在跑，不启动真实 VLM/渲染器。
用本地临时 socket / 临时 HTTP 服务模拟"活着""死了""活着但病了"三种状态，
验证守护程序的判定、阈值、配额、以及**不误杀**这几条关键契约。
"""
from __future__ import annotations

import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.watch_re0_workstation import (  # noqa: E402
    Service,
    Watchdog,
    _ok_asr,
    _ok_bridge,
    _ok_flask,
    _ok_true,
    build_services,
    port_listening,
    probe,
)


# --------------------------------------------------------------------------- #
# 工具：临时 HTTP 服务 / 空闲端口
# --------------------------------------------------------------------------- #
class _Handler(BaseHTTPRequestHandler):
    status = 200
    body = b'{"ok": true}'

    def do_GET(self):  # noqa: N802
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *a):  # 静音
        pass


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def http_server():
    """返回 (port, set_response, stop) 三元组，用完自动关闭。"""
    servers: list[HTTPServer] = []

    def start(status: int = 200, body: bytes = b'{"ok": true}') -> int:
        handler = type("H", (_Handler,), {"status": status, "body": body})
        srv = HTTPServer(("127.0.0.1", 0), handler)
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv.server_address[1]

    def stop():
        for srv in servers:
            srv.shutdown()
            srv.server_close()

    yield start, stop
    stop()


def _svc(port: int, **kw) -> Service:
    defaults = dict(
        key="fake",
        label="假服务",
        port=port,
        health_url=f"http://127.0.0.1:{port}/health",
        healthy=_ok_true,
        cwd=REPO_ROOT,
        argv=["python", "-c", "pass"],
        grace_s=0.0,
    )
    defaults.update(kw)
    return Service(**defaults)


# --------------------------------------------------------------------------- #
# 1. 判据
# --------------------------------------------------------------------------- #
def test_ok_predicates_are_strict():
    assert _ok_true({"ok": True}) is True
    assert _ok_true({"status": "ok"}) is True
    assert _ok_true({"ok": False}) is False
    assert _ok_true({"ok": "true"}) is False, "字符串 true 不应被当成健康"
    assert _ok_true(None) is False
    assert _ok_true("ok") is False, "非 dict 不应被当成健康"

    # ASR：进程活着但模型没加载 == 不可用
    assert _ok_asr({"ok": True, "loaded": True}) is True
    assert _ok_asr({"ok": True, "loaded": False}) is False
    assert _ok_asr({"ok": True}) is False

    # 渲染器：必须真握手
    assert _ok_bridge({"ok": True}) is True
    assert _ok_bridge({"ok": False}) is False
    assert _ok_bridge([1, 2]) is False

    assert _ok_flask({"status": "ok"}) is True
    assert _ok_flask({"status": "degraded"}) is False


# --------------------------------------------------------------------------- #
# 2. 端口探测
# --------------------------------------------------------------------------- #
def test_port_listening_true_then_false():
    port = _free_port()
    assert port_listening(port) is False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.bind(("127.0.0.1", port))
        srv.listen(1)
        assert port_listening(port) is True
    assert port_listening(port) is False


# --------------------------------------------------------------------------- #
# 3. probe：死 / 活 / 活但病
# --------------------------------------------------------------------------- #
def test_probe_dead_service_is_unhealthy_and_never_raises():
    res = probe(_svc(_free_port()))
    assert res["healthy"] is False
    assert res["listening"] is False
    assert res["http_ok"] is False
    assert res["error"], "必须记录失败原因，不能静默"


def test_probe_live_service_is_healthy(http_server):
    start, _ = http_server
    port = start(200, b'{"ok": true, "loaded": true}')
    res = probe(_svc(port, healthy=_ok_asr))
    assert res["listening"] is True
    assert res["http_ok"] is True
    assert res["healthy"] is True
    assert res["error"] is None


def test_probe_listening_but_sick_is_not_healthy(http_server):
    """端口在监听、HTTP 200，但业务字段说不可用 —— 必须判失败。"""
    start, _ = http_server
    port = start(200, b'{"ok": true, "loaded": false}')
    res = probe(_svc(port, healthy=_ok_asr))
    assert res["listening"] is True
    assert res["http_ok"] is True
    assert res["healthy"] is False


def test_probe_non_json_body_is_unhealthy(http_server):
    start, _ = http_server
    port = start(200, b"<html>not json</html>")
    res = probe(_svc(port))
    assert res["http_ok"] is True
    assert res["healthy"] is False
    assert "JSON" in (res["error"] or "")


def test_probe_http_error_is_unhealthy(http_server):
    start, _ = http_server
    port = start(503, b'{"ok": true}')
    res = probe(_svc(port))
    assert res["healthy"] is False
    assert "503" in (res["error"] or "")


# --------------------------------------------------------------------------- #
# 4. 阈值：单次抖动不重启
# --------------------------------------------------------------------------- #
def test_watchdog_waits_for_fail_threshold(monkeypatch):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True, "pid": 1})

    wd = Watchdog([_svc(_free_port())], fail_threshold=3)
    r1 = wd.tick()[0]
    assert r1["action"] == "observe", "第 1 次失败不能重启"
    assert calls == []
    r2 = wd.tick()[0]
    assert r2["action"] == "observe"
    assert calls == []
    r3 = wd.tick()[0]
    assert r3["action"] == "restarted"
    assert calls == ["fake"], "达阈值才重启，且只重启一次"


def test_watchdog_healthy_service_never_restarted(monkeypatch, http_server):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True})
    start, _ = http_server
    port = start()
    wd = Watchdog([_svc(port)], fail_threshold=1)
    for _ in range(3):
        assert wd.tick()[0]["healthy"] is True
    assert calls == []


# --------------------------------------------------------------------------- #
# 5. 不误杀：端口活着但健康失败
# --------------------------------------------------------------------------- #
def test_watchdog_does_not_kill_listening_but_unhealthy(monkeypatch, http_server):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True})
    start, _ = http_server
    port = start(200, b'{"ok": false}')
    wd = Watchdog([_svc(port, healthy=_ok_true)], fail_threshold=1, kill_hung=False)
    r = wd.tick()[0]
    assert r["action"] == "degraded_no_kill"
    assert calls == [], "端口在监听时不得强杀（可能正在跑推理）"


def test_watchdog_kill_hung_opt_in_restarts(monkeypatch, http_server):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True, "pid": 7})
    start, _ = http_server
    port = start(200, b'{"ok": false}')
    wd = Watchdog([_svc(port, healthy=_ok_true)], fail_threshold=1, kill_hung=True)
    r = wd.tick()[0]
    assert r["action"] == "restarted"
    assert calls == ["fake"]


# --------------------------------------------------------------------------- #
# 6. 配额：故障循环必须停手
# --------------------------------------------------------------------------- #
def test_watchdog_gives_up_after_restart_quota(monkeypatch):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True, "pid": 1})
    wd = Watchdog([_svc(_free_port())], fail_threshold=1, max_restarts=2)
    assert wd.tick()[0]["action"] == "restarted"
    wd.grace_until["fake"] = 0.0  # 跳过宽限
    assert wd.tick()[0]["action"] == "restarted"
    wd.grace_until["fake"] = 0.0
    r = wd.tick()[0]
    assert r["action"] == "give_up_quota", "超过配额必须停手，不能无限重启"
    assert len(calls) == 2
    # 再 tick 也不会重启
    wd.grace_until["fake"] = 0.0
    assert wd.tick()[0]["action"] == "given_up"
    assert len(calls) == 2


def test_watchdog_grace_period_suppresses_restart(monkeypatch):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True, "pid": 1})
    wd = Watchdog([_svc(_free_port(), grace_s=999)], fail_threshold=1)
    wd.grace_until["fake"] = __import__("time").time() + 999
    r = wd.tick()[0]
    assert r["action"] == "in_grace"
    assert calls == [], "宽限期内（VLM 首载 1-2 分钟）不得重启"


def test_watchdog_no_autostart_service_is_left_alone(monkeypatch):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True})
    wd = Watchdog([_svc(_free_port(), autostart=False)], fail_threshold=1)
    r = wd.tick()[0]
    assert r["action"] == "no_autostart"
    assert calls == []


def test_watchdog_dry_run_never_spawns(monkeypatch):
    calls = []
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: calls.append(svc.key) or {"started": True})
    wd = Watchdog([_svc(_free_port())], fail_threshold=1, dry_run=True)
    assert wd.tick()[0]["action"] == "would_restart"
    assert calls == []


def test_watchdog_spawn_failure_is_reported(monkeypatch):
    monkeypatch.setattr("scripts.watch_re0_workstation.spawn",
                        lambda svc: {"started": False, "error": "可执行文件不存在"})
    wd = Watchdog([_svc(_free_port())], fail_threshold=1)
    r = wd.tick()[0]
    assert r["action"] == "restart_failed"
    assert "spawn_error" in r
    # 失败不占配额，下一轮仍会尝试（不像成功重启那样进宽限）
    assert wd.restarts["fake"] == []


# --------------------------------------------------------------------------- #
# 7. 服务定义必须与真实现场一致
# --------------------------------------------------------------------------- #
def test_build_services_matches_reality():
    services = build_services()
    by_key = {s.key: s for s in services}
    assert set(by_key) == {"flask", "vlm", "asr", "renderer"}
    assert by_key["flask"].port == 8000
    assert by_key["vlm"].port == 8010
    assert by_key["asr"].port == 8021
    assert by_key["renderer"].port == 8797

    # Flask 健康路由是 /health（不是 /api/health）
    assert by_key["flask"].health_url.endswith("/health")
    assert "/api/" not in by_key["flask"].health_url

    # 渲染器必须带 bridge-preload，否则 /__bridge/* 全 404
    argv = by_key["renderer"].argv
    assert "--import" in argv
    assert "./bridge-preload.mjs" in argv
    assert by_key["renderer"].env.get("YOUXING_PORT") == "8797"
    assert by_key["renderer"].health_url.endswith("/__bridge/hello")

    # ASR 用 loaded 判据，VLM 首载宽限要够长
    assert by_key["asr"].healthy is _ok_asr
    assert by_key["vlm"].grace_s >= 120, "VLM NF4 首载 1-2 分钟，宽限不能太短"


def test_watchdog_check_mode_exit_code_is_unhealthy_count(capsys):
    """--check 的退出码必须等于不健康服务数（供外部监控直接使用）。"""
    from scripts.watch_re0_workstation import main as wd_main
    code = wd_main(["--check", "--json"])
    out = capsys.readouterr().out
    rows = json.loads(out)
    assert isinstance(rows, list) and len(rows) == 4
    assert code == sum(1 for r in rows if not r["healthy"])
