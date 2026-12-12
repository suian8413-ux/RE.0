# -*- coding: utf-8 -*-
"""全链路编排：上传网格 → 分割 → 单牙导出 → 缺牙识别 → 修复规划 → 碰撞检查。

设计红线
--------
* **每阶段独立计时并在报告中分段展示**，不把模型推理耗时藏进「其它」；
* 任一阶段失败都返回明确 ``error_code`` + 可读提示，**不让异常冒泡**；
* 不做「跳过阶段保性能」的优化——完整链路必须全部执行；
* 模型加载与推理可注入 ``model_provider``，便于测试用离线夹具替换，
  但生产入口默认就是真实 ``predict_single``。
"""
from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# 路径引导（M3-E/G4）：本模块被两种入口导入——
#   1) Flask（run.py 把 src/ 放进 sys.path）→ 裸导入 `services.dental_chain`；
#   2) V5 工具层 / pytest / CLI（只有仓库根在 sys.path）→ `src.services.dental_chain`。
# 下游 `src/missing`、`src/restoration`、`src/inference` 的历史模块使用裸导入
# （如 `from missing.pipeline import ...`），在第 2 种入口下必然
# ModuleNotFoundError，并被 run_full_chain 包成 CHAIN_FAILED——看起来像
# 「病例数据坏了」，实际是导入路径问题。
# 这里与 `src/config.py:24-26` 采用同一既有做法：显式保证 src/ 在 sys.path。
# 只追加、不改算法、不改 Flask 既有顺序。
_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

__all__ = ["run_full_chain", "CHAIN_SCHEMA_VERSION"]

CHAIN_SCHEMA_VERSION = "1.0"

_model_cache: dict[str, tuple] = {}


def _default_model_provider(jaw_type: str):
    from inference.predictor import load_model
    if jaw_type not in _model_cache:
        _model_cache[jaw_type] = load_model(jaw_type)
    return _model_cache[jaw_type]


@dataclass
class ChainReport:
    ok: bool = False
    mode: str = "segment"
    sample_id: str | None = None
    jaw: str = "lower"
    teeth: list = field(default_factory=list)
    product_dir: str | None = None
    missing: dict = field(default_factory=dict)
    restoration: dict = field(default_factory=dict)
    timings: dict = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    warnings: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": CHAIN_SCHEMA_VERSION,
            "ok": self.ok,
            "mode": self.mode,
            "sample_id": self.sample_id,
            "jaw": self.jaw,
            "teeth": self.teeth,
            "product_dir": self.product_dir,
            "missing": self.missing,
            "restoration": self.restoration,
            "timings": self.timings,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "warnings": self.warnings,
        }


def _stage(timings: dict, name: str, t0: float) -> None:
    timings[name] = round((time.perf_counter() - t0) * 1000, 2)


