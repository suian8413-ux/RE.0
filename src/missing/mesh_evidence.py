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

from .arch import SLOT_T, slot_table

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
                  snap_to_mesh: bool = True,
                  snap_max_mm: float = 12.0,
                  ) -> dict[str, dict[str, float]]:
    """沿弓走廊测各槽位嵴顶几何（邻位排除 + 形态四元组 + 失焦吸附）。

    mesh: trimesh 对象（原始牙颌网格，含牙龈/牙列/颌骨）。
    curve_xy: t → (x_mm, y_mm) 弓曲线采样（毫米坐标，与网格同一坐标系
    ——由调用方保证：产物质心与原始网格同源时自然一致，否则先做配准）。
    返回 {t: {"max": 走廊最高点, "med": 中位水平, "p10"/"p90": 分位}}。

    v1.1 校准（真实数据依据，见验证报告 §E2）：
      - **邻位排除**：每槽位走廊剔除其它槽位中心 5.0mm（冠半对角）邻域点，
        区分「空拔牙窝 / 漏检牙 / 邻冠污染」（空窝 med 低；漏检牙自身冠面
        横跨走廊——"漏检≠缺牙"由 R5 多条件门控与人工确认环兜底）；
      - **失焦吸附**（P4 val 实验）：二次弓曲线在远中磨牙位外推失真，
        槽位点可偏离网格 5-12mm——走廊扑空且最近顶点 ≤ snap_max_mm 时
        吸附到最近顶点为中心重测（90 例评测 82/93 个不确定缺位源于此）；
      - max 用于**在位牙**咬合面参考（牙冠顶，自牙中心点不被排除）。
    """
    verts = np.asarray(mesh.vertices)
    if len(verts) == 0:
        return {}
    keys = list(curve_xy.keys())
    centers = np.asarray([curve_xy[k] for k in keys], dtype=float)  # (n,2)
    out: dict[str, dict[str, float]] = {}
    tree2d = None
    for i, t_str in enumerate(keys):
        cx, cy = centers[i]
        d2_own = (verts[:, 0] - cx) ** 2 + (verts[:, 1] - cy) ** 2
        mask = d2_own <= half_width_mm ** 2
        # 邻位排除（i 自己的中心不排除——自牙结构保留）
        others = np.delete(centers, i, axis=0)
        from scipy.spatial import cKDTree
        if len(others):
            sub = verts[mask]
            if len(sub):
                d_sub, _ = cKDTree(others).query(sub[:, :2], k=1)
                kept_idx = np.flatnonzero(mask)[d_sub > 5.0]
                mask = np.zeros(len(verts), dtype=bool)
                mask[kept_idx] = True
        if not mask.any() and snap_to_mesh:
            # 失焦吸附：走廊扑空且最近网格顶点在吸附半径内 → 以该顶点为
            # 中心重测（邻位排除同样施加于吸附后走廊）
            if tree2d is None:
                tree2d = cKDTree(verts[:, :2])
            dist, idx = tree2d.query([cx, cy])
            if dist <= snap_max_mm:
                sx, sy = float(verts[idx, 0]), float(verts[idx, 1])
                d2s = (verts[:, 0] - sx) ** 2 + (verts[:, 1] - sy) ** 2
                mask = d2s <= half_width_mm ** 2
                if len(others):
                    sub = verts[mask]
                    if len(sub):
                        d_sub, _ = cKDTree(others).query(sub[:, :2], k=1)
                        kept_idx = np.flatnonzero(mask)[d_sub > 5.0]
                        mask = np.zeros(len(verts), dtype=bool)
                        mask[kept_idx] = True
        if not mask.any():
            out[t_str] = {k: float("nan") for k in ("max", "med", "p10", "p90")}
            continue
        zs = verts[mask, 2]
        out[t_str] = {"max": float(zs.max()), "med": float(np.median(zs)),
                      "p10": float(np.percentile(zs, 10)),
                      "p90": float(np.percentile(zs, 90))}
    return out


def bone_evidence_for_gap(gap_fdi: int,
                          ridge: dict[str, dict[str, float]],
                          present_fdis: list[int],
                          slots: dict[int, float] | None = None,
                          ) -> tuple[float, str] | None:
    """缺位牙槽嵴证据 → (value, detail)。信息不足返回 None。

    value 语义与本模块约定一致：1=支持"有牙"，0=支持"缺牙"。

    解剖学口径（v2→v1.1 修订）：
      - 空窝情形：嵴顶 = 走廊 **med**（邻位排除后牙龈水平；走廊扑空时
        ridge_profile 已失焦吸附重测）；
      - 咬合面参考 = 邻域在位牙走廊 **max**（牙冠顶）中位数；
      - depth：<1mm 有结构 / 1-3mm 存疑 / >3mm 拔牙窝（§10 多例标定）；
      - 「漏检 vs 空窝」纯几何不可靠区分（P4 实验结论）——漏检方向残余
        风险由 R5 多条件门控 + 强制人工确认环兜底。
    """
    # 颌位感知槽位表(P4 修复:此前内部硬引用下颌 SLOT_T,上颌 FDI 直接
    # KeyError 且被管线兜底 except 吞掉——上颌全部缺位骨证据静默失效)
    tbl = slots if slots is not None else SLOT_T
    vals = {k: v for k, v in ridge.items()
            if isinstance(v, dict)
            and not any(np.isnan(v.get(k2, float("nan")))
                        for k2 in ("max", "med", "p10", "p90"))}
    if len(vals) < 4:
        return None
    if gap_fdi not in tbl:
        return None
    t_key = f"{tbl[gap_fdi]:.4f}"
    if t_key not in vals:
        return None
    slot = vals[t_key]
    gap_z = slot["med"]

    # 邻域在位牙（弓参数距离 ≤0.45）；不足 3 颗时回退全局
    near = [vals[f"{tbl[f]:.4f}"]["max"] for f in present_fdis
            if f in tbl and f"{tbl[f]:.4f}" in vals
            and abs(tbl[f] - tbl[gap_fdi]) <= 0.45]
    scope = "邻域"
    if len(near) < 3:
        near = [vals[f"{tbl[f]:.4f}"]["max"] for f in present_fdis
                if f in tbl and f"{tbl[f]:.4f}" in vals]
        scope = "全局"
    if len(near) < 3:
        return None
    occlusal = float(np.median(near))
    depth = occlusal - gap_z               # >0：缺位低于局部咬合面
    value = _calibrate_depth(depth)
    detail = (f"{scope}咬合面中位 {occlusal:.1f}，缺位嵴顶(邻位排除后走廊中位) {gap_z:.1f}，"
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
