"""将逐顶点 JSON 标签转换为与 voxel.npy 空间严格对齐的 128³ label 数组。

方法（v2 - 距离场标注）：
  对每颗牙的顶点集构建 KDTree，包围盒内距离顶点小于阈值的体素标为该牙类别。
  比凸包方法更紧贴牙齿表面，不会把牙龈/骨骼包进去。

归属规则（v3 - 最近顶点归属，2026-10）：
  旧 voxelize_by_hull 按 FDI 字典序先到先得，接触壁争议体素全给字典序
  靠前的牙（37/47 约 5% 表面被 36/46 抢走），模型忠实学会该偏置 -> 错涂。
  新 voxelize_by_nearest_vertex：争议体素归几何上最近顶点的类别，与
  遍历顺序无关，接缝落在几何中面。壳厚截断语义不变（< max_dist 才标）。
  旧函数保留不删，供 A/B 对照。
"""

import os
import sys
import json
import argparse

import numpy as np
from scipy.spatial import cKDTree

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)

for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from utils.paths import (
    ANNOTATIONS_LOWER_DIR,
    ANNOTATIONS_UPPER_DIR,
    TRAIN_DIR,
    TRAIN_RAW_LOWER_DIR,
    TRAIN_RAW_UPPER_DIR,
)

GRID_SIZE = 128
MIN_BOUND = np.array([-1.0, -1.0, -1.0], dtype=np.float64)
MAX_BOUND = np.array([1.0, 1.0, 1.0], dtype=np.float64)
PITCH = (MAX_BOUND[0] - MIN_BOUND[0]) / GRID_SIZE

# 标签壳厚度（PITCH 单位）。2026-10 重训从 2.5 降到 1.2：
# 2.5 的壳把约 2mm 牙龈写进标签，模型忠实学会牙龈误涂（raw fp ~52%）；
# 1.2 仍 >= 2 体素厚可学习，外溢大幅缩小。对上色无影响（顶点都在表面）。
DEFAULT_MAX_DIST_PITCHES = 1.2

FDI_TO_CLASS_UPPER = {
    11: 1, 12: 2, 13: 3, 14: 4, 15: 5, 16: 6, 17: 7,
    21: 8, 22: 9, 23: 10, 24: 11, 25: 12, 26: 13, 27: 14,
}
FDI_TO_CLASS_LOWER = {
    31: 1, 32: 2, 33: 3, 34: 4, 35: 5, 36: 6, 37: 7,
    41: 8, 42: 9, 43: 10, 44: 11, 45: 12, 46: 13, 47: 14,
}

CLASS_NAMES_UPPER = {0: "背景", 1: "11", 2: "12", 3: "13", 4: "14", 5: "15", 6: "16", 7: "17",
                     8: "21", 9: "22", 10: "23", 11: "24", 12: "25", 13: "26", 14: "27"}
CLASS_NAMES_LOWER = {0: "背景", 1: "31", 2: "32", 3: "33", 4: "34", 5: "35", 6: "36", 7: "37",
                     8: "41", 9: "42", 10: "43", 11: "44", 12: "45", 13: "46", 14: "47"}


def get_fdi_map(jaw: str) -> dict:
    if jaw == "lower":
        return FDI_TO_CLASS_LOWER
    elif jaw == "upper":
        return FDI_TO_CLASS_UPPER
    else:
        raise ValueError(f"jaw 必须是 'lower' 或 'upper'，收到 '{jaw}'。")


