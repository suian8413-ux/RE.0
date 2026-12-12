# -*- coding: utf-8 -*-
"""跨进程 Gate 指标聚合（RE0-GPU-GOVERNANCE M4 的 VLM 服务联动）。

VLM 服务（独立进程 8010）的 FairGate 统计通过其 /metrics 端点暴露；
本模块在 Flask 侧按需拉取并缓存（3s TTL），失败静默留空——治理指标
是增强能力，任何故障不影响业务链路。
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request

__all__ = ["gate_stats_snapshot", "fetch_vlm_metrics"]

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_cache: dict = {"data": None, "at": 0.0}
_lock = threading.Lock()
_TTL_S = 3.0
_VLM_METRICS_URL = "http://127.0.0.1:8010/metrics"


def fetch_vlm_metrics(timeout: float = 2.0) -> dict | None:
    try:
        with _OPENER.open(_VLM_METRICS_URL, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:  # noqa: BLE001 —— 服务未升级/未启动时静默
        return None


def fetch_vlm_selfreport(timeout: float = 2.0) -> dict | None:
    """/health 的模型自报（旧版服务即有：vram_allocated_gb 等）。"""
    try:
        with _OPENER.open("http://127.0.0.1:8010/health", timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return None


def gate_stats_snapshot() -> dict:
    now = time.time()
    with _lock:
        if _cache["data"] is not None and now - _cache["at"] < _TTL_S:
            return _cache["data"]
    data = fetch_vlm_metrics() or {}
    # 服务自报接入 Monitor（旧版服务也带 vram_allocated_gb；M0 实测 2.73GB）
    try:
        health = fetch_vlm_selfreport()
        model = (health or {}).get("model") or {}
        if model.get("vram_allocated_gb") is not None:
            from .monitor import get_monitor
            get_monitor().report_service("vlm", {
                "allocated_mb": round(float(model["vram_allocated_gb"]) * 1024),
                "quantize": model.get("quantize"),
                "device_name": model.get("device_name"),
                "source": "health-selfreport",
            })
            data["selfreport"] = {"allocated_mb": round(float(model["vram_allocated_gb"]) * 1024)}
    except Exception:  # noqa: BLE001
        pass
    with _lock:
        _cache["data"] = data
        _cache["at"] = now
    return data
