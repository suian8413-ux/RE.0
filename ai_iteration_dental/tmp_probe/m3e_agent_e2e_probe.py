# -*- coding: utf-8 -*-
"""M3-E 探针 3：V5Agent 端到端（规则规划路径，真实只读工具）。

`RE0_AGENT_BRAIN=off`（默认生产路径）：意图 → 规划 → 执行 → 评估 → 汇总，
全部经 ToolRegistry / ToolExecutor；试点工具零副作用（不写业务数据）。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["RE0_AGENT_BRAIN"] = "off"


def main() -> int:
    from src.agent.v5.agent_core import V5Agent
    from src.agent.v5.context import WorkspaceContext
    from src.agent.tools.v5_registry import build_v5_registry

    agent = V5Agent(root_dir=str(ROOT), registry=build_v5_registry(ROOT))
    out: dict = {"brain_mode": os.environ.get("RE0_AGENT_BRAIN"),
                 "cases": []}

    cases = [
        ("真实病例（manifest 有 jaw）",
         "检查病例 01346914_v431_20261117_123012 有没有缺牙"),
        ("真实病例（jaw 由指令给出）",
         "病例 01346914_v431_20261117_123012 下颌有没有缺牙"),
        ("无 manifest 的样本（应 fail-closed）",
         "检查病例 00OMSZGW_upper 有没有缺牙"),
        ("不存在的病例（应澄清）", "检查病例 nope_99999 有没有缺牙"),
        ("既有意图不被吞掉", "检查病例 01346914_v431_20261117_123012 的质量"),
        ("修复 CAD 请求（应诚实直答）", "帮我做个牙冠修复设计"),
    ]
    for idx, (label, text) in enumerate(cases):
        ctx = WorkspaceContext(conversation_id=f"probe_{idx}",
                               root_dir=str(ROOT))
        try:
            result = agent.handle(text, ctx, session_id=f"probe_{idx}")
        except Exception as exc:  # noqa: BLE001
            out["cases"].append({"label": label, "text": text,
                                 "error": f"{type(exc).__name__}: {exc}"})
            continue
        data = result.get("data") or {}
        report = data.get("report") or {}
        plan = data.get("plan") or {}
        out["cases"].append({
            "label": label, "text": text,
            "type": result.get("type"),
            "text_answer": (result.get("text") or "")[:600],
            "plan_steps": [{"action": s.get("action"),
                            "status": s.get("status"),
                            "args": s.get("args")}
                           for s in (plan.get("steps") or [])],
            "report_status": report.get("status"),
            "report_steps": report.get("steps"),
            "failures": report.get("failures"),
            "context_sample": ctx.sample_id,
        })
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
