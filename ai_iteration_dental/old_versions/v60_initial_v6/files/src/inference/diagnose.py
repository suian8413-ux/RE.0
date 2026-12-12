"""
预测质量诊断脚本。

接收一个样本的 voxel、label（可选）、pred，输出 5 项统计：
  1. 前景体素数（voxel / label / pred）
  2. 模型幻觉：pred 非零但 voxel=0 的体素数
  3. 每类连通域数量、最大/最小连通域体素数
  4. 每类 pred vs label IoU（需要 label）
  5. 每类 pred 空洞数量（binary_fill_holes 前后差值）

用法:
  python -m inference.diagnose --voxel path/to/voxel.npy --pred path/to/pred.npy [--label path/to/label.npy]

也可在代码中直接调用 diagnose(voxel, pred, label)。

文件路径: src/inference/diagnose.py
作用: 诊断推理质量，不修改任何现有代码
新增文件
"""

import os
import sys
import argparse

import numpy as np
from scipy import ndimage
from skimage.measure import label as sk_label

# -- path setup --
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)


# -- constants --
NUM_CLASSES = 15   # background(0) + 14 teeth(1..14)
GRID_SIZE = 128

# lower jaw: class_id -> FDI
CLASS_TO_FDI_LOWER = {
    1: 31, 2: 32, 3: 33, 4: 34, 5: 35, 6: 36, 7: 37,
    8: 41, 9: 42, 10: 43, 11: 44, 12: 45, 13: 46, 14: 47,
}

_CUBE3 = np.ones((3, 3, 3), dtype=bool)


# ===========================================================
#  core diagnostic function
# ===========================================================

def diagnose(voxel: np.ndarray, pred: np.ndarray, label: np.ndarray = None):
    """Run full diagnostic on one inference sample.

    Args:
        voxel: (128,128,128) uint8  input occupancy (1=filled, 0=empty)
        pred:  (128,128,128) int    model prediction (0=bg, 1..14=tooth)
        label: (128,128,128) int    ground-truth label (optional)

    Returns:
        dict with all diagnostic results
    """
    results = {}

    assert voxel.shape == pred.shape == (GRID_SIZE, GRID_SIZE, GRID_SIZE), \
        f"shape mismatch: voxel={voxel.shape}, pred={pred.shape}"
    if label is not None:
        assert label.shape == voxel.shape, \
            f"label shape mismatch: {label.shape}"

    # -- 1. foreground counts --
    voxel_fg = int((voxel > 0).sum())
    pred_fg = int((pred > 0).sum())
    label_fg = int((label > 0).sum()) if label is not None else None

    results["foreground"] = {
        "voxel": voxel_fg,
        "pred": pred_fg,
        "label": label_fg,
    }

    # -- 2. hallucination: pred!=0 but voxel==0 --
    halluc_mask = (pred > 0) & (voxel == 0)
    halluc_count = int(halluc_mask.sum())
    halluc_ratio = halluc_count / max(pred_fg, 1)

    results["hallucination"] = {
        "count": halluc_count,
        "ratio_of_pred_fg": round(halluc_ratio, 6),
    }

    # -- 3. per-class connected components --
    per_class_comp = {}
    for cls_id in range(1, NUM_CLASSES):
        cls_mask = (pred == cls_id)
        n_vox = int(cls_mask.sum())
        if n_vox == 0:
            per_class_comp[cls_id] = {
                "fdi": CLASS_TO_FDI_LOWER.get(cls_id, "?"),
                "voxels": 0, "components": 0,
                "max_size": 0, "min_size": 0,
                "halluc_in_voxel0": 0,
            }
            continue

        labeled_arr, num_comp = sk_label(cls_mask.astype(np.uint8), return_num=True)
        if num_comp == 0:
            comp_max = comp_min = 0
        else:
            comp_sizes = [(labeled_arr == rid).sum() for rid in range(1, num_comp + 1)]
            comp_max = int(max(comp_sizes))
            comp_min = int(min(comp_sizes))

        cls_halluc = int((cls_mask & (voxel == 0)).sum())

        per_class_comp[cls_id] = {
            "fdi": CLASS_TO_FDI_LOWER.get(cls_id, "?"),
            "voxels": n_vox,
            "components": num_comp,
            "max_size": comp_max,
            "min_size": comp_min,
            "halluc_in_voxel0": cls_halluc,
        }

    results["components"] = per_class_comp

    # -- 4. per-class IoU (requires label) --
    per_class_iou = {}
    if label is not None:
        for cls_id in range(1, NUM_CLASSES):
            pred_m = (pred == cls_id)
            label_m = (label == cls_id)
            inter = int((pred_m & label_m).sum())
            union = int((pred_m | label_m).sum())
            iou = inter / max(union, 1)
            per_class_iou[cls_id] = {
                "fdi": CLASS_TO_FDI_LOWER.get(cls_id, "?"),
                "intersection": inter,
                "union": union,
                "iou": round(iou, 6),
                "pred_only": int(pred_m.sum()) - inter,
                "label_only": int(label_m.sum()) - inter,
            }
    results["iou"] = per_class_iou

    # -- 5. per-class hole count --
    per_class_holes = {}
    for cls_id in range(1, NUM_CLASSES):
        cls_mask = (pred == cls_id).astype(np.uint8)
        n_vox = int(cls_mask.sum())
        if n_vox == 0:
            per_class_holes[cls_id] = {
                "fdi": CLASS_TO_FDI_LOWER.get(cls_id, "?"),
                "voxels": 0, "holes": 0,
            }
            continue

        filled = ndimage.binary_fill_holes(cls_mask).astype(np.uint8)
        hole_count = int(filled.sum()) - n_vox

        per_class_holes[cls_id] = {
            "fdi": CLASS_TO_FDI_LOWER.get(cls_id, "?"),
            "voxels": n_vox,
            "holes": hole_count,
        }
    results["holes"] = per_class_holes

    return results


