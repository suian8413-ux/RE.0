# -*- coding: utf-8 -*-
"""RE.0 全局 GPU 资源管理（RE0-GLOBAL-GPU-MEMORY-GOVERNANCE-001 M3）。

模块布局：
  config    阈值与优先级（env 可覆盖，fail-open）
  monitor   GPU 总量/利用率/温度轮询 + 服务自报聚合 + 事件日志
  registry  模型登记与状态机 + 显存预估 + 准入控制
  scheduler FairGate 优先级排队 + 任务槽登记
  recovery  生命周期登记 + OOM 分类与有界恢复
  api       Flask 只读 API（/api/gpu/snapshot）
  integration_gate  VLM 服务进程内指标拉取

纪律：零第三方依赖（nvidia-smi CLI）；全部 fail-open（治理层任何故障不阻断业务）；
禁止伪造实测值（未实测项诚实标注 N/A / no-measured-peak）。
"""
from .config import (GPU_GOVERNANCE_ENABLED, PRIORITY, SAFE_RESERVE_MB,
                     TOTAL_VRAM_MB)
from .monitor import GPUMonitor, get_monitor, vram_sample
from .registry import (AdmissionController, MemoryEstimator, ModelRegistry,
                       get_registry)
from .scheduler import FairGate, TaskScheduler, get_scheduler
from .recovery import OOMRecovery, LifecycleManager, classify_oom, get_lifecycle

__all__ = [
    "GPU_GOVERNANCE_ENABLED", "PRIORITY", "SAFE_RESERVE_MB", "TOTAL_VRAM_MB",
    "GPUMonitor", "get_monitor", "vram_sample",
    "ModelRegistry", "get_registry", "MemoryEstimator", "AdmissionController",
    "FairGate", "TaskScheduler", "get_scheduler",
    "LifecycleManager", "OOMRecovery", "classify_oom", "get_lifecycle",
]