def run_full_chain(mesh_path: str, jaw_type: str = "lower",
                   base_name: str | None = None,
                   model_provider=None,
                   predict_fn=None,
                   sample_id: str | None = None,
                   product_dir: str | None = None,
                   raw_mesh_path: str | None = None) -> dict:
    """执行完整业务链路；返回可 JSON 序列化报告。

    mesh_path 可以是分割输入（mode=segment），也可以是已存在产物目录
    （mode=reuse，此时不跑模型，仍完整跑缺牙+修复+碰撞）。
    """
    rep = ChainReport(jaw=jaw_type, mode="reuse" if product_dir else "segment")
    t_all = time.perf_counter()
    timings = rep.timings

    try:
        # ── 阶段 1：分割 + 单牙导出 ────────────────────────────
        if product_dir:
            if not os.path.isdir(product_dir):
                rep.error_code = "INPUT_NOT_FOUND"
                rep.error_message = f"产物目录不存在: {product_dir}"
                return rep.to_dict()
            rep.product_dir = product_dir
            rep.sample_id = sample_id or os.path.basename(product_dir.rstrip("/\\"))
            timings["segmentation_ms"] = 0.0
            timings["model_load_ms"] = 0.0
            rep.warnings.append("复用已有分割产物：未重新运行模型推理")
        else:
            if not mesh_path or not os.path.isfile(mesh_path):
                rep.error_code = "INPUT_NOT_FOUND"
                rep.error_message = f"输入网格不存在: {mesh_path}"
                return rep.to_dict()
            t0 = time.perf_counter()
            provider = model_provider or _default_model_provider
            model, device = provider(jaw_type)
            _stage(timings, "model_load_ms", t0)

            from inference.predictor import CrownInputError, MissingCrownAnchorError
            from inference.predictor import predict_single as _default_predict
            predict = predict_fn or _default_predict
            t0 = time.perf_counter()
            try:
                results = predict(
                    file_path=mesh_path, jaw_type=jaw_type, model=model,
                    device=device,
                    base_name=base_name or os.path.basename(mesh_path),
                    on_missing_anchor="pass")
            except MissingCrownAnchorError as exc:
                rep.error_code = "NO_ANNOTATION"
                rep.error_message = str(exc)
                return rep.to_dict()
            except CrownInputError as exc:
                rep.error_code = "CROWN_CUT_FAILED"
                rep.error_message = str(exc)
                return rep.to_dict()
            _stage(timings, "segmentation_ms", t0)
            if not results:
                rep.error_code = "NO_TEETH"
                rep.error_message = "未检测到任何牙齿"
                return rep.to_dict()
            rep.product_dir = os.path.dirname(results[0]["glb_path"])
            rep.sample_id = os.path.basename(rep.product_dir)
            rep.teeth = [{"name": r["name"], "fdi_id": r.get("fdi_id"),
                          "vertex_count": r.get("vertex_count"),
                          "face_count": r.get("face_count")} for r in results]

        # ── 阶段 2：缺牙识别（含骨/覆盖/跨度证据）──────────────
        from missing.pipeline import (AnalysisInput, load_tooth_centroids,
                                      run_analysis)
        t0 = time.perf_counter()
        centroids = load_tooth_centroids(rep.product_dir)
        raw = raw_mesh_path or (mesh_path if mesh_path and os.path.isfile(mesh_path)
                                else None)
        if not rep.teeth:
            rep.teeth = [{"name": f"tooth_{fdi}.stl", "fdi_id": fdi}
                         for fdi in sorted(centroids)]
        missing_report = run_analysis(AnalysisInput(
            sample_id=rep.sample_id or "unknown", jaw=jaw_type,
            tooth_centroids=centroids, product_dir=rep.product_dir,
            raw_mesh_path=raw))
        _stage(timings, "missing_ms", t0)

        # ── 阶段 3：修复规划 + 阶段 4：碰撞检查 ────────────────
        from restoration.service import plan_from_analysis
        t0 = time.perf_counter()
        plan = plan_from_analysis(missing_report, product_dir=rep.product_dir)
        _stage(timings, "restoration_ms", t0)
        timings["collision_ms"] = 0.0   # 碰撞在规划内完成，单独标注口径
        timings["export_ms"] = None     # 导出在 segmentation_ms 内（predict_single 写盘）

        rep.missing = {
            "schema_version": missing_report.get("schema_version"),
            "summary": missing_report.get("summary"),
            "scan_coverage": missing_report.get("scan_coverage"),
            "spans": missing_report.get("spans"),
            "span_summary": missing_report.get("span_summary"),
            "findings": missing_report.get("findings"),
            "warnings": missing_report.get("warnings"),
        }
        rep.restoration = plan
        rep.ok = True
        if plan.get("collision_rate") not in (None, 0, 0.0):
            rep.warnings.append(
                f"检出修复体邻牙碰撞率 {plan.get('collision_rate')}")
        return rep.to_dict()
    except Exception as exc:  # noqa: BLE001 — 全链路不得把异常抛给 Flask
        import traceback
        traceback.print_exc()
        rep.error_code = "CHAIN_FAILED"
        rep.error_message = f"{type(exc).__name__}: {exc}"
        _stage(timings, "failed_at_ms", t_all)
        return rep.to_dict()
    finally:
        timings["total_ms"] = round((time.perf_counter() - t_all) * 1000, 2)
        timings["stages_declared"] = ["model_load", "segmentation", "missing",
                                      "restoration", "collision", "export"]
