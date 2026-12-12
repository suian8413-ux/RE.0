# -*- coding: utf-8 -*-
"""Model Registry + Memory Estimator + Admission Controller
（RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M3）。

三件合一文件（模块小、共享同一状态锁）：
  - ModelRegistry：模型登记与状态机（UNLOADED/LOADING/READY/BUSY/UNLOADING/FAILED）
  - MemoryEstimator：基于 M1 实测常量的任务显存预估
  - AdmissionController：推理前准入评估（fail-open：评估失败=放行）

线程安全；永不抛异常给调用方。
"""
from __future__ import annotations

import threading
import time
from typing import Any

from .config import SAFE_RESERVE_MB, GPU_GOVERNANCE_ENABLED
from .monitor import get_monitor

__all__ = ["ModelRegistry", "get_registry", "MemoryEstimator", "AdmissionController"]

# 模型状态机
UNLOADED, LOADING, READY, BUSY, UNLOADING, FAILED = (
    "UNLOADED", "LOADING", "READY", "BUSY", "UNLOADING", "FAILED")

# M1 实测显存常量（MB）。口径：单次任务额外峰值（不含常驻权重）。
# 来源：evals/gpu/results/*.json + 进程内 torch 自报实测（2026-11-15）。
MEASURED_TASK_PEAK_MB = {
    # 文本 96tk 增量未实测（需 VLM 服务 /metrics 上线后回填）；当前走低水位守卫
    "qwen2_vl_2b_text_96tk": 0,
    "qwen3_vl_4b_text_96tk": 0,   # 4B 已降为回退资产，键保留供回退期兼容
    # UNet3D 128³ AMP：torch.cuda.max_memory_allocated=534MB（权重 22MB），0.42s/次
    "unet3d_infer_128": 540,
    "jaw_classifier": 0,
}
# 常驻权重估算下限（只作提示，不冒充实测；实测值由服务自报覆盖）
MODEL_WEIGHT_HINT_MB = {
    "qwen2_vl_2b": 1500,   # NF4 2B 实测 1420MB（P1，2026-11-16）
    "qwen3_vl_4b": 3000,   # NF4 4B 典型值提示（回退期参考）
    "unet3d": 200,
}

_VALID_STATES = {UNLOADED, LOADING, READY, BUSY, UNLOADING, FAILED}


