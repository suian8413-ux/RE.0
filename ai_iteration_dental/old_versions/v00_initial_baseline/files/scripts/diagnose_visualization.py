"""可视化问题量化诊断脚本（只读诊断，不修改、不读取任何项目代码）。

针对前端渲染的三类问题（漏涂 A / 误涂 B / 边界不稳定 C），在四个层面输出量化指标：
  A. 体素层面   —— 模型预测准确性（raw 预测 vs 后处理后预测 各一份）
  B. 传播层面   —— 顶点标签传播质量（对照 JSON 真值 raw_labels）
  C. 几何层面   —— 法线 / 曲率 / 距离 是否具备区分牙齿-牙龈的能力
  D. 边界层面   —— 真实边界处的准确率、近牙侧误涂、深牙侧漏涂
  E. 索引约定   —— 排查传播是否存在半体素偏移

本脚本完全自包含：
  - 唯一允许 import 的项目文件是 model.py（仅取 UNet3D 定义，路径由 --model-py 传入）
  - 归一化 / 体素索引 / 标签传播 / 邻接平滑 / 后处理均在本文件内联实现
  - 其余依赖只有第三方库: numpy / scipy / torch / scikit-image（.stl 时可选 trimesh）
  - 数据分辨率固定 128^3，所有路径经 argparse 传入，只打印不写文件

真值说明:
  JSON 的 data['labels'] 是逐顶点 FDI 码（31~37 / 41~47，0=背景，38/48 视为背景），
  而 vertex_labels 是类别 id（1~14）。比较前统一把 FDI 映射为类别 id，否则永远对不上。

用法（在项目根目录运行，一行一个参数便于阅读）:
  python scripts/diagnose_visualization.py ^
      --voxel      data/processed/train/0EJBIPTC_lower_voxel.npy ^
      --label      data/processed/train/0EJBIPTC_lower_label.npy ^
      --mesh       data/raw/train/lower/0EJBIPTC_lower.obj ^
      --json       data/annotations/lower/0EJBIPTC_lower.json ^
      --model-py   src/train/model.py ^
      --checkpoint models/finetuned/lower_unet_best.pth ^
      --jaw        lower

可选:
  --pred PATH        直接读取已保存的 pred npy（128^3），跳过模型推理
                     （给了 --pred 时 --model-py / --checkpoint 不需要）
  --smooth-iters N   邻接平滑迭代次数（默认 2，与线上一致）
  --device cpu|cuda  推理设备（默认自动）

文件路径: scripts/diagnose_visualization.py
作用: 诊断可视化问题的量化归因，独立运行
"""

import argparse
import importlib.util
import json
import os
import sys
from collections import defaultdict

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from scipy.stats import rankdata

# ===========================================================
#  常量（与训练 / 推理约定一致）
# ===========================================================
GRID_SIZE = 128
NUM_CLASSES = 15          # 0=背景, 1..14=牙齿
MIN_BOUND = -1.0
MAX_BOUND = 1.0
PITCH = (MAX_BOUND - MIN_BOUND) / GRID_SIZE   # 归一化空间体素尺寸 = 2/128

FDI_TO_CLASS_LOWER = {
    31: 1, 32: 2, 33: 3, 34: 4, 35: 5, 36: 6, 37: 7,
    41: 8, 42: 9, 43: 10, 44: 11, 45: 12, 46: 13, 47: 14,
}
FDI_TO_CLASS_UPPER = {
    11: 1, 12: 2, 13: 3, 14: 4, 15: 5, 16: 6, 17: 7,
    21: 8, 22: 9, 23: 10, 24: 11, 25: 12, 26: 13, 27: 14,
}

_CUBE3 = np.ones((3, 3, 3), dtype=bool)


# ===========================================================
#  打印工具
# ===========================================================

def _pct(x):
    return "   n/a" if x is None or not np.isfinite(x) else f"{100.0 * x:6.2f}%"


def _f(x, width=8):
    return "   n/a" if x is None or not np.isfinite(x) else f"{x:{width}.4f}"


def _sep(title):
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def _auc(neg_scores, pos_scores):
    """Mann-Whitney AUC = P(正样本得分 > 负样本得分)。0.5 = 完全不可分。"""
    neg = np.asarray(neg_scores, dtype=np.float64)
    pos = np.asarray(pos_scores, dtype=np.float64)
    neg = neg[np.isfinite(neg)]
    pos = pos[np.isfinite(pos)]
    if len(neg) == 0 or len(pos) == 0:
        return float("nan")
    ranks = rankdata(np.concatenate([neg, pos]))
    n_pos, n_neg = len(pos), len(neg)
    rank_sum_pos = ranks[n_neg:].sum()
    return float((rank_sum_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))


def _stats(values):
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return (float("nan"),) * 5
    return (float(v.mean()), float(v.std()),
            float(np.percentile(v, 25)), float(np.percentile(v, 50)),
            float(np.percentile(v, 75)))


