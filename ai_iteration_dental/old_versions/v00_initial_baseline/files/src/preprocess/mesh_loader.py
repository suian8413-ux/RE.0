"""读取 .obj / .stl / .ply 网格，返回 (verts, faces) 数组。

基于 trimesh，不再依赖 open3d。
"""

import os
import numpy as np
import trimesh


def load_mesh_as_arrays(file_path: str):
    """加载网格文件，返回 (verts, faces)。

    参数:
        file_path: .obj / .stl / .ply 等格式路径

    返回:
        verts: (N, 3) float64
        faces: (M, 3) int32
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"网格文件不存在: {file_path}")

    mesh = trimesh.load(file_path, process=False)

    # 处理 Scene 情况（一个文件里多个子网格）
    if isinstance(mesh, trimesh.Scene):
        geoms = [g for g in mesh.geometry.values()
                 if isinstance(g, trimesh.Trimesh)]
        if not geoms:
            raise ValueError(f"Scene 中没有可用的 Trimesh: {file_path}")
        mesh = trimesh.util.concatenate(geoms)

    verts = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int32)

    if verts.ndim != 2 or verts.shape[1] != 3:
        raise ValueError(f"verts 形状异常: {verts.shape}")
    if faces.ndim != 2 or faces.shape[1] != 3:
        raise ValueError(f"faces 形状异常: {faces.shape}")

    return verts, faces


if __name__ == "__main__":
    import sys
    _THIS_DIR = os.path.dirname(os.path.abspath(__file__))
    _SRC_DIR = os.path.dirname(_THIS_DIR)
    _PROJECT_ROOT = os.path.dirname(_SRC_DIR)
    for _p in (_PROJECT_ROOT, _SRC_DIR):
        if _p and _p not in sys.path:
            sys.path.insert(0, _p)

    from utils.paths import TRAIN_RAW_LOWER_DIR

    test_path = os.path.join(TRAIN_RAW_LOWER_DIR, "0EJBIPTC_lower.obj")
    verts, faces = load_mesh_as_arrays(test_path)
    print(f"顶点数: {len(verts)}, 面数: {len(faces)}")
    print(f"verts 范围: min={verts.min(axis=0)}, max={verts.max(axis=0)}")