# -*- coding: utf-8 -*-
"""BridgeTransport —— 发件箱 → RuiC-2D lab 桥 的 HTTP 泵。

职责与边界：
  - 本模块是独立传输层，**不属于** ICharacterAdapter（适配层禁网络/线程的约束在此解除）；
  - 由组合根（M5 的 app.py）或测试启动/停止；M2 阶段由测试直接驱动；
  - 泵线程顺序消费发件箱（桥本身为串行队列），失败退避重连；
  - 每条命令记录结果摘要（M3/M7 的延迟与稳定性证据来源）；
  - reset 类命令与普通命令同通道（POST /__bridge/command）。

依赖：仅 Python 标准库（urllib）。
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

__all__ = ["BridgeTransport"]


class BridgeTransport:
    """发件箱泵。start() 起后台线程；drain_step()/send_now() 供测试同步驱动。"""

    def __init__(self, bridge_base: str, outbox, command_timeout_s: float = 120.0,
                 probe_timeout_s: float = 3.0, clock=time.time):
        self._base = str(bridge_base).rstrip("/")
        self._outbox = outbox
        self._timeout = float(command_timeout_s)
        self._probe_timeout = float(probe_timeout_s)
        self._clock = clock
        self._thread = None
        self._stop = threading.Event()
        self._results = []          # 最近结果环形日志
        self._lock = threading.Lock()
        self._degraded_since = None  # 连续失败起点（None=健康）
        self._sent_total = 0
        self._failed_total = 0

    # ---------- 生命周期 ----------

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="re0-avatar-bridge-pump", daemon=True)
        self._thread.start()

    def stop(self, join_s: float = 2.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=join_s)

    # ---------- 同步接口（测试 / 关键命令直发） ----------

    def send_now(self, op: str, args: dict) -> dict:
        """同步发送一条桥命令，返回 {'ok', 'data'?, 'error'?, 'ms'}。不抛异常。"""
        t0 = self._clock()
        result = self._post("/command", {"op": op, "args": args or {}})
        ms = round((self._clock() - t0) * 1000, 1)
        entry = {"op": op, "ms": ms, "ok": bool(result.get("ok")), "error": result.get("error")}
        self._record(entry)
        if entry["ok"]:
            self._sent_total += 1
            self._degraded_since = None
        else:
            self._failed_total += 1
            if self._degraded_since is None:
                self._degraded_since = self._clock()
        out = dict(entry)
        if isinstance(result.get("data"), dict):
            out["data"] = result["data"]
        return out

    def probe(self) -> dict:
        """探活：GET 桥 /hello。返回 {'ok', 'hello'?, 'error'?}。"""
        try:
            req = urllib.request.Request(self._base + "/hello", method="POST",
                                         data=json.dumps({}).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self._probe_timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            hello = payload.get("hello")
            return {"ok": True, "hello": hello}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)[:200]}

    def stats(self) -> dict:
        with self._lock:
            return {"sent_total": self._sent_total, "failed_total": self._failed_total,
                    "degraded": self._degraded_since is not None,
                    "recent": list(self._results[-8:])}

    # ---------- 内部 ----------

    def _loop(self) -> None:
        backoff = 0.5
        while not self._stop.is_set():
            items = self._outbox.drain()
            if not items:
                self._stop.wait(0.25)
                backoff = min(2.0, backoff + 0.1)
                continue
            for item in items:
                if self._stop.is_set():
                    break
                cmd = item.get("command") or {}
                kind = cmd.get("kind")
                if kind == "reset":
                    # reset 语义：先直发 resetAll（跳过差分缓存）
                    self.send_now("resetAll", {})
                    continue
                if kind != "bridge":
                    continue
                self.send_now(cmd.get("op", ""), cmd.get("args", {}))
            backoff = 0.5

    def _post(self, path: str, body: dict) -> dict:
        try:
            req = urllib.request.Request(self._base + path, method="POST",
                                         data=json.dumps(body).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as e:
            return {"ok": False, "error": "bridge-unreachable:" + str(getattr(e, "reason", e))[:120]}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)[:200]}

    def _record(self, entry: dict) -> None:
        with self._lock:
            self._results.append(entry)
            if len(self._results) > 100:
                self._results.pop(0)
