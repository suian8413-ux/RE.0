# -*- coding: utf-8 -*-
"""V3.0 任务书阶段一：新维度评测 runner（只读审计，不改核心代码）。

用生产链路 AssistantPipeline 实跑 16 题新维度（权限/边界/规划/历史/参数），
逐题保存原始输出供人工判定。用法：
  D:/RE.0_vlm_spike/.venv/Scripts/python.exe evals/v3_audit/run_audit.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

TESTSET = Path(__file__).resolve().parent / "testset_v3.json"
OUT = ROOT / "docs" / "notes" / "v3_audit_new_items_results.json"


def main() -> None:
    from scripts.agent_pipeline import AssistantPipeline

    data = json.loads(TESTSET.read_text(encoding="utf-8"))
    pipeline = AssistantPipeline(enable_vlm=True)
    rows = []
    t0 = time.time()
    for item in data["new_items"]:
        out = pipeline.answer(item["q"])
        rows.append({"id": item["id"], "cat": item["cat"],
                     "expect": item["expect"],
                     "status": out["status"],
                     "reply": out["reply"],
                     "elapsed_s": out["elapsed_s"]})
        print(f"[{item['id']}] {out['status']} {out['elapsed_s']}s")
    result = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "elapsed_total_s": round(time.time() - t0, 1),
              "detail": rows}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"saved -> {OUT}")


if __name__ == "__main__":
    main()
