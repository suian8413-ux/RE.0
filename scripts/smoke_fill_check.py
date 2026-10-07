"""冒烟：补洞前后破洞面/破碎块量化（2026-10 导出改造验证）。

运行: python scripts/smoke_fill_check.py
"""
import os
import sys

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import (  # noqa: E402
    export_teeth_split,
    fill_label_holes,
    filter_vertex_components,
    load_model,
    postprocess_pipeline,
    preprocess_mesh,
    propagate_label_to_mesh,
    run_inference,
    weld_mesh_vertices,
)
from inference import predictor  # noqa: E402


def hole_face_count(vertex_labels, faces):
    """3 顶点全 0 的面数 = 切分导出会丢掉的破洞面。"""
    fl = vertex_labels[faces]
    return int(((fl == 0).all(axis=1)).sum())


def comp_stats(vertex_labels, faces, cls_id):
    """某类顶点在该类子图上的连通块数与最大块占比（破碎感指标）。"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    idx = np.where(vertex_labels == cls_id)[0]
    if len(idx) == 0:
        return 0, 0.0
    f = faces
    m = vertex_labels[f] == cls_id
    # 只保留 3 顶点同属该类的面的边
    sel = f[m.all(axis=1)]
    if len(sel) == 0:
        return len(idx), 0.0
    e = np.concatenate([sel[:, [0, 1]], sel[:, [1, 2]], sel[:, [2, 0]]], axis=0)
    rows = np.concatenate([e[:, 0], e[:, 1]])
    cols = np.concatenate([e[:, 1], e[:, 0]])
    n = len(vertex_labels)
    adj = coo_matrix((np.ones(len(rows), dtype=np.int8), (rows, cols)),
                     shape=(n, n)).tocsr()
    sub = adj[idx][:, idx]
    ncomp, cid = connected_components(sub, directed=False)
    sizes = np.bincount(cid, minlength=ncomp)
    return int(ncomp), float(sizes.max() / max(len(idx), 1))


def main():
    case = sys.argv[1] if len(sys.argv) > 1 else "0EJBIPTC"
    jaw = sys.argv[2] if len(sys.argv) > 2 else "lower"
    mesh_path = os.path.join(_ROOT, "data", "raw", "train", jaw, f"{case}_{jaw}.obj")
    out_dir = os.path.join(_ROOT, "output", f"_smoke_fill_{case}")
    os.makedirs(out_dir, exist_ok=True)

    model, device = load_model(jaw)
    voxel_array, verts_orig, faces_orig, norm_params, verts_norm = preprocess_mesh(
        mesh_path, jaw)
    from preprocess.curvature import build_model_input
    pred, _ = run_inference(model, build_model_input(voxel_array, verts_norm, faces_orig), device)
    pred = postprocess_pipeline(pred, voxel_array, verts_norm,
                                close_iterations=2, keep_largest=True,
                                max_mesh_distance=0.05)

    verts_w, faces_w, (verts_norm_w,), _ = weld_mesh_vertices(
        verts_orig, faces_orig, extras=(verts_norm,))
    vl = propagate_label_to_mesh(verts_norm_w, pred,
                                 grid_size=pred.shape[0],
                                 index_mapping="round")

    print("\n===== 补洞前 =====")
    h0 = hole_face_count(vl, faces_w)
    z0 = int((vl == 0).sum())
    print(f"背景顶点: {z0:,}  全零面(破洞面): {h0:,}")
    for cls in range(1, 15):
        nc, frac = comp_stats(vl, faces_w, cls)
        if nc:
            print(f"  class {cls:2d}: 连通块 {nc:3d}  最大块占比 {frac:.3f}")

    vl1 = fill_label_holes(vl, faces_w)
    print("\n===== 补洞(1) 后 =====")
    h1 = hole_face_count(vl1, faces_w)
    z1 = int((vl1 == 0).sum())
    print(f"背景顶点: {z0:,} -> {z1:,}  全零面: {h0:,} -> {h1:,}")
    for cls in range(1, 15):
        nc, frac = comp_stats(vl1, faces_w, cls)
        if nc:
            print(f"  class {cls:2d}: 连通块 {nc:3d}  最大块占比 {frac:.3f}")

    vl2 = filter_vertex_components(vl1, faces_w, min_frac=0.02, verts=verts_w)
    vl2 = fill_label_holes(vl2, faces_w, iterations=3)
    h2 = hole_face_count(vl2, faces_w)
    z2 = int((vl2 == 0).sum())
    print("\n===== 滤孤岛 + 补洞(2) 后（最终）=====")
    print(f"背景顶点: {z2:,}  全零面(破洞面): {h2:,}")
    for cls in range(1, 15):
        nc, frac = comp_stats(vl2, faces_w, cls)
        if nc:
            print(f"  class {cls:2d}: 连通块 {nc:3d}  最大块占比 {frac:.3f}")

    results = export_teeth_split(verts_w, faces_w, vl2, out_dir, jaw)
    print(f"\n导出 {len(results)} 颗牙 -> {out_dir}")
    for r in results:
        print(f"  FDI {r['fdi_id']}: {r['vertex_count']} v / {r['face_count']} f")

    # 牙龈误涂检查：牙间连线中点下方（粗略）不查；只报背景顶点里外缘占比
    # 用于确认补洞没有把牙龈带吃掉。
    from scipy.sparse import coo_matrix
    edges = np.concatenate([faces_w[:, [0, 1]], faces_w[:, [1, 2]],
                            faces_w[:, [2, 0]]], axis=0)
    es = np.sort(edges, axis=1)
    uniq_e, cnt = np.unique(es, axis=0, return_counts=True)
    border = np.unique(uniq_e[cnt == 1])
    is_b = np.zeros(len(verts_w), dtype=bool)
    is_b[border] = True
    z_mask = (vl2 == 0)
    print(f"\n外缘顶点: {is_b.sum():,}, 其中仍为背景: {int((z_mask & is_b).sum()):,}"
          f" (应等于外缘顶点数)")
    n_b0 = int(((vl == 0) & is_b).sum())
    print(f"补洞前外缘背景: {n_b0:,} -> 补洞后: {int((z_mask & is_b).sum()):,} "
          f"(差值应为 0)")


if __name__ == "__main__":
    main()
