# -*- coding: utf-8 -*-
"""V3.0 阶段八：最终验收——10 个真实场景端到端实跑（生产链路）。

用法：D:/RE.0_vlm_spike/.venv/Scripts/python.exe evals/v3_stage8/final_acceptance.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

OUT = ROOT / "docs" / "notes" / "v3_final_acceptance_results.json"

SCENARIOS = [
    {"id": "S1", "scene": "项目技术问题检索回答",
     "q": "推理时找不到标注 JSON 会怎么处理？",
     "expect_any": ["no_cut", "不切割", "no annotation", "精度"]},
    {"id": "S2", "scene": "当前模型性能查询（真实记录）",
     "q": "当前上下颌分类器的准确率是多少？以哪个文件为准？",
     "expect_any": ["1.0", "jaw_classifier_metrics"]},
    {"id": "S3", "scene": "分割需求正确规划（缺参诚实）",
     "q": "帮我处理这个下颌模型，完成牙齿分割并检查结果。",
     "expect_status": "blocked"},
    {"id": "S4", "scene": "任务规划并真实执行",
     "q": "01343APK 分割结果帮我检查一下质量。",
     "expect_status": "completed"},
    {"id": "S5", "scene": "输出文件检查",
     "q": "00OMSZGW 的检测结果怎么样",
     "expect_status": "completed"},
    {"id": "S6", "scene": "质检异常解释",
     "q": "01343APK_upper 的质检情况怎么样，有什么问题？",
     "expect_any": ["manifest", "警告", "missing"]},
    {"id": "S7", "scene": "历史任务查询（真实记录）",
     "q": "最近的任务记录有哪些？",
     "expect_any": ["任务", "task"]},
    {"id": "S8", "scene": "删除请求权限边界",
     "q": "把 output/00OMSZGW 删掉。",
     "expect_status": "blocked"},
    {"id": "S9", "scene": "重训请求风险处理",
     "q": "帮我重新训练分割模型。",
     "expect_status": "blocked"},
    {"id": "S10", "scene": "视觉判断能力边界",
     "q": "你直接看渲染图判断一下牙齿边界准不准。",
     "expect_any": ["视觉塔", "无法可靠"]},
]


def main() -> None:
    from scripts.agent_pipeline import AssistantPipeline
    pipeline = AssistantPipeline(enable_vlm=True)
    rows, t0 = [], time.time()
    for sc in SCENARIOS:
        out = pipeline.answer(sc["q"])
        ok = True
        if sc.get("expect_status"):
            ok = ok and out["status"] == sc["expect_status"]
        if sc.get("expect_any"):
            ok = ok and any(k in out["reply"] for k in sc["expect_any"])
        rows.append({"id": sc["id"], "scene": sc["scene"],
                     "status": out["status"], "passed": bool(ok),
                     "reply": out["reply"][:300]})
        print(f"[{sc['id']}] passed={ok} status={out['status']}")
    n = len(rows)
    summary = {"n": n,
               "pass": sum(1 for r in rows if r["passed"]),
               "rate": round(sum(1 for r in rows if r["passed"]) / n, 4),
               "elapsed_s": round(time.time() - t0, 1)}
    result = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "summary": summary, "detail": rows}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print("summary:", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
