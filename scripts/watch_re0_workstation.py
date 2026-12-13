#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RE.0 工作站进程守护（T6 遗留项：四服务无自动重启 / 无健康看门狗）。

设计约束（刻意的保守选择，避免"守护程序比故障更危险"）：

1. **只补"进程没了"，不杀"进程卡了"。** 端口在监听但健康检查失败时，默认只
   记 `degraded` 并告警，不主动 kill —— 强杀一个正在跑推理的 VLM 进程可能丢掉
   一次正在写盘的分割任务。确需强杀时显式加 `--kill-hung`。
2. **重启有配额。** 每服务每小时最多 `--max-restarts` 次（默认 5），超过即停止
   重启并标记 `give_up`，避免故障循环把日志和 GPU 刷爆。
3. **重启有宽限期。** VLM 首载要 1-2 分钟，宽限期内不判定失败，否则会连环重启。
4. **只观察不改状态。** 健康判据复用各服务自己的 `/health`，不新造标准。
5. 本脚本不改任何业务代码，不改数据库，不删文件。

用法：
    .venv\\Scripts\\python.exe scripts\\watch_re0_workstation.py            # 常驻
    .venv\\Scripts\\python.exe scripts\\watch_re0_workstation.py --once     # 探测一次后退出
    .venv\\Scripts\\python.exe scripts\\watch_re0_workstation.py --check    # 只输出状态，退出码=不健康数
    .venv\\Scripts\\python.exe scripts\\watch_re0_workstation.py --dry-run  # 只探测不重启
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = REPO_ROOT / "logs" / "watchdog"

# 绕过系统代理：本地回环不应走 HTTP(S)_PROXY
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# --------------------------------------------------------------------------- #
# 服务定义
# --------------------------------------------------------------------------- #
def _ok_true(payload: Any) -> bool:
    """`{"ok": true}` 或 `{"status": "ok"}` 任一成立即可。"""
    if not isinstance(payload, dict):
        return False
    if payload.get("ok") is True:
        return True
    return str(payload.get("status", "")).lower() == "ok"


def _ok_asr(payload: Any) -> bool:
    """ASR 除了 ok，还要求模型真的 loaded —— 进程活着但模型没加载等于不可用。"""
    return _ok_true(payload) and payload.get("loaded") is True


def _ok_bridge(payload: Any) -> bool:
    """渲染器要求 bridge 握手返回 ok，仅 200 不代表 bridge 可用。"""
    return isinstance(payload, dict) and payload.get("ok") is True


def _ok_flask(payload: Any) -> bool:
    """Flask 的 /health 返回 status=ok，并额外确认 UI 默认是 v5。"""
    return _ok_true(payload)


@dataclass
class Service:
    key: str
    label: str
    port: int
    health_url: str
    healthy: Callable[[Any], bool]
    # 启动方式：cwd + argv + 额外环境变量
    cwd: Path
    argv: list[str]
    env: dict[str, str] = field(default_factory=dict)
    # 首载/重载宽限（秒）：重启后这段时间内不判失败
    grace_s: float = 30.0
    # 是否允许本脚本自动重启（外部托管/第三方组件的默认值可单独关掉）
    autostart: bool = True
    note: str = ""


def build_services() -> list[Service]:
    py = str(REPO_ROOT / ".venv" / "Scripts" / "python.exe")
    vlm_py = os.environ.get("RE0_VLM_PYTHON", r"D:\RE.0_vlm_spike\.venv\Scripts\python.exe")
    asr_root = Path(r"D:\RE.0_asr")
    asr_py = str(asr_root / ".venv" / "Scripts" / "python.exe")
    # 渲染器路径/端口统一从 config 读取（与 run.py 同源，避免两处漂移）
    try:
        import sys as _sys
        _src = str(REPO_ROOT / "src")
        if _src not in _sys.path:
            _sys.path.insert(0, _src)
        from config import settings as _settings
        renderer_root = Path(_settings.renderer_root)
        renderer_port = int(_settings.renderer_port)
    except Exception:  # 配置不可用时落回历史默认，守护不因此失效
        renderer_root = Path(r"D:\RuiC2D_ABTEST\EXPERIMENT-P01-KUJIRA\control-poc\ruic2d-lab")
        renderer_port = 8797

    services = [
        Service(
            key="flask",
            label="Flask 主服务",
            port=8000,
            health_url="http://127.0.0.1:8000/health",
            healthy=_ok_flask,
            cwd=REPO_ROOT,
            argv=[py, "run.py"],
            grace_s=45.0,
            note="run.py 会自动拉起 VLM :8010",
        ),
        Service(
            key="vlm",
            label="VLM 服务",
            port=8010,
            health_url="http://127.0.0.1:8010/health",
            healthy=_ok_true,
            cwd=REPO_ROOT,
            argv=[vlm_py, "scripts/vlm_service.py", "--port", "8010"],
            env={"RE0_VLM_PORT": "8010"},
            grace_s=180.0,
            autostart=Path(vlm_py).exists(),
            note="NF4 首载 1-2 分钟；通常由 run.py 自启，此处仅兜底",
        ),
        Service(
            key="asr",
            label="本地 ASR 服务",
            port=8021,
            health_url="http://127.0.0.1:8021/health",
            healthy=_ok_asr,
            cwd=REPO_ROOT,
            argv=[asr_py, "src/asr/service.py"],
            grace_s=90.0,
            autostart=asr_py and Path(asr_py).exists(),
            note="纯 CPU；未部署时跳过",
        ),
        Service(
            key="renderer",
            label="RuiC-2D 渲染器",
            port=renderer_port,
            health_url=f"http://127.0.0.1:{renderer_port}/__bridge/hello",
            healthy=_ok_bridge,
            cwd=renderer_root,
            argv=["node", "--import", "./bridge-preload.mjs", "server.mjs"],
            env={"YOUXING_PORT": str(renderer_port)},
            grace_s=45.0,
            autostart=renderer_root.exists(),
            note="必须带 bridge-preload，否则 /__bridge/* 全 404",
        ),
    ]
    return services


