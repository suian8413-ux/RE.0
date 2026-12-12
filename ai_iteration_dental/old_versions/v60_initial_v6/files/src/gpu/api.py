# -*- coding: utf-8 -*-
"""GPU 治理 HTTP 面（RE0-GPU-GOVERNANCE M3/M8 数据源）。

Flask 蓝图注册（组合根一行接入，与 voice/avatar 注册行同模式）：
    from src.gpu.api import register_gpu_api
    register_gpu_api(app)

端点（全部只读，失败降级不抛异常）：
  GET /api/gpu/snapshot  统一资源快照（Monitor + Registry + Scheduler + Gate 状态）
  GET /api/gpu/events    最近治理事件
"""
from __future__ import annotations

from flask import Blueprint, jsonify

from .config import GPU_GOVERNANCE_ENABLED, PRIORITY, SAFE_RESERVE_MB
from .monitor import get_monitor
from .registry import get_registry
from .scheduler import get_scheduler

__all__ = ["register_gpu_api"]


def _reservations_snapshot() -> dict:
    """跨进程预留账本快照（002-M3）。失败返回空壳（诚实降级）。"""
    try:
        from .reservations import get_reservations
        return get_reservations().snapshot()
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}", "active_count": 0}


def _bootstrap_registry() -> None:
    """常驻模型登记（P1 迁移后口径：默认 2B-NF4 @1420MB；失败静默）。"""
    try:
        reg = get_registry()
        reg.register("qwen2_vl_2b", model_type="VLM", path="D:/RE.0_vlm_spike/models/Qwen2-VL-2B-Instruct",
                     service="vlm-8010", device="cuda", allow_unload=False)
        reg.set_state("qwen2_vl_2b", "READY", vram_weight_mb=1420)  # /health 自报 1.42GB（P1 实测，NF4）
        reg.register("unet3d_lower", model_type="CNN-3D", path="models/finetuned/lower_unet_best.pth",
                     service="flask", device="cuda", allow_unload=True)
        reg.register("unet3d_upper", model_type="CNN-3D", path="models/finetuned/upper_unet_best.pth",
                     service="flask", device="cuda", allow_unload=True)
        # RE0-SYSTEM-WIDE-AUDIT-001 P2：kokoro TTS 已移除，登记项不再注册
    except Exception:  # noqa: BLE001
        pass


def register_gpu_api(app) -> None:
    """把 GPU 治理只读 API 挂上主应用。永不抛异常。"""
    try:
        _bootstrap_registry()
        bp = Blueprint("gpu_governance", __name__)

        @bp.route("/api/gpu/snapshot")
        def gpu_snapshot():
            try:
                mon = get_monitor()
                sched = get_scheduler()
                reg = get_registry()
                gate_stats = {}
                try:
                    from .integration_gate import gate_stats_snapshot
                    gate_stats = gate_stats_snapshot()
                except Exception:  # noqa: BLE001 —— VLM 服务进程内指标不可达时留空
                    pass
                return jsonify({
                    "ok": True,
                    "governance_enabled": GPU_GOVERNANCE_ENABLED,
                    "safe_reserve_mb": SAFE_RESERVE_MB,
                    "priorities": PRIORITY,
                    "monitor": mon.snapshot(),
                    "models": reg.snapshot(),
                    "scheduler": sched.snapshot(),
                    "gates": gate_stats,
                    "reservations": _reservations_snapshot(),
                })
            except Exception as exc:  # noqa: BLE001
                return jsonify({"ok": False, "error": f"{type(exc).__name__}",
                                "degraded": True}), 200

        @bp.route("/api/gpu/events")
        def gpu_events():
            try:
                mon = get_monitor()
                snap = mon.snapshot()
                return jsonify({"ok": True, "events": snap.get("events", [])})
            except Exception as exc:  # noqa: BLE001
                return jsonify({"ok": False, "error": f"{type(exc).__name__}"}), 200

        app.register_blueprint(bp)
    except Exception:  # noqa: BLE001 —— 治理 API 失败不影响主站
        pass
