# -*- coding: utf-8 -*-
"""网格骨形态证据（07 设计书 E2：牙槽嵴分析，v2 网格入口）。

原理（§7.2/§5-E2，文献出处：Al-Asali 2024 缺牙区骨可分割利用、
Bayrakdar 2021 邻牙排列信息）：
  1. 在原始牙颌网格上，沿拟合弓曲线取走廊（半径 = 槽位半宽）；
  2. 对每个槽位 t 测量走廊内网格点的**嵴顶相对高度**（最高点 z 减去
     该槽位邻域基准面）；
  3. 有牙位被牙冠占据（嵴高 ≈ 牙冠高度）； healed 拔牙窝嵴低平圆钝；
  4. 证据值 = clamp(缺位嵴高 / 在位牙位嵴高中位数, 0, 1)，再做分段校准
     （低嵴 → 支持缺牙；嵴高接近在位牙 → 提示残根/阻生/漏检，降证据）。

红线：只读原始网格，不调用/不修改 src/inference；网格缺失时返回 None
（调用方保持证据不可用 → UNDETERMINED，诚实兜底）。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .arch import SLOT_T

__all__ = ["ridge_profile", "bone_evidence_for_gap"]

# 嵴高校准分段（v1 经验值，§8 标定任务修订）：
#   占位比 r = gap_ridge_h / present_median_h
#   r < 0.45  → 拔牙窝形态明确        → 证据值 0.15（支持缺牙）
#   0.45-0.75 → 嵴轻度萎缩            → 线性 0.15-0.5（弱缺牙倾向）
#   0.75-0.95 → 嵴高接近在位牙        → 0.5-0.75（存疑：残根/漏检可能）
#   r > 0.95  → 与在位牙同高          → 0.85（强烈提示有结构占据）
def _calibrate(ratio: float) -> float:
    if ratio < 0.45:
        return 0.15
    if ratio < 0.75:
        return 0.15 + (ratio - 0.45) / 0.30 * 0.35
    if ratio < 0.95:
        return 0.50 + (ratio - 0.75) / 0.20 * 0.25
    return 0.85


def ridge_profile(mesh, curve_xy: dict[float, tuple[float, float]],
                  half_width_mm: float = 6.0,
                  ) -> dict[str, float]:
    """沿弓走廊测各槽位嵴顶高度。

    mesh: trimesh 对象（原始牙颌网格，含牙龈/牙列/颌骨）。
    curve_xy: t → (x_mm, y_mm) 弓曲线采样（毫米坐标，与网格同一坐标系
    ——由调用方保证：产物质心与原始网格同源时自然一致，否则先做配准）。
    返回 {t: 相对嵴顶高}（z 的最高值，坐标轴约定：z 越大越高）。
    """
    verts = np.asarray(mesh.vertices)
    if len(verts) == 0:
        return {}
    out: dict[str, float] = {}
    for t_str, (cx, cy) in curve_xy.items():
        d2 = (verts[:, 0] - cx) ** 2 + (verts[:, 1] - cy) ** 2
        mask = d2 <= half_width_mm ** 2
        if not mask.any():
            out[t_str] = float("nan")
            continue
        out[t_str] = float(verts[mask, 2].max())
    return out


def bone_evidence_for_gap(gap_fdi: int,
                          ridge: dict[str, float],
                          present_fdis: list[int],
                          ) -> tuple[float, str] | None:
    """缺位牙槽嵴证据 → (value, detail)。信息不足返回 None。

    value 语义与本模块约定一致：1=支持"有牙"，0=支持"缺牙"。

    解剖学正确口径（v2 修订）：嵴高沿弓天然渐变，全局中位数比较会误判。
    改用**局部咬合面深度**：depth = 邻域在位牙冠顶中位高 − 缺位嵴顶。
    depth≈0 → 该高度有结构占据（残根/漏检嫌疑）；depth 大 → 拔牙窝形态。
    阈值 v1：<1mm 有结构 / 1-3mm 存疑 / >3mm 拔牙窝（§10 多例标定修订）。
    """
    vals = {k: v for k, v in ridge.items() if v is not None
            and not np.isnan(v)}
    if len(vals) < 4:
        return None
    t_key = f"{SLOT_T[gap_fdi]:.4f}"
    if t_key not in vals:
        return None
    gap_z = vals[t_key]

    # 邻域在位牙（弓参数距离 ≤0.45）；不足 3 颗时回退全局
    near = [vals[f"{SLOT_T[f]:.4f}"] for f in present_fdis
            if f in SLOT_T and f"{SLOT_T[f]:.4f}" in vals
            and abs(SLOT_T[f] - SLOT_T[gap_fdi]) <= 0.45]
    scope = "邻域"
    if len(near) < 3:
        near = [vals[f"{SLOT_T[f]:.4f}"] for f in present_fdis
                if f in SLOT_T and f"{SLOT_T[f]:.4f}" in vals]
        scope = "全局"
    if len(near) < 3:
        return None
    occlusal = float(np.median(near))
    depth = occlusal - gap_z               # >0：缺位低于局部咬合面
    value = _calibrate_depth(depth)
    detail = (f"{scope}咬合面中位 {occlusal:.1f}，缺位嵴顶 {gap_z:.1f}，"
              f"深度 {depth:.1f}mm"
              f"（{'有结构占据嫌疑' if depth < 1.0 else '深度存疑，需人工复核' if depth < 3.0 else '拔牙窝形态'}）")
    return value, detail


def _calibrate_depth(depth_mm: float) -> float:
    """深度（mm，>0=低于局部咬合面）→ 证据值（1=支持有牙）。"""
    if depth_mm < 1.0:
        return 0.85
    if depth_mm < 3.0:
        return 0.85 - (depth_mm - 1.0) / 2.0 * 0.55   # 0.85 → 0.30
    return max(0.10, 0.30 - (depth_mm - 3.0) * 0.05)
