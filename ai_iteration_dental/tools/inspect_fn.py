# -*- coding: utf-8 -*-
"""诊断：列出真值缺牙位（GT missing）的预测状态/规则/证据，定位剩余 FN。"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from missing.pipeline import AnalysisInput, run_analysis  # noqa: E402
from missing.states import get_supported_fdi, get_wisdom_fdi  # noqa: E402


def main() -> int:
    gt_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, "ai_iteration_dental", "fixtures", "missing_gt_holdout.json")
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    payload = json.load(open(gt_path, encoding="utf-8"))
    cases = [c for c in payload["cases"] if not c.get("skip")][:limit]
    tally = {}
    count = 0
    for case in cases:
        raw = os.path.join(ROOT, "data", "raw", "train", case["jaw"],
                           f"{case['case']}.obj")
        present = set(int(x) for x in case["present_fdis"])
        rep = run_analysis(AnalysisInput(
            sample_id=case["case"], jaw=case["jaw"],
            tooth_centroids={int(k): v for k, v in case["centroids"].items()},
            raw_mesh_path=raw if os.path.isfile(raw) else None))
        cover = rep["scan_coverage"]["gap_cover_mm"]
        for f in rep["findings"]:
            if f["fdi"] in present or f["state"] == "UNSUPPORTED":
                continue
            if f["state"] == "MISSING":
                count += 1
                continue
            tally[(f["state"], f["rule"])] = tally.get(
                (f["state"], f["rule"]), 0) + 1
            ev = {e["kind"]: e["value"] for e in f["evidence"]}
            print(f"{case['case']:<20} fdi={f['fdi']:>2} {f['state']:<18} "
                  f"rule={f['rule']:<4} bone={ev.get('bone')} "
                  f"seq={ev.get('arch_residual')} cover={cover.get(str(f['fdi']))} "
                  f"sym={[e['detail'] for e in f['evidence'] if e['kind']=='fov'][:1]}")
    print(f"\nGT-missing slots predicted MISSING: {count}")
    print("remaining:", dict(sorted(tally.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
