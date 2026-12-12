"""从隔离预置产物生成 M1 前端可加载的 viewport manifest，并留下完整证据。

运行： <venv-python> m2_isolated/tests/build_viewport_manifest.py
输出： m2_isolated/assets/viewport_manifest.json
       m2_isolated/logs/viewport_manifest_build.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.imaging.adapter import ImagingAdapter  # noqa: E402

DB = ISO / "db" / "m2_test.sqlite3"
OUT = ISO / "assets" / "viewport_manifest.json"
LOG = ISO / "logs"


def main() -> int:
    adapter = ImagingAdapter(ISO, DB)
    adapter.store.clear()
    result = adapter.process_sample(
        "m2_synthetic_ok", ISO / "inputs" / "synthetic_arch.stl")

    evidence = {
        "status": result.status,
        "sample_id": result.sample_id,
        "sample_kind": result.sample_kind,
        "jaw": result.jaw,
        "mode": result.mode,
        "warnings": result.warnings,
        "diagnostics": result.diagnostics,
        "qc_summary": result.viewport_manifest.get("qc_summary") if result.viewport_manifest else None,
        "artifact_count": len(result.artifacts),
        "qc_report_count": len(result.qc_reports),
        "consistency": result.consistency,
        "viewport_manifest": result.viewport_manifest,
        "dental_semantics": "NOT_VERIFIED",
        "statement": "预置产物由合成几何构成；FDI 标签仅用于契约验证，不代表真实牙颌分割结果。",
    }
    (LOG / "viewport_manifest_build.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": result.status,
        "objects": len(result.viewport_manifest["objects"]) if result.viewport_manifest else 0,
        "qc_summary": evidence["qc_summary"],
        "diagnostics": result.diagnostics,
    }, ensure_ascii=False, indent=2))

    if result.status != "success" or not result.viewport_manifest:
        print("[FAIL] 适配处理失败，不写出前端 manifest（不伪造成功）")
        return 1
    OUT.write_text(json.dumps(result.viewport_manifest, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"[OK] 写出 {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
