# -*- coding: utf-8 -*-
"""M3-C 场景行为探查（非验收脚本）。

用途：在固化断言之前，用真实 V5Agent 跑一遍十类场景，把实际返回
（type / 计划步骤 / 票据 / 错误码）打印出来，避免「按想象写断言」。

运行： <venv-python> m3c_isolated/explore.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))

from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.v5.agent_core import V5Agent  # noqa: E402
from src.agent.v5.authorization import reset_authority  # noqa: E402
from src.agent.v5.context import WorkspaceContext  # noqa: E402

DB = HERE / "db" / "m3c_test.sqlite3"


def brief(out: dict) -> str:
    typ = out.get("type")
    lines = [f"type={typ}"]
    if out.get("text"):
        lines.append(f"  text: {out['text'][:200]}")
    data = out.get("data") or {}
    conf = data.get("confirmation")
    if conf:
        lines.append(f"  grant: step={conf.get('step_id')} "
                     f"tool={conf.get('tool_id')} "
                     f"token={str(conf.get('confirmation_token'))[:12]}...")
    plan = (data.get("plan") or {})
    for step in plan.get("steps") or []:
        lines.append(f"  step {step['step_id']:<16} {step['action']:<22} "
                     f"{step['status']:<20} "
                     f"args={json.dumps(step.get('args'), ensure_ascii=False)}")
    rep = (data.get("report") or {})
    if rep.get("status"):
        lines.append(f"  report.status={rep.get('status')} "
                     f"needs_confirm={rep.get('needs_confirm_step')}")
        for s in rep.get("steps") or []:
            err = s.get("error") or {}
            lines.append(f"    -> {s.get('step_id'):<16} {s.get('status'):<12} "
                         f"{err.get('code', '')} "
                         f"{str(err.get('message', ''))[:80]}")
    return "\n".join(lines)


def show(label: str, out: dict) -> None:
    print(f"\n=== {label} ===")
    print(brief(out))


def main() -> int:
    reset_authority()
    reg = build_v5_registry(HERE, db_path=DB, sample_kind="synthetic")
    agent = V5Agent(str(HERE), registry=reg)
    ctx = WorkspaceContext("conv_m3c", HERE)
    stl = str(HERE / "inputs" / "synthetic_arch.stl")
    ctx.attach_file(stl)

    # S6 / S7：确认流程
    out = agent.handle("导出 m3c_ok 的产物", ctx)
    show("S6a 导出产物（需确认）", out)
    token = ((out.get("data") or {}).get("confirmation") or {}).get(
        "confirmation_token")

    show("S7b 裸 step_id 无票据", agent.confirm_and_continue(
        ctx, step_id="export_artifacts"))
    show("S7c 伪造票据", agent.confirm_and_continue(
        ctx, confirmation_token="forged-token-0000"))

    show("S6b 持票确认执行", agent.confirm_and_continue(
        ctx, confirmation_token=token))
    show("S9b 重复确认（同票二次）", agent.confirm_and_continue(
        ctx, confirmation_token=token))

    # S9a：取消
    ctx2 = WorkspaceContext("conv_cancel", HERE)
    ctx2.attach_file(stl)
    show("S9a 取消执行", agent.handle(
        "分割这个文件的牙齿", ctx2, should_cancel=lambda: True))

    # S10：失败反馈（m3c_broken 缺 GLB）
    ctx3 = WorkspaceContext("conv_fail", HERE)
    show("S10a collect 不完整产物", agent.handle("收集 m3c_broken 的分割结果", ctx3))
    show("S10b 导出不存在样本", agent.handle("导出 nope_999 的产物", ctx3))

    # S8：重规划（改已确认参数）
    ctx4 = WorkspaceContext("conv_replan", HERE)
    ctx4.attach_file(stl)
    out = agent.handle("用 cut 模式分割这个文件", ctx4)
    show("S8a 首次计划", out)
    show("S8b 改参数重规划", agent.replan_and_execute(
        ctx4, new_goal="用 no_cut 模式分割这个文件"))

    # 连续对话上下文切换
    ctx5 = WorkspaceContext("conv_multi", HERE)
    ctx5.attach_file(stl)
    show("C1 从文件开始", agent.handle("这个文件能用吗", ctx5))
    show("C2 转到颌位", agent.handle("那它属于上颌还是下颌", ctx5))
    show("C3 转到分割", agent.handle("分割它", ctx5))
    ctx5.sample_id = "m3c_ok"
    show("C4 转到结果", agent.handle("查看分割结果", ctx5))
    show("C5 转到 QC", agent.handle("质量检查", ctx5))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
