# -*- coding: utf-8 -*-
"""捕获重构前基线：Flask 路由契约 + 核心几何/决策函数黄金输出。

用途：重构阶段红线「FDI 标签和面片分类必须一致；几何坐标按明确容差比较；
API 契约保持兼容」的机械化对照物。

    python ai_iteration_dental/gates/capture_baseline.py --out ai_iteration_dental/fixtures/baseline_contract.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for p in (ROOT, os.path.join(ROOT, "src")):
    if p not in sys.path:
        sys.path.insert(0, p)


def _arr_digest(arr) -> dict:
    a = np.asarray(arr)
    if a.dtype.kind == "f":
        a = np.round(a, 6)
    payload = a.tobytes()
    return {"shape": list(a.shape), "dtype": str(np.asarray(arr).dtype),
            "sha256": hashlib.sha256(payload).hexdigest()}


def _two_blobs():
    verts, faces = [], []
    for bx in (0.0, 5.0):
        base = len(verts)
        for dz in (0.0, 1.0):
            for dy in (0.0, 1.0):
                for dx in (0.0, 1.0):
                    verts.append([bx + dx, dy, dz])
        v = lambda i, j, k: base + k * 4 + j * 2 + i  # noqa: E731
        quads = [
            ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)),
            ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),
            ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)),
            ((0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)),
            ((0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)),
            ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)),
        ]
        for a, b, c, d in quads:
            faces.append([v(*a), v(*b), v(*c)])
            faces.append([v(*a), v(*c), v(*d)])
    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    labels = np.zeros(len(verts), dtype=np.int64)
    labels[:8] = 1
    labels[8:] = 2
    return verts, faces, labels


def capture_routes(app) -> list[dict]:
    rows = []
    for rule in app.url_map.iter_rules():
        methods = sorted(m for m in rule.methods if m not in ("HEAD", "OPTIONS"))
        rows.append({"rule": str(rule), "methods": methods,
                     "endpoint": rule.endpoint})
    return sorted(rows, key=lambda r: (r["rule"], r["methods"]))


def capture_goldens() -> dict:
    from inference.predictor import (_boundary_loop_info,
                                     split_mesh_by_vertex_labels,
                                     weld_mesh_vertices)
    from missing.arch import match_slots, slot_table
    from missing.engine import SlotContext, decide_fdi
    from missing.mesh_evidence import _calibrate_depth, bone_evidence_for_gap
    from missing.pipeline import curve_point, fit_arch_curve_3d
    from missing.states import ToothEvidence

    out: dict = {}

    # ── 几何：切分 / 焊接 / 边界环 ──
    verts, faces, labels = _two_blobs()
    parts = split_mesh_by_vertex_labels(verts, faces, labels)
    out["split_two_blobs"] = {
        str(cls): {"verts": _arr_digest(v), "faces": _arr_digest(f)}
        for cls, (v, f) in sorted(parts.items())
    }
    vw, fw, _extras, inv = weld_mesh_vertices(verts, faces)
    out["weld_two_blobs"] = {"verts": _arr_digest(vw), "faces": _arr_digest(fw),
                             "inverse": _arr_digest(inv)}
    info = _boundary_loop_info(np.asarray(vw), np.asarray(fw))
    out["boundary_loop_two_blobs"] = {
        k: (sorted(v) if isinstance(v, list) else v)
        for k, v in info.items() if isinstance(v, (int, float, list, str))
    }

    # ── 缺牙决策表 R0-R8 ──
    tbl = slot_table("lower")
    cases = []

    def add(name, ctx, ev):
        r = decide_fdi(ctx, ev)
        cases.append({"name": name, "fdi": ctx.fdi, "state": r.finding.state.value,
                      "rule": r.rule,
                      "confidence": round(float(r.finding.confidence), 6),
                      "rationale_prefix": r.finding.rationale[:24],
                      "position": r.finding.position_estimate})

    add("R0_wisdom", SlotContext(fdi=38, jaw="lower"),
        [ToothEvidence("instance", 0.0, "t")])
    add("R1_out_of_scan", SlotContext(fdi=36, jaw="lower", out_of_scan=True),
        [ToothEvidence("instance", 0.0, "t")])
    add("R2_impacted", SlotContext(fdi=38, jaw="lower"),
        [ToothEvidence("impacted", 0.8, "t")])
    add("R3_present", SlotContext(fdi=36, jaw="lower", matched_candidate=object()),
        [ToothEvidence("instance", 0.95, "t")])
    add("R4_restoration", SlotContext(fdi=36, jaw="lower"),
        [ToothEvidence("instance", 0.0, "t"),
         ToothEvidence("restoration", 0.9, "t")])
    add("R5_missing", SlotContext(fdi=36, jaw="lower", symmetric_state="PRESENT",
                                 arch_t=tbl[36]),
        [ToothEvidence("instance", 0.0, "t"),
         ToothEvidence("bone", 0.15, "t"),
         ToothEvidence("arch_residual", 0.9, "t")])
    add("R6_continuous", SlotContext(fdi=36, jaw="lower", symmetric_state="PRESENT",
                                    neighbor_gaps=(35,), arch_t=tbl[36]),
        [ToothEvidence("instance", 0.0, "t"),
         ToothEvidence("bone", 0.15, "t"),
         ToothEvidence("arch_residual", 0.9, "t")])
    add("R6_terminal", SlotContext(fdi=37, jaw="lower", symmetric_state="PRESENT",
                                  arch_t=tbl[37]),
        [ToothEvidence("instance", 0.0, "t"),
         ToothEvidence("bone", 0.15, "t"),
         ToothEvidence("arch_residual", 0.9, "t")])
    add("R7_symmetric", SlotContext(fdi=36, jaw="lower", symmetric_state="MISSING",
                                   arch_t=tbl[36]),
        [ToothEvidence("instance", 0.0, "t"),
         ToothEvidence("bone", 0.15, "t"),
         ToothEvidence("arch_residual", 0.9, "t")])
    add("R8_undetermined", SlotContext(fdi=36, jaw="lower", arch_t=tbl[36]),
        [ToothEvidence("instance", 0.0, "t"),
         ToothEvidence("bone", 0.5, "t")])
    out["decide_fdi_cases"] = cases

    # ── 槽位匹配 ──
    from missing.arch import ToothCandidate
    cands = [ToothCandidate(arch_t=tbl[36], size=1.0, source="g"),
             ToothCandidate(arch_t=tbl[31], size=1.0, source="g"),
             ToothCandidate(arch_t=0.5, size=1.0, source="g")]
    matched, unmatched = match_slots(cands, slots=tbl)
    out["match_slots"] = {
        "matched": {str(k): {"arch_t": v.arch_t, "source": v.source}
                    for k, v in sorted(matched.items())},
        "unmatched": [{"arch_t": c.arch_t, "source": c.source} for c in unmatched],
    }

    # ── 弓曲线 ──
    centroids = {36: [10.0, 2.0, 0.0], 35: [7.0, 5.0, 0.0],
                 34: [4.0, 7.0, 0.0], 33: [1.0, 8.0, 0.0],
                 32: [-1.0, 8.0, 0.0], 31: [-3.0, 7.0, 0.0]}
    t_map = {f: tbl[f] for f in centroids}
    curve = fit_arch_curve_3d(centroids, t_map)
    out["arch_curve"] = {"fit": curve,
                         "points": [curve_point(curve, t)
                                    for t in (-0.9, -0.5, 0.0, 0.5, 0.9)]}

    # ── 骨证据标定 ──
    out["calibrate_depth"] = {str(d): _calibrate_depth(d)
                              for d in (0.0, 0.5, 1.0, 2.0, 3.0, 5.0)}
    ridge = {}
    for f in (31, 32, 33, 34, 35, 36):
        ridge[f"{tbl[f]:.4f}"] = {"max": 10.0, "med": 10.0, "p10": 9.0, "p90": 10.0}
    ridge[f"{tbl[36]:.4f}"] = {"max": 4.0, "med": 4.0, "p10": 3.0, "p90": 4.0}
    ev = bone_evidence_for_gap(36, ridge, [31, 32, 33, 34, 35], slots=tbl)
    out["bone_evidence_gap36"] = {"value": round(ev[0], 6) if ev else None,
                                  "detail_has_depth": bool(ev and "深度" in ev[1])}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(
        ROOT, "ai_iteration_dental", "fixtures", "baseline_contract.json"))
    args = ap.parse_args(argv)

    from src.server.app import app

    payload = {
        "captured_from": ROOT,
        "routes": capture_routes(app),
        "goldens": capture_goldens(),
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"[OK] 基线契约已写入 {args.out}")
    print(f"     routes={len(payload['routes'])} "
          f"golden_sections={len(payload['goldens'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
