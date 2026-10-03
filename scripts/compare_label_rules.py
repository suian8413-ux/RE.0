"""静态度量：firstwin vs nearest 两种标签归属规则的差异（重训前可看对错）。

对若干病例分别用两种规则生成 label 体素，报告：
  - 差异体素占比（应集中在 5~24% 接触壁争议带）
  - 逐类体素数变化（37/47 应从 36/46 找回约 5%）
  - 变化流向矩阵（哪颗牙还给哪颗牙）

运行: python scripts/compare_label_rules.py --cases 5 --jaw lower
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_THIS_DIR)
for _p in (_PROJECT_ROOT, os.path.join(_PROJECT_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from preprocess.label_parser import (  # noqa: E402
    CLASS_NAMES_LOWER,
    CLASS_NAMES_UPPER,
    get_fdi_map,
    voxelize_by_hull,
    voxelize_by_nearest_vertex,
)
from preprocess.mesh_loader import load_mesh_as_arrays  # noqa: E402
from preprocess.normalization import normalize_and_align  # noqa: E402
from utils.paths import (  # noqa: E402
    ANNOTATIONS_LOWER_DIR,
    ANNOTATIONS_UPPER_DIR,
    TRAIN_RAW_LOWER_DIR,
    TRAIN_RAW_UPPER_DIR,
)


def compare_case(obj_path, json_path, jaw):
    verts, faces = load_mesh_as_arrays(obj_path)
    verts, faces = normalize_and_align(verts, faces, jaw=jaw)

    with open(json_path, "r", encoding="utf-8") as f:
        raw = np.asarray(json.load(f)["labels"], dtype=np.int64)
    raw = np.where(np.isin(raw, [38, 48]), 0, raw)

    fdi_map = get_fdi_map(jaw)
    old = voxelize_by_hull(verts, raw, fdi_map)
    new = voxelize_by_nearest_vertex(verts, raw, fdi_map)
    return old, new


def report(old, new, class_names):
    n_fg = int(((old > 0) | (new > 0)).sum())
    diff = int((old != new).sum())
    print(f"  前景体素(并集) {n_fg}  差异 {diff} ({diff / max(n_fg, 1):.2%})")

    # 逐类体素数
    print(f"  {'类':<8} {'firstwin':>9} {'nearest':>9} {'Δ':>8} {'Δ%':>8}")
    for cls in range(1, 15):
        oc = int((old == cls).sum())
        nc = int((new == cls).sum())
        if oc == 0 and nc == 0:
            continue
        name = class_names.get(cls, str(cls))
        pct = (nc - oc) / oc * 100 if oc else float("inf")
        print(f"  FDI {name:<4} {oc:>9} {nc:>9} {nc - oc:>+8} {pct:>+7.1f}%")

    # 变化流向：old=A, new=B 的体素数（列前 15 条）
    trans = {}
    m = (old != new) & (old > 0) & (new > 0)
    for a, b in zip(old[m].tolist(), new[m].tolist()):
        trans[(a, b)] = trans.get((a, b), 0) + 1
    print("  流向（firstwin -> nearest，前 15 条）:")
    for (a, b), n in sorted(trans.items(), key=lambda kv: -kv[1])[:15]:
        na, nb = class_names.get(a, str(a)), class_names.get(b, str(b))
        print(f"    {na} -> {nb}: {n} ({n / max(n_fg, 1):.2%})")
    # 前景增减（含与背景的交换）
    gain = int(((old == 0) & (new > 0)).sum())
    loss = int(((old > 0) & (new == 0)).sum())
    print(f"  与背景交换: 0->fg {gain}  fg->0 {loss}（截断语义应严格相等）")
    return trans


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=5)
    ap.add_argument("--jaw", type=str, default="lower", choices=["lower", "upper"])
    args = ap.parse_args()

    raw_dir = TRAIN_RAW_LOWER_DIR if args.jaw == "lower" else TRAIN_RAW_UPPER_DIR
    anno_dir = ANNOTATIONS_LOWER_DIR if args.jaw == "lower" else ANNOTATIONS_UPPER_DIR
    class_names = CLASS_NAMES_LOWER if args.jaw == "lower" else CLASS_NAMES_UPPER

    objs = sorted(glob.glob(os.path.join(raw_dir, f"*_{args.jaw}.obj")))[: args.cases]
    agg_old = np.zeros(15, dtype=np.int64)
    agg_new = np.zeros(15, dtype=np.int64)
    agg_trans = {}
    agg_fg = agg_diff = 0
    for obj_path in objs:
        base = os.path.splitext(os.path.basename(obj_path))[0]
        json_path = os.path.join(anno_dir, base + ".json")
        if not os.path.isfile(json_path):
            continue
        print(f"\n===== {base} =====")
        old, new = compare_case(obj_path, json_path, args.jaw)
        trans = report(old, new, class_names)
        for k, v in trans.items():
            agg_trans[k] = agg_trans.get(k, 0) + v
        for cls in range(15):
            agg_old[cls] += int((old == cls).sum())
            agg_new[cls] += int((new == cls).sum())
        agg_fg += int(((old > 0) | (new > 0)).sum())
        agg_diff += int((old != new).sum())

    print(f"\n===== 汇总（{len(objs)} 例）=====")
    print(f"前景体素(并集) {agg_fg}  差异 {agg_diff} ({agg_diff / max(agg_fg, 1):.2%})")
    print(f"  {'类':<8} {'firstwin':>9} {'nearest':>9} {'Δ':>8} {'Δ%':>8}")
    for cls in range(1, 15):
        oc, nc = int(agg_old[cls]), int(agg_new[cls])
        if oc == 0 and nc == 0:
            continue
        name = class_names.get(cls, str(cls))
        pct = (nc - oc) / oc * 100 if oc else float("inf")
        print(f"  FDI {name:<4} {oc:>9} {nc:>9} {nc - oc:>+8} {pct:>+7.1f}%")
    print("  汇总流向（前 15 条）:")
    for (a, b), n in sorted(agg_trans.items(), key=lambda kv: -kv[1])[:15]:
        na, nb = class_names.get(a, str(a)), class_names.get(b, str(b))
        print(f"    {na} -> {nb}: {n} ({n / max(agg_fg, 1):.2%})")


if __name__ == "__main__":
    main()
