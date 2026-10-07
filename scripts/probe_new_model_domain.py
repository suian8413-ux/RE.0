"""判定新权重吃的是「切割后的牙冠域」还是「未切割的全牙弓」。

只读诊断：不修改管线、不动 Flask。用当前代码现场重算两种预处理，
各跑一次模型，对同口径 GT 算逐类 Dice，看哪边高。

对照:
  A = 切割(标注锚定, 与 batch_preprocess 同款) → 归一化 → 体素化(floor)
  B = 不切割 → 归一化 → 体素化(floor)          （当前推理 preprocess_mesh 的口径）

用法: python scripts/probe_new_model_domain.py [样本名 ...]
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "src", _ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from preprocess.mesh_loader import load_mesh_as_arrays          # noqa: E402
from preprocess.normalization import normalize_and_align        # noqa: E402
from preprocess.synth_crown_only import trim_crown_only         # noqa: E402
from preprocess.voxelizer import GRID_SIZE, voxelize            # noqa: E402
from preprocess.label_parser import parse_labels                # noqa: E402
from inference.predictor import load_model, run_inference       # noqa: E402
from preprocess.curvature import build_model_input              # noqa: E402

RAW = _ROOT / "data/raw/train/lower"
ANNO = _ROOT / "data/annotations/lower"


def dice_per_class(pred, gt):
    ds, hit = [], []
    for c in range(1, 15):
        p, t = pred == c, gt == c
        if t.sum() == 0 and p.sum() == 0:
            continue
        d = 2.0 * float((p & t).sum()) / max(int(p.sum() + t.sum()), 1)
        ds.append(d)
        if t.sum() > 0:
            hit.append((c, d, int(t.sum()), int(p.sum())))
    return (float(np.mean(ds)) if ds else 0.0), hit


def run_case(model, device, tag, base, cut):
    obj = RAW / f"{base}_lower.obj"
    js = ANNO / f"{base}_lower.json"
    verts, faces = load_mesh_as_arrays(str(obj))
    labels_cut = None
    note = "未切割"
    if cut:
        raw = np.asarray(json.load(open(js, encoding="utf-8"))["labels"], np.int64)
        verts, faces, labels_cut, _used, tinfo = trim_crown_only(verts, faces, raw)
        note = f"切割保留 {tinfo['frac']:.0%}"
    vn, fn = normalize_and_align(verts, faces, jaw="lower")
    vox = voxelize(vn, fn, grid_size=GRID_SIZE)
    gt = parse_labels(vn, fn, str(js), grid_size=GRID_SIZE, jaw="lower",
                      max_dist_pitches=None, rule="nearest", raw_labels=labels_cut)
    t0 = time.time()
    pred, _ = run_inference(model, build_model_input(vox, vn, fn), device)
    d, hit = dice_per_class(pred, gt)
    print(f"\n──── {base}  输入={tag}（{note}）")
    print(f"   体素前景 {float((vox>0).mean()):.4f}   GT前景 {float((gt>0).mean()):.4f}"
          f"   预测前景 {float((pred>0).mean()):.4f}")
    print(f"   预测类别 {sorted(set(np.unique(pred).tolist()))}")
    print(f"   >>> 逐类均值 Dice = {d:.3f}   （推理 {time.time()-t0:.1f}s）")
    for c, dd, nt, np_ in hit:
        print(f"       class {c:2d}: dice={dd:.3f}  GT={nt:6d}  pred={np_:6d}")
    return vox


def run_case_production(model, device, base):
    """C 臂：走生产函数 prepare_crown_input（应与 A 臂逐位一致）。"""
    from inference.predictor import prepare_crown_input

    obj = RAW / f"{base}_lower.obj"
    js = ANNO / f"{base}_lower.json"
    vox, verts_cut, faces_cut, vn, cut_info = prepare_crown_input(
        str(obj), "lower", base_name=obj.name)

    raw = np.asarray(json.load(open(js, encoding="utf-8"))["labels"], np.int64)
    v0, f0 = load_mesh_as_arrays(str(obj))
    _v, _f, labels_cut, _u, _ti = trim_crown_only(v0, f0, raw)
    gt = parse_labels(vn, np.asarray(faces_cut, np.int64), str(js),
                      grid_size=GRID_SIZE, jaw="lower", max_dist_pitches=None,
                      rule="nearest", raw_labels=labels_cut)
    pred, _ = run_inference(model, vox, device)
    d, _hit = dice_per_class(pred, gt)
    print(f"\n──── {base}  输入=C 生产函数 prepare_crown_input"
          f"（{cut_info['anchor']}，保留 {cut_info['kept_frac']:.0%}）")
    print(f"   体素前景 {float((vox>0).mean()):.4f}   预测前景 {float((pred>0).mean()):.4f}")
    print(f"   >>> 逐类均值 Dice = {d:.3f}")
    return vox


def main():
    bases = sys.argv[1:] or ["01343APK_lower"]
    model, device = load_model("lower")
    print(f"模型 device={device}  样本={bases}")
    for base in bases:
        base = base.replace("_lower", "")
        vox_a = None
        for tag, cut in (("A 牙冠域切割", True), ("B 未切割", False)):
            try:
                vox = run_case(model, device, tag, base, cut)
                if cut:
                    vox_a = vox
            except Exception as e:  # noqa: BLE001
                print(f"\n──── {base} {tag}: 失败 {type(e).__name__}: {e}")
        try:
            vox_c = run_case_production(model, device, base)
            if vox_a is not None:
                same = np.array_equal(vox_a, vox_c)
                print(f"   >>> 与 A 臂体素逐位一致: {same}"
                      f"{'' if same else '  ← 生产函数与训练口径不一致！'}")
        except Exception as e:  # noqa: BLE001
            print(f"\n──── {base} C 生产函数: 失败 {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
