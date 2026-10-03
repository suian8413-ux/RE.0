"""将归一化后的三角网格转换为实心体素数组。"""

import os
import sys

import numpy as np
import trimesh
from scipy import ndimage

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from utils.paths import TRAIN_DIR, TRAIN_RAW_LOWER_DIR

GRID_SIZE = 128
MIN_BOUND = np.array([-1.0, -1.0, -1.0], dtype=np.float64)
PITCH = 2.0 / GRID_SIZE


def _fill_3axis(matrix):
    filled = matrix.copy()
    for i in range(matrix.shape[0]):
        filled[i] |= ndimage.binary_fill_holes(matrix[i])
    for j in range(matrix.shape[1]):
        filled[:, j] |= ndimage.binary_fill_holes(matrix[:, j])
    for k in range(matrix.shape[2]):
        filled[:, :, k] |= ndimage.binary_fill_holes(matrix[:, :, k])
    return filled


def voxelize(verts, faces, grid_size=GRID_SIZE):
    if grid_size != GRID_SIZE:
        raise ValueError(f"当前项目固定使用 {GRID_SIZE}^3。")

    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int32)

    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    voxel_grid = mesh.voxelized(pitch=PITCH)

    surface = np.asarray(voxel_grid.matrix, dtype=bool)
    solid = _fill_3axis(surface)
    solid = ndimage.binary_closing(solid, structure=np.ones((3, 3, 3)))
    solid = ndimage.binary_fill_holes(solid)

    indices = np.argwhere(solid == 1)
    if len(indices) == 0:
        return np.zeros((grid_size, grid_size, grid_size), dtype=np.uint8)

    origin = np.asarray(voxel_grid.bounds[0], dtype=np.float64)
    world_points = origin + (indices.astype(np.float64) + 0.5) * PITCH
    # 世界坐标 → 网格索引（体素中心约定 min+(i+0.5)*pitch ⇒ i = floor((w-min)/pitch)）。
    # 2026-10-03 修复：原实现 np.round(x - 0.5) 在 trimesh 栅格原点导致的
    # 半整数偏移（实测 [5.5,16.5,36.5] 等，全项目系统性如此）上触发 numpy
    # 银行家舍入，把相邻两片合并到同一索引——三轴各 2× 塌缩（斑马格，
    # 输入密度损失 ~7×，奇数切片全空）。floor 无 tie 歧义、无碰撞，
    # 且与 label_parser / 传播的体素中心约定一致。回归测试:
    # tests/test_voxelizer_remap.py
    final_idx = np.floor((world_points - MIN_BOUND) / PITCH).astype(np.int64)

    valid = np.all((final_idx >= 0) & (final_idx < grid_size), axis=1)
    final_idx = final_idx[valid]

    voxel_array = np.zeros((grid_size, grid_size, grid_size), dtype=np.uint8)
    voxel_array[final_idx[:, 0], final_idx[:, 1], final_idx[:, 2]] = 1

    print(f"  表面 {surface.sum()} -> 实心 {voxel_array.sum()} "
          f"(前景 {voxel_array.mean():.3f})")
    return voxel_array


if __name__ == "__main__":
    import mesh_loader
    import normalization

    mesh_path = os.path.join(TRAIN_RAW_LOWER_DIR, "0EJBIPTC_lower.obj")
    base_name = os.path.splitext(os.path.basename(mesh_path))[0]
    output_path = os.path.join(TRAIN_DIR, f"{base_name}_voxel.npy")

    verts, faces = mesh_loader.load_mesh_as_arrays(mesh_path)
    verts, faces = normalization.normalize_and_align(verts, faces, jaw="lower")

    voxels = voxelize(verts, faces, grid_size=GRID_SIZE)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    np.save(output_path, voxels)
    print(f"已保存: {output_path}")