def voxelize_by_hull(verts, raw_labels, fdi_map, grid_size=GRID_SIZE, margin=1.0,
                     max_dist=None):
    """用每颗牙的顶点距离生成标签体素（v2 - 距离场标注）。"""
    if max_dist is None:
        max_dist = DEFAULT_MAX_DIST_PITCHES * PITCH

    label_volume = np.zeros((grid_size, grid_size, grid_size), dtype=np.uint8)
    pitch = PITCH

    gx = np.arange(grid_size)
    gy = np.arange(grid_size)
    gz = np.arange(grid_size)

    total_verts = 0
    for fdi_id, class_id in fdi_map.items():
        mask = (raw_labels == fdi_id)
        n = int(mask.sum())
        if n < 1:
            print(f"  FDI {fdi_id}: 无顶点，跳过")
            continue

        tooth_verts = verts[mask]
        total_verts += n

        tree = cKDTree(tooth_verts)

        bbox_min = tooth_verts.min(axis=0)
        bbox_max = tooth_verts.max(axis=0)

        gmin = np.floor((bbox_min - MIN_BOUND) / pitch).astype(np.int64) - int(np.ceil(margin))
        gmax = np.ceil((bbox_max - MIN_BOUND) / pitch).astype(np.int64) + int(np.ceil(margin))

        gmin = np.maximum(gmin, 0)
        gmax = np.minimum(gmax, grid_size - 1)

        if np.any(gmax < gmin):
            continue

        xs = gx[gmin[0]: gmax[0] + 1]
        ys = gy[gmin[1]: gmax[1] + 1]
        zs = gz[gmin[2]: gmax[2] + 1]

        xx, yy, zz = np.meshgrid(xs, ys, zs, indexing="ij")
        idx = np.stack([xx.ravel(), yy.ravel(), zz.ravel()], axis=1)
        world = MIN_BOUND + (idx.astype(np.float64) + 0.5) * pitch

        dists, _ = tree.query(world, k=1)
        inside = dists < max_dist

        if inside.sum() == 0:
            print(f"  FDI {fdi_id}: 阈值内无体素 (max_dist={max_dist:.4f})")
            continue

        inside_idx = idx[inside]
        x, y, z = inside_idx[:, 0], inside_idx[:, 1], inside_idx[:, 2]

        empty = (label_volume[x, y, z] == 0)
        label_volume[x[empty], y[empty], z[empty]] = class_id

        print(f"  FDI {fdi_id} -> class {class_id}: verts {n} -> voxels {int(inside.sum())}")

    print(f"  总顶点数: {total_verts}, max_dist={max_dist:.4f} ({max_dist/PITCH:.1f} pitches)")
    return label_volume


