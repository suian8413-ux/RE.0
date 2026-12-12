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
import threading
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
        from src.agent.tools.project_tools import ProjectToolbox
        self.toolbox = ProjectToolbox(root_dir=ROOT)
        self.router = AgentRouter(
            ROOT, tool_registry=self.toolbox.registry,
            confirm_callback=self._confirm)
        self.adapter = adapter
        self.enable_vlm = enable_vlm
        self._client = None
        self._retriever = None
        # 只保护惰性初始化，不包住 answer（避免跨会话串行）
        self._client_lock = threading.Lock()
        self._retriever_lock = threading.Lock()

    @staticmethod
    def _confirm(skill_name: str, params: dict) -> bool:
        """SAFE_ACTION 管道内交互确认；拒绝即不执行并落审计。"""
        try:
            if not sys.stdin.isatty():
                print(f"  [确认] 非交互环境，拒绝执行 {skill_name}；"
                      f"如需放行请在交互式终端中运行。")
                return False
            ans = input(f"  [确认] 执行 {skill_name}（{params}）？"
                        f"[y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return ans in ("y", "yes")

    # ── 惰性资源 ─────────────────────────────────────────

    @property
    def client(self):
        if not self.enable_vlm:
            return None
        if self._client is None:
            with self._client_lock:
                if self._client is None:
                    from src.agent.vlm.qwen2vl import Qwen2VLClient
                    client = Qwen2VLClient()
                    if self.adapter:
                        from peft import PeftModel
                        client.model = PeftModel.from_pretrained(
                            client.model, self.adapter)
                        client.model.eval()
                    self._client = client
        return self._client

    @property
    def retriever(self):
        if self._retriever is None:
            with self._retriever_lock:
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

    def answer(self, query: str, confirm: bool = False,
               file_path: str | None = None,
               params: dict | None = None,
               conversation_id: str = "",
               file_id: str = "",
               task_service=None) -> dict:
        t0 = time.time()
        context = dict(params or {})
        if file_id and not context.get("file_id"):
            context["file_id"] = file_id
        result = self.router.route(
            query, params=context, confirm=confirm, file_path=file_path,
            defer_plan=task_service is not None)
        fb = result.fallback or {}
        out: dict = {"query": query, "status": result.status,
                     "steps": result.steps, "evidence": result.evidence,
                     "plan": fb.get("plan"),
                     "permission_explanation": fb.get(
                         "permission_explanation"),
                     "visual_boundary": fb.get("visual_boundary"),
                     "tool_results": fb.get("tool_results"),
                     "sample_id": fb.get("sample_id")}

        if result.status == "planned" and task_service is not None:
            task = task_service.start(
                result.plan_obj, conversation_id=conversation_id,
                file_id=file_id, confirm=confirm)
            reverse = {
                "WAITING_FOR_CONFIRMATION": "needs_confirmation",
                "RUNNING": "running",
                "COMPLETED": "completed",
                "FAILED": "failed",
                "CANCELLED": "cancelled",
                "WAITING_FOR_INPUT": "needs_input",
            }
            out["status"] = reverse.get(task["status"], "running")
            out["task_id"] = task["task_id"]
            out["task"] = task
            out["plan"] = task.get("plan")
            out["plan_version"] = task.get("plan_version", 1)
            out["reply"] = task_service.summary_text(task)
            out["verification"] = task.get("verification")
            out["result"] = task.get("result")
            out["elapsed_s"] = round(time.time() - t0, 1)
            return out

        if result.status == "needs_input":
            missing = fb.get("missing_inputs") or result.evidence or []
            out["missing_inputs"] = list(missing)
            out["reply"] = (
                "还没有可用的模型文件。请先上传 .obj/.stl/.ply 网格"
                "（输入框左侧回形针），或给我服务器上的绝对路径；"
                "拿到文件后我会先生成计划，再请你确认分割。")
            out["elapsed_s"] = round(time.time() - t0, 1)
            return out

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
            out["answer_type"] = "rag" if self.retriever.search_expanded(
                query, top_k=1) else "fallback_answered"

        out["elapsed_s"] = round(time.time() - t0, 1)
        return out

    # ── 分支格式化 ────────────────────────────────────────

    def _format_skill(self, result) -> str:
        lines = [result.summary()]
        fb = result.fallback or {}
        # V4.3：身份/能力/闲聊意图回答
        if fb.get("identity_answer"):
            return fb["identity_answer"]
        if fb.get("capability_answer"):
            cap = fb["capability_answer"]
            if isinstance(cap, str):
                return cap
            return (f"能力【{cap['name']}】状态：{cap['status']}\n"
                    f"{cap.get('description', '')}\n"
                    f"{cap.get('note', '')}")
        if fb.get("capability_summary"):
            return fb["capability_summary"]
        if fb.get("general_reply"):
            return fb["general_reply"]
        plan = fb.get("plan")
        if plan:
            lines.append(f"  目标：{plan['goal']}")
            if plan.get("missing_inputs"):
                lines.append(f"  缺少输入：{plan['missing_inputs']}")
                lines.append("  请补充后重试；我不会在缺参时虚构执行。")
                return "\n".join(lines)
            for s in plan["steps"]:
                lines.append(f"  · [{s['status']}] {s['step_id']} "
                             f"{s['action']}: {s['description']}")
                if s.get("error"):
                    lines.append(f"      错误：{s['error']}")
            if plan["status"] == "needs_confirmation":
                lines.append("  该计划包含需确认的操作：请在交互式终端中"
                             "确认，或明确回复同意后重试。")
            lines.append(f"  计划状态：{plan['status']}（已落盘 output/agent/plans/）")
            return "\n".join(lines)
        perm = fb.get("permission_explanation")
        if perm:
            lines.append(f"  拒绝：{perm['refuse']}")
            lines.append(f"  影响：{perm['impact']}")
            lines.append(f"  权限范围内我能做的：{perm['alternatives']}")
            return "\n".join(lines)
        visual = fb.get("visual_boundary")
        if visual:
            lines.append(f"  {visual['declaration']}")
            lines.append(f"  {visual['suggestion']}")
            if visual.get("extra"):
                lines.append(f"  {visual['extra']}")
            for tr in fb.get("tool_results") or []:
                flag = "ok" if tr["ok"] else "FAIL"
                lines.append(f"  · [{flag}] {tr['tool']}")
                data = tr.get("data") or {}
                man = data.get("manifest") or {}
                if man:
                    m = data.get("metrics_summary") or {}
                    lines.append(
                        f"    颌位={man.get('jaw')} 模式={man.get('mode')}"
                        f" 单牙STL数={data.get('tooth_count')}")
                    if data.get("has_metrics"):
                        lines.append("    量化指标：见 agent/metrics.json（可继续查询单牙指标）")
            return "\n".join(lines)
        d = result.dispatch
        tool_results = fb.get("tool_results")
        if tool_results:
            sample_id = (result.fallback or {}).get("sample_id", "")
            for tr in tool_results:
                flag = "ok" if tr["ok"] else "FAIL"
                lines.append(f"  · [{flag}] {tr['tool']}")
                data = tr.get("data") or {}
                if tr["tool"] == "get_sample_info" and tr["ok"]:
                    man = data.get("manifest") or {}
                    lines.append(
                        f"    颌位={man.get('jaw')} 模式={man.get('mode')}"
                        f" 状态={man.get('status')}"
                        f" 单牙STL数={data.get('tooth_count')}")
                    fdi = man.get("fdi_ids")
                    if fdi:
                        lines.append(f"    牙位：{fdi}")
                    det = (man.get("detected") or {})
                    if det.get("jaw_confidence"):
                        lines.append(
                            f"    判颌置信度：{det['jaw_confidence']}")
                    if data.get("warnings"):
                        lines.append(f"    警告：{data['warnings']}")
                    if not man:
                        lines.append("    （manifest 缺失或为空）")
                elif tr["tool"] == "get_metrics" and tr["ok"]:
                    m = data.get("overall") or data.get(
                        "summary") or data
                    if isinstance(m, dict):
                        keep = {k: v for k, v in m.items()
                                if isinstance(v, (int, float, str))
                                and k not in ("sample_id",)}
                        lines.append(f"    {keep}")
                elif tr["tool"] == "get_render_summary" and tr["ok"]:
                    prob = data.get("problem_teeth") or data.get(
                        "defects") or []
                    lines.append(f"    问题牙：{prob}")
            lines.append(f"  病例：output/{sample_id}/")
            return "\n".join(lines)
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
        """V4.3 M4：命中片段走 RAG 合成；未命中降级为模型直接回答
        （带身份与诚实约束），不再把 KNOWLEDGE_NOT_FOUND 当最终回答。"""
        hits = self.retriever.search_expanded(query, top_k=5)
        if self.client is None:
            if not hits:
                return ("项目文档暂未收录与该问题直接相关的资料。"
                        "如涉及 RE.0 具体实现细节，建议换个说法再试；"
                        "通用概念我可以直接解答。")
            return "\n\n".join(
                f"【{h['path']} | {h['heading']}】\n{h['text'][:300]}"
                for h in hits)
        if not hits:
            # 降级：模型直接回答（身份+诚实约束；项目细节要求声明未找到）
            from src.agent.config.assistant_identity import (
                identity_system_prompt)
            msgs = [{"role": "system",
                     "content": identity_system_prompt()},
                    {"role": "user", "content": query}]
            return self.client.generate(msgs, max_new_tokens=320,
                                        do_sample=False)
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
