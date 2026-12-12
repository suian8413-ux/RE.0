"""牙缝锯齿归因：拿标注 GT 的缝当基准，逐环关掉后处理，量交界边数。

指标：对每对相邻牙 (A,B)，统计「一端是 A 一端是 B」的网格边数 = 交界长度代理。
锯齿（梳齿/细指交错）会把同一条缝的边数放大数倍。
变体：
  GT      标注本身的缝（基准）
  raw     仅三线性传播（连后处理都不做）
  full    现行默认全链路
  noSeam  全链路 − 凹槽吸附
  noSmooth全链路 − 邻接平滑
用法: python scripts/diag_seam_jaggedness.py 01343APK [更多样本]
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "src", _ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from preprocess.mesh_loader import load_mesh_as_arrays                # noqa: E402
from preprocess.synth_crown_only import trim_crown_only               # noqa: E402
from preprocess.voxelizer import GRID_SIZE, voxelize                  # noqa: E402
from preprocess.curvature import build_model_input                    # noqa: E402
from preprocess.label_parser import parse_labels                      # noqa: E402
from inference.predictor import (load_model, prepare_crown_input,     # noqa: E402
                                 weld_mesh_vertices, run_inference,
                                 propagate_probs_trilinear, smooth_vertex_labels,
                                 refine_seams_by_crease, filter_vertex_components,
                                 fill_label_holes, FDI_MAP_LOWER,
                                 DEFAULT_TRILINEAR_BLUR, DEFAULT_BG_BLUR)
from inference.postprocess import postprocess_pipeline                # noqa: E402


def interface_edges(labels, faces):
    """(A,B) → 交界边数（只统计牙齿↔牙齿）。"""
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    a, b = labels[e[:, 0]], labels[e[:, 1]]
    keep = (a > 0) & (b > 0) & (a != b)
    pair = np.sort(np.stack([a[keep], b[keep]], 1), axis=1)
    return Counter(map(tuple, pair.tolist()))


def main():
    bases = [b.replace("_lower", "") for b in (sys.argv[1:] or ["01343APK"])]
    model, device = load_model("lower")
    for base in bases:
        obj = _ROOT / "data/raw/train/lower" / f"{base}_lower.obj"
        js = _ROOT / "data/annotations/lower" / f"{base}_lower.json"
        _vox, _v, _f, verts_norm, _ci = prepare_crown_input(str(obj), "lower",
                                                             base_name=obj.name)
        v0, f0 = load_mesh_as_arrays(str(obj))
        raw_lab = np.asarray(json.load(open(js, encoding="utf-8"))["labels"], np.int64)
        vc, fc, lab_c, _u, _i = trim_crown_only(v0, f0, raw_lab)

        # GT 顶点标签（与服务端同序：先焊接，再取标注）
        vw, fw, (lab_w, vn_w), _inv = weld_mesh_vertices(
            vc, fc, extras=(lab_c, np.asarray(verts_norm, np.float64)))
        gt = np.zeros(len(lab_w), np.int64)
        for fdi, k in FDI_MAP_LOWER.items():
            gt[lab_w == fdi] = k

        vox = voxelize(np.asarray(vn_w, np.float64), fw, grid_size=GRID_SIZE)
        pred, probs = run_inference(model, build_model_input(vox, vn_w, fw), device)
        p = postprocess_pipeline(pred, vox, np.asarray(vn_w, np.float64),
                                 close_iterations=0, keep_largest=True,
                                 max_mesh_distance=0.03, fill_holes=False)

        variants = {}
        variants["raw(仅传播)"] = propagate_probs_trilinear(
            vn_w, probs, gate=p, blur_sigma=DEFAULT_TRILINEAR_BLUR,
            bg_blur_sigma=DEFAULT_BG_BLUR)
        vl = propagate_probs_trilinear(
            vn_w, probs, gate=p, blur_sigma=DEFAULT_TRILINEAR_BLUR,
            bg_blur_sigma=DEFAULT_BG_BLUR)
        vl = filter_vertex_components(vl, fw, min_frac=0.02, verts=vn_w)
        vl = smooth_vertex_labels(vl, fw, iterations=2)
        variants["noSeam"] = fill_label_holes(refine_seams_by_crease(
            vl.copy(), vn_w, fw), fw, iterations=3)
        v2 = filter_vertex_components(
            propagate_probs_trilinear(
                vn_w, probs, gate=p, blur_sigma=DEFAULT_TRILINEAR_BLUR,
                bg_blur_sigma=DEFAULT_BG_BLUR),
            fw, min_frac=0.02, verts=vn_w)
        v2 = smooth_vertex_labels(v2, fw, iterations=2)
        variants["full(现行默认)"] = fill_label_holes(
            refine_seams_by_crease(v2.copy(), vn_w, fw), fw, iterations=3)
        pairs = interface_edges(gt, fw)
        top = [pr for pr, _ in pairs.most_common(6)]
        fdi = {v: k for k, v in FDI_MAP_LOWER.items()}
        print(f"\n{'='*96}\n{base}   GT 牙齿间交界最长的 6 对\n{'='*96}")
        names = [f"{fdi[a]}-{fdi[b]}" for a, b in top]
        print(f"{'变体':<14} {'总交界边':>9} " + " ".join(f"{n:>9}" for n in names))
        print(f"{'GT(标注)':<14} {sum(pairs.values()):>9,} "
              + " ".join(f"{pairs.get(pr, 0):>9,}" for pr in top))
        for tag, vlab in variants.items():
            pe = interface_edges(vlab, fw)
            print(f"{tag:<14} {sum(pe.values()):>9,} "
                  + " ".join(f"{pe.get(pr, 0):>9,}" for pr in top))


if __name__ == "__main__":
    main()
