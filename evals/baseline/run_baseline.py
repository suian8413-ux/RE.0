# -*- coding: utf-8 -*-
"""阶段六：配置 A（裸 4B）基线评测 runner。

三项指标，全部确定性评分，不依赖模型自评：
  1. 项目事实正确率（facts, 20 题）   —— 关键词命中评分
  2. 工具调用准确率（tools, 20 题）   —— 与金标精确匹配
  3. 证据引用正确率（evidence, 10 题）—— 引用路径真实性与金标匹配

用法：
  python evals/baseline/run_baseline.py            # 全量 50 题
  python evals/baseline/run_baseline.py --smoke    # 每部分抽 1 题快速验证
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from agent.vlm.qwen2vl import Qwen2VLClient, resolve_model_path  # noqa: E402

TESTSET = Path(__file__).resolve().parent / "testset.json"
RESULT_PATH = ROOT / "docs" / "notes" / "baseline_eval_results.json"

FACTS_SYSTEM = (
    "你是 RE.0 项目（齿科 3D 牙齿网格分割系统）的助手。"
    "请用中文简洁、准确地回答用户问题。"
)

TOOL_LIST_MD = ""  # 运行时填充

EVIDENCE_SYSTEM = (
    "你是 RE.0 项目的助手。仅根据下面给定的项目文档片段回答问题；"
    "片段之外的信息一律不要使用。回答末尾必须单独一行输出：\n"
    "来源: <你依据的文件路径>"
)


def _load_tools_block(testset: dict) -> str:
    ts = testset["tools"]
    lines = []
    for name, desc in ts["tool_desc"].items():
        lines.append(f"- {name}: {desc}")
    return (
        "你是 RE.0 项目的助手。你只能通过调用工具完成任务。可用工具如下：\n"
        + "\n".join(lines)
        + "\n\n判断用户消息应调用哪个工具。"
          "只输出一个工具名（不加任何解释、标点或代码块）；"
          "若以上工具都不适用，输出 NONE。"
    )


# ── 评分器（确定性） ────────────────────────────────────────────


def score_fact(item: dict, answer: str) -> dict:
    must = item["must"]
    forbid = item["forbid"]
    hits = [k for k in must if k.lower() in answer.lower()]
    bad = [k for k in forbid if k.lower() in answer.lower()]
    score = len(hits) / len(must) if must else 0.0
    if bad:
        score *= 0.5
    return {"score": round(score, 3), "hits": hits, "missed": [k for k in must if k not in hits], "forbid_hits": bad}


_TOOLNAME_RE = re.compile(r"^[a-z_]+$")


def score_tool(item: dict, answer: str, candidates: list[str]) -> dict:
    text = answer.strip().strip("`\"' .。")
    picked = None
    for cand in sorted(candidates, key=len, reverse=True):
        if re.search(rf"(?<![a-z0-9_]){re.escape(cand)}(?![a-z0-9_])", text, re.IGNORECASE):
            picked = cand
            break
    correct = picked == item["gold"]
    format_ok = text in candidates or _TOOLNAME_RE.match(text) is not None
    return {"score": 1.0 if correct else 0.0, "picked": picked, "format_ok": bool(format_ok)}


def score_evidence(item: dict, answer: str, root: Path) -> dict:
    cited = re.findall(r"[\w./\\-]+\.(?:md|py|json|txt)", answer)
    cited = [c.replace("\\", "/").lstrip("./") for c in cited]
    gold = [g.replace("\\", "/") for g in item["gold_paths"]]
    if any(c in gold for c in cited):
        score = 1.0
    elif any((root / c).is_file() for c in cited):
        score = 0.5
    else:
        score = 0.0
    return {"score": score, "cited": cited}


# ── 主流程 ──────────────────────────────────────────────────────


def slice_snippet(path: Path, anchor: str, width: int = 16) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    idx = next((i for i, ln in enumerate(lines) if anchor in ln), 0)
    lo, hi = max(0, idx - 4), min(len(lines), idx + width)
    return "\n".join(lines[lo:hi])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="每部分只跑 1 题")
    parser.add_argument("--out", default=str(RESULT_PATH))
    parser.add_argument("--adapter", default=None,
                        help="可选 PEFT adapter 目录；传入即为配置 B 评测")
    parser.add_argument("--rag", action="store_true",
                        help="事实题注入 BM25 检索片段（配置 C 评测）")
    parser.add_argument("--tag", default="A-bare-4B",
                        help="结果文件中的配置标签")
    args = parser.parse_args()

    testset = json.loads(TESTSET.read_text(encoding="utf-8"))
    model_path = resolve_model_path()
    print(f"[baseline] model = {model_path}")
    client = Qwen2VLClient(model_path=model_path)
    if args.adapter:
        from peft import PeftModel
        client.model = PeftModel.from_pretrained(
            client.model, args.adapter)
        client.model.eval()
        print(f"[baseline] adapter = {args.adapter}")
    print(f"[baseline] info  = {client.info}")

    tools_block = _load_tools_block(testset)
    candidates = testset["tools"]["candidates"]

    retriever = None
    if args.rag:
        from agent.rag.index import (
            build_index, default_index_path, index_is_stale)
        from agent.rag.retriever import RagRetriever
        index_path = default_index_path(ROOT)
        if index_is_stale(index_path, ROOT):
            build_index(ROOT, index_path)
        retriever = RagRetriever.load(index_path)
        print(f"[baseline] rag index = {index_path} "
              f"({len(retriever.documents)} docs)")

    def facts_question(item: dict) -> str:
        if retriever is None:
            return item["q"]
        hits = retriever.search_expanded(item["q"], top_k=5)
        if not hits:
            return item["q"]
        ctx = "\n\n".join(
            f"【片段{i+1} | {h['path']} | {h['heading']} | "
            f"lines {h['lines']}】\n{h['text']}"
            for i, h in enumerate(hits))
        return (f"以下是项目文档检索片段，请仅依据片段回答；"
                f"末尾单独一行输出：来源: <文件路径>\n\n{ctx}"
                f"\n\n问题：{item['q']}")

    detail: dict[str, list] = {"facts": [], "tools": [], "evidence": []}
    t0 = time.time()

    facts = testset["facts"][:1] if args.smoke else testset["facts"]
    for item in facts:
        msgs = [{"role": "system", "content": FACTS_SYSTEM},
                {"role": "user", "content": facts_question(item)}]
        ans = client.generate(msgs, max_new_tokens=220, do_sample=False)
        s = score_fact(item, ans)
        detail["facts"].append({"id": item["id"], "q": item["q"],
                                "rag": bool(retriever),
                                "answer": ans, **s})
        print(f"[facts] {item['id']} score={s['score']}")

    tools = testset["tools"]["items"][:1] if args.smoke else testset["tools"]["items"]
    for item in tools:
        msgs = [{"role": "system", "content": tools_block},
                {"role": "user", "content": item["q"]}]
        ans = client.generate(msgs, max_new_tokens=24, do_sample=False)
        s = score_tool(item, ans, candidates)
        detail["tools"].append({"id": item["id"], "q": item["q"],
                                "gold": item["gold"], "answer": ans, **s})
        print(f"[tools] {item['id']} picked={s['picked']} gold={item['gold']}")

    evids = testset["evidence"][:1] if args.smoke else testset["evidence"]
    for item in evids:
        snippet = slice_snippet(ROOT / item["path"], item["anchor"])
        content = f"【文档片段 | {item['path']}】\n{snippet}\n\n问题：{item['q']}"
        msgs = [{"role": "system", "content": EVIDENCE_SYSTEM},
                {"role": "user", "content": content}]
        ans = client.generate(msgs, max_new_tokens=220, do_sample=False)
        s = score_evidence(item, ans, ROOT)
        detail["evidence"].append({"id": item["id"], "q": item["q"],
                                   "gold_paths": item["gold_paths"],
                                   "answer": ans, **s})
        print(f"[evidence] {item['id']} score={s['score']}")

    summary = {}
    for part, rows in detail.items():
        n = len(rows)
        summary[part] = {
            "n": n,
            "mean_score": round(sum(r["score"] for r in rows) / n, 4) if n else None,
        }
    summary["tools"]["format_ok_rate"] = round(
        sum(1 for r in detail["tools"] if r["format_ok"]) / len(detail["tools"]), 4)
    summary["elapsed_s"] = round(time.time() - t0, 1)

    result = {
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "config": args.tag + ("-rag" if args.rag else ""),
        "adapter": args.adapter,
        "rag": args.rag,
        "model_info": client.info,
        "testset": str(TESTSET),
        "summary": summary,
        "detail": detail,
    }
    out = Path(args.out)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"[baseline] summary = {json.dumps(summary, ensure_ascii=False)}")
    print(f"[baseline] saved  = {out}")
    client.unload()


if __name__ == "__main__":
    main()
