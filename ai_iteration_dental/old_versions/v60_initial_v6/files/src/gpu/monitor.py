# -*- coding: utf-8 -*-
"""GPU Monitor（RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M3）。

职责：采集总量/利用率/温度 + RE.0 计算进程存在性 + 推理服务自报统计的聚合快照。
口径纪律（M0-ENVIRONMENT-AUDIT §3）：
  - nvidia-smi 总量为权威（Dedicated 口径）；
  - 进程级显存在 WDDM 下为 N/A，不做伪造；
  - torch.cuda 统计由各推理服务自报，本模块只透传聚合；
  - 任何采集失败都降级为可用性标记（degraded），绝不抛异常。

零第三方依赖（nvidia-smi CLI + 标准库）。线程安全。
"""
from __future__ import annotations

import subprocess
import threading
import time
from collections import deque
from typing import Any

from .config import MONITOR_SAMPLES, POLL_INTERVAL_S

__all__ = ["GPUMonitor", "get_monitor"]


def _nvidia_query(fields: str) -> list[str] | None:
    """单次 nvidia-smi 查询。失败返回 None（调用方降级）。"""
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=8)
        if out.returncode != 0:
            return None
        return [x.strip() for x in out.stdout.strip().splitlines()]
    except Exception:  # noqa: BLE001 —— 治理层永不抛
        return None


def vram_sample() -> dict:
    """一次总显存/利用率/温度采样。失败返回 {"available": False}。"""
    rows = _nvidia_query("memory.used,memory.total,utilization.gpu,temperature.gpu")
    if not rows:
        return {"available": False, "ts": round(time.time(), 3)}
    try:
        used, total, util, temp = rows[0].split(", ")
        return {"available": True, "ts": round(time.time(), 3),
                "used_mb": int(used), "total_mb": int(total),
                "util_pct": int(util), "temp_c": int(temp)}
    except (ValueError, IndexError):
        return {"available": False, "ts": round(time.time(), 3)}


def compute_process_count() -> int | None:
    """GPU 计算进程（C 类型）数量。WDDM 下无法按进程归因显存，只计数。"""
    try:
        out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=8)
        if out.returncode != 0:
            return None
        return len([x for x in out.stdout.strip().splitlines() if x.strip()])
    except Exception:  # noqa: BLE001
        return None


class GPUMonitor:
    """后台轮询 + 快照聚合。单实例（get_monitor）。"""

    def __init__(self, interval: float = POLL_INTERVAL_S, window: int = MONITOR_SAMPLES):
        self._interval = max(1.0, float(interval))
        self._history: deque = deque(maxlen=max(10, window))
        self._service_stats: dict = {}       # 推理服务自报（/metrics 聚合），键=服务名
        self._events: deque = deque(maxlen=100)  # OOM/加载/卸载事件
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ── 生命周期 ─────────────────────────────────────────────
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="re0-gpu-monitor",
                                        daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            s = vram_sample()
            s["compute_procs"] = compute_process_count()
            with self._lock:
                self._history.append(s)
            self._stop.wait(self._interval)

    # ── 数据注入（推理服务自报） ──────────────────────────────
    def report_service(self, name: str, stats: dict) -> None:
        """推理服务（VLM/医学）上报自己的 torch.cuda 统计。永不抛异常。"""
        if not isinstance(name, str) or not isinstance(stats, dict):
            return
        with self._lock:
            self._service_stats[name] = dict(stats, reported_at=round(time.time(), 3))

    def log_event(self, kind: str, detail: dict | None = None) -> None:
        """事件日志：oom / load / unload / admission_deny / queue_timeout ..."""
        with self._lock:
            self._events.append({"ts": round(time.time(), 3), "kind": str(kind)[:40],
                                 "detail": detail or {}})

    # ── 快照 ─────────────────────────────────────────────────
    def snapshot(self) -> dict:
        """统一资源快照（前端 /api/gpu/snapshot 数据源）。永不抛异常。"""
        with self._lock:
            hist = list(self._history)
            service = {k: dict(v) for k, v in self._service_stats.items()}
            events = list(self._events)
        now = time.time()
        cur = hist[-1] if hist else vram_sample()
        recent = [h for h in hist if now - h.get("ts", 0) <= 300]
        used = [h["used_mb"] for h in recent if h.get("used_mb")]
        return {
            "available": bool(cur.get("available")),
            "ts": cur.get("ts"),
            "memory": {"used_mb": cur.get("used_mb"), "total_mb": cur.get("total_mb"),
                       "util_pct": cur.get("util_pct"), "temp_c": cur.get("temp_c"),
                       "free_mb": (cur.get("total_mb", 0) - cur.get("used_mb", 0))
                       if cur.get("available") else None},
            "compute_procs": cur.get("compute_procs"),
            "window_5min": {"samples": len(recent),
                            "peak_used_mb": max(used) if used else None,
                            "min_used_mb": min(used) if used else None},
            "services": service,          # 推理服务自报（各进程 torch 统计）
            "events": events[-20:],       # 最近 20 条治理事件
            "degraded": not bool(cur.get("available")),
        }

    def free_mb(self) -> int | None:
        """当前可用显存（专用口径）。采集不可用时返回 None（调用方 fail-open）。"""
        with self._lock:
            hist = list(self._history)
        cur = hist[-1] if hist else None
        if cur and cur.get("available"):
            return max(0, int(cur["total_mb"]) - int(cur["used_mb"]))
        return None


_monitor: GPUMonitor | None = None
_monitor_lock = threading.Lock()


def get_monitor() -> GPUMonitor:
    global _monitor
    with _monitor_lock:
        if _monitor is None:
            _monitor = GPUMonitor()
            _monitor.start()
        return _monitor
