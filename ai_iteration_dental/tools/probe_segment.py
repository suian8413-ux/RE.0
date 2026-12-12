# -*- coding: utf-8 -*-
"""真实全链路探针：分割 → 导出 → 缺牙 → 修复 → 碰撞，输出分段耗时 JSON。

    set RE0_DATA_ROOT=D:\RE.0\ai_iteration_dental\tmp_probe
    python ai_iteration_dental/tools/probe_segment.py <mesh> [jaw]
"""
from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for p in (ROOT, os.path.join(ROOT, "src")):
    if p not in sys.path:
        sys.path.insert(0, p)


def main() -> int:
    mesh = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, "data", "raw", "train", "lower", "C3TQ47Z0_lower.obj")
    jaw = sys.argv[2] if len(sys.argv) > 2 else "lower"

    from services.dental_chain import run_full_chain

    t0 = time.perf_counter()
    report = run_full_chain(mesh, jaw_type=jaw,
                            base_name=os.path.basename(mesh))
    wall = round((time.perf_counter() - t0) * 1000, 1)

    payload = {
        "mesh": mesh,
        "jaw": jaw,
        "wall_ms": wall,
        "ok": report.get("ok"),
        "error_code": report.get("error_code"),
        "sample_id": report.get("sample_id"),
        "teeth": len(report.get("teeth") or []),
        "timings": report.get("timings"),
        "total_ms": (report.get("timings") or {}).get("total_ms"),
        "missing_state_counts": ((report.get("missing") or {}).get("summary")
                                 or {}).get("state_counts"),
        "span_summary": (report.get("missing") or {}).get("span_summary"),
        "planned_crowns": (report.get("restoration") or {}).get("planned_crowns"),
        "collision_rate": (report.get("restoration") or {}).get("collision_rate"),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
