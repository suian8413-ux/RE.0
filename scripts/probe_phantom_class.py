"""探针：class 4 巨型幻影块的空间位置，以及与网格表面的贴近程度。

只读。回答：幻影块是「远离网格的空域」还是「紧贴网格外表面」？
（决定 predict_single_enhanced 的 max_mesh_distance 过滤能否挡住它）
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "src", _ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from preprocess.mesh_loader import load_mesh_as_arrays      # noqa: E402
from preprocess.normalization import normalize_and_align    # noqa: E402
from preprocess.synth_crown_only import trim_crown_only     # noqa: E402
from preprocess.voxelizer import GRID_SIZE, PITCH, voxelize  # noqa: E402
from inference.predictor import load_model, run_inference   # noqa: E402
from preprocess.curvature import build_model_input          # noqa: E402

RAW = _ROOT / "data/raw/train/lower"
ANNO = _ROOT / "data/annotations/lower"


def main():
    base = (sys.argv[1] if len(sys.argv) > 1 else "013H3Y8H").replace("_lower", "")
    verts, faces = load_mesh_as_arrays(str(RAW / f"{base}_lower.obj"))
    raw = np.asarray(json.load(open(ANNO / f"{base}_lower.json", encoding="utf-8"))["labels"], np.int64)
    verts, faces, _lc, _u, _ti = trim_crown_only(verts, faces, raw)
    vn, fn = normalize_and_align(verts, faces, jaw="lower")
    vox = voxelize(vn, fn, grid_size=GRID_SIZE)

    model, device = load_model("lower")
    pred, _ = run_inference(model, build_model_input(vox, vn, fn), device)

    fg = vox > 0
    # 网格表面周围 1 体素带（顶点传播实际会采样到的范围）
    near = ndimage.binary_dilation(fg, np.ones((3, 3, 3)), iterations=1)
    classes, counts = np.unique(pred[fg], return_counts=True)
    print(f"\n【{base}】切割后前景体素 {int(fg.sum()):,}")
    print("  网格体素自身的预测类别分布:", dict(zip(classes.tolist(), counts.tolist())))
    for c in (4,):
        m = pred == c
        near_c = int((m & near).sum())
        print(f"  class {c}: 总体素 {int(m.sum()):,}（占立方体 {m.mean():.1%}）"
              f"  其中紧贴网格 1 体素带内 {near_c:,}（占该类 {near_c/max(int(m.sum()),1):.1%}）")
    idx = np.argwhere(fg)
    mi = np.argwhere(pred == 4)
    if len(mi):
        print(f"  网格前景 bbox: {idx.min(0).tolist()} → {idx.max(0).tolist()}")
        print(f"  幻影块 bbox:   {mi.min(0).tolist()} → {mi.max(0).tolist()}")
    # 前景表面顶点向外 1 层的预测（≈ 传播会取到的值）
    shell = near & ~fg
    cc, ncc = np.unique(pred[shell], return_counts=True)
    print("  网格外 1 体素带的预测分布:", dict(zip(cc.tolist(), ncc.tolist())))


if __name__ == "__main__":
    main()
