"""牙冠域模型的顶点级后处理标定（误涂 / 漏涂 / 缝锯齿）。

只读诊断：调用**真实** predict_single_enhanced（不重写链路），扫
trilinear_blur × erode_pitches × seam_refine，对同名标注算顶点级指标：
  漏涂 = 牙顶点被判 0 的比例
  错类 = 牙顶点被判成别的牙的比例
  误涂 = 牙龈/背景顶点被判成牙的比例
  误涂近场占比 = 误涂顶点中「离最近 GT 牙顶点 ≤3 体素」的比例（缝晕染 vs 真牙龈误涂）
  边界顶点 = 至少有一个邻居标签不同的顶点数（缝越锯齿，边界越长）

用法: python scripts/calibrate_crown_postprocess.py 01343APK [更多样本...]
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "src", _ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from preprocess.mesh_loader import load_mesh_as_arrays            # noqa: E402
from preprocess.synth_crown_only import trim_crown_only           # noqa: E402
from preprocess.voxelizer import PITCH                            # noqa: E402
from inference.predictor import (load_model, predict_single_enhanced,  # noqa: E402
                                 weld_mesh_vertices, prepare_crown_input,
                                 FDI_MAP_LOWER)

CONFIGS = [
    # (trilinear_blur, bg_blur, erode_pitches, seam_refine)
    (1.2, 1.2, 0.0, True),    # 旧默认（对照）
    (1.4, 1.4, 0.0, True),    # 单 blur 漏涂优先档（漏涂 ~3-4%）
    (1.5, 1.5, 0.0, True),    # 2026-10-17 前的现默认（牙缝最平滑）
    (1.5, 1.0, 0.0, True),    # 2026-10-17 现默认：牙缝 1.5 + 龈缘锐化
    (1.5, 1.2, 0.0, True),    # 保守档（漏涂减半，误涂小幅上升）
    (1.6, 1.6, 0.0, True),    # 误涂优先档（漏涂 ~7-9%）
    (1.5, 1.0, 0.0, False),   # 关缝吸附（看锯齿归谁）
    (1.5, 1.0, 1.0, True),    # erode 路线对照（1.0 起才有效）
]


def gt_aligned(base):
    """返回 (verts_w, faces_w, gt_cls, verts_norm_w) —— 与服务端同序的焊接顶点。"""
    obj = _ROOT / "data/raw/train/lower" / f"{base}_lower.obj"
    js = _ROOT / "data/annotations/lower" / f"{base}_lower.json"
    v, f = load_mesh_as_arrays(str(obj))
    raw = np.asarray(json.load(open(js, encoding="utf-8"))["labels"], np.int64)
    vc, fc, lab_c, _u, _i = trim_crown_only(v, f, raw)
    _vox, _vv, _ff, vn, _ci = prepare_crown_input(str(obj), "lower",
                                                  base_name=obj.name)
    vw, fw, (vn_w, lab_w), _inv = weld_mesh_vertices(vc, fc, extras=(vn, lab_c))
    gt = np.zeros(len(lab_w), np.int64)
    for fdi, k in FDI_MAP_LOWER.items():
        gt[lab_w == fdi] = k
    return vw, fw, gt, np.asarray(vn_w, np.float64)


def boundary_verts(labels, faces):
    """至少有一个邻居标签不同的顶点数（缝总长代理）。"""
    a, b, c = faces[:, 0], faces[:, 1], faces[:, 2]
    diff = ((labels[a] != labels[b]) | (labels[b] != labels[c])
            | (labels[a] != labels[c]))
    m = np.zeros(len(labels), bool)
    np.logical_or.at(m, a[diff], True)
    np.logical_or.at(m, b[diff], True)
    np.logical_or.at(m, c[diff], True)
    return int(m.sum())


def fragments(labels, faces):
    """牙齿标签在顶点空间的连通片总数（干净分割 ≈ 牙齿颗数；锯齿/碎屑会变多）。"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    n = len(labels)
    r = np.concatenate([faces[:, 0], faces[:, 1], faces[:, 0]])
    c = np.concatenate([faces[:, 1], faces[:, 2], faces[:, 2]])
    keep = (labels[r] == labels[c]) & (labels[r] > 0)
    r, c = r[keep], c[keep]
    if len(r) == 0:
        return 0
    g = coo_matrix((np.ones(len(r), np.int8), (r, c)), shape=(n, n))
    ncomp, lab = connected_components(g, directed=False)
    # 只统计含牙齿顶点的片
    has_tooth = np.zeros(ncomp, bool)
    np.logical_or.at(has_tooth, lab[labels > 0], True)
    return int(has_tooth.sum())


def main():
    bases = [b.replace("_lower", "") for b in (sys.argv[1:] or ["01343APK"])]
    model, device = load_model("lower")
    for base in bases:
        _vw, fw, gt, vn_w = gt_aligned(base)
        tooth, bg = gt > 0, gt == 0
        tree = cKDTree(vn_w[tooth])
        print(f"\n{'='*100}\n样本 {base}   牙齿顶点 {int(tooth.sum()):,} / 背景 {int(bg.sum()):,}\n{'='*100}")
        print(f"{'blur':>5} {'bg':>5} {'erode':>6} {'seam':>5} | {'漏涂':>6} {'错类':>6} {'误涂':>6} "
              f"{'误涂≤1vox':>9} {'误涂>3vox':>9} {'边界顶点':>8} {'碎片片数':>8} {'耗时':>5}")
        for blur, bg_blur, erode, seam in CONFIGS:
            t0 = time.time()
            r = predict_single_enhanced(
                str(_ROOT / "data/raw/train/lower" / f"{base}_lower.obj"),
                "lower", model=model, device=device,
                output_dir=str(_ROOT / "output" / f"_calib_{base}"),
                trilinear_blur=blur, bg_blur_sigma=bg_blur,
                erode_pitches=erode, seam_refine=seam)
            vl = np.asarray(r["vertex_labels"])
            over = bg & (vl > 0)
            nb = max(int(bg.sum()), 1)
            if int(over.sum()):
                d, _ = tree.query(vn_w[over], k=1)
                near = float((d <= 1 * PITCH).mean())      # 贴牙龈沟一圈
                far = float((d > 3 * PITCH).mean())        # 远离牙齿（切面/深牙龈）
            else:
                near = far = float("nan")
            nbd = boundary_verts(vl, fw)
            print(f"{blur:>5} {bg_blur:>5} {erode:>6} {str(seam):>5} | "
                  f"{float((vl[tooth]==0).mean()):>6.1%} "
                  f"{float(((vl[tooth]>0)&(vl[tooth]!=gt[tooth])).mean()):>6.1%} "
                  f"{float(over.sum())/nb:>6.1%} {near:>9.1%} {far:>9.1%} "
                  f"{nbd:>8,} {fragments(vl, fw):>8,} {time.time()-t0:>4.0f}s")


if __name__ == "__main__":
    main()
