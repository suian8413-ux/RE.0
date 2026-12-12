# -*- coding: utf-8 -*-
"""对比两版单牙导出产物的网格质量（碎片 / 退化面 / 颈缘锯齿度）。

    python ai_iteration_dental/tools/compare_export_quality.py <dirA> <dirB>
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from inference.mesh_quality import mesh_topology  # noqa: E402
from inference.predictor import weld_mesh_vertices  # noqa: E402


def evaluate(directory: str) -> dict:
    import trimesh

    teeth = []
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".stl"):
            continue
        mesh = trimesh.load(os.path.join(directory, fname), process=False)
        v, f = np.asarray(mesh.vertices), np.asarray(mesh.faces)
        vw, fw, _e, _i = weld_mesh_vertices(v, f)
        topo = mesh_topology(np.asarray(vw), np.asarray(fw))
        teeth.append({"tooth": fname, **topo.to_dict()})
    frag = sum(max(0, t["components"] - 1) for t in teeth)
    rough = [t["cervical_roughness_deg"] for t in teeth
             if t["cervical_roughness_deg"] is not None]
    return {
        "dir": directory,
        "teeth": len(teeth),
        "isolated_fragments": frag,
        "degenerate_faces": sum(t["degenerate_faces"] for t in teeth),
        "nonmanifold_edges": sum(t["nonmanifold_edges"] for t in teeth),
        "watertight_teeth": sum(1 for t in teeth if t["watertight"]),
        "roughness_mean_deg": round(float(np.mean(rough)), 3) if rough else None,
        "roughness_max_deg": round(float(np.max(rough)), 3) if rough else None,
        "faces_total": sum(t["faces"] for t in teeth),
        "per_tooth": teeth,
    }


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    a = evaluate(sys.argv[1])
    b = evaluate(sys.argv[2])
    print(json.dumps({
        "before": {k: v for k, v in a.items() if k != "per_tooth"},
        "after": {k: v for k, v in b.items() if k != "per_tooth"},
        "delta": {
            "isolated_fragments": (b["isolated_fragments"]
                                   - a["isolated_fragments"]),
            "degenerate_faces": (b["degenerate_faces"]
                                 - a["degenerate_faces"]),
            "roughness_mean_deg": (
                None if a["roughness_mean_deg"] is None
                or b["roughness_mean_deg"] is None
                else round(b["roughness_mean_deg"] - a["roughness_mean_deg"], 3)),
            "faces_total": b["faces_total"] - a["faces_total"],
        },
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
