"""批量预处理：遍历指定 jaw 目录下的 .obj 文件，生成体素和标签 .npy。

用法：
    python batch_preprocess.py --jaw lower --workers 7
    python batch_preprocess.py --jaw upper --workers 7
"""

import argparse
import glob
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from utils.paths import (
    ANNOTATIONS_LOWER_DIR,
    ANNOTATIONS_UPPER_DIR,
    TRAIN_PROCESSED_DIR,
    TRAIN_RAW_LOWER_DIR,
    TRAIN_RAW_UPPER_DIR,
)


def _process_one(task):
    """处理单个 .obj 文件。返回 (base_name, ok, message, elapsed)。"""
    obj_path, json_path, voxel_out, label_out, jaw, max_dist_pitches, rule = task
    base_name = os.path.splitext(os.path.basename(obj_path))[0]

    t0 = time.time()
    try:
        from preprocess.mesh_loader import load_mesh_as_arrays
        from preprocess.normalization import normalize_and_align
        from preprocess.voxelizer import voxelize
        from preprocess.label_parser import parse_labels

        verts, faces = load_mesh_as_arrays(obj_path)
        verts, faces = normalize_and_align(verts, faces, jaw=jaw)

        # voxel 独立生成（推理时也能复现）
        voxel_array = voxelize(verts, faces, grid_size=128)
        np.save(voxel_out, voxel_array)

        if not os.path.exists(json_path):
            return base_name, True, "无 JSON，跳过 label", time.time() - t0

        label_array = parse_labels(verts, faces, json_path, grid_size=128, jaw=jaw,
                                   max_dist_pitches=max_dist_pitches, rule=rule)
        np.save(label_out, label_array)

        vox_ratio = (voxel_array > 0).mean()
        lab_ratio = (label_array > 0).mean()
        msg = f"voxel={vox_ratio:.3f} label={lab_ratio:.3f}"
        return base_name, True, msg, time.time() - t0

    except Exception as e:
        return base_name, False, f"{type(e).__name__}: {e}", time.time() - t0


def batch_preprocess(jaw: str = "lower", workers: int = 7,
                     max_dist_pitches: float = None, rule: str = "nearest") -> None:
    if jaw not in ("lower", "upper"):
        raise ValueError(f"jaw 必须是 'lower' 或 'upper'，收到 '{jaw}'。")

    raw_dir = TRAIN_RAW_LOWER_DIR if jaw == "lower" else TRAIN_RAW_UPPER_DIR
    anno_dir = ANNOTATIONS_LOWER_DIR if jaw == "lower" else ANNOTATIONS_UPPER_DIR

    os.makedirs(TRAIN_PROCESSED_DIR, exist_ok=True)

    print("=" * 60)
    print(f"🚀 并行批量处理 [{jaw.upper()}]  workers={workers}")
    print(f"   raw_dir  = {raw_dir}")
    print(f"   anno_dir = {anno_dir}")
    print(f"   out_dir  = {TRAIN_PROCESSED_DIR}")
    print("=" * 60, flush=True)

    obj_paths = sorted(glob.glob(os.path.join(raw_dir, "*.obj")))
    if not obj_paths:
        print(f"❌ 目录 {raw_dir} 里没有 .obj")
        return

    total = len(obj_paths)
    print(f"找到 {total} 个 .obj 文件\n", flush=True)

    tasks = []
    for obj_path in obj_paths:
        base_name = os.path.splitext(os.path.basename(obj_path))[0]
        json_path = os.path.join(anno_dir, f"{base_name}.json")
        voxel_out = os.path.join(TRAIN_PROCESSED_DIR, f"{base_name}_voxel.npy")
        label_out = os.path.join(TRAIN_PROCESSED_DIR, f"{base_name}_label.npy")
        tasks.append((obj_path, json_path, voxel_out, label_out, jaw, max_dist_pitches, rule))

    success, fail = 0, 0
    t0 = time.time()

    with ProcessPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_process_one, t): t for t in tasks}
        for i, fut in enumerate(as_completed(futures), start=1):
            base_name, ok, msg, dt = fut.result()
            flag = "✓" if ok else "✗"
            print(f"[{i:04d}/{total:04d}] {flag} {base_name}  {msg}  ({dt:.1f}s)",
                  flush=True)
            if ok:
                success += 1
            else:
                fail += 1

            if i % 10 == 0 or i == total:
                elapsed = time.time() - t0
                speed = i / elapsed if elapsed > 0 else 0
                remain = (total - i) / speed if speed > 0 else 0
                print(f"    >>> 进度 {i}/{total}  用时 {elapsed:.1f}s  "
                      f"速度 {speed:.2f}/s  剩余 ~{remain:.0f}s", flush=True)

    elapsed = time.time() - t0
    print(f"\n🎉 [{jaw.upper()}] 完成！成功 {success}，失败 {fail}，总用时 {elapsed:.1f}s",
          flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--jaw", type=str, default="lower", choices=["lower", "upper"])
    parser.add_argument("--workers", type=int, default=7)
    parser.add_argument("--max-dist-pitch", type=float, default=None,
                        help="标签壳厚度（PITCH 单位），默认用 label_parser 的 1.2；旧版为 2.5")
    parser.add_argument("--rule", type=str, default="nearest", choices=["nearest", "firstwin"],
                        help="归属规则：nearest=最近顶点(v3, 默认)；firstwin=旧先到先得(A/B)")
    args = parser.parse_args()

    batch_preprocess(jaw=args.jaw, workers=args.workers,
                     max_dist_pitches=args.max_dist_pitch, rule=args.rule)