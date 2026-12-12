"""网格归一化与朝向对齐模块（优化版）。

优化点：
  1. RANSAC 采样点数从 5000 降到 500
  2. RANSAC 迭代从 300 降到 50
  3. 加提前终止：一旦找到 > 60% 的内点就退出
  4. 用向量化替代部分循环
"""

import numpy as np


def _detect_base_plane(verts, dist_thresh_ratio=0.02, n_iterations=50, seed=42):
    """RANSAC 检测最大平面（底座），返回非平面顶点的 mask。

    优化：采样 500 点、迭代 50 次、提前终止。
    """
    n = len(verts)
    if n < 10:
        return np.ones(n, dtype=bool)

    bbox = verts.max(0) - verts.min(0)
    longest = bbox.max()
    dist_thresh = dist_thresh_ratio * longest

    # 🔴 优化：采样 500 点
    sample_size = min(n, 500)
    rng = np.random.default_rng(seed)
    sample_idx = rng.choice(n, sample_size, replace=False)
    sample = verts[sample_idx]

    best_inliers = 0
    best_plane = None
    early_stop = int(sample_size * 0.6)   # 🔴 提前终止阈值

    # 🔴 优化：迭代 50 次
    for _ in range(n_iterations):
        idx = rng.choice(sample_size, 3, replace=False)
        p1, p2, p3 = sample[idx]
        normal = np.cross(p2 - p1, p3 - p1)
        norm = np.linalg.norm(normal)
        if norm < 1e-10:
            continue
        normal = normal / norm
        d = -normal @ p1
        dist = np.abs(sample @ normal + d)
        inliers = int((dist < dist_thresh).sum())
        if inliers > best_inliers:
            best_inliers = inliers
            best_plane = (normal, d)
            if best_inliers >= early_stop:   # 🔴 提前终止
                break

    if best_plane is None:
        return np.ones(n, dtype=bool)

    normal, d = best_plane
    dist = np.abs(verts @ normal + d)
    keep_mask = dist >= dist_thresh

    removed_ratio = 1 - keep_mask.mean()
    if removed_ratio > 0.7 or removed_ratio < 0.02:
        return np.ones(n, dtype=bool)

    return keep_mask


def normalize_and_align(
    verts: np.ndarray,
    faces: np.ndarray,
    jaw: str = "lower",
    verbose: bool = False,
) -> tuple:
    """对网格顶点进行平移、缩放和 PCA 朝向对齐。"""
    if jaw not in ("lower", "upper"):
        raise ValueError(f"jaw 必须是 'lower' 或 'upper'，收到 '{jaw}'。")

    verts = verts.astype(np.float64, copy=True)

    # ── 0. 检测底座 ────────────────────────────────────────
    keep_mask = _detect_base_plane(verts)
    n_removed = int((~keep_mask).sum())
    if verbose:
        print(f"  RANSAC 剔除底座顶点: {n_removed} / {len(verts)} "
              f"({100 * n_removed / len(verts):.1f}%)")

    if keep_mask.sum() < 100:
        keep_mask = np.ones(len(verts), dtype=bool)

    # ── 1. 平移 ────────────────────────────────────────────
    tooth_verts = verts[keep_mask]
    bbox_min = tooth_verts.min(axis=0)
    bbox_max = tooth_verts.max(axis=0)
    center = (bbox_min + bbox_max) / 2.0
    verts -= center

    # ── 2. PCA 朝向对齐 ────────────────────────────────────
    tooth_verts_c = verts[keep_mask]
    cov = np.cov(tooth_verts_c, rowvar=False)
    eigenvalues, eigenvectors = np.linalg.eigh(cov)
    pca_axes = eigenvectors[:, ::-1]
    rotation = pca_axes.T
    verts = verts @ rotation.T

    # ── 3. 正负方向矫正 ────────────────────────────────────
    z_mean = verts[keep_mask][:, 2].mean()
    if (jaw == "lower" and z_mean < 0) or (jaw == "upper" and z_mean > 0):
        verts[:, 1] *= -1.0
        verts[:, 2] *= -1.0

    # ── 4. 缩放 ────────────────────────────────────────────
    tooth_verts_r = verts[keep_mask]
    tooth_sizes = tooth_verts_r.max(axis=0) - tooth_verts_r.min(axis=0)
    longest_edge = tooth_sizes.max()
    if longest_edge < 1e-12:
        raise ValueError("牙齿区域退化为点或线，无法归一化。")
    verts *= 2.0 / longest_edge

    # ── 5. Clip ────────────────────────────────────────────
    verts = np.clip(verts, -1.0, 1.0)

    verts_out = verts.astype(np.float32)
    faces_out = faces.astype(np.int64)

    if verbose:
        tooth_final = verts_out[keep_mask]
        print(f"  归一化后牙齿范围: "
              f"min={tooth_final.min(0)}, max={tooth_final.max(0)}")

    return verts_out, faces_out


if __name__ == "__main__":
    import os
    import sys
    import time
    from pathlib import Path

    _this_dir = str(Path(__file__).resolve().parent)
    if _this_dir not in sys.path:
        sys.path.insert(0, _this_dir)

    _SRC_DIR = os.path.dirname(_this_dir)
    _PROJECT_ROOT = os.path.dirname(_SRC_DIR)
    for _p in (_PROJECT_ROOT, _SRC_DIR):
        if _p and _p not in sys.path:
            sys.path.insert(0, _p)

    from mesh_loader import load_mesh_as_arrays
    from utils.paths import TRAIN_RAW_LOWER_DIR

    test_file = os.path.join(TRAIN_RAW_LOWER_DIR, "0EJBIPTC_lower.obj")
    print(f"测试文件: {test_file}")

    t0 = time.time()
    verts_raw, faces_raw = load_mesh_as_arrays(test_file)
    t1 = time.time()
    print(f"load_mesh : {t1-t0:.3f}s")

    verts_norm, faces_norm = normalize_and_align(
        verts_raw, faces_raw, jaw="lower", verbose=True
    )
    t2 = time.time()
    print(f"normalize : {t2-t1:.3f}s")
    print(f"总耗时    : {t2-t0:.3f}s")
    print(f"最终形状: verts={verts_norm.shape}, faces={faces_norm.shape}")