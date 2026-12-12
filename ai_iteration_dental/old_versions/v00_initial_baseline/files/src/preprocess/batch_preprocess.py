"""批量预处理：遍历指定 jaw 目录下的 .obj 文件，生成体素 / 标签 / 凹度通道 .npy。

产出（每例三个文件，缺一不可）：
    <id>_voxel.npy  二值占据栅格          uint8    (128³)  —— 模型输入通道 0
    <id>_label.npy  逐体素类别（1..14）  int64    (128³)  —— 监督目标
    <id>_curv.npy   逐体素凹度（0..1）   float16  (128³)  —— 模型输入通道 1
凹度通道定义见 src/preprocess/curvature.py（训练/推理唯一定义处）。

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
    """处理单个 .obj 文件（默认先做牙冠域切割，再归一化/体素化/生成标签）。

    切割（2026-10-05 集成）：用同名标注锚定，在最低牙齿顶点下方切掉牙龈/封底，
    输出 12.stl 式牙冠域对象；标注子集化后直接传给 parse_labels，不落临时文件。
    切割失败（标注异常等）视为该例失败，避免混入与其余病例不同形态的数据。
    返回 (base_name, ok, message, elapsed)。
    """
    (obj_path, json_path, voxel_out, label_out, curv_out, jaw, max_dist_pitches,
     rule, trim_crown) = task
    base_name = os.path.splitext(os.path.basename(obj_path))[0]

    t0 = time.time()
    try:
        import json as _json

        from preprocess.mesh_loader import load_mesh_as_arrays
        from preprocess.normalization import normalize_and_align
        from preprocess.voxelizer import voxelize
        from preprocess.label_parser import parse_labels
        from preprocess.synth_crown_only import trim_crown_only
        from preprocess.curvature import concavity_volume

        verts, faces = load_mesh_as_arrays(obj_path)

        labels_cut = None
        trim_note = "未切割"
        if trim_crown:
            if not os.path.exists(json_path):
                trim_note = "未切割(无JSON)"
            else:
                with open(json_path, "r", encoding="utf-8") as fh:
                    raw_labels = np.asarray(_json.load(fh)["labels"], dtype=np.int64)
                verts, faces, labels_cut, _used, tinfo = trim_crown_only(
                    verts, faces, raw_labels)
                trim_note = f"切割保留{tinfo['frac']:.0%}"

        verts, faces = normalize_and_align(verts, faces, jaw=jaw)

        # voxel 独立生成（推理时也能复现）
        voxel_array = voxelize(verts, faces, grid_size=128)
        np.save(voxel_out, voxel_array)

        # 凹度通道（2026-10-07）：与 voxel 同网格同归一化，必须先于任何焊接/
        # 重排计算。float16 存盘（值域 0..1，精度足够）省一半磁盘。
        curv = concavity_volume(verts, faces)
        np.save(curv_out, curv.astype(np.float16))
        curv_hi = float((curv > 0.5).mean())

        if not os.path.exists(json_path):
            return (base_name, True,
                    f"无 JSON，跳过 label ({trim_note})", time.time() - t0)

        label_array = parse_labels(verts, faces, json_path, grid_size=128, jaw=jaw,
                                   max_dist_pitches=max_dist_pitches, rule=rule,
                                   raw_labels=labels_cut)
        np.save(label_out, label_array)

        vox_ratio = (voxel_array > 0).mean()
        lab_ratio = (label_array > 0).mean()
        msg = (f"voxel={vox_ratio:.3f} label={lab_ratio:.3f} curv>{0.5}={curv_hi:.5f} "
               f"({trim_note})")
        return base_name, True, msg, time.time() - t0

    except Exception as e:
        return base_name, False, f"{type(e).__name__}: {e}", time.time() - t0


def batch_preprocess(jaw: str = "lower", workers: int = 7,
                     max_dist_pitches: float = None, rule: str = "nearest",
                     trim_crown: bool = True) -> None:
    if jaw not in ("lower", "upper"):
        raise ValueError(f"jaw 必须是 'lower' 或 'upper'，收到 '{jaw}'。")

    raw_dir = TRAIN_RAW_LOWER_DIR if jaw == "lower" else TRAIN_RAW_UPPER_DIR
    anno_dir = ANNOTATIONS_LOWER_DIR if jaw == "lower" else ANNOTATIONS_UPPER_DIR

    os.makedirs(TRAIN_PROCESSED_DIR, exist_ok=True)

    print("=" * 60)
    print(f"🚀 并行批量处理 [{jaw.upper()}]  workers={workers}")
    print(f"   牙冠域切割: {'开（12.stl 式，标注锚定）' if trim_crown else '关'}")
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
        curv_out = os.path.join(TRAIN_PROCESSED_DIR, f"{base_name}_curv.npy")
        tasks.append((obj_path, json_path, voxel_out, label_out, curv_out, jaw,
                      max_dist_pitches, rule, trim_crown))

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
    parser.add_argument("--no-trim-crown", action="store_true",
                        help="关闭牙冠域切割（默认开启：预处理时先切成 12.stl 式牙冠域）")
    args = parser.parse_args()

    batch_preprocess(jaw=args.jaw, workers=args.workers,
                     max_dist_pitches=args.max_dist_pitch, rule=args.rule,
                     trim_crown=not args.no_trim_crown)