def _print_group_stats(name, neg_vals, pos_vals):
    """两组数值分布 + AUC 可分性。pos = 真实牙齿顶点, neg = 真实背景顶点。"""
    n_mean, n_std, n_q25, n_q50, n_q75 = _stats(neg_vals)
    p_mean, p_std, p_q25, p_q50, p_q75 = _stats(pos_vals)
    auc = _auc(neg_vals, pos_vals)
    print(f"  [{name}]")
    print(f"    背景顶点 : mean={n_mean:9.4f} std={n_std:8.4f} "
          f"q25={n_q25:8.4f} q50={n_q50:8.4f} q75={n_q75:8.4f}  (n={len(neg_vals)})")
    print(f"    牙齿顶点 : mean={p_mean:9.4f} std={p_std:8.4f} "
          f"q25={p_q25:8.4f} q50={p_q50:8.4f} q75={p_q75:8.4f}  (n={len(pos_vals)})")
    print(f"    AUC={auc:.4f}  (0.5=不可分; |AUC-0.5|*2={abs(auc - 0.5) * 2:.4f} 可分性)")


# ===========================================================
#  网格读取（.obj 自带解析器；.stl/.ply 借助 trimesh）
# ===========================================================

def load_mesh(path):
    """返回 (verts (N,3) float64, faces (M,3) int64)。

    .obj 用内置解析器（保留文件中的顶点顺序，保证与 JSON 逐顶点标签对齐）。
    其他格式回退到 trimesh（注意: .stl 无共享顶点，逐顶点标签无法对齐，
    本诊断的真值对比要求 .obj 或顶点数与 JSON 一致的网格）。
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".obj":
        verts, faces = [], []
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if line.startswith("v "):
                    p = line.split()
                    verts.append((float(p[1]), float(p[2]), float(p[3])))
                elif line.startswith("f "):
                    idx = []
                    for tok in line.split()[1:]:
                        i = int(tok.split("/")[0])
                        idx.append(i - 1 if i > 0 else len(verts) + i)
                    for k in range(1, len(idx) - 1):      # 多边形扇形三角化
                        faces.append((idx[0], idx[k], idx[k + 1]))
        return (np.asarray(verts, dtype=np.float64),
                np.asarray(faces, dtype=np.int64))

    try:
        import trimesh
    except ImportError:
        raise RuntimeError(f"{ext} 网格需要 trimesh，请 pip install trimesh 或改用 .obj")
    m = trimesh.load(path, process=False)
    return (np.asarray(m.vertices, dtype=np.float64),
            np.asarray(m.faces, dtype=np.int64))


# ===========================================================
#  归一化（与线上 normalize_and_align 相同逻辑，内联）
# ===========================================================

def _detect_base_plane(verts, dist_thresh_ratio=0.02, n_iterations=50, seed=42):
    """RANSAC 检测最大平面（底座），返回非平面顶点 mask。"""
    n = len(verts)
    if n < 10:
        return np.ones(n, dtype=bool)

    bbox = verts.max(0) - verts.min(0)
    longest = bbox.max()
    dist_thresh = dist_thresh_ratio * longest

    sample_size = min(n, 500)
    rng = np.random.default_rng(seed)
    sample_idx = rng.choice(n, sample_size, replace=False)
    sample = verts[sample_idx]

    best_inliers, best_plane = 0, None
    early_stop = int(sample_size * 0.6)
    for _ in range(n_iterations):
        idx = rng.choice(sample_size, 3, replace=False)
        p1, p2, p3 = sample[idx]
        normal = np.cross(p2 - p1, p3 - p1)
        norm = np.linalg.norm(normal)
        if norm < 1e-10:
            continue
        normal = normal / norm
        d = -normal @ p1
        inliers = int((np.abs(sample @ normal + d) < dist_thresh).sum())
        if inliers > best_inliers:
            best_inliers = inliers
            best_plane = (normal, d)
            if best_inliers >= early_stop:
                break

    if best_plane is None:
        return np.ones(n, dtype=bool)

    normal, d = best_plane
    keep_mask = np.abs(verts @ normal + d) >= dist_thresh
    removed_ratio = 1 - keep_mask.mean()
    if removed_ratio > 0.7 or removed_ratio < 0.02:
        return np.ones(n, dtype=bool)
    return keep_mask


def normalize_and_align(verts, faces, jaw="lower"):
    """平移 + PCA 朝向对齐 + 缩放到 [-1,1]^3（与线上逻辑一致）。"""
    if jaw not in ("lower", "upper"):
        raise ValueError(f"jaw 必须是 'lower' 或 'upper'，收到 '{jaw}'")

    verts = verts.astype(np.float64, copy=True)

    keep_mask = _detect_base_plane(verts)
    if keep_mask.sum() < 100:
        keep_mask = np.ones(len(verts), dtype=bool)

    tooth_verts = verts[keep_mask]
    center = (tooth_verts.min(axis=0) + tooth_verts.max(axis=0)) / 2.0
    verts -= center

    tooth_verts_c = verts[keep_mask]
    cov = np.cov(tooth_verts_c, rowvar=False)
    _, eigenvectors = np.linalg.eigh(cov)
    pca_axes = eigenvectors[:, ::-1]
    rotation = pca_axes.T
    verts = verts @ rotation.T

    z_mean = verts[keep_mask][:, 2].mean()
    if (jaw == "lower" and z_mean < 0) or (jaw == "upper" and z_mean > 0):
        verts[:, 1] *= -1.0
        verts[:, 2] *= -1.0

    tooth_sizes = verts[keep_mask].max(axis=0) - verts[keep_mask].min(axis=0)
    longest_edge = tooth_sizes.max()
    if longest_edge < 1e-12:
        raise ValueError("牙齿区域退化为点或线，无法归一化。")
    verts *= 2.0 / longest_edge
    verts = np.clip(verts, -1.0, 1.0)

    return verts.astype(np.float32), faces.astype(np.int64)


# ===========================================================
#  标签传播 + 邻接平滑（与线上 predictor 相同逻辑，内联）
# ===========================================================

def propagate_label_to_mesh(verts_norm, pred_voxel,
                            grid_size=GRID_SIZE,
                            min_bound=MIN_BOUND, max_bound=MAX_BOUND):
    """最近邻体素查表传播（= 线上 propagate_label_to_mesh 修复后实现）。

    2026-09 修复: 含入体素映射 floor((v-min)/pitch)，与体素中心约定
    min+(i+0.5)*pitch 一致；旧版 np.round(...) 偏移半个体素。
    """
    pitch = (max_bound - min_bound) / grid_size
    voxel_indices = np.floor((verts_norm - min_bound) / pitch).astype(np.int64)
    voxel_indices = np.clip(voxel_indices, 0, grid_size - 1)
    return pred_voxel[voxel_indices[:, 0],
                      voxel_indices[:, 1],
                      voxel_indices[:, 2]]


def smooth_vertex_labels(vertex_labels, faces, iterations=2):
    """顶点邻接多数投票平滑（= 线上 smooth_vertex_labels 原实现）。"""
    adjacency = defaultdict(set)
    for face in faces:
        v0, v1, v2 = int(face[0]), int(face[1]), int(face[2])
        adjacency[v0].add(v1)
        adjacency[v0].add(v2)
        adjacency[v1].add(v0)
        adjacency[v1].add(v2)
        adjacency[v2].add(v0)
        adjacency[v2].add(v1)

    smoothed = vertex_labels.copy()
    for _ in range(iterations):
        new_labels = smoothed.copy()
        for i in range(len(smoothed)):
            neighbors = adjacency[i]
            if not neighbors:
                continue
            counts = defaultdict(int)
            counts[int(smoothed[i])] += 1
            for nb in neighbors:
                counts[int(smoothed[nb])] += 1
            new_labels[i] = max(counts.items(), key=lambda kv: kv[1])[0]
        smoothed = new_labels
    return smoothed


# ===========================================================
#  后处理（与线上 postprocess_pipeline 相同逻辑，内联）
# ===========================================================

def restrict_to_voxel(pred, voxel):
    out = pred.copy()
    out[voxel == 0] = 0
    return out


def clean_prediction(pred, close_iterations=2, keep_largest=True,
                     min_component_size=50, fill_holes=True):
    from skimage.measure import label as sk_label

    pred_clean = np.zeros_like(pred)
    for cls_id in range(1, NUM_CLASSES):
        mask = (pred == cls_id).astype(np.uint8)
        if mask.sum() == 0:
            continue
        if close_iterations > 0:
            mask = ndimage.binary_closing(
                mask, structure=_CUBE3, iterations=close_iterations).astype(np.uint8)
        if keep_largest or min_component_size > 0:
            labeled_arr, num_comp = sk_label(mask, return_num=True)
            if num_comp > 0:
                if keep_largest:
                    best_area, best_id = 0, 1
                    for rid in range(1, num_comp + 1):
                        area = int((labeled_arr == rid).sum())
                        if area > best_area:
                            best_area, best_id = area, rid
                    mask = (labeled_arr == best_id).astype(np.uint8)
                else:
                    keep = np.zeros_like(mask)
                    for rid in range(1, num_comp + 1):
                        if int((labeled_arr == rid).sum()) >= min_component_size:
                            keep[labeled_arr == rid] = 1
                    mask = keep
        if fill_holes:
            mask = ndimage.binary_fill_holes(mask).astype(np.uint8)
        pred_clean[mask == 1] = cls_id
    return pred_clean


def restrict_by_mesh_distance(pred, verts_norm, grid_size=GRID_SIZE,
                              max_distance=0.08, min_bound=MIN_BOUND,
                              max_bound=MAX_BOUND):
    fg_indices = np.argwhere(pred > 0)
    if len(fg_indices) == 0:
        return pred.copy()
    pitch = (max_bound - min_bound) / grid_size
    fg_world = min_bound + (fg_indices.astype(np.float64) + 0.5) * pitch
    tree = cKDTree(verts_norm.astype(np.float64))
    dists, _ = tree.query(fg_world, k=1)
    out = pred.copy()
    far = fg_indices[dists > max_distance]
    out[far[:, 0], far[:, 1], far[:, 2]] = 0
    return out


def shrink_foreground(pred, erode_pitches):
    """边界回缩（= 线上 shrink_foreground 实现）：对牙齿并集向内回缩 r，
    压制标签壳膨胀导致的牙龈误涂。erode_pitches <= 0 时关闭。"""
    if erode_pitches <= 0:
        return pred.copy()
    fg = pred > 0
    n_fg = int(fg.sum())
    if n_fg == 0:
        return pred.copy()
    depth = ndimage.distance_transform_edt(fg)
    keep = depth > float(erode_pitches)
    n_keep = int(keep.sum())
    if n_keep < 0.15 * n_fg:
        print(f"  [shrink] 回缩后前景仅剩 {n_keep}/{n_fg} (<15%)，半径过大，跳过回缩")
        return pred.copy()
    pred_out = np.where(keep, pred, 0)
    for cls_id in range(1, NUM_CLASSES):
        n_old = int((pred == cls_id).sum())
        if n_old == 0:
            continue
        if int((pred_out == cls_id).sum()) < 0.3 * n_old:
            pred_out[pred == cls_id] = cls_id
    return pred_out


def postprocess_pipeline(pred, voxel, verts_norm,
                         close_iterations=2, keep_largest=True,
                         max_mesh_distance=0.05, use_voxel_mask=False,
                         erode_pitches=0.0):
    """= 线上 postprocess_pipeline 修复后实现。

    2026-09 修复: 默认跳过 restrict_to_voxel（与 2.5*PITCH 距离场标签矛盾，
    会误删正确预测）；max_mesh_distance 0.08 -> 0.05；
    新增 erode_pitches 边界回缩（0=关闭）。
    """
    if use_voxel_mask:
        pred = restrict_to_voxel(pred, voxel)
    pred = clean_prediction(pred, close_iterations=close_iterations,
                            keep_largest=keep_largest)
    if erode_pitches > 0:
        pred = shrink_foreground(pred, erode_pitches)
    pred = restrict_by_mesh_distance(pred, verts_norm,
                                     max_distance=max_mesh_distance)
    return pred


# ===========================================================
#  几何量（纯 numpy）
# ===========================================================

def compute_vertex_normals(verts, faces):
    """面积加权顶点法线 (N,3)。"""
    v0, v1, v2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)                 # 模长 = 2*面积
    normals = np.zeros_like(verts)
    for k in range(3):
        np.add.at(normals, faces[:, k], fn)
    norms = np.linalg.norm(normals, axis=1, keepdims=True)
    norms[norms < 1e-12] = 1.0
    return normals / norms


def compute_vertex_curvature(verts, faces):
    """角亏（angle defect）高斯曲率代理: K = 2π - Σ角（边界顶点 π - Σ角）。"""
    v0, v1, v2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]

    def corner_angle(a, b, c):
        u, w = b - a, c - a
        cos = np.sum(u * w, axis=1) / (
            np.linalg.norm(u, axis=1) * np.linalg.norm(w, axis=1) + 1e-12)
        return np.arccos(np.clip(cos, -1.0, 1.0))

    angle_sum = np.zeros(len(verts), dtype=np.float64)
    for corner, (b, c) in ((faces[:, 0], (v1, v2)),
                           (faces[:, 1], (v2, v0)),
                           (faces[:, 2], (v0, v1))):
        np.add.at(angle_sum, corner, corner_angle(verts[corner], b, c))

    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    uniq, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    boundary = np.zeros(len(verts), dtype=bool)
    b_edges = uniq[counts == 1]
    boundary[b_edges[:, 0]] = True
    boundary[b_edges[:, 1]] = True

    base = np.full(len(verts), 2.0 * np.pi, dtype=np.float64)
    base[boundary] = np.pi
    return base - angle_sum


# ===========================================================
#  模型加载（只 import model.py，路径由参数传入）
# ===========================================================

def load_unet_class(model_py_path):
    """从指定路径加载 model.py，返回 UNet3D 类。"""
    model_py = os.path.abspath(model_py_path)
    if not os.path.isfile(model_py):
        raise FileNotFoundError(f"找不到 model.py: {model_py}")
    model_dir = os.path.dirname(model_py)
    # 仅为让 model.py 自身的 import 可解析，不主动 import 其他项目模块
    for p in (model_dir, os.path.dirname(model_dir),
              os.path.dirname(os.path.dirname(model_dir))):
        if p and p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location("tooth_unet_model", model_py)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "UNet3D"):
        raise AttributeError(f"{model_py} 中没有 UNet3D 类")
    return module.UNet3D


def run_inference(unet_cls, checkpoint_path, voxel, device_str=None):
    """加载权重 → 128^3 前向 → argmax 预测。"""
    import torch

    if device_str is None:
        device_str = "cuda" if torch.cuda.is_available() else "cpu"
    device = torch.device(device_str)

    model = unet_cls(in_channels=1, out_channels=NUM_CLASSES, base_channels=16)
    state = torch.load(checkpoint_path, map_location=device, weights_only=True)
    model.load_state_dict(state)
    model.to(device)
    model.eval()
    print(f"  [推理] checkpoint={checkpoint_path}  device={device}")

    x = torch.from_numpy(voxel.astype(np.float32))[None, None].to(device)
    with torch.inference_mode():
        if device.type == "cuda":
            with torch.amp.autocast("cuda"):
                logits = model(x)
        else:
            logits = model(x)
    return logits.argmax(dim=1).squeeze(0).cpu().numpy().astype(np.int64)


# ===========================================================
#  报表 A: 体素层面
# ===========================================================

def report_voxel_level(pred, voxel, label, fdi_map, tag):
    """指标 1~4: 每类 IoU / 每类体素数 / 幻觉体素数 / 整体准确率与平均 IoU。"""
    _sep(f"A. 体素层面 —— {tag}")

    halluc = int(((pred > 0) & (voxel == 0)).sum())
    pred_fg = int((pred > 0).sum())
    print(f"[3] 模型幻觉: pred>0 且 voxel=0 的体素数 = {halluc:,} "
          f"(占 pred 前景 {100.0 * halluc / max(pred_fg, 1):.2f}%)")

    if label is None:
        print("[1][2][4] 未提供 --label，跳过 pred vs label 指标")
        return

    class_to_fdi = {v: k for k, v in fdi_map.items()}
    print()
    print("  cls  FDI   pred 体素数    label 体素数      IoU")
    print("  " + "-" * 58)
    ious = []
    for cls in range(1, NUM_CLASSES):
        p, g = pred == cls, label == cls
        n_p, n_g = int(p.sum()), int(g.sum())
        union = int((p | g).sum())
        iou = int((p & g).sum()) / union if union > 0 else float("nan")
        if union > 0:
            ious.append(iou)
        print(f"  {cls:3d}  {class_to_fdi.get(cls, '?'):>3}   "
              f"{n_p:12,}    {n_g:12,}   {_f(iou)}")

    acc_all = float((pred == label).mean())
    fg_union = (pred > 0) | (label > 0)
    acc_fg = float((pred[fg_union] == label[fg_union]).mean()) if fg_union.any() else float("nan")
    mean_iou = float(np.mean(ious)) if ious else float("nan")
    print()
    print(f"[4] 整体体素准确率          : {100.0 * acc_all:.2f}%  ({pred.size:,} voxels)")
    print(f"    前景并集上的准确率      : {_pct(acc_fg)}  (排除双背景，避免背景刷分)")
    print(f"    平均 IoU (有实例的类别) : {_f(mean_iou)}  (共 {len(ious)} 类)")


# ===========================================================
#  报表 B: 传播层面
# ===========================================================

def report_propagation(vertex_labels, raw_cls, fdi_map, tag):
    """指标 5~8: 准确率 / 漏涂率 / 误涂率 / 每类顶点 IoU。"""
    _sep(f"B. 传播层面 —— {tag}")
    print("  (真值 raw FDI 码已映射为类别 id 1~14 后再比较)")

    fg_true = raw_cls > 0
    bg_true = ~fg_true
    fg_union = fg_true | (vertex_labels > 0)     # 指标5 的 fg_mask: 双方任一认为是牙
    n_fg, n_bg = int(fg_true.sum()), int(bg_true.sum())

    acc_all = float((vertex_labels == raw_cls).mean())
    acc_union = float((vertex_labels[fg_union] == raw_cls[fg_union]).mean()) if fg_union.any() else float("nan")
    acc_fg = float((vertex_labels[fg_true] == raw_cls[fg_true]).mean()) if n_fg else float("nan")
    acc_bg = float((vertex_labels[bg_true] == raw_cls[bg_true]).mean()) if n_bg else float("nan")

    miss = float(((raw_cls > 0) & (vertex_labels == 0)).sum() / max(n_fg, 1))
    wrong_cls = float(((raw_cls > 0) & (vertex_labels > 0) &
                       (vertex_labels != raw_cls)).sum() / max(n_fg, 1))
    false_paint = float(((raw_cls == 0) & (vertex_labels > 0)).sum() / max(n_bg, 1))

    print(f"[5] 顶点级传播准确率        : {100.0 * acc_all:.2f}%  (全部 {len(raw_cls):,} 顶点)")
    print(f"    前景并集上的准确率      : {_pct(acc_union)}  (n={int(fg_union.sum()):,})")
    print(f"    真实牙齿顶点上的准确率  : {_pct(acc_fg)}  (n={n_fg:,})")
    print(f"    真实背景顶点上的准确率  : {_pct(acc_bg)}  (n={n_bg:,})")
    print(f"[6] 漏涂率 (真牙→标成0)    : {_pct(miss)}   <-- 对应问题 A")
    print(f"    错类率 (真牙→标成他牙)  : {_pct(wrong_cls)}   <-- 对应问题 C")
    print(f"[7] 误涂率 (真龈→标成牙)   : {_pct(false_paint)}   <-- 对应问题 B")

    class_to_fdi = {v: k for k, v in fdi_map.items()}
    print()
    print("[8] 每类别顶点级 IoU (vertex_labels vs raw_labels)")
    print("  cls  FDI   pred 顶点数    raw 顶点数      IoU")
    print("  " + "-" * 58)
    ious = []
    for cls in range(1, NUM_CLASSES):
        p, g = vertex_labels == cls, raw_cls == cls
        n_p, n_g = int(p.sum()), int(g.sum())
        union = int((p | g).sum())
        iou = int((p & g).sum()) / union if union > 0 else float("nan")
        if union > 0:
            ious.append(iou)
        print(f"  {cls:3d}  {class_to_fdi.get(cls, '?'):>3}   "
              f"{n_p:12,}    {n_g:12,}   {_f(iou)}")
    if ious:
        print(f"  平均 IoU = {_f(float(np.mean(ious)))}  (共 {len(ious)} 类)")


def report_variant_table(variants, raw_cls):
    """B' 变体对比: 归因后处理 / 平滑各自的贡献。"""
    _sep("B'. 传播变体对比 —— 归因: 后处理 / 平滑 各贡献多少")
    fg_true = raw_cls > 0
    n_fg, n_bg = int(fg_true.sum()), int((~fg_true).sum())
    print("  变体                               整体准确率   牙齿准确率     漏涂率     误涂率")
    print("  " + "-" * 92)
    for name, vl in variants:
        acc_all = float((vl == raw_cls).mean())
        acc_fg = float((vl[fg_true] == raw_cls[fg_true]).mean()) if n_fg else float("nan")
        miss = float(((raw_cls > 0) & (vl == 0)).sum() / max(n_fg, 1))
        fp = float(((raw_cls == 0) & (vl > 0)).sum() / max(n_bg, 1))
        print(f"  {name}   {100.0 * acc_all:8.2f}%   {100.0 * acc_fg:8.2f}%  "
              f"{100.0 * miss:8.2f}%  {100.0 * fp:8.2f}%")


