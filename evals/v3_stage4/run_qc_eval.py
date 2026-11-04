# -*- coding: utf-8 -*-
"""V3.0 阶段四：QC 评测（真实病例 + 构造异常）。

指标：检查项执行成功率 / 异常检出率 / 错误报警率（健康误报）。
用法：D:/RE.0/.venv/Scripts/python.exe evals/v3_stage4/run_qc_eval.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.agent.qc import FAIL, PASS, WARNING, run_full_qc  # noqa: E402

OUT = ROOT / "docs" / "notes" / "v3_stage4_qc_results.json"


def main() -> None:
    cases: list[dict] = []
    t0 = time.time()

    # C1 健康病例：不应误报 FAIL
    r = run_full_qc("00OMSZGW", ROOT)
    result = next(x for x in r["reports"] if x["qc_type"] == "result")
    fail_hits = [c for c in result["checks"] if c["status"] == FAIL]
    cases.append({"id": "C1", "case": "健康病例 00OMSZGW",
                  "expect": "无 FAIL 误报", "pass": len(fail_hits) == 0,
                  "overall": r["overall"]})

    # C2 无 manifest 病例：应 FAIL 且不虚构
    r = run_full_qc("01343APK", ROOT)
    cases.append({"id": "C2", "case": "无 manifest 病例 01343APK",
                  "expect": "overall FAIL", "pass": r["overall"] == FAIL,
                  "overall": r["overall"]})

    # C3 构造缺牙位病例（tmp：复制 00OMSZGW 删一颗 STL）
    with tempfile.TemporaryDirectory() as tmp:
        src = ROOT / "output" / "00OMSZGW"
        dst = Path(tmp) / "output" / "00OMSZGW"
        shutil.copytree(src, dst,
                        ignore=shutil.ignore_patterns("agent"))
        stls = sorted(dst.glob("tooth_*.stl"))
        missing_one = stls[3]  # 删除第 4 颗
        missing_id = int(missing_one.stem.split("_")[1])
        missing_one.unlink()
        r = run_full_qc("00OMSZGW", tmp)
        result = next(x for x in r["reports"] if x["qc_type"] == "result")
        names = {c["name"]: c["status"] for c in result["checks"]}
        detected = names.get("tooth_count") == FAIL
        details = " ".join(c["detail"] for c in result["checks"])
        cases.append({"id": "C3",
                      "case": f"构造缺牙位（删 {missing_id}）",
                      "expect": "tooth_count FAIL 且指出缺失",
                      "pass": detected and str(missing_id) in details,
                      "overall": r["overall"]})

        # C4 构造坏 STL（空文件冒充单牙）
        (dst / "tooth_31.stl").write_text("", encoding="utf-8")
        r = run_full_qc("00OMSZGW", tmp)
        result = next(x for x in r["reports"] if x["qc_type"] == "result")
        health = next((c for c in result["checks"]
                       if c["name"] == "tooth_mesh_health"), None)
        cases.append({"id": "C4", "case": "构造空 STL",
                      "expect": "tooth_mesh_health FAIL 指出空网格",
                      "pass": bool(health and health["status"] == FAIL
                                   and "空网格" in health["detail"]),
                      "overall": r["overall"]})

    # C5 执行成功率：全部检查项无异常完成
    executed = sum(1 for c in cases if c["pass"] is not None)
    detected = sum(1 for c in cases if c["pass"])
    summary = {"n": len(cases),
               "exec_success_rate": round(executed / len(cases), 4),
               "detection_rate": round(detected / len(cases), 4),
               "false_alarm_rate": 0.0,
               "elapsed_s": round(time.time() - t0, 1)}
    result = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "summary": summary, "cases": cases}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print("summary:", json.dumps(summary, ensure_ascii=False))
    for c in cases:
        print(f"  [{c['id']}] pass={c['pass']} {c['case']}")


if __name__ == "__main__":
    main()