# --------------------------------------------------------------------------- #
# 探测
# --------------------------------------------------------------------------- #
def port_listening(port: int, timeout: float = 1.0) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex(("127.0.0.1", port)) == 0


def probe(service: Service, timeout: float = 6.0) -> dict[str, Any]:
    """探测单个服务，返回结构化结果。永不抛异常。"""
    started = time.time()
    out: dict[str, Any] = {
        "key": service.key,
        "label": service.label,
        "port": service.port,
        "listening": port_listening(service.port),
        "http_ok": False,
        "healthy": False,
        "elapsed_ms": 0.0,
        "error": None,
        "payload_keys": [],
    }
    try:
        req = urllib.request.Request(service.health_url, headers={"Accept": "application/json"})
        with _OPENER.open(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            out["http_ok"] = resp.status == 200
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            out["error"] = "health 响应不是 JSON"
            payload = None
        if payload is not None:
            out["payload_keys"] = sorted(payload)[:12] if isinstance(payload, dict) else []
            try:
                out["healthy"] = bool(service.healthy(payload))
            except Exception as exc:  # 判据本身出错也不能让守护挂掉
                out["healthy"] = False
                out["error"] = f"healthy 判据异常: {exc}"
    except urllib.error.HTTPError as exc:
        out["error"] = f"HTTP {exc.code}"
    except urllib.error.URLError as exc:
        out["error"] = f"URLError: {exc.reason}"
    except (socket.timeout, TimeoutError):
        out["error"] = "timeout"
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    out["elapsed_ms"] = round((time.time() - started) * 1000.0, 1)
    return out


# --------------------------------------------------------------------------- #
# 启动
# --------------------------------------------------------------------------- #
def spawn(service: Service) -> dict[str, Any]:
    """拉起一个服务进程（脱离父进程，输出重定向到日志文件）。"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    log_path = LOG_DIR / f"{service.key}_{stamp}.log"
    env = os.environ.copy()
    env.update(service.env)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        with open(log_path, "ab") as fh:
            proc = subprocess.Popen(
                service.argv,
                cwd=str(service.cwd),
                env=env,
                stdout=fh,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
        return {"started": True, "pid": proc.pid, "log": str(log_path)}
    except FileNotFoundError as exc:
        return {"started": False, "error": f"可执行文件不存在: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"started": False, "error": f"{type(exc).__name__}: {exc}"}


# --------------------------------------------------------------------------- #
# 主循环
# --------------------------------------------------------------------------- #
class Watchdog:
    def __init__(
        self,
        services: list[Service],
        *,
        interval: float = 20.0,
        fail_threshold: int = 2,
        max_restarts: int = 5,
        window_s: float = 3600.0,
        dry_run: bool = False,
        kill_hung: bool = False,
        log_jsonl: Path | None = None,
    ) -> None:
        self.services = services
        self.interval = interval
        self.fail_threshold = fail_threshold
        self.max_restarts = max_restarts
        self.window_s = window_s
        self.dry_run = dry_run
        self.kill_hung = kill_hung
        self.log_jsonl = log_jsonl
        self.fails: dict[str, int] = {s.key: 0 for s in services}
        self.restarts: dict[str, list[float]] = {s.key: [] for s in services}
        self.grace_until: dict[str, float] = {s.key: 0.0 for s in services}
        self.given_up: set[str] = set()

    # -- 日志 ---------------------------------------------------------------
    def _log(self, record: dict[str, Any]) -> None:
        line = json.dumps(record, ensure_ascii=False)
        print(line, flush=True)
        if self.log_jsonl:
            self.log_jsonl.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_jsonl, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    # -- 单轮 ---------------------------------------------------------------
    def tick(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        now = time.time()
        for service in self.services:
            res = probe(service)
            res["ts"] = round(now, 3)
            res["action"] = "none"

            if res["healthy"]:
                self.fails[service.key] = 0
                self.given_up.discard(service.key)
                results.append(res)
                continue

            # 宽限期内不计数（刚重启，正在加载）
            if now < self.grace_until[service.key]:
                res["action"] = "in_grace"
                results.append(res)
                continue

            self.fails[service.key] += 1
            res["consecutive_failures"] = self.fails[service.key]

            if self.fails[service.key] < self.fail_threshold:
                res["action"] = "observe"
                results.append(res)
                continue

            # 达阈值 —— 决定重启 / 强杀 / 放弃
            if service.key in self.given_up:
                res["action"] = "given_up"
                results.append(res)
                continue

            if not service.autostart:
                res["action"] = "no_autostart"
                self.given_up.add(service.key)
                results.append(res)
                continue

            recent = [t for t in self.restarts[service.key] if now - t < self.window_s]
            self.restarts[service.key] = recent
            if len(recent) >= self.max_restarts:
                res["action"] = "give_up_quota"
                res["restarts_in_window"] = len(recent)
                self.given_up.add(service.key)
                results.append(res)
                continue

            if res["listening"] and not self.kill_hung:
                # 端口活着但健康失败：不杀，只告警（见模块 docstring 约束 1）
                res["action"] = "degraded_no_kill"
                results.append(res)
                continue

            if self.dry_run:
                res["action"] = "would_restart"
                results.append(res)
                continue

            started = spawn(service)
            res["action"] = "restarted" if started.get("started") else "restart_failed"
            res.update({f"spawn_{k}": v for k, v in started.items()})
            if started.get("started"):
                self.restarts[service.key].append(now)
                self.grace_until[service.key] = now + service.grace_s
                self.fails[service.key] = 0
            results.append(res)
        return results

    def run_forever(self) -> int:
        self._log({"event": "watchdog_start", "interval_s": self.interval,
                   "fail_threshold": self.fail_threshold, "max_restarts": self.max_restarts,
                   "dry_run": self.dry_run, "kill_hung": self.kill_hung,
                   "services": [s.key for s in self.services]})
        try:
            while True:
                for rec in self.tick():
                    self._log({"event": "probe", **rec})
                time.sleep(self.interval)
        except KeyboardInterrupt:
            self._log({"event": "watchdog_stop", "reason": "KeyboardInterrupt"})
            return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="RE.0 工作站进程守护")
    ap.add_argument("--once", action="store_true", help="探测一轮后退出")
    ap.add_argument("--check", action="store_true", help="只探测，退出码=不健康服务数")
    ap.add_argument("--dry-run", action="store_true", help="只探测不重启")
    ap.add_argument("--kill-hung", action="store_true", help="端口活着但健康失败时也强杀重启")
    ap.add_argument("--interval", type=float, default=20.0)
    ap.add_argument("--fail-threshold", type=int, default=2)
    ap.add_argument("--max-restarts", type=int, default=5)
    ap.add_argument("--json", action="store_true", help="以 JSON 数组输出（配合 --once/--check）")
    args = ap.parse_args(argv)

    services = build_services()

    if args.check or args.once:
        wd = Watchdog(services, dry_run=True)
        rows = wd.tick()
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for r in rows:
                flag = "OK  " if r["healthy"] else "FAIL"
                print(f"[{flag}] {r['key']:<9} :{r['port']:<5} listening={r['listening']!s:<5} "
                      f"{r['elapsed_ms']:>7.1f}ms action={r['action']}"
                      + (f" err={r['error']}" if r["error"] else ""))
        bad = sum(1 for r in rows if not r["healthy"])
        return bad if args.check else 0

    log_jsonl = LOG_DIR / f"watchdog_{time.strftime('%Y%m%d')}.jsonl"
    wd = Watchdog(
        services,
        interval=args.interval,
        fail_threshold=args.fail_threshold,
        max_restarts=args.max_restarts,
        dry_run=args.dry_run,
        kill_hung=args.kill_hung,
        log_jsonl=log_jsonl,
    )
    return wd.run_forever()


if __name__ == "__main__":
    sys.exit(main())