# ===========================================================
#  报表 C: 几何层面
# ===========================================================

def report_geometry(verts_norm, faces, raw_cls):
    """指标 9~11: 法线 / 曲率 / 距离分布 + 单特征可分性。"""
    _sep("C. 几何层面 —— 几何约束是否可用（AUC 越远离 0.5 越有用）")

    fg_mask = raw_cls > 0
    if not fg_mask.any() or fg_mask.all():
        print("  raw_labels 无牙齿或无背景顶点，无法分组统计")
        return

    normals = compute_vertex_normals(verts_norm, faces)
    curvature = compute_vertex_curvature(verts_norm, faces)
    center_tooth = verts_norm[fg_mask].mean(axis=0)

    # [9] 法线方向分布
    _print_group_stats("9a 法线 z 分量", normals[~fg_mask, 2], normals[fg_mask, 2])
    d = verts_norm - center_tooth
    d /= (np.linalg.norm(d, axis=1, keepdims=True) + 1e-12)
    cos_out = np.sum(normals * d, axis=1)
    _print_group_stats("9b 法线·朝外方向 余弦", cos_out[~fg_mask], cos_out[fg_mask])

    # [10] 曲率分布
    _print_group_stats("10 角亏曲率 (angle defect)",
                       curvature[~fg_mask], curvature[fg_mask])

    # [11] 到牙冠质心（raw 牙齿顶点均值）的距离分布
    dist_c = np.linalg.norm(verts_norm - center_tooth, axis=1)
    _print_group_stats("11 到牙冠质心距离", dist_c[~fg_mask], dist_c[fg_mask])

    print()
    print("  补充: 单一几何特征做牙/龈二分类的最优准确率 (max(AUC, 1-AUC))")
    for name, vals in (("法线z", normals[:, 2]),
                       ("朝外余弦", cos_out),
                       ("曲率", curvature),
                       ("质心距离", dist_c)):
        auc = _auc(vals[~fg_mask], vals[fg_mask])
        print(f"    {name:10s} AUC={auc:.4f}  ->  最优阈值准确率 ≈ "
              f"{100.0 * max(auc, 1.0 - auc):.2f}%")