def voxelize_by_nearest_vertex(verts, raw_labels, fdi_map, grid_size=GRID_SIZE, margin=1.0,
                               max_dist=None):
    """归属规则 v3：体素归几何上最近顶点的类别（无 FDI 字典序偏置）。

    与 voxelize_by_hull 的区别只在归属：争议体素不再先到先得，而是归
    最近顶点的类别，接缝落在两牙顶点集的几何中面。
    - 距离并列（差 < 1e-12）取 class_id 较小者，结果与遍历顺序无关；
    - 壳厚截断不变：最近距离 >= max_dist 的体素保持 0；
    - 38/48 在 parse_labels 里已清零，不会进入顶点集。
    """
    if max_dist is None:
        max_dist = DEFAULT_MAX_DIST_PITCHES * PITCH

    label_volume = np.zeros((grid_size, grid_size, grid_size), dtype=np.uint8)
    pitch = PITCH

    pts_list, cls_list = [], []
    total_verts = 0
    for fdi_id, class_id in fdi_map.items():
        mask = (raw_labels == fdi_id)
        n = int(mask.sum())
        if n < 1:
            print(f"  FDI {fdi_id}: 无顶点，跳过")
            continue
        pts_list.append(verts[mask])
        cls_list.append(np.full(n, class_id, dtype=np.uint8))
        total_verts += n

    if not pts_list:
        print("  无任何牙顶点，返回全零标签")
        return label_volume

    pts = np.concatenate(pts_list, axis=0)
    cls = np.concatenate(cls_list, axis=0)

    # 规范排序：KDTree 构建顺序与 fdi_map 遍历顺序解耦（并列时索引也稳定）
    order = np.lexsort((pts[:, 2], pts[:, 1], pts[:, 0], cls.astype(np.int64)))
    pts = pts[order]
    cls = cls[order]
    tree = cKDTree(pts)

    # 查询范围：全体牙顶点包围盒外扩 max_dist + margin
    bbox_min = pts.min(axis=0) - max_dist - margin * pitch
    bbox_max = pts.max(axis=0) + max_dist + margin * pitch
    gmin = np.floor((bbox_min - MIN_BOUND) / pitch).astype(np.int64)
    gmax = np.ceil((bbox_max - MIN_BOUND) / pitch).astype(np.int64)
    gmin = np.maximum(gmin, 0)
    gmax = np.minimum(gmax, grid_size - 1)
    if np.any(gmax < gmin):
        print("  查询范围与网格无交集，返回全零标签")
        return label_volume

    xs = np.arange(gmin[0], gmax[0] + 1)
    ys = np.arange(gmin[1], gmax[1] + 1)
    zs = np.arange(gmin[2], gmax[2] + 1)
    xx, yy, zz = np.meshgrid(xs, ys, zs, indexing="ij")
    idx = np.stack([xx.ravel(), yy.ravel(), zz.ravel()], axis=1)
    world = MIN_BOUND + (idx.astype(np.float64) + 0.5) * pitch

    k = 2 if len(pts) >= 2 else 1
    dists, nn = tree.query(world, k=k, workers=-1)
    if k == 1:
        d0 = np.asarray(dists)
        owner = cls[nn].copy()
    else:
        d0 = dists[:, 0]
        owner = cls[nn[:, 0]].copy()
        tie = (dists[:, 1] - d0) < 1e-12
        if np.any(tie):
            # 并列可能涉及 >2 个顶点：球查询半径 d0+1e-12 内取最小 class_id
            tie_rows = np.where(tie)[0]
            cand = tree.query_ball_point(world[tie_rows], d0[tie_rows] + 1e-12,
                                         workers=-1)
            for row, idx_list in zip(tie_rows, cand):
                owner[row] = cls[idx_list].min()

    inside = d0 < max_dist
    n_inside = int(inside.sum())
    if n_inside:
        x, y, z = idx[inside, 0], idx[inside, 1], idx[inside, 2]
        label_volume[x, y, z] = owner[inside]

    print(f"  最近顶点归属: verts {total_verts} -> voxels {n_inside}")
    print(f"  总顶点数: {total_verts}, max_dist={max_dist:.4f} ({max_dist/PITCH:.1f} pitches)")
    return label_volume


