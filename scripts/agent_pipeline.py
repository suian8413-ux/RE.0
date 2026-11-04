# -*- coding: utf-8 -*-
"""阶段八：RE.0 专业 AI 助手生产链路（端到端）。

流程：
  query
    → AgentRouter（阶段五：三层分类）
        ├─ ambiguous        → 返回候选，请用户澄清
        ├─ skill            → 调度 Skill（阶段三）→ ToolRegistry（阶段一：
        │                     权限/确认/审计）→ 结构化结果
        └─ unknown/retrieved → 只读检索回退 + RAG 文档检索（阶段二）
                              → 4B 合成自然语言回答（带 来源: path）

用法：
  D:/RE.0_vlm_spike/.venv/Scripts/python.exe scripts/agent_pipeline.py "查询"
  D:/RE.0_vlm_spike/.venv/Scripts/python.exe scripts/agent_pipeline.py            # 交互 REPL
  可选：--adapter models/sft/lora_v1   --no-vlm   --confirm
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

RAG_SYSTEM = (
    "你是 RE.0 项目（齿科 3D 牙齿网格分割系统）的助手。"
    "仅依据给定项目文档片段回答用户问题；片段之外的信息不要使用，"
    "不要编造文件名、路径或数字。回答末尾单独一行输出：\n来源: <文件路径>"
)


class AssistantPipeline:
    """Router + RAG + 4B 合成的端到端助手。VLM 惰性加载。"""

    def __init__(self, adapter: str | None = None,
                 enable_vlm: bool = True) -> None:
        from src.agent.router.router import AgentRouter
        self.router = AgentRouter(ROOT)
        self.adapter = adapter
        self.enable_vlm = enable_vlm
        self._client = None
        self._retriever = None

    # ── 惰性资源 ─────────────────────────────────────────

    @property
    def client(self):
        if not self.enable_vlm:
            return None
        if self._client is None:
            from src.agent.vlm.qwen2vl import Qwen2VLClient
            self._client = Qwen2VLClient()
            if self.adapter:
                from peft import PeftModel
                self._client.model = PeftModel.from_pretrained(
                    self._client.model, self.adapter)
                self._client.model.eval()
        return self._client

    @property
    def retriever(self):
        if self._retriever is None:
            from src.agent.rag.index import (
                build_index, default_index_path, index_is_stale)
            from src.agent.rag.retriever import RagRetriever
            index_path = default_index_path(ROOT)
            if index_is_stale(index_path, ROOT):
                build_index(ROOT, index_path)
            self._retriever = RagRetriever.load(index_path)
        return self._retriever

    # ── 主入口 ───────────────────────────────────────────

    def answer(self, query: str) -> dict:
        t0 = time.time()
        result = self.router.route(query)
        out: dict = {"query": query, "status": result.status,
                     "steps": result.steps, "evidence": result.evidence}

        if result.status == "ambiguous":
            out["needs_clarification"] = True
            out["reply"] = (
                "这个问题可能有多种理解，请确认您想要：\n" + "\n".join(
                    f"- {c['skill']}" for c in
                    result.classification.candidates))
            ref = self._answer_with_rag(query)
            out["reply"] += f"\n\n（供参考，项目文档相关说明：）\n{ref}"

        elif result.status in ("completed", "needs_confirmation",
                               "blocked", "failed", "cancelled"):
            out["reply"] = self._format_skill(result)

        elif result.status == "retrieved":
            out["reply"] = self._answer_with_rag(query)

        out["elapsed_s"] = round(time.time() - t0, 1)
        return out

    # ── 分支格式化 ────────────────────────────────────────

    def _format_skill(self, result) -> str:
        lines = [result.summary()]
        d = result.dispatch
        if d and d.result is not None:
            for step in d.result.steps:
                flag = "ok" if step.ok else "FAIL"
                lines.append(f"  · [{flag}] {step.step}: {step.detail}")
            data = d.result.data
            if isinstance(data, dict) and data.get("error"):
                lines.append(f"  错误：{data['error']}")
        if result.status == "blocked":
            lines.append(f"  缺少输入：{result.evidence}")
        elif result.status == "needs_confirmation":
            lines.append("  该操作需要您确认后才会执行（--confirm 跳过）")
        if result.evidence and result.status == "completed":
            lines.append("  证据：" + "；".join(result.evidence[:5]))
        return "\n".join(lines)

    def _answer_with_rag(self, query: str) -> str:
        hits = self.retriever.search(query, top_k=3)
        if not hits:
            return ("项目文档检索未命中。可换个说法，"
                    "或使用明确的操作指令（如\"列出病例\"）。")
        if self.client is None:
            return "\n\n".join(
                f"【{h['path']} | {h['heading']}】\n{h['text'][:300]}"
                for h in hits)
        ctx = "\n\n".join(
            f"【片段{i+1} | {h['path']} | {h['heading']} | "
            f"lines {h['lines']}】\n{h['text']}"
            for i, h in enumerate(hits))
        msgs = [{"role": "system", "content": RAG_SYSTEM},
                {"role": "user", "content":
                    f"{ctx}\n\n问题：{query}"}]
        return self.client.generate(msgs, max_new_tokens=320,
                                    do_sample=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="*", help="一次性查询；留空进入 REPL")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--no-vlm", action="store_true",
                    help="不加载 4B，直接返回检索片段")
    ap.add_argument("--confirm", action="store_true")
    args = ap.parse_args()

    pipeline = AssistantPipeline(adapter=args.adapter,
                                 enable_vlm=not args.no_vlm)
    if args.query:
        out = pipeline.answer(" ".join(args.query))
        print(out["reply"])
        print(f"\n[{out['status']} | {out['elapsed_s']}s]")
        return
    print("RE.0 助手已就绪（exit / quit 退出）。")
    while True:
        try:
            q = input("你> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q or q.lower() in ("exit", "quit"):
            break
        out = pipeline.answer(q)
        print(out["reply"])
        print(f"[{out['status']} | {out['elapsed_s']}s]")


if __name__ == "__main__":
    main()
