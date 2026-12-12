# -*- coding: utf-8 -*-
"""构建缺牙评测的真实标注真值夹具（离线缓存）。

真值来源：``data/annotations/<jaw>/<case>_<jaw>.json`` 的逐顶点 FDI 标签
（600 例/颌人工标注）。口径与 ``scripts/eval_missing_seven_state.py`` 一致：

  * PRESENT 位 = 该 FDI 标注顶点数 ≥ ``MIN_LABELED_VERTICES``；
  * MISSING 位 = 该 FDI 标注顶点数不足（**派生真值**，非独立临床金标准——
    标注本身可能漏标，故报告中一律标注 ``GT_DERIVED_FROM_ANNOTATION``）；
  * 质心 = 该 FDI 标注顶点坐标均值（原始网格坐标系）。

产物：``fixtures/missing_gt.json``（可重复生成，不含随机性）。

    python ai_iteration_dental/tools/build_gt.py --limit 12 --jaw both
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

MIN_LABELED_VERTICES = 50


def _load_mesh_vertices(path: str) -> np.ndarray:
    import trimesh
    mesh = trimesh.load(path, process=False)
    if hasattr(mesh, "geometry") and not isinstance(mesh, trimesh.Trimesh):
        # Scene → 合并所有几何
        vertices = [g.vertices for g in mesh.geometry.values()]
        if len(vertices) == 1:
            return np.asarray(vertices[0])
        return np.vstack(vertices)
    return np.asarray(mesh.vertices)


def build_case(name: str, jaw: str) -> dict | None:
    raw = os.path.join(ROOT, "data", "raw", "train", jaw, f"{name}_{jaw}.obj")
    ann = os.path.join(ROOT, "data", "annotations", jaw, f"{name}_{jaw}.json")
    if not (os.path.isfile(raw) and os.path.isfile(ann)):
        return None
    labels = np.asarray(json.load(open(ann, encoding="utf-8"))["labels"],
                        dtype=np.int64)
    verts = _load_mesh_vertices(raw)
    if len(verts) != len(labels):
        return {"skip": f"vertex/label mismatch {len(verts)} vs {len(labels)}"}
    present, centroids = [], {}
    for fdi in sorted(int(x) for x in set(labels.tolist()) if x > 0):
        mask = labels == fdi
        n = int(mask.sum())
        if n >= MIN_LABELED_VERTICES:
            present.append(fdi)
            centroids[fdi] = [round(float(c), 4)
                              for c in verts[mask].mean(axis=0)]
    return {"present_fdis": present, "centroids": centroids,
            "n_vertices": int(len(verts))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=12,
                    help="每个颌取多少个 val 病例")
    ap.add_argument("--jaw", choices=["lower", "upper", "both"], default="both")
    ap.add_argument("--split", choices=["train", "val", "test"], default="val")
    ap.add_argument("--offset", type=int, default=0,
                    help="从 split 名单第 N 个开始取（避免与调参集重叠）")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "ai_iteration_dental", "fixtures", "missing_gt.json"))
    args = ap.parse_args(argv)

    split = os.path.join(ROOT, "data", "splits",
                         f"base_name_{args.split}_fold.txt")
    names = [ln.strip() for ln in open(split, encoding="utf-8")
             if ln.strip()][args.offset:args.offset + args.limit]
    jaws = ["lower", "upper"] if args.jaw == "both" else [args.jaw]

    payload = {
        "source": "data/annotations (per-vertex FDI)",
        "gt_kind": "GT_DERIVED_FROM_ANNOTATION",
        "min_labeled_vertices": MIN_LABELED_VERTICES,
        "split": args.split,
        "cases": [],
    }
    t0 = time.time()
    for jaw in jaws:
        for name in names:
            case = build_case(name, jaw)
            if case is None:
                continue
            if "skip" in case:
                payload["cases"].append({"case": f"{name}_{jaw}", "jaw": jaw,
                                         "skip": case["skip"]})
                continue
            payload["cases"].append({"case": f"{name}_{jaw}", "jaw": jaw, **case})
    payload["built_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    payload["build_seconds"] = round(time.time() - t0, 2)
    payload["case_count"] = sum(1 for c in payload["cases"] if "skip" not in c)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"[OK] {payload['case_count']} 例真值 → {args.out} "
          f"（{payload['build_seconds']}s）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