def parse_labels(verts, faces, json_path, grid_size=GRID_SIZE, jaw="lower",
                 max_dist_pitches=None, rule="nearest", raw_labels=None):
    """rule='nearest'：最近顶点归属（v3，默认）；rule='firstwin'：旧先到先得（A/B 对照）。

    raw_labels: 可选的逐顶点 FDI 数组（如切割后的子集标注）——提供时直接使用，
                不再读 json_path（长度需与 verts 一致）。切割管线用此参数避免
                临时写盘。
    """
    if grid_size != GRID_SIZE:
        raise ValueError(f"当前项目固定使用 {GRID_SIZE}^3。")

    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int32)

    if len(verts) == 0 or len(faces) == 0:
        raise ValueError("verts 或 faces 为空。")

    mesh_min, mesh_max = verts.min(axis=0), verts.max(axis=0)
    print(f"Mesh 范围: min={mesh_min}, max={mesh_max}")

    if raw_labels is None:
        if not os.path.isfile(json_path):
            raise FileNotFoundError(f"JSON 文件不存在: {json_path}")

        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if "labels" not in data:
            raise KeyError(f"JSON 中没有找到 'labels' 字段: {json_path}")

        raw_labels = np.asarray(data["labels"], dtype=np.int64)
    else:
        raw_labels = np.asarray(raw_labels, dtype=np.int64)

    # 🔴 智齿 38/48 当背景忽略，避免 ValueError
    raw_labels = np.where(np.isin(raw_labels, [38, 48]), 0, raw_labels)

    if raw_labels.shape[0] != verts.shape[0]:
        raise ValueError(f"标签数量 ({raw_labels.shape[0]}) 与顶点数量 ({verts.shape[0]}) 不匹配。")

    fdi_map = get_fdi_map(jaw)
    allowed = np.array([0] + list(fdi_map.keys()), dtype=np.int64)
    unique_raw = np.unique(raw_labels)
    unknown = np.setdiff1d(unique_raw, allowed)
    if len(unknown) > 0:
        raise ValueError(f"发现未定义的 FDI 标签：{unknown.tolist()}")

    print(f"JSON 中出现的原始 FDI 标签: {unique_raw.tolist()}")
    print("正在按距离场生成标签体素...")

    max_dist = None if max_dist_pitches is None else max_dist_pitches * PITCH
    if rule == "nearest":
        voxelize_fn = voxelize_by_nearest_vertex
    elif rule == "firstwin":
        voxelize_fn = voxelize_by_hull
    else:
        raise ValueError(f"rule 必须是 'nearest' 或 'firstwin'，收到 {rule!r}。")
    label_volume = voxelize_fn(verts, raw_labels, fdi_map, grid_size,
                               max_dist=max_dist)

    unique_classes = np.unique(label_volume)
    if np.any(unique_classes > 14):
        raise ValueError(f"发现非法训练类别：{unique_classes.tolist()}")

    fg_ratio = (label_volume != 0).mean()
    print(f"生成的类别: {unique_classes.tolist()}")
    print(f"前景占比: {fg_ratio:.4f} ({fg_ratio * 100:.2f}%)")

    return label_volume


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="单例生成 label.npy (距离场标注 v2)")
    parser.add_argument("--jaw", type=str, default="lower", choices=["lower", "upper"])
    parser.add_argument("--case", type=str, default="0EJBIPTC", help="样本 ID")
    parser.add_argument("--max-dist-pitch", type=float, default=DEFAULT_MAX_DIST_PITCHES,
                        help="标签壳厚度（PITCH 单位），默认 1.2；旧版为 2.5")
    parser.add_argument("--rule", type=str, default="nearest", choices=["nearest", "firstwin"],
                        help="归属规则：nearest=最近顶点(v3, 默认)；firstwin=旧先到先得(A/B)")
    args = parser.parse_args()

    import mesh_loader
    import normalization

    if args.jaw == "lower":
        raw_dir = TRAIN_RAW_LOWER_DIR
        anno_dir = ANNOTATIONS_LOWER_DIR
        class_names = CLASS_NAMES_LOWER
    else:
        raw_dir = TRAIN_RAW_UPPER_DIR
        anno_dir = ANNOTATIONS_UPPER_DIR
        class_names = CLASS_NAMES_UPPER

    obj_path = os.path.join(raw_dir, f"{args.case}_{args.jaw}.obj")
    json_path = os.path.join(anno_dir, f"{args.case}_{args.jaw}.json")
    output_path = os.path.join(TRAIN_DIR, f"{args.case}_{args.jaw}_label.npy")

    print("=" * 60)
    print(f"读取 Mesh: {obj_path}")
    print("=" * 60)

    verts, faces = mesh_loader.load_mesh_as_arrays(obj_path)
    verts, faces = normalization.normalize_and_align(verts, faces, jaw=args.jaw)

    print(f"归一化后 min: {verts.min(axis=0)}")
    print(f"归一化后 max: {verts.max(axis=0)}")

    label_array = parse_labels(verts, faces, json_path, grid_size=GRID_SIZE, jaw=args.jaw,
                               max_dist_pitches=args.max_dist_pitch, rule=args.rule)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    np.save(output_path, label_array)

    print("\n" + "=" * 60)
    print("Label 统计")
    print("=" * 60)
    total_voxels = label_array.size
    unique, counts = np.unique(label_array, return_counts=True)
    for cls, cnt in zip(unique, counts):
        cls = int(cls)
        name = class_names.get(cls, f"未知({cls})")
        print(f"  class {cls:2d} (FDI={name:>2s}): {cnt:8d} ({cnt / total_voxels:.6%})")

    print(f"\nlabel.npy 已保存到: {output_path}")