# ===========================================================
#  报表 D: 边界层面
# ===========================================================

def report_boundary(vertex_labels, raw_cls, verts_norm, faces, tag):
    """指标 12~14: 边界准确率 / 近牙侧误涂 / 深牙侧漏涂。"""
    _sep(f"D. 边界层面 —— {tag}")

    # [12] 真实牙齿-牙龈边界 = 网格边两端 raw 类别不同的顶点
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    diff = raw_cls[edges[:, 0]] != raw_cls[edges[:, 1]]
    boundary = np.zeros(len(raw_cls), dtype=bool)
    boundary[edges[diff][:, 0]] = True
    boundary[edges[diff][:, 1]] = True
    acc_b = (float((vertex_labels[boundary] == raw_cls[boundary]).mean())
             if boundary.any() else float("nan"))
    print(f"[12] 真实边界顶点上的准确率 : {_pct(acc_b)}  (n={int(boundary.sum()):,})")

    fg_mask = raw_cls > 0
    tooth_verts = verts_norm[fg_mask]
    bg_verts = verts_norm[~fg_mask]

    if len(tooth_verts) and len(bg_verts):
        tree_tooth = cKDTree(tooth_verts)
        tree_bg = cKDTree(bg_verts)

        # [13] 距牙齿顶点 < 1 PITCH 的背景顶点被误涂的比例
        d_bg, _ = tree_tooth.query(bg_verts, k=1)
        near = d_bg < 1.0 * PITCH
        if near.any():
            fp = float((vertex_labels[~fg_mask][near] > 0).mean())
            print(f"[13] 近牙侧背景顶点 (<1 PITCH={PITCH:.4f}) 误涂率: {_pct(fp)}"
                  f"  (n={int(near.sum()):,})   <-- 对应问题 B")
        else:
            print("[13] 无 <1 PITCH 的背景顶点，跳过")

        # [14] 深牙侧牙齿顶点漏涂率
        #   “距牙齿顶点较远的牙齿顶点”按对称语义取"远离牙龈/背景的牙体内部顶点"
        d_tooth, _ = tree_bg.query(tooth_verts, k=1)
        deep = d_tooth > 2.0 * PITCH
        if deep.any():
            vl_deep = vertex_labels[fg_mask][deep]
            raw_deep = raw_cls[fg_mask][deep]
            ms = float((vl_deep == 0).mean())
            wc = float(((vl_deep > 0) & (vl_deep != raw_deep)).mean())
            print(f"[14] 深牙侧牙齿顶点 (>2 PITCH) 漏涂率: {_pct(ms)}  错类率: {_pct(wc)}"
                  f"  (n={int(deep.sum()):,})   <-- 对应问题 A")
        else:
            print("[14] 无 >2 PITCH 的牙齿顶点，跳过")

    # 补充: 按到真实边界距离分桶的错误率（定位问题 C 发生在哪一层）
    print()
    print("  补充: 按'到最近真实边界顶点的距离'分桶的顶点错误率")
    if boundary.any():
        tree_b = cKDTree(verts_norm[boundary])
        d_b, _ = tree_b.query(verts_norm, k=1)
        wrong = vertex_labels != raw_cls
        print("    距离桶(PITCH)      n       错误率     其中漏涂    其中误涂")
        for lo, hi in ((0.0, 0.5), (0.5, 1.0), (1.0, 2.0), (2.0, 4.0), (4.0, np.inf)):
            m = (d_b >= lo * PITCH) & (d_b < hi * PITCH)
            if not m.any():
                continue
            err = float(wrong[m].mean())
            ms = float(((raw_cls[m] > 0) & (vertex_labels[m] == 0)).mean())
            fp = float(((raw_cls[m] == 0) & (vertex_labels[m] > 0)).mean())
            hi_str = " inf" if np.isinf(hi) else f"{hi:5.1f}"
            print(f"    [{lo:4.1f}, {hi_str})  {int(m.sum()):8,}  {_pct(err)}  {_pct(ms)}  {_pct(fp)}")


