# -*- coding: utf-8 -*-
"""Model Lifecycle + OOM Recovery（RE0-GPU-GOVERNANCE M3/M7）。

LifecycleManager：模型加载→执行→释放的登记钩子（不接管实际加载逻辑，
只记录状态机与峰值回填；真实的加载/卸载仍归属各服务，避免越权重构）。

OOMRecovery：CUDA OOM 分类 + 有界恢复建议。原则（任务书 M7）：
  - 记录（模型/任务/当时显存）→ 更新任务状态 → 释放可安全释放的临时资源 →
    识别可卸载候选 → 给出是否可重试的建议；
  - 禁止无限自动重试（重试决策由调用方按建议执行，最多一次）；
  - 禁止对正在执行的任务做无保护清理。
"""
from __future__ import annotations

import threading
import time

from .monitor import get_monitor
from .registry import BUSY, FAILED, READY, UNLOADING, get_registry
from .scheduler import get_scheduler

__all__ = ["LifecycleManager", "get_lifecycle", "classify_oom", "OOMRecovery"]


class LifecycleManager:
    """模型生命周期登记（加载/保留/释放 + 峰值回填）。"""

    def __init__(self, monitor=None):
        self._mon = monitor

    def _m(self):
        try:
            return self._mon or get_monitor()
        except Exception:  # noqa: BLE001
            return None

    def load_begin(self, model_id: str, task: str = "load") -> None:
        get_registry().set_state(model_id, "LOADING", task=task)
        m = self._m()
        if m:
            m.log_event("load_begin", {"model_id": model_id})

    def load_done(self, model_id: str, *, vram_weight_mb: int | None = None) -> None:
        get_registry().set_state(model_id, READY, task=None,
                                 vram_weight_mb=vram_weight_mb)
        m = self._m()
        if m:
            m.log_event("load_done", {"model_id": model_id,
                                      "vram_weight_mb": vram_weight_mb})

    def load_failed(self, model_id: str, reason: str) -> None:
        get_registry().set_state(model_id, FAILED, fail_reason=reason)
        m = self._m()
        if m:
            m.log_event("load_failed", {"model_id": model_id, "reason": reason[:160]})

    def task_begin(self, model_id: str, task_id: str, priority: int = 0) -> None:
        get_registry().set_state(model_id, BUSY, task=task_id)
        get_scheduler().begin(f"{model_id}:{task_id}", model_id, priority)

    def task_done(self, model_id: str, task_id: str, *,
                  peak_mb: int | None = None, status: str = "done") -> None:
        """任务结束：回填实测峰值 → 回 READY 保留态（task="" 清除占用）。"""
        get_registry().set_state(model_id, READY, task="",
                                 vram_peak_mb=peak_mb)
        get_scheduler().end(f"{model_id}:{task_id}", status=status)
        m = self._m()
        if m and peak_mb:
            m.log_event("task_peak", {"model_id": model_id, "peak_mb": peak_mb})

    def release(self, model_id: str) -> dict:
        """登记卸载（实际释放动作由服务执行后调用 confirm_release）。"""
        r = get_registry().set_state(model_id, UNLOADING, task=None)
        m = self._m()
        if m:
            m.log_event("release_begin", {"model_id": model_id})
        return r

    def confirm_release(self, model_id: str) -> None:
        get_registry().set_state(model_id, "UNLOADED", task=None)
        m = self._m()
        if m:
            m.log_event("released", {"model_id": model_id})


_lifecycle: LifecycleManager | None = None
_lifecycle_lock = threading.Lock()


def get_lifecycle() -> LifecycleManager:
    global _lifecycle
    with _lifecycle_lock:
        if _lifecycle is None:
            _lifecycle = LifecycleManager()
        return _lifecycle


# ── OOM 分类与恢复 ───────────────────────────────────────────────

def classify_oom(exc: BaseException) -> dict:
    """CUDA/内存异常分类。永不抛异常。"""
    text = f"{type(exc).__name__}: {exc}".lower()
    if "outofmemoryerror" in text or "out of memory" in text:
        kind = "cuda_oom"
    elif "no accelerator" in text or "cuda not available" in text:
        kind = "cuda_unavailable"
    elif "driver" in text:
        kind = "driver_error"
    else:
        kind = "inference_error"
    return {"kind": kind, "exception": f"{type(exc).__name__}",
            "message": str(exc)[:200]}


class OOMRecovery:
    """OOM 应对：记录 → 评估 → 建议（不自动执行卸载/重试）。"""

    def __init__(self, monitor=None):
        self._mon = monitor
        self._recent_oom: list = []
        self._lock = threading.Lock()

    def handle(self, *, model_id: str, task_id: str, exc: BaseException) -> dict:
        """返回结构化恢复建议。调用方据此决定重试一次或失败返回。"""
        info = classify_oom(exc)
        try:
            mon = self._mon or get_monitor()
        except Exception:  # noqa: BLE001
            mon = None
        snap = mon.snapshot() if mon else {}
        used = (snap.get("memory") or {}).get("used_mb")
        free = (snap.get("memory") or {}).get("free_mb")
        # 登记：任务失败 + 事件
        try:
            get_scheduler().end(f"{model_id}:{task_id}", status="oom")
        except Exception:  # noqa: BLE001
            pass
        try:
            get_registry().set_state(model_id, READY, task="")  # 不遗留 BUSY
        except Exception:  # noqa: BLE001
            pass
        if mon:
            mon.log_event("oom", {"model_id": model_id, "task_id": task_id, **info,
                                  "used_mb": used, "free_mb": free})
        with self._lock:
            self._recent_oom.append({"ts": round(time.time(), 3), "model_id": model_id,
                                     "task_id": task_id, **info})
            del self._recent_oom[:-20]
        # 建议链（任务书 M7.2）：识别可卸载候选；只允许一次重试；不无限自动重试
        candidates = []
        try:
            candidates = [c["model_id"] for c in get_registry().unloadable_candidates()]
        except Exception:  # noqa: BLE001
            pass
        retry_advised = False
        if info["kind"] == "cuda_oom" and candidates:
            retry_advised = True  # 有闲置候选可让位时，允许一次重试
        return {"kind": info["kind"], "used_mb": used, "free_mb": free,
                "unloadable_candidates": candidates,
                "retry_advised": retry_advised,
                "policy": "max-one-retry-after-unload; never preempt running tasks"}

    def recent(self) -> list:
        with self._lock:
            return list(self._recent_oom)
