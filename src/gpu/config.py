# -*- coding: utf-8 -*-
"""GPU 治理配置（RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M3）。

原则：
  - 所有阈值可由环境变量覆盖，默认值来自 M1 实测基线（docs/gpu-governance/M1-PERFORMANCE-BASELINE.md）；
  - fail-open：配置缺失/非法时回退默认，治理层永不阻断业务。
"""
from __future__ import annotations

import os

__all__ = [
    "GPU_GOVERNANCE_ENABLED", "SAFE_RESERVE_MB", "TOTAL_VRAM_MB",
    "QUEUE_TIMEOUT_S", "PRIORITY", "POLL_INTERVAL_S", "MONITOR_SAMPLES",
]


def _env_int(name: str, default: int) -> int:
    try:
        raw = os.environ.get(name)
        return int(raw) if raw and int(raw) > 0 else default
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        raw = os.environ.get(name)
        return float(raw) if raw else default
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# 总开关：默认开启，但治理层全部 fail-open（任何故障都不阻断业务）
GPU_GOVERNANCE_ENABLED = _env_bool("RE0_GPU_GOVERNANCE", True)

# RTX 5060 Laptop 8151MiB；nvidia-smi 读不到时用作兜底口径
TOTAL_VRAM_MB = _env_int("RE0_GPU_TOTAL_MB", 8151)

# 安全预留：M1 实测推理峰值 + 桌面波动余量。低于该水位时准入控制器拒绝新 GPU 任务
# （医学 UNet 128³ AMP 峰值与 4B 96tk 峰值见 M1 报告；默认 900MB ≈ 4B 一次 96tk 生成的
# 激活+KV 余量 + 桌面 C+G 波动）。
SAFE_RESERVE_MB = _env_int("RE0_GPU_SAFE_RESERVE_MB", 900)

# 排队超时：FairGate 等待锁的最长时间（超时返回 QUEUE_TIMEOUT，不再无限排队）
QUEUE_TIMEOUT_S = _env_float("RE0_GPU_QUEUE_TIMEOUT_S", 300.0)

# 任务优先级（数值越大越优先；对齐任务书 §7.5）
PRIORITY = {
    "P0_MEDICAL_RUNNING": 40,     # 正在执行的关键医学任务
    "P1_MEDICAL_USER": 30,        # 用户主动发起的医学推理
    "P2_BRAIN_USER": 20,          # 用户当前交互所需的中央决策
    "P3_AVATAR_BACKGROUND": 10,   # 后台辅助（Avatar 决策等）
    "P4_WARMUP_ANALYSIS": 5,      # 非必要后台/预热
}
DEFAULT_PRIORITY = PRIORITY["P2_BRAIN_USER"]

# Monitor 轮询间隔与窗口
POLL_INTERVAL_S = _env_float("RE0_GPU_POLL_INTERVAL_S", 2.0)
MONITOR_SAMPLES = _env_int("RE0_GPU_MONITOR_SAMPLES", 150)  # 快照历史窗口（~5min）