# ===========================================================
#  formatted terminal output
# ===========================================================

def print_report(results: dict):
    """Pretty-print the diagnostic report."""

    sep = "=" * 64

    # -- 1. foreground --
    print(f"\n{sep}")
    print("[1] Foreground voxel counts")
    print(sep)
    fg = results["foreground"]
    print(f"  voxel (input) : {fg['voxel']:>10,}")
    print(f"  pred  (output): {fg['pred']:>10,}")
    if fg["label"] is not None:
        print(f"  label (truth) : {fg['label']:>10,}")
    else:
        print(f"  label (truth) : {'N/A':>10s}")

    # -- 2. hallucination --
    print(f"\n{sep}")
    print("[2] Hallucination (pred!=0 but voxel==0)")
    print(sep)
    h = results["hallucination"]
    print(f"  halluc voxels       : {h['count']:>10,}")
    print(f"  ratio of pred fg    : {h['ratio_of_pred_fg'] * 100:>9.2f}%")

    # -- 3. connected components --
    print(f"\n{sep}")
    print("[3] Per-class connected components")
    print(sep)
    hdr = (f"  {'Cls':>4s} {'FDI':>4s} {'Voxels':>8s} {'Comps':>6s} "
           f"{'Max':>8s} {'Min':>8s} {'Hal(v0)':>8s}")
    print(hdr)
    print(f"  {'----':>4s} {'---':>4s} {'------':>8s} {'-----':>6s} "
          f"{'---':>8s} {'---':>8s} {'-------':>8s}")
    for cls_id in range(1, NUM_CLASSES):
        c = results["components"][cls_id]
        if c["voxels"] == 0:
            continue
        print(f"  {cls_id:>4d} {c['fdi']:>4} {c['voxels']:>8,} {c['components']:>6d} "
              f"{c['max_size']:>8,} {c['min_size']:>8,} {c['halluc_in_voxel0']:>8,}")

    # -- 4. IoU --
    iou_data = results.get("iou", {})
    if iou_data:
        print(f"\n{sep}")
        print("[4] Per-class IoU (pred vs label)")
        print(sep)
        hdr = (f"  {'Cls':>4s} {'FDI':>4s} {'IoU':>7s} {'Inter':>8s} "
               f"{'Union':>8s} {'PdOnly':>8s} {'LblOnly':>8s}")
        print(hdr)
        print(f"  {'----':>4s} {'---':>4s} {'---':>7s} {'-----':>8s} "
              f"{'-----':>8s} {'------':>8s} {'-------':>8s}")
        for cls_id in range(1, NUM_CLASSES):
            i = iou_data[cls_id]
            if i["union"] == 0:
                continue
            print(f"  {cls_id:>4d} {i['fdi']:>4} {i['iou']:>7.4f} "
                  f"{i['intersection']:>8,} {i['union']:>8,} "
                  f"{i['pred_only']:>8,} {i['label_only']:>8,}")

    # -- 5. holes --
    print(f"\n{sep}")
    print("[5] Per-class holes (fill_holes diff)")
    print(sep)
    print(f"  {'Cls':>4s} {'FDI':>4s} {'Voxels':>8s} {'Holes':>8s}")
    print(f"  {'----':>4s} {'---':>4s} {'------':>8s} {'-----':>8s}")
    for cls_id in range(1, NUM_CLASSES):
        h = results["holes"][cls_id]
        if h["voxels"] == 0:
            continue
        print(f"  {cls_id:>4d} {h['fdi']:>4} {h['voxels']:>8,} {h['holes']:>8,}")

    # -- summary --
    print(f"\n{sep}")
    print("[SUMMARY]")
    print(sep)

    total_halluc = results["hallucination"]["count"]
    if total_halluc > 0:
        print(f"  [A] Hallucination: {total_halluc:,} voxels")
        print(f"      -> restrict_to_voxel(pred, voxel) can eliminate this")
    else:
        print(f"  [A] No hallucination")

    total_holes = sum(h["holes"] for h in results["holes"].values())
    if total_holes > 0:
        print(f"  [B] Holes: {total_holes:,} voxels total")
        print(f"      -> clean_prediction(pred) can fix this")
    else:
        print(f"  [B] No holes")

    frag_classes = [
        cls_id for cls_id in range(1, NUM_CLASSES)
        if results["components"][cls_id]["components"] > 1
    ]
    if frag_classes:
        fdis = [CLASS_TO_FDI_LOWER[c] for c in frag_classes]
        print(f"  [C] Fragmentation: {len(frag_classes)} classes with >1 component: {fdis}")
        print(f"      -> clean_prediction(pred, keep_largest=True) can fix this")
    else:
        print(f"  [C] No fragmentation")

    print()


