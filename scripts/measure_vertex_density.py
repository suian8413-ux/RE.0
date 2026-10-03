"""设计点 1 测量：每颗牙顶点密度（单位表面积顶点数）是否均衡。

最近顶点归属规则的偏置风险：顶点更密的牙在争议带里天然占优。
统计每颗牙的 顶点数/表面积 与接触带（离异牙 < 1.2 PITCH）顶点密度，
跨牙 max/min 比 < 2 视为无偏置，可直接用朴素 KDTree 规则。

运行: python scripts/measure_vertex_density.py --cases 5 --jaw lower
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
    DEFAULT_MAX_DIST_PITCHES,
    PITCH,
    get_fdi_map,
)
from preprocess.mesh_loader import load_mesh_as_arrays  # noqa: E402
from preprocess.normalization import normalize_and_align  # noqa: E402
from utils.paths import (  # noqa: E402
    ANNOTATIONS_LOWER_DIR,
    ANNOTATIONS_UPPER_DIR,
    TRAIN_RAW_LOWER_DIR,
    TRAIN_RAW_UPPER_DIR,
)


def measure_case(obj_path, json_path, jaw):
    verts, faces = load_mesh_as_arrays(obj_path)
    verts, faces = normalize_and_align(verts, faces, jaw=jaw)

    with open(json_path, "r", encoding="utf-8") as f:
        raw = np.asarray(json.load(f)["labels"], dtype=np.int64)
    raw = np.where(np.isin(raw, [38, 48]), 0, raw)

    fdi_map = get_fdi_map(jaw)
    max_dist = DEFAULT_MAX_DIST_PITCHES * PITCH

    # 面表面积：三个顶点同属一颗牙才计入该牙
    tri = verts[faces]
    area = 0.5 * np.linalg.norm(
        np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    face_lab = raw[faces]

    rows = {}
    tooth_verts = {}
    for fdi_id in fdi_map:
        mask = (raw == fdi_id)
        if mask.sum() == 0:
            continue
        tooth_verts[fdi_id] = verts[mask]
        same = (face_lab == fdi_id).all(axis=1)
        rows[fdi_id] = {"n": int(mask.sum()), "area": float(area[same].sum())}

    # 接触带：离任一异牙顶点 < max_dist 的顶点；带内密度 = 带内顶点 / 带内表面积
    fdis = sorted(tooth_verts)
    from scipy.spatial import cKDTree
    for f in fdis:
        others = np.vstack([tooth_verts[g] for g in fdis if g != f])
        tree_o = cKDTree(others)
        d, _ = tree_o.query(tooth_verts[f], k=1)
        band = d < max_dist
        rows[f]["band_n"] = int(band.sum())
        # 带内面：面心离异牙 < max_dist
        cent = tri.mean(axis=1)
        dc, _ = tree_o.query(cent, k=1)
        band_face = dc < max_dist
        rows[f]["band_area"] = float(area[band_face & (face_lab == f).all(axis=1)].sum())

    # 相邻牙对两侧的带内密度比——真正决定最近顶点归属偏置的量
    # 密度 = 带内顶点数 / 带内表面积（面心离对面牙 < max_dist 的面）
    pairs = []
    cent = tri.mean(axis=1)
    for i, f in enumerate(fdis):
        for g in fdis[i + 1:]:
            tree_g = cKDTree(tooth_verts[g])
            tree_f = cKDTree(tooth_verts[f])
            dg, _ = tree_g.query(tooth_verts[f], k=1)
            df, _ = tree_f.query(tooth_verts[g], k=1)
            nf, ng = int((dg < max_dist).sum()), int((df < max_dist).sum())
            if nf < 5 or ng < 5:
                continue  # 接触太少，不构成争议带
            dcent_g, _ = tree_g.query(cent, k=1)
            dcent_f, _ = tree_f.query(cent, k=1)
            area_fg = float(area[(dcent_g < max_dist) & (face_lab == f).all(axis=1)].sum())
            area_gf = float(area[(dcent_f < max_dist) & (face_lab == g).all(axis=1)].sum())
            dens_f = nf / max(area_fg, 1e-9)
            dens_g = ng / max(area_gf, 1e-9)
            pairs.append((f, g, nf, ng, dens_f, dens_g))
    rows["_pairs"] = pairs
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=5)
    ap.add_argument("--jaw", type=str, default="lower", choices=["lower", "upper"])
    args = ap.parse_args()

    raw_dir = TRAIN_RAW_LOWER_DIR if args.jaw == "lower" else TRAIN_RAW_UPPER_DIR
    anno_dir = ANNOTATIONS_LOWER_DIR if args.jaw == "lower" else ANNOTATIONS_UPPER_DIR

    objs = sorted(glob.glob(os.path.join(raw_dir, f"*_{args.jaw}.obj")))[: args.cases]
    case_ratios = []
    print(f"{'case':<12} {'FDI':>4} {'verts':>7} {'area':>8} {'dens':>7} {'band_v':>7}")
    for obj_path in objs:
        base = os.path.splitext(os.path.basename(obj_path))[0]
        json_path = os.path.join(anno_dir, base + ".json")
        if not os.path.isfile(json_path):
            continue
        rows = measure_case(obj_path, json_path, args.jaw)
        pairs = rows.pop("_pairs")
        dens_list, pair_ratios = [], []
        for fdi, r in sorted(rows.items()):
            dens = r["n"] / max(r["area"], 1e-9)
            dens_list.append(dens)
            print(f"{base[:12]:<12} {fdi:>4} {r['n']:>7} {r['area']:>8.3f} "
                  f"{dens:>7.2f} {r['band_n']:>7}")
        for f, g, nf, ng, df, dg in pairs:
            ratio = max(df, dg) / max(min(df, dg), 1e-9)
            pair_ratios.append(ratio)
            h_lo = 1.0 / np.sqrt(max(df, dg)) / PITCH          # 密侧间距 (PITCH)
            h_hi = 1.0 / np.sqrt(min(df, dg)) / PITCH          # 稀侧间距 (PITCH)
            shift = 0.5 * (h_hi - h_lo)                        # 缝偏移 (PITCH)
            print(f"{base[:12]:<12} pair {f}-{g}: band_v {nf} vs {ng}  "
                  f"dens_ratio={ratio:.2f}  缝偏移≈{shift:.2f} PITCH")
        if len(dens_list) >= 2:
            case_ratios.append((base, dens_list, pair_ratios or [1.0]))

    # 偏置只发生在同一病例内竞争同一体素的牙之间 -> 按病例内比值判定
    print("\n===== 同一病例内 每牙密度 max/min（决定偏置的量）=====")
    worst = 0.0
    for case, dens_list, band_list in case_ratios:
        r1 = max(dens_list) / min(dens_list)
        r2 = max(band_list) if band_list else 1.0
        worst = max(worst, r1, r2)
        print(f"{case[:12]:<12} 全表面密度 max/min={r1:5.2f}   相邻对带内最坏比={r2:5.2f}")
    print(f"\n跨病例最坏比值: {worst:.2f}")
    # 密度失衡 -> 缝偏移估计：采样间距 h=1/sqrt(dens)，
    # 最近顶点规则的缝相对几何中面偏移约 (h_稀 - h_密)/2
    print("（偏置后果换算：缝偏移 ≈ (h_稀-h_密)/2，h=1/sqrt(密度)；见各 pair 的 PITCH 数）")
    print("结论:", "病例内密度均衡(<2)，可直接用朴素最近顶点规则" if worst < 2
          else "密度比 >=2，但若缝偏移 << 1 PITCH 仍可用朴素规则（见 pair 明细）")


if __name__ == "__main__":
    main()
