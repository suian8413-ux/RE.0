"""一次性基准：restrict_by_mesh_distance 慢在哪一步，替换方案各多快。

背景：新模型（双通道）会把第 9 类涂成 ~93 万体素的大斑块（旧模型前景只有
~1.5 万体素），距离过滤要对每个前景体素查 KDTree —— 查询量放大 60 倍。

运行: .venv/Scripts/python.exe scripts/_bench_distfilter.py
"""
import os
import sys
import time

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree as KDTree

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import load_model, prepare_crown_input, run_inference  # noqa: E402
from preprocess.curvature import build_model_input  # noqa: E402

STL = r"C:\Users\岁安\Desktop\STL结果\12.stl"
GRID, MINB, MAXB = 128, -1.0, 1.0


def t(tag, fn):
    t0 = time.time()
    r = fn()
    print(f"  {tag:44s} {time.time() - t0:7.2f}s")
    return r


def main():
    model, device = load_model("lower")
    vox, _vo, fo, vn, _cut = prepare_crown_input(
        STL, "lower", base_name="12.stl", on_missing_anchor="pass")
    mi = build_model_input(vox, vn, fo)
    pred, _ = run_inference(model, mi, device)

    fg_mask = pred > 0
    print(f"前景体素={int(fg_mask.sum()):,}  网格顶点={len(vn):,}  "
          f"max_distance=0.03 → {0.03 / (2.0 / GRID):.2f} PITCH")

    pitch = (MAXB - MINB) / GRID
    fg_indices = np.argwhere(fg_mask)
    fg_world = MINB + (fg_indices.astype(np.float64) + 0.5) * pitch
    verts = np.asarray(vn, dtype=np.float64)

    print("\n[现状实现]")
    tree_v = t("建 KDTree(网格顶点 172k)", lambda: KDTree(verts))
    dists, _ = t(f"query {len(fg_world):,} 个前景体素（单线程）",
                 lambda: tree_v.query(fg_world, k=1))
    t("query（workers=-1 多线程）",
      lambda: tree_v.query(fg_world, k=1, workers=-1))

    print("\n[反向查询：按顶点找邻近前景体素]")
    tree_f = t("建 KDTree(前景体素 933k)", lambda: KDTree(fg_world))
    hits = t(f"query_ball_point {len(verts):,} 个顶点 r=0.03",
             lambda: tree_f.query_ball_point(verts, r=0.03, workers=-1))
    n_hit = sum(len(h) for h in hits)
    print(f"    命中体素 {n_hit:,}（应 ≈ 距离过滤的保留量）")

    print("\n[形态学：顶点体素球膨胀]")
    vi = np.floor((verts - MINB) / pitch).astype(np.int64)
    vi = np.clip(vi, 0, GRID - 1)
    seed = np.zeros((GRID,) * 3, dtype=bool)
    seed[vi[:, 0], vi[:, 1], vi[:, 2]] = True
    t("种子标记", lambda: None)
    r_a, r_b, r_c = np.ogrid[-2:3, -2:3, -2:3]
    ball = (r_a ** 2 + r_b ** 2 + r_c ** 2) <= (0.03 / pitch) ** 2
    t("binary_dilation（球半径 1.92 体素）",
      lambda: ndimage.binary_dilation(seed, structure=ball))


if __name__ == "__main__":
    main()