# ===========================================================
#  CLI entry point
# ===========================================================

def main():
    parser = argparse.ArgumentParser(
        description="Diagnose prediction quality: voxel/pred/label statistics"
    )
    parser.add_argument("--voxel", required=True, help="voxel.npy path (128^3 uint8)")
    parser.add_argument("--pred", required=True, help="pred.npy path (128^3 int)")
    parser.add_argument("--label", default=None, help="label.npy path (128^3 int, optional)")
    args = parser.parse_args()

    print(f"[load] voxel: {args.voxel}")
    voxel = np.load(args.voxel).astype(np.uint8)
    print(f"  shape={voxel.shape}, dtype={voxel.dtype}, "
          f"nonzero={int((voxel > 0).sum()):,}")

    print(f"[load] pred: {args.pred}")
    pred = np.load(args.pred).astype(np.int64)
    print(f"  shape={pred.shape}, dtype={pred.dtype}, "
          f"classes={sorted(np.unique(pred).tolist())}")

    label = None
    if args.label:
        print(f"[load] label: {args.label}")
        label = np.load(args.label).astype(np.int64)
        print(f"  shape={label.shape}, dtype={label.dtype}, "
              f"classes={sorted(np.unique(label).tolist())}")

    print("\nRunning diagnostics...")
    results = diagnose(voxel, pred, label)
    print_report(results)


if __name__ == "__main__":
    main()
