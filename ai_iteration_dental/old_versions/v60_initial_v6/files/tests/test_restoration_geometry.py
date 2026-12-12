# -*- coding: utf-8 -*-
"""修复几何规划单测（r04）：冠位/朝向/尺寸、邻牙碰撞、咬合间隙、术式匹配。

红线：辅助规划不得冒充临床诊断；数据不足必须 None/UNVERIFIED，不许编造。
"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)

from restoration.geometry import (DEFAULT_MESIODISTAL_MM,  # noqa: E402
                                  ellipsoid_signed_distance, gap_groups,
                                  plan_restorations, recommend_type)


def _pair(distance: float = 11.0):
    """两颗邻牙质心（沿 x 轴），中间 36 缺位。"""
    return {35: [-distance / 2, 0.0, 0.0], 37: [distance / 2, 0.0, 0.0]}


def _span(state="NORMAL", ratio=1.0, available=11.0, expected=11.0,
          mesial=35, distal=37):
    return {"fdi": 36, "state": state, "ratio": ratio,
            "available_mm": available, "expected_mm": expected,
            "mesial_fdi": mesial, "distal_fdi": distal,
            "neighbor_tilt_deg": None, "tilt_state": "UNKNOWN", "detail": ""}


def test_gap_groups_contiguous():
    assert gap_groups([36]) == [[36]]
    assert gap_groups([35, 36, 37]) == [[35, 36, 37]]
    assert gap_groups([35, 36, 46]) == [[35, 36], [46]]
    assert gap_groups([]) == []


def test_plan_single_gap_has_crown_and_no_collision():
    centroids = _pair()
    out = plan_restorations("lower", [36], centroids,
                            spans={36: _span()},
                            arch_normal=[0, 0, 1],
                            tooth_meshes={35: np.array([[10.0, 0, 0]]),
                                          37: np.array([[-10.0, 0, 0]])})
    assert out["planned_crowns"] == 1, out
    plan = out["plans"][0]
    assert plan["advisory_only"] is True
    assert plan["crown"] is not None
    assert plan["crown"]["volume_mm3"] > 0
    # 冠心应落在两颗邻牙中点附近
    assert abs(plan["crown"]["center"][0]) < 1e-6, plan["crown"]
    assert out["collision_rate"] == 0.0, out
    assert plan["collisions"] == []


def test_collision_detected_when_neighbor_inside_crown():
    centroids = _pair()
    # 邻牙顶点直接落在冠心 → 必然穿模
    out = plan_restorations("lower", [36], centroids,
                            spans={36: _span()},
                            arch_normal=[0, 0, 1],
                            tooth_meshes={35: np.array([[0.0, 0.0, 0.0]]),
                                          37: np.array([[5.0, 0.0, 0.0]])})
    assert out["collision_rate"] == 1.0, out
    plan = out["plans"][0]
    assert plan["collisions"], plan
    assert plan["min_clearance_mm"] is not None
    assert any("碰撞" in w for w in plan["warnings"])


def test_free_end_plan_offsets_crown_toward_gap():
    # 游离端需要两颗已检出邻牙才能外推切向（35→36 的方向）
    centroids = {35: [-11.0, 0.0, 0.0], 36: [-5.0, 0.0, 0.0]}
    span = _span(state="FREE_END", ratio=None, available=None, expected=None,
                 mesial=36, distal=None)
    out = plan_restorations("lower", [37], centroids, spans={37: span},
                            arch_normal=[0, 0, 1])
    plan = out["plans"][0]
    assert "游离端" in plan["recommendation"], plan["recommendation"]
    assert plan["crown"] is not None, plan
    # 单侧邻牙 → 冠心向缺位方向（+x）偏移
    assert plan["crown"]["center"][0] > centroids[36][0], plan["crown"]


def test_free_end_without_second_neighbor_has_no_crown():
    """数据不足（仅一颗邻牙）→ 不得臆造冠位。"""
    out = plan_restorations("lower", [37], {36: [-5.0, 0.0, 0.0]},
                            spans={37: _span(state="FREE_END", ratio=None,
                                             available=None, expected=None,
                                             mesial=36, distal=None)},
                            arch_normal=[0, 0, 1])
    assert out["plans"][0]["crown"] is None, out["plans"][0]
    assert out["planned_crowns"] == 0


def test_continuous_missing_prefers_bridge():
    centroids = {34: [-18.0, 0.0, 0.0], 37: [16.0, 0.0, 0.0]}
    spans = {35: _span(mesial=34, distal=37, available=34.0, expected=34.0)}
    out = plan_restorations("lower", [35, 36], centroids, spans=spans,
                            arch_normal=[0, 0, 1])
    assert out["groups"] == [[35, 36]], out["groups"]
    assert out["plans"][0]["prosthesis_type"] == "FIXED_BRIDGE", out["plans"][0]
    assert out["planned_crowns"] == 2


def test_occlusal_clearance_and_warning():
    centroids = _pair()
    base = plan_restorations("lower", [36], centroids, spans={36: _span()},
                             arch_normal=[0, 0, 1])
    c = base["plans"][0]["crown"]["axes"][2]
    # 对颌点位于冠顶上方 0.10mm（低于 0.30mm 安全间隙）
    antagonist = np.array([[0.0, 0.0, c + 0.10]])
    out = plan_restorations("lower", [36], centroids, spans={36: _span()},
                            arch_normal=[0, 0, 1],
                            antagonist_points=antagonist)
    plan = out["plans"][0]
    assert out["occlusal_verified"] is True
    assert plan["occlusal_clearance_mm"] is not None
    assert abs(plan["occlusal_clearance_mm"] - 0.10) < 1e-6, plan
    assert any("咬合间隙" in w for w in plan["warnings"])


def test_occlusal_unverified_without_antagonist():
    out = plan_restorations("lower", [36], _pair(), spans={36: _span()},
                            arch_normal=[0, 0, 1])
    assert out["occlusal_verified"] is False
    assert out["plans"][0]["occlusal_clearance_mm"] is None


def test_ellipsoid_signed_distance_signs():
    rot = np.eye(3)
    inside = ellipsoid_signed_distance([[0, 0, 0]], [0, 0, 0], [1, 1, 1], rot)
    surface = ellipsoid_signed_distance([[1, 0, 0]], [0, 0, 0], [1, 1, 1], rot)
    outside = ellipsoid_signed_distance([[3, 0, 0]], [0, 0, 0], [1, 1, 1], rot)
    assert inside[0] < 0 < outside[0]
    assert abs(surface[0]) < 1e-9


def test_recommend_type_compressed_flags_ortho():
    rec, ptype, conf, warns = recommend_type([36], _span(state="COMPRESSED",
                                                        ratio=0.6), "lower")
    assert ptype == "ORTHO_THEN_RESTORE", ptype
    assert warns and "间隙" in warns[0]


def test_recommend_type_no_gap():
    rec, ptype, conf, warns = recommend_type([], {}, "lower")
    assert ptype == "NONE" and not warns


def test_crown_width_never_exceeds_available_span():
    """冠宽取模板近远中宽，且不得超过实测可用跨度的 92%。"""
    out = plan_restorations("lower", [36], _pair(),
                            spans={36: _span(available=8.0, expected=8.0)},
                            arch_normal=[0, 0, 1])
    crown = out["plans"][0]["crown"]
    assert crown["axes"][0] * 2.0 <= 8.0 * 0.92 + 1e-9, crown


def test_crown_width_clipped_to_safe_range():
    """极端宽间隙也要被 MAX 安全上限截断。"""
    centroids = {fdi: [30.0 * t, 0.0, 0.0]
                 for fdi, t in __import__("missing.arch", fromlist=["SLOT_T"])
                 .SLOT_T.items()}
    out = plan_restorations("lower", [36], centroids,
                            spans={36: _span(available=60.0, expected=60.0)},
                            arch_normal=[0, 0, 1])
    crown = out["plans"][0]["crown"]
    from config import settings
    assert crown["axes"][0] <= settings.restoration_max_crown_width_mm / 2.0 + 1e-9


def test_default_width_when_span_unknown():
    out = plan_restorations("lower", [36], _pair(),
                            spans={36: {"state": "UNKNOWN",
                                        "mesial_fdi": 35, "distal_fdi": 37}},
                            arch_normal=[0, 0, 1])
    crown = out["plans"][0]["crown"]
    assert abs(crown["axes"][0] - DEFAULT_MESIODISTAL_MM / 2.0) < 1e-9, crown