# ===========================================================
#  报表 E: 索引约定检查（半体素偏移排查）
# ===========================================================

def report_indexing_conventions(verts_norm, pred, raw_cls, tag):
    """对比三种 vertex->voxel 索引映射的传播准确率。

    背景:
      - 体素 i 的中心 = MIN_BOUND + (i + 0.5) * PITCH
      - 旧版传播用 idx = round((v - MIN_BOUND) / PITCH)，相对体素中心偏移半体素
      - 2026-09 已修复为 floor（含入体素）；本节保留旧版对照
    """
    _sep(f"E. 索引约定检查 —— 排查传播的半体素偏移 ({tag})")

    v_idx = (verts_norm - MIN_BOUND) / PITCH
    variants = {
        "旧版 round((v-min)/pitch) 半体素偏移 ": np.round(v_idx),
        "线上现状 floor((v-min)/pitch)        ": np.floor(v_idx),
        "最近体素中心 round((v-min)/pitch-0.5)": np.round(v_idx - 0.5),
    }

    fg_mask = raw_cls > 0
    n_fg, n_bg = int(fg_mask.sum()), int((~fg_mask).sum())
    print("  映射方式                                   整体准确率  牙齿准确率    漏涂率    误涂率")
    print("  " + "-" * 96)
    for name, idx in variants.items():
        idx = np.clip(idx.astype(np.int64), 0, GRID_SIZE - 1)
        vl = pred[idx[:, 0], idx[:, 1], idx[:, 2]]
        acc_all = float((vl == raw_cls).mean())
        acc_fg = float((vl[fg_mask] == raw_cls[fg_mask]).mean()) if n_fg else float("nan")
        miss = float(((raw_cls > 0) & (vl == 0)).sum() / max(n_fg, 1))
        fp = float(((raw_cls == 0) & (vl > 0)).sum() / max(n_bg, 1))
        print(f"  {name}    {100.0 * acc_all:7.2f}%   {100.0 * acc_fg:7.2f}%  "
              f"{100.0 * miss:7.2f}%  {100.0 * fp:7.2f}%")
    print()
    print("  说明: 若'旧版'明显差于后两行，即修复前的半体素偏移（2026-09 已修复）；")
    print("        后两行接近属正常，可继续用 floor 版本。")


