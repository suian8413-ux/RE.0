# -*- coding: utf-8 -*-
"""诊断：逐例打印「真值缺牙位」的证据与命中规则，定位 R5 不触发的原因。"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from missing.pipeline import AnalysisInput, run_analysis  # noqa: E402


def main() -> int:
    payload = json.load(open(os.path.join(
        ROOT, "ai_iteration_dental", "fixtures", "missing_gt.json"),
        encoding="utf-8"))
    cases = [c for c in payload["cases"] if "skip" not in c]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    for case in cases[:limit]:
        raw = os.path.join(ROOT, "data", "raw", "train", case["jaw"],
                           f"{case['case']}.obj")
        inp = AnalysisInput(sample_id=case["case"], jaw=case["jaw"],
                            tooth_centroids={int(k): v for k, v in
                                             case["centroids"].items()},
                            raw_mesh_path=raw if os.path.isfile(raw) else None)
        rep = run_analysis(inp)
        present = set(case["present_fdis"])
        print(f"\n=== {case['case']} present={sorted(present)}")
        for f in rep["findings"]:
            if f["fdi"] in present or f["state"] in ("PRESENT", "UNSUPPORTED"):
                continue
            ev = ", ".join(f"{e['kind']}={e['value']:.2f}" for e in f["evidence"])
            print(f"  fdi={f['fdi']:>2} state={f['state']:<20} rule={f['rule']:<3} "
                  f"conf={f['confidence']:.2f} | {ev}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
