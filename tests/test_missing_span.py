# -*- coding: utf-8 -*-
"""缺牙间隙量化（r03）：近远中可用跨度 + 邻牙倾斜角。

只测「几何事实」，不改变任何缺牙决策；数据不足时必须返回 UNKNOWN/None。
"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)

from missing.arch import slot_table  # noqa: E402
from missing.pipeline import AnalysisInput, run_analysis  # noqa: E402
from missing.span import (arch_plane_normal, estimate_arch_scale,  # noqa: E402
                          measure_gap_spans, tooth_axis_tilt_deg)

SLOTS = slot_table("lower")


def _line_arch(scale: float = 12.0) -> dict[int, list[float]]:
    """共线理想牙弓：x = scale·t，便于精确验证比例尺。"""
    return {fdi: [scale * t, 0.0, 0.0] for fdi, t in SLOTS.items()}


def test_arch_scale_exact_on_collinear_arch():
    scale = estimate_arch_scale(_line_arch(12.0), SLOTS)
    assert scale is not None and abs(scale - 12.0) < 1e-6, scale


def test_arch_scale_requires_enough_pairs():
    sparse = {fdi: _line_arch()[fdi] for fdi in (31, 32)}
    assert estimate_arch_scale(sparse, SLOTS) is None


def test_single_gap_normal_span():
    arch = _line_arch()
    arch.pop(36)
    spans = measure_gap_spans(arch, [36], jaw="lower")
    s = spans[36]
    assert s.state == "NORMAL", s
    assert s.mesial_fdi == 35 and s.distal_fdi == 37, (s.mesial_fdi, s.distal_fdi)
    assert abs(s.ratio - 1.0) < 1e-6, s.ratio
    # available_mm 在报告口径里保留 2 位小数
    assert abs(s.available_mm - 12.0 * (SLOTS[37] - SLOTS[35])) < 0.01


def test_compressed_and_wide_gap():
    base = _line_arch()
    base.pop(36)
    mesial, distal = np.array(base[35]), np.array(base[37])

    def _move_distal(factor: float) -> dict[int, list[float]]:
        arch = dict(base)
        arch[37] = list(mesial + factor * (distal - mesial))
        return arch

    s = measure_gap_spans(_move_distal(0.70), [36], jaw="lower")[36]
    assert s.state == "COMPRESSED", s
    assert s.ratio is not None and s.ratio < 0.8, s.ratio

    s2 = measure_gap_spans(_move_distal(1.45), [36], jaw="lower")[36]
    assert s2.state == "WIDE", s2
    assert s2.ratio is not None and s2.ratio > 1.25, s2.ratio


def test_terminal_gap_is_free_end():
    arch = _line_arch()
    arch.pop(37)
    s = measure_gap_spans(arch, [37], jaw="lower")[37]
    assert s.state == "FREE_END", s
    assert s.distal_fdi is None and s.mesial_fdi == 36
    assert s.ratio is None and s.available_mm is None


def test_gap_without_neighbors_is_unknown():
    # 仅右象限有牙 → 左象限缺位两侧都没有已检出邻牙 → UNKNOWN
    arch = {41: [0.0, 0.0, 0.0], 42: [1.0, 0.0, 0.0]}
    s = measure_gap_spans(arch, [31], jaw="lower")[31]
    assert s.state == "UNKNOWN", s


def test_tooth_tilt_angle():
    # 细长盒 (0.5,0.5,2)，绕 x 轴倾斜 30°，长轴与 z 轴夹角应为 30°
    xs = np.array([-0.25, 0.25])
    ys = np.array([-0.25, 0.25])
    zs = np.array([-2.0, 2.0])
    grid = np.array([[x, y, z] for x in xs for y in ys for z in zs], float)
    ang = np.radians(30.0)
    rot = np.array([[1, 0, 0],
                    [0, np.cos(ang), -np.sin(ang)],
                    [0, np.sin(ang), np.cos(ang)]])
    tilted = grid @ rot.T
    deg = tooth_axis_tilt_deg(tilted, np.array([0.0, 0.0, 1.0]))
    assert deg is not None and abs(deg - 30.0) < 1.0, deg


def test_tilt_none_for_tiny_mesh():
    assert tooth_axis_tilt_deg(np.zeros((3, 3)), np.array([0, 0, 1.0])) is None


def test_arch_plane_normal_for_planar_arch():
    arch = {fdi: [10.0 * t, 8.0 * (1.0 - t * t), 0.5]
            for fdi, t in SLOTS.items()}
    normal = arch_plane_normal(arch)
    assert normal is not None
    # 牙弓近似平面 → 法线应接近 z 轴
    assert abs(abs(float(normal[2])) - 1.0) < 0.05, normal


def test_pipeline_report_includes_spans():
    """集成：报告必须含 spans 段与逐位 span 字段（无网格时 tilt=UNKNOWN）。"""
    arch = _line_arch()
    arch.pop(36)
    report = run_analysis(AnalysisInput(
        sample_id="pytest_span", jaw="lower", tooth_centroids=arch))
    assert "spans" in report and "36" in report["spans"], report.get("spans")
    assert report["spans"]["36"]["state"] == "NORMAL"
    assert report["span_summary"].get("NORMAL") == 1
    by_fdi = {f["fdi"]: f for f in report["findings"]}
    assert by_fdi[36]["span"]["ratio"] is not None
    assert by_fdi[36]["span"]["tilt_state"] == "UNKNOWN"