# ===========================================================
#  主流程
# ===========================================================

def _check_128(name, arr):
    if arr.shape != (GRID_SIZE, GRID_SIZE, GRID_SIZE):
        raise ValueError(f"{name} 必须是 {GRID_SIZE}^3, 收到 {arr.shape}")


def main():
    parser = argparse.ArgumentParser(
        description="3D 牙齿分割可视化问题量化诊断（只读、只打印、固定 128^3）")
    parser.add_argument("--voxel", required=True,
                        help="模型输入体素 npy (128,128,128) uint8")
    parser.add_argument("--mesh", required=True,
                        help="原始扫描网格 .obj（逐顶点标签需与 JSON 顶点一一对应）")
    parser.add_argument("--json", required=True,
                        help="逐顶点标注 JSON（data['labels'] 为 FDI 码）")
    parser.add_argument("--label", default=None,
                        help="训练真值体素 npy (128,128,128)（可选）")
    parser.add_argument("--pred", default=None,
                        help="已保存的 pred npy (128,128,128)；给了则跳过模型推理")
    parser.add_argument("--model-py", default=None,
                        help="model.py 路径（含 UNet3D；未给 --pred 时必填）")
    parser.add_argument("--checkpoint", default=None,
                        help="模型权重 .pth（未给 --pred 时必填）")
    parser.add_argument("--jaw", default="lower", choices=["lower", "upper"])
    parser.add_argument("--smooth-iters", type=int, default=2,
                        help="邻接平滑迭代次数（默认 2，与线上一致）")
    parser.add_argument("--erode-pitches", type=float, default=0.0,
                        help="边界回缩半径（PITCH 单位，0=关闭）")
    parser.add_argument("--device", default=None, help="cpu 或 cuda（默认自动）")
    args = parser.parse_args()

    fdi_map = FDI_TO_CLASS_LOWER if args.jaw == "lower" else FDI_TO_CLASS_UPPER

    # ── 1. 加载体素数据（固定 128^3）────────────────────────
    voxel = np.load(args.voxel)
    _check_128("voxel", voxel)

    label = np.load(args.label) if args.label else None
    if label is not None:
        _check_128("label", label)

    # ── 2. 加载网格 + 归一化 ────────────────────────────────
    verts_raw, faces = load_mesh(args.mesh)
    verts_norm, faces = normalize_and_align(verts_raw, faces, jaw=args.jaw)
    verts_norm = np.asarray(verts_norm, dtype=np.float64)

    # ── 3. JSON 真值: FDI 码 -> 类别 id ─────────────────────
    with open(args.json, "r", encoding="utf-8") as fh:
        anno = json.load(fh)
    raw_fdi = np.asarray(anno["labels"], dtype=np.int64)
    if len(raw_fdi) != len(verts_norm):
        raise ValueError(f"JSON 标签数 ({len(raw_fdi)}) != 顶点数 ({len(verts_norm)})，"
                         f"逐顶点真值要求与网格顶点一一对应")
    raw_fdi = np.where(np.isin(raw_fdi, [38, 48]), 0, raw_fdi)   # 智齿当背景
    raw_cls = np.zeros(len(raw_fdi), dtype=np.int64)
    for fdi, cls in fdi_map.items():
        raw_cls[raw_fdi == fdi] = cls
    bad = np.setdiff1d(np.unique(raw_fdi), [0] + list(fdi_map.keys()))
    if len(bad):
        print(f"[警告] JSON 中有未定义 FDI 码 {bad.tolist()}，按背景处理")

    _sep("0. 数据概况")
    print(f"  mesh           : {args.mesh}")
    print(f"  顶点 / 面片    : {len(verts_norm):,} / {len(faces):,}")
    print(f"  体素网格       : {GRID_SIZE}^3 (固定), PITCH={PITCH:.6f} (归一化空间)")
    print(f"  voxel 前景占比 : {(voxel > 0).mean():.4f}")
    print(f"  raw 标签分布   : 牙齿顶点 {int((raw_cls > 0).sum()):,} / "
          f"背景顶点 {int((raw_cls == 0).sum()):,}")
    present = {cls: int((raw_cls == cls).sum())
               for cls in range(1, NUM_CLASSES) if (raw_cls == cls).any()}
    print(f"  出现的类别     : {present}")

    # ── 4. 推理（raw pred）+ 后处理（pp pred）────────────────
    if args.pred is not None:
        pred_raw = np.load(args.pred).astype(np.int64)
        _check_128("pred", pred_raw)
        print(f"\n  [推理] 从文件读取 pred: {args.pred}")
    else:
        if not args.model_py or not args.checkpoint:
            parser.error("未给 --pred 时必须提供 --model-py 和 --checkpoint")
        unet_cls = load_unet_class(args.model_py)
        pred_raw = run_inference(unet_cls, args.checkpoint, voxel,
                                 device_str=args.device)

    print("  [后处理] postprocess_pipeline (去幻觉 + 形态学 + 距离过滤) ...")
    pred_pp = postprocess_pipeline(
        pred_raw.copy(), voxel, verts_norm,
        close_iterations=2, keep_largest=True, max_mesh_distance=0.05,
        erode_pitches=args.erode_pitches)

    # ── 5. 标签传播（raw / 后处理 各一套）───────────────────
    print(f"  [传播] propagate + smooth (iterations={args.smooth_iters}) ...")
    vl_raw = propagate_label_to_mesh(verts_norm, pred_raw)
    vl_raw_s = smooth_vertex_labels(vl_raw, faces, iterations=args.smooth_iters)
    vl_pp = propagate_label_to_mesh(verts_norm, pred_pp)
    vl_pp_s = smooth_vertex_labels(vl_pp, faces, iterations=args.smooth_iters)

    # ── 6. 报表 ────────────────────────────────────────────
    report_voxel_level(pred_raw, voxel, label, fdi_map, "模型原始输出 (raw)")
    report_voxel_level(pred_pp, voxel, label, fdi_map, "后处理后 (postprocess)")

    report_propagation(vl_pp_s, raw_cls, fdi_map,
                       "线上当前链路 (后处理 + 最近邻 + 邻接平滑)")

    report_variant_table([
        ("raw  + 最近邻(不平滑)        ", vl_raw),
        ("raw  + 最近邻 + 平滑         ", vl_raw_s),
        ("后处理 + 最近邻(不平滑)      ", vl_pp),
        ("后处理 + 最近邻 + 平滑(线上)  ", vl_pp_s),
    ], raw_cls)

    report_geometry(verts_norm, faces, raw_cls)

    report_boundary(vl_pp_s, raw_cls, verts_norm, faces,
                    "线上当前链路 (后处理 + 最近邻 + 邻接平滑)")

    report_indexing_conventions(verts_norm, pred_pp, raw_cls,
                                "后处理预测")

    print()
    print("=" * 72)
    print("诊断完成。请把以上完整输出发回，用于第二步归因分析。")
    print("=" * 72)


if __name__ == "__main__":
    main()