class ModelRegistry:
    """模型登记表（进程内单例）。跨进程状态由各服务自报到 Monitor 聚合。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._models: dict[str, dict] = {}

    def register(self, model_id: str, *, model_type: str = "", path: str = "",
                 service: str = "", device: str = "cuda",
                 allow_unload: bool = False, allow_cpu_offload: bool = False) -> dict:
        """登记或更新模型元信息。返回登记快照。永不抛异常。"""
        mid = str(model_id or "")[:64]
        if not mid:
            return {"ok": False, "error": "model-id-required"}
        with self._lock:
            cur = self._models.get(mid)
            if cur is None:
                cur = {"model_id": mid, "state": UNLOADED,
                       "registered_at": round(time.time(), 3),
                       "last_used_at": None, "current_task": None,
                       "vram_weight_mb": None, "vram_peak_mb": None,
                       "load_fail_reason": None}
                self._models[mid] = cur
            cur.update({k: v for k, v in {
                "model_type": str(model_type or (cur.get("model_type") or ""))[:32],
                "path": str(path or (cur.get("path") or "")),
                "service": str(service or (cur.get("service") or ""))[:40],
                "device": str(device or "cuda")[:16],
                "allow_unload": bool(allow_unload),
                "allow_cpu_offload": bool(allow_cpu_offload),
            }.items()})
            return {"ok": True, "model": dict(cur)}

    def set_state(self, model_id: str, state: str, *,
                  task: str | None = None, vram_weight_mb: int | None = None,
                  vram_peak_mb: int | None = None, fail_reason: str | None = None) -> dict:
        """状态迁移。task 语义：None=不更新占用；空串=清除占用（回保留态）。
        未登记的 model_id 惰性登记（服务自报状态可先于显式注册到达）。"""
        mid = str(model_id or "")
        st = str(state or "")
        if st not in _VALID_STATES or not mid:
            return {"ok": False, "error": "invalid-state-or-id"}
        with self._lock:
            m = self._models.get(mid)
            if m is None:
                m = {"model_id": mid, "state": UNLOADED,
                     "registered_at": round(time.time(), 3),
                     "last_used_at": None, "current_task": None,
                     "vram_weight_mb": None, "vram_peak_mb": None,
                     "load_fail_reason": None,
                     "model_type": "", "path": "", "service": "", "device": "cuda",
                     "allow_unload": False, "allow_cpu_offload": False}
                self._models[mid] = m
            m["state"] = st
            if task is not None:
                m["current_task"] = str(task)[:64] or None
                m["last_used_at"] = round(time.time(), 3)
            if vram_weight_mb is not None:
                m["vram_weight_mb"] = max(0, int(vram_weight_mb))
            if vram_peak_mb is not None:
                m["vram_peak_mb"] = max(0, int(vram_peak_mb))
            m["load_fail_reason"] = (str(fail_reason)[:160] if fail_reason else None)
            return {"ok": True, "model": dict(m)}

    def get(self, model_id: str) -> dict | None:
        with self._lock:
            m = self._models.get(str(model_id or ""))
            return dict(m) if m else None

    def unloadable_candidates(self) -> list[dict]:
        """可卸载候选：READY 且 allow_unload 且当前无任务。供 OOM 恢复与准入让位参考。"""
        with self._lock:
            return [dict(m) for m in self._models.values()
                    if m["state"] == READY and m.get("allow_unload")
                    and not m.get("current_task")]

    def snapshot(self) -> list[dict]:
        with self._lock:
            return [dict(m) for m in self._models.values()]


_registry: ModelRegistry | None = None
_registry_lock = threading.Lock()


def get_registry() -> ModelRegistry:
    global _registry
    with _registry_lock:
        if _registry is None:
            _registry = ModelRegistry()
        return _registry


class MemoryEstimator:
    """任务显存预估。数据源：M1 实测常量 + 服务自报，禁止凭空数字冒充实测。"""

    @staticmethod
    def task_peak_mb(task_kind: str) -> int | None:
        """返回该类任务的额外峰值（MB）；未实测返回 None（诚实降级）。"""
        key = str(task_kind or "")
        if key in MEASURED_TASK_PEAK_MB and MEASURED_TASK_PEAK_MB[key] > 0:
            return MEASURED_TASK_PEAK_MB[key]
        return None

    @staticmethod
    def update_measured(task_kind: str, peak_mb: int) -> None:
        """回填实测值（M1/M9 基线脚本调用）。"""
        if str(task_kind) in MEASURED_TASK_PEAK_MB and peak_mb > 0:
            MEASURED_TASK_PEAK_MB[str(task_kind)] = int(peak_mb)


class AdmissionController:
    """资源准入：推理开始前评估可用显存是否满足任务峰值 + 安全预留。

    fail-open 纪律：
      - 监控不可用 / 任务未实测（peak=None）→ 放行（不阻断业务）；
      - 仅当「实测峰值存在 ∧ 监控可用 ∧ free < peak + SAFE_RESERVE」→ 拒绝（明确资源不足）。
    永不抢占正在运行的任务；永不抛异常。
    """

    def __init__(self, monitor=None):
        self._monitor = monitor

    def _mon(self):
        try:
            return self._monitor or get_monitor()
        except Exception:  # noqa: BLE001
            return None

    def evaluate(self, task_kind: str, priority: int = 0) -> dict:
        """返回 {allowed, reason, free_mb, required_mb}。

        两级评估：
          1) 实测峰值存在 → free ≥ peak + SAFE_RESERVE；
          2) 未实测峰值（fail-open 语义的收紧版：仍执行水位守卫）→
             free ≥ SAFE_RESERVE 才放行（M1 实测依据：UNet 128³ 峰值 534MB + 余量；
             VRAM 挤压下 4B 退化 15-25x，低水位走规则回退优于硬闯 GPU）。
        监控不可用 → 放行（fail-open 底线）。永不抢占；永不抛异常。
        """
        if not GPU_GOVERNANCE_ENABLED:
            return {"allowed": True, "reason": "governance-disabled"}
        peak = MemoryEstimator.task_peak_mb(task_kind)
        mon = self._mon()
        free = mon.free_mb() if mon else None
        if free is None:
            return {"allowed": True, "reason": "monitor-unavailable"}
        if peak is None:
            if free >= SAFE_RESERVE_MB:
                return {"allowed": True, "reason": "no-measured-peak-low-vram-guard-pass",
                        "free_mb": free, "required_mb": SAFE_RESERVE_MB}
            mon.log_event("admission_deny", {"task_kind": task_kind, "free_mb": free,
                                             "required_mb": SAFE_RESERVE_MB,
                                             "mode": "low-vram-guard"})
            return {"allowed": False, "reason": "low-vram-guard",
                    "free_mb": free, "required_mb": SAFE_RESERVE_MB,
                    "hint": "未实测峰值任务在低水位时让位（规则回退）"}
        required = peak + SAFE_RESERVE_MB
        if free >= required:
            return {"allowed": True, "reason": "ok", "free_mb": free, "required_mb": required}
        mon.log_event("admission_deny", {"task_kind": task_kind,
                                         "free_mb": free, "required_mb": required})
        return {"allowed": False, "reason": "insufficient-vram",
                "free_mb": free, "required_mb": required,
                "hint": "存在可卸载候选时由调用方决定让位；本控制器不强制抢占"}
