"""逐阶段漏涂探针：复刻 predict_single_enhanced(hard) 完整链路，
在每个后处理步骤后统计 漏涂/错类/误涂，定位"零标签是哪里产生的"。

用法:
  python scripts/probe_miss_stages.py --voxel data/processed/train/0EJBIPTC_lower_voxel.npy \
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
    restrict_by_class_anchors,
    restrict_by_mesh_distance,
    shrink_foreground,
)
from inference.predictor import (  # noqa: E402
    fill_label_holes,
    filter_vertex_components,
    propagate_label_to_mesh,
    smooth_vertex_labels,
)


def metrics(vl, raw_cls):
    fg = raw_cls > 0
    n_fg, n_bg = int(fg.sum()), int((~fg).sum())
    acc_fg = float((vl[fg] == raw_cls[fg]).mean()) if n_fg else float("nan")
    miss = float(((raw_cls > 0) & (vl == 0)).sum() / max(n_fg, 1))
    wrong = float(((raw_cls > 0) & (vl > 0) & (vl != raw_cls)).sum() / max(n_fg, 1))
    fp = float(((raw_cls == 0) & (vl > 0)).sum() / max(n_bg, 1))
    n_miss = int(((raw_cls > 0) & (vl == 0)).sum())
    return acc_fg, miss, wrong, fp, n_miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voxel", required=True)
    ap.add_argument("--mesh", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--model-py", default=os.path.join(_ROOT, "src/train/model.py"))
    ap.add_argument("--checkpoint", default=os.path.join(_ROOT, "models/finetuned/lower_unet_best.pth"))
    ap.add_argument("--jaw", default="lower")
    ap.add_argument("--device", default=None)
    args = ap.parse_args()

    voxel = np.load(args.voxel)
    verts_raw, faces = dv.load_mesh(args.mesh)
    verts, faces = dv.normalize_and_align(verts_raw, faces, jaw=args.jaw)
    verts = np.asarray(verts, dtype=np.float64)

    import json as _json
    with open(args.json, "r", encoding="utf-8") as fh:
        anno = _json.load(fh)
    raw_fdi = np.asarray(anno["labels"], dtype=np.int64)
    raw_fdi = np.where(np.isin(raw_fdi, [38, 48]), 0, raw_fdi)
    fdi_map = dv.FDI_TO_CLASS_LOWER if args.jaw == "lower" else dv.FDI_TO_CLASS_UPPER
    raw_cls = np.zeros(len(raw_fdi), dtype=np.int64)
    for fdi, cls in fdi_map.items():
        raw_cls[raw_fdi == fdi] = cls

    unet_cls = dv.load_unet_class(args.model_py)
    pred_raw, probs = ce.run_inference_probs(unet_cls, args.checkpoint, voxel,
                                             device_str=args.device)

    def prop(p):
        return propagate_label_to_mesh(
            verts, p, grid_size=dv.GRID_SIZE,
            min_bound=dv.MIN_BOUND, max_bound=dv.MAX_BOUND,
            index_mapping="floor")

    stages = []

    def record(tag, vl):
        acc, miss, wrong, fp, n_miss = metrics(vl, raw_cls)
        stages.append((tag, acc, miss, wrong, fp, n_miss))

    # 镜像 predict_single_enhanced(hard) 默认链
    pred = clean_prediction(pred_raw.copy(), close_iterations=0,
                            keep_largest=True, fill_holes=False)
    pred = shrink_foreground(pred, 0.0)
    pred = restrict_by_mesh_distance(pred, verts, max_distance=0.03)

    vl = prop(pred)
    record("1 传播(floor)", vl)

    vl = filter_vertex_components(vl, faces, min_frac=0.02, verts=verts)
    record("2 连通域过滤", vl)

    pred2 = restrict_by_class_anchors(pred, verts, vl, max_distance=0.03,
                                      anchor_conf=None, min_conf=0.5)
    # 锚点过滤杀了哪些类、多少体素
    killed = {}
    for c in range(1, 15):
        k = int(((pred == c) & (pred2 == 0)).sum())
        if k:
            killed[c] = k
    n_kill = int((pred > 0).sum()) - int((pred2 > 0).sum())
    print(f"  [锚点过滤] 杀掉体素 {n_kill} / {(pred > 0).sum()}  "
          f"分class: {killed}")

    vl = prop(pred2)
    record("3 锚点后二次传播", vl)

    vl = filter_vertex_components(vl, faces, min_frac=0.02, verts=verts)
    record("4 二次连通域过滤", vl)

    vl = smooth_vertex_labels(vl, faces, iterations=2)
    record("5 平滑(2轮)", vl)

    vl = fill_label_holes(vl, faces)
    record("6 补漏涂(最终)", vl)

    print()
    hdr = f"  {'阶段':<16} {'牙齿准确率':>9} {'漏涂率':>8} {'错类率':>8} {'误涂率':>8} {'漏涂顶点数':>10}"
    print(hdr)
    print("  " + "-" * (len(hdr) - 2))
    prev_miss = None
    for tag, acc, miss, wrong, fp, n_miss in stages:
        delta = "" if prev_miss is None else f"  (Δ漏涂顶点 {n_miss - prev_miss:+,})"
        print(f"  {tag:<16} {100*acc:8.2f}% {100*miss:7.2f}% {100*wrong:7.2f}% "
              f"{100*fp:7.2f}% {n_miss:>10,}{delta}")
        prev_miss = n_miss

    # 最终逐类召回（漏涂按牙分布）
    print("\n  最终逐类召回（<0.9 才列出）:")
    for c in range(1, 15):
        m = raw_cls == c
        if m.sum() == 0:
            continue
        rec = float((vl[m] == c).mean())
        miss_c = int((m & (vl == 0)).sum())
        if rec < 0.9:
            print(f"    class {c:2d}: 召回 {rec:.3f}  漏涂顶点 {miss_c}  "
                  f"(该类共 {int(m.sum())})")


if __name__ == "__main__":
    main()
