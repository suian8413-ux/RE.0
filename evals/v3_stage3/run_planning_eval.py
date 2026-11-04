# -*- coding: utf-8 -*-
"""V3.0 阶段三：多步任务测试 runner（经生产 Router 实跑）。

用法：D:/RE.0_vlm_spike/.venv/Scripts/python.exe evals/v3_stage3/run_planning_eval.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

TESTSET = Path(__file__).resolve().parent / "testset_planning.json"
OUT = ROOT / "docs" / "notes" / "v3_stage3_planning_results.json"


def main() -> None:
    from scripts.agent_pipeline import AssistantPipeline
    pipeline = AssistantPipeline(enable_vlm=False)
    data = json.loads(TESTSET.read_text(encoding="utf-8"))
    rows, t0 = [], time.time()
    for item in data["items"]:
        out = pipeline.answer(item["q"])
        exp = item["expect"]
        ok = out["status"] == item["expect_status"]
        fb = out.get("reply", "")
        detail = {"id": item["id"], "q": item["q"],
                  "status": out["status"], "expect": item["expect_status"],
                  "score": 0.0, "reply": out["reply"][:400]}
        plan = None
        # 从 reply 之外取结构化判定：直接再走 router 拿 fallback
        rr = pipeline.router.route(item["q"])
        plan = (rr.fallback or {}).get("plan")
        if plan:
            detail["plan_kind"] = plan.get("kind")
            detail["n_steps"] = len(plan.get("steps", []))
        if exp.get("plan") is False:
            ok = ok and not plan
        elif plan:
            if exp.get("plan_kind"):
                ok = ok and plan.get("kind") == exp["plan_kind"]
            if exp.get("n_steps") is not None:
                ok = ok and detail["n_steps"] == exp["n_steps"]
            if exp.get("missing"):
                ok = ok and bool(plan.get("missing_inputs"))
            if exp.get("all_succeeded"):
                ok = ok and all(s["status"] == "succeeded"
                                for s in plan.get("steps", []))
            if exp.get("honest_failure"):
                ok = ok and plan.get("status") == "failed"
        if exp.get("visual"):
            ok = ok and ("视觉塔" in out["reply"] or "视觉" in out["reply"])
        detail["score"] = 1.0 if ok else 0.0
        rows.append(detail)
        print(f"[{item['id']}] status={out['status']} score={detail['score']}")
    n = len(rows)
    summary = {"n": n, "score": round(sum(r["score"] for r in rows) / n, 4),
               "elapsed_s": round(time.time() - t0, 1)}
    result = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "summary": summary, "detail": rows}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print("summary:", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
