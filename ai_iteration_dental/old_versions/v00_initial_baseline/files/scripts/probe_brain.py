"""直测 VLM 与 brain 多轮决策（诊断 W3 多轮上下文断裂）。"""
import sys
import time

sys.path.insert(0, ".")

from src.agent.vlm.http_client import HttpVLMClient

t0 = time.time()
c = HttpVLMClient("http://127.0.0.1:8010", timeout=120)
out = c.generate([{"role": "user", "content": 'reply with JSON only: {"ok": true}'}],
                 max_new_tokens=32)
print(f"VLM 直测: {out[:80]} ({time.time()-t0:.1f}s)")

# brain 初始决策：模拟"继续检查缺牙"的多轮消息
from src.agent.v5.brain.engine import V5Brain
from src.agent.tools.registry import ToolRegistry
from src.agent.tools.v5_registry import build_v5_registry
from src.agent.v5.context import WorkspaceContext

reg = build_v5_registry(root_dir=".")
brain = V5Brain(registry=reg)
ctx = WorkspaceContext(root_dir=".")
ctx.conversation_id = "e2e-scenario-c-v5"
ctx.sample_id = "0Y047OQK_v431_20261113_120450"
# 注入上一任务的已成功步骤（模拟真实多轮上下文）
ctx.results = [
    {"tool_id": "run_segmentation", "ok": True,
     "summary": {"sample_id": "0Y047OQK_v431_20261113_120450",
                 "output_dir": "output/0Y047OQK_v431_20261113_120450",
                 "tooth_count": 14}},
    {"tool_id": "run_quality_control", "ok": True, "summary": {}},
]
t0 = time.time()
outcome = brain.decide_initial("分割已完成，现在继续检查是否缺牙，并整理一份分析报告。", ctx)
print(f"brain used={outcome.used} ({time.time()-t0:.1f}s) notes={outcome.notes[:3]}")
if outcome.decision is not None:
    d = outcome.decision
    print(f"decision action={d.action}")
    if d.action == "plan":
        for s in d.plan_steps or []:
            print(f"  plan step: {s.tool_id} {s.args}")
    elif d.action == "call_tool":
        print(f"  single call: {d.tool_id} {d.arguments}")
    elif d.action == "ask_user":
        print(f"  question: {d.question_to_user}")
    else:
        print(f"  summary: {d.summary_for_user}")
