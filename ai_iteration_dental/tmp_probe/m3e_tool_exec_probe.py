# -*- coding: utf-8 -*-
"""M3-E 探针 2：现有只读医学工具的**真实执行**证据（不写业务数据）。

只调用 READ/pure 工具；不调用任何需确认工具；不产生新产物。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from src.agent.tools.protocol import ToolCallRequest
    from src.agent.tools.unified import UnifiedToolService
    from src.agent.tools.v5_registry import build_v5_registry

    service = UnifiedToolService(build_v5_registry(ROOT))
    out: dict = {"calls": []}

    cases = [
        ("dental_case_pipeline", {"sample_id": "00OMSZGW_upper",
                                  "include_findings": False}),
        ("restoration_status", {"sample_id": "00OMSZGW_upper"}),
        ("verify_sample_artifacts", {"sample_id": "00OMSZGW_upper"}),
        ("get_viewport_manifest", {"sample_id": "00OMSZGW_upper"}),
    ]
    for tool_id, args in cases:
        started = time.perf_counter()
        res = service.call(ToolCallRequest(tool_id=tool_id, arguments=args,
                                           caller="m3e_probe"))
        ms = (time.perf_counter() - started) * 1000
        data = res.data if isinstance(res.data, dict) else {}
        out["calls"].append({
            "tool_id": tool_id,
            "ok": res.ok,
            "error_code": res.error_code,
            "error_message": (res.error_message or "")[:300],
            "duration_ms": round(ms, 1),
            "status": res.status,
            "warnings": res.warnings,
            "keys": sorted(data.keys())[:20],
            "sample_id": data.get("sample_id"),
            "tooth_count": data.get("tooth_count"),
            "missing_summary": data.get("missing_summary"),
            "gaps_n": len(data.get("gaps") or []),
            "plans_n": len(data.get("restoration_plans") or []),
            "ui_link": data.get("ui_link"),
            "report_keys": sorted((data.get("reports") or [{}])[0].keys())
            if data.get("reports") else None,
        })
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
