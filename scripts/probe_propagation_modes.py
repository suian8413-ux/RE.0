"""传播方式对比：hard-floor / soft-KNN / 三线性概率插值。

针对症状：牙齿涂色边界碎、错涂。碎度指标 = 每类顶点连通片数 +
小岛数（<2% 该类顶点），边界精度 = GT 指标。
三线性插值直接在概率场上以顶点坐标采样后 argmax——亚体素平滑边界。

用法:
  python scripts/probe_propagation_modes.py --voxel <floor版npy> \
      --mesh data/raw/train/lower/0EJBIPTC_lower.obj \
      --json data/annotations/lower/0EJBIPTC_lower.json
"""
import argparse
import os
import sys

import numpy as np

_THIS = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_THIS)
for _p in (_THIS, os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import diagnose_visualization as dv  # noqa: E402
import calibrate_erosion as ce  # noqa: E402
from inference.postprocess import (  # noqa: E402
    clean_prediction,
    restrict_by_mesh_distance,
)
from inference.predictor import (  # noqa: E402
    propagate_label_to_mesh,
    propagate_probs_to_mesh,
)


def trilinear_propagate(verts_norm, probs, min_bound, pitch):
    """顶点坐标处对 15 通道概率场做三线性采样后 argmax（含背景类竞争）。"""
    from scipy.ndimage import map_coordinates

    c = (verts_norm - min_bound) / pitch - 0.5  # 体素中心索引空间
    coords = c.T  # (3, N)
    chans = []
    for k in range(probs.shape[0]):
        chans.append(map_coordinates(probs[k], coords, order=1, mode="constant",
                                     cval=0.0))
    return np.argmax(np.stack(chans, axis=0), axis=0).astype(np.int64)


def frac_metrics(vl, raw_cls):
    fg = raw_cls > 0
    n_fg, n_bg = int(fg.sum()), int((~fg).sum())
    acc_fg = float((vl[fg] == raw_cls[fg]).mean()) if n_fg else float("nan")
    miss = float(((raw_cls > 0) & (vl == 0)).sum() / max(n_fg, 1))
    wrong = float(((raw_cls > 0) & (vl > 0) & (vl != raw_cls)).sum() / max(n_fg, 1))
    fp = float(((raw_cls == 0) & (vl > 0)).sum() / max(n_bg, 1))
    return acc_fg, miss, wrong, fp


def fragmentation(vl, faces):
    """每类顶点连通片数 + 小岛数（<2% 该类顶点）。片数越少边界越整。"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    f = np.asarray(faces, dtype=np.int64)
    n = len(vl)
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=0)
    rows = np.concatenate([edges[:, 0], edges[:, 1]])
    cols = np.concatenate([edges[:, 1], edges[:, 0]])
    adj = coo_matrix((np.ones(len(rows), np.uint8), (rows, cols)),
                     shape=(n, n)).tocsr()
    total_comp, total_island = 0, 0
    for c in range(1, 15):
        idx = np.where(vl == c)[0]
        if len(idx) == 0:
            continue
        sub = adj[idx][:, idx]
        k, lab = connected_components(sub, directed=False)
        total_comp += k
        sizes = np.bincount(lab)
        total_island += int((sizes < max(1, 0.02 * len(idx))).sum())
    return total_comp, total_island


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voxel", required=True)
    ap.add_argument("--mesh", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--checkpoint",
                    default=os.path.join(_ROOT, "models/finetuned/lower_unet_best.pth"))
    ap.add_argument("--model-py", default=os.path.join(_ROOT, "src/train/model.py"))
    ap.add_argument("--jaw", default="lower")
    ap.add_argument("--device", default=None)
    args = ap.parse_args()

    voxel = np.load(args.voxel)
    verts_raw, faces = dv.load_mesh(args.mesh)
    verts, faces = dv.normalize_and_align(verts_raw, faces, jaw=args.jaw)
    verts = np.asarray(verts, dtype=np.float64)

    import json as _json
    with open(args.json, "r", encoding="utf-8") as fh:
        raw_fdi = np.asarray(_json.load(fh)["labels"], dtype=np.int64)
    raw_fdi = np.where(np.isin(raw_fdi, [38, 48]), 0, raw_fdi)
    fdi_map = dv.FDI_TO_CLASS_LOWER if args.jaw == "lower" else dv.FDI_TO_CLASS_UPPER
    raw_cls = np.zeros(len(raw_fdi), dtype=np.int64)
    for fdi, cls in fdi_map.items():
        raw_cls[raw_fdi == fdi] = cls

    unet_cls = dv.load_unet_class(args.model_py)
    pred_raw, probs = ce.run_inference_probs(unet_cls, args.checkpoint, voxel,
                                             device_str=args.device)
    pred = clean_prediction(pred_raw.copy(), close_iterations=0,
                            keep_largest=True, fill_holes=False)
    pred = restrict_by_mesh_distance(pred, verts, max_distance=0.03)
    print(f"  输入前景: {int((np.load(args.voxel) > 0).sum())}  "
          f"预测前景: {int((pred > 0).sum())}")

    variants = {}
    variants["hard-floor"] = propagate_label_to_mesh(
        verts, pred, grid_size=dv.GRID_SIZE, min_bound=dv.MIN_BOUND,
        max_bound=dv.MAX_BOUND, index_mapping="floor")
    variants["soft-s1"] = propagate_probs_to_mesh(
        verts, probs, gate=pred, sigma_pitches=1.0, conf_thresh=0.5)[0]
    variants["trilinear"] = trilinear_propagate(verts, probs, dv.MIN_BOUND,
                                                dv.PITCH)
    from scipy.ndimage import gaussian_filter
    for s in (0.7, 1.2):
        pb = gaussian_filter(probs, sigma=(0, s, s, s))
        variants[f"tri+blur{s}"] = trilinear_propagate(verts, pb, dv.MIN_BOUND,
                                                       dv.PITCH)

    hdr = (f"  {'传播方式':<12} {'牙齿准确率':>9} {'漏涂率':>8} {'错类率':>8} "
           f"{'误涂率':>8} {'连通片':>7} {'小岛':>6}")
    print(hdr)
    print("  " + "-" * (len(hdr) - 4))
    for name, vl in variants.items():
        acc, miss, wrong, fp = frac_metrics(vl, raw_cls)
        comp, isl = fragmentation(vl, faces)
        print(f"  {name:<12} {100*acc:8.2f}% {100*miss:7.2f}% {100*wrong:7.2f}% "
              f"{100*fp:7.2f}% {comp:>7d} {isl:>6d}")

    # 前牙错类明细：GT 各类顶点被涂成了谁（谁抢走了谁）
    names = {1: "31", 2: "32", 3: "33", 8: "41", 9: "42", 10: "43"}
    for name in ("hard-floor", "trilinear", "tri+blur1.2"):
        vl = variants[name]
        print(f"\n  逐牙明细 [{name}]（前牙类 + 全部类召回）:")
        for c in range(1, 15):
            m = raw_cls == c
            n = int(m.sum())
            if n == 0:
                continue
            rec = float((vl[m] == c).mean())
            got = vl[m]
            uniq, cnt = np.unique(got[got > 0], return_counts=True)
            top = sorted(zip(cnt, uniq), reverse=True)
            top_str = ", ".join(f"{names.get(int(u), u)}×{int(k)}"
                                for k, u in top if int(u) != c)[:52]
            tag = "★" if c in names else " "
            print(f"   {tag}类{c:2d}({names.get(c, ''):>2}): n={n:5d} 召回={rec:.3f}  "
                  f"被涂成: {top_str if top_str else '-'}")


if __name__ == "__main__":
    main()
