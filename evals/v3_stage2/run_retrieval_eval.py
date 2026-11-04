# -*- coding: utf-8 -*-
"""V3.0 阶段二：检索能力测试 runner（纯检索层，无 VLM）。

评分：search_expanded top5 命中任一 gold_paths = 1，否则 0。
输出逐题结果与分维度得分。用法：
  D:/RE.0_vlm_spike/.venv/Scripts/python.exe evals/v3_stage2/run_retrieval_eval.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

TESTSET = Path(__file__).resolve().parent / "testset_retrieval.json"
OUT = ROOT / "docs" / "notes" / "v3_stage2_retrieval_results.json"


def main() -> None:
    from src.agent.rag.index import default_index_path
    from src.agent.rag.retriever import RagRetriever

    data = json.loads(TESTSET.read_text(encoding="utf-8"))
    retriever = RagRetriever.load(default_index_path(ROOT))
    rows, t0 = [], time.time()
    for item in data["items"]:
        hits = retriever.search_expanded(item["q"], top_k=5)
        hit_paths = [h["path"] for h in hits]
        gold = item["gold_paths"]
        score = 1.0 if any(g in hit_paths for g in gold) else 0.0
        rank = next((i + 1 for i, h in enumerate(hits)
                     if h["path"] in gold), None)
        rows.append({"id": item["id"], "cat": item["cat"],
                     "q": item["q"], "score": score, "rank": rank,
                     "hit": hit_paths[:3]})
        print(f"[{item['id']}] score={score} rank={rank}")
    by_cat: dict[str, dict] = {}
    for r in rows:
        c = by_cat.setdefault(r["cat"], {"n": 0, "score": 0.0})
        c["n"] += 1
        c["score"] += r["score"]
    summary = {c: {"n": v["n"], "score": round(v["score"] / v["n"], 4)}
               for c, v in by_cat.items()}
    summary["overall"] = {"n": len(rows),
                          "score": round(sum(r["score"] for r in rows)
                                         / len(rows), 4)}
    result = {"created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "index_docs": len(retriever.documents),
              "elapsed_s": round(time.time() - t0, 1),
              "summary": summary, "detail": rows}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print("summary:", json.dumps(summary, ensure_ascii=False))
    print(f"saved -> {OUT}")


if __name__ == "__main__":
    main()
