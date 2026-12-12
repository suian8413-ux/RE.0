# -*- coding: utf-8 -*-
"""修复规划服务层：把缺牙分析结果接到几何规划（无 Flask 依赖）。

作用：给路由与全链路编排提供同一个纯函数入口，避免业务逻辑散落在
HTTP 处理器里（红线段：算法与 Flask 严格隔离）。
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from missing.span import arch_plane_normal, measure_gap_spans
from restoration.geometry import plan_restorations

__all__ = ["plan_case", "plan_from_analysis"]


def _load_centroids(product_dir: str | os.PathLike) -> dict[int, list[float]]:
    from missing.pipeline import load_tooth_centroids
    return load_tooth_centroids(product_dir)


def _load_meshes(product_dir: str | os.PathLike) -> dict[int, np.ndarray]:
    from missing.pipeline import load_tooth_meshes
    return load_tooth_meshes(product_dir)


def plan_case(jaw: str,
              centroids: dict[int, list[float]],
              spans: dict[int, dict] | None = None,
              gap_fdis: list[int] | None = None,
              product_dir: str | os.PathLike | None = None,
              antagonist_points=None) -> dict:
    """对给定质心/跨度生成修复几何规划。

    spans 为空时用 ``missing.span`` 现算（需要 gap_fdis 或由质心反推缺位）。
    """
    if spans is None:
        spans = _compute_spans(jaw, centroids, gap_fdis)
    if gap_fdis is None:
        gap_fdis = sorted(int(f) for f in spans)
    normal = arch_plane_normal(centroids)
    meshes = None
    if product_dir and Path(product_dir).is_dir():
        meshes = _load_meshes(product_dir)
    return plan_restorations(jaw, gap_fdis, centroids, spans=spans,
                             arch_normal=normal, tooth_meshes=meshes,
                             antagonist_points=antagonist_points)


def _compute_spans(jaw: str, centroids: dict[int, list[float]],
                   gap_fdis: list[int] | None) -> dict[int, dict]:
    from missing.states import get_supported_fdi
    if gap_fdis is None:
        supported = get_supported_fdi(jaw)
        gap_fdis = [f for f in supported if f not in centroids]
    out = measure_gap_spans(centroids, sorted(gap_fdis), jaw=jaw)
    return {fdi: s.to_dict() for fdi, s in out.items()}


def plan_from_analysis(report: dict,
                       product_dir: str | os.PathLike | None = None,
                       antagonist_points=None) -> dict:
    """直接消费 ``missing.pipeline.run_analysis`` 的报告。"""
    jaw = str(report.get("jaw") or "lower")
    spans = {int(k): v for k, v in (report.get("spans") or {}).items()}
    gap_fdis = sorted(spans) or [
        int(f["fdi"]) for f in report.get("findings", [])
        if f.get("state") in ("MISSING", "SUSPECTED_MISSING", "UNDETERMINED")
    ]
    centroids: dict[int, list[float]] = {}
    if product_dir:
        centroids = _load_centroids(product_dir)
    # 缺位质心由 span 的邻牙信息无法补齐 → 无产物时用空集（冠位不可得，
    # 但术式建议仍可给出，且明确标注 crown=None）
    return plan_case(jaw, centroids, spans=spans, gap_fdis=gap_fdis,
                     product_dir=product_dir,
                     antagonist_points=antagonist_points)
