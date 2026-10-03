"""用修复后的 floor 重映射为指定病例生成全分辨率体素（诊断/复验用）。

用法: python scripts/make_floor_voxel.py --cases 01M0RWA6 01328DDN --jaw lower
输出: data/processed/_diag/<case>_<jaw>_voxel_floor.npy
"""
import argparse
import os
import sys

import numpy as np

_THIS = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_THIS)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import trimesh  # noqa: E402
from scipy import ndimage  # noqa: E402

from preprocess.mesh_loader import load_mesh_as_arrays  # noqa: E402
from preprocess.normalization import normalize_and_align  # noqa: E402
from preprocess.voxelizer import (  # noqa: E402
    GRID_SIZE,
    MIN_BOUND,
    PITCH,
    _fill_3axis,
)


def voxelize_floor(verts, faces):
    mesh = trimesh.Trimesh(vertices=np.asarray(verts, np.float64),
                           faces=np.asarray(faces, np.int32), process=False)
    vg = mesh.voxelized(pitch=PITCH)
    s = _fill_3axis(np.asarray(vg.matrix, bool))
    s = ndimage.binary_closing(s, structure=np.ones((3, 3, 3)))
    s = ndimage.binary_fill_holes(s)
    idx = np.argwhere(s == 1)
    origin = np.asarray(vg.bounds[0], np.float64)
    world = origin + (idx.astype(np.float64) + 0.5) * PITCH
    final = np.floor((world - MIN_BOUND) / PITCH).astype(np.int64)
    valid = np.all((final >= 0) & (final < GRID_SIZE), axis=1)
    final = final[valid]
    out = np.zeros((GRID_SIZE,) * 3, np.uint8)
    out[final[:, 0], final[:, 1], final[:, 2]] = 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", nargs="+", required=True)
    ap.add_argument("--jaw", default="lower")
    args = ap.parse_args()

    out_dir = os.path.join(_ROOT, "data", "processed", "_diag")
    os.makedirs(out_dir, exist_ok=True)
    for case in args.cases:
        obj = os.path.join(_ROOT, "data", "raw", "train", args.jaw,
                           f"{case}_{args.jaw}.obj")
        vr, fr = load_mesh_as_arrays(obj)
        vn, fn = normalize_and_align(vr, fr, jaw=args.jaw)
        v = voxelize_floor(vn, fn)
        out = os.path.join(out_dir, f"{case}_{args.jaw}_voxel_floor.npy")
        np.save(out, v)
        print(f"{case}: fg={int(v.sum())} saved {out}", flush=True)


if __name__ == "__main__":
    main()
