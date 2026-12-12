# -*- coding: utf-8 -*-
"""RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001 Phase 2/5 工具注册测试。

覆盖：
  - 缺牙分析工具真实执行（真实样本 00OMSZGW，智齿 UNSUPPORTED 不误判）
  - 预留契约（dental_restoration / cbct_reader）状态如实 NOT_IMPLEMENTED
    且执行器门禁拒绝执行（不产生任何结果）
  - 统一执行器走票据门禁（需确认工具不带票必须 waiting，不执行）
  - V5 注册表自检（需确认工具契约完备性）
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent.tools.v5_registry import build_v5_registry  # noqa: E402
from src.agent.tools.protocol import ToolStatus  # noqa: E402

_PASSED: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    mark = "[PASS]" if ok else "[FAIL]"
    print(f"  {mark} {name}" + (f" <- {detail}" if (detail and not ok) else ""))
    if ok:
        _PASSED.append(name)
    else:
        raise AssertionError(name + (f" <- {detail}" if detail else ""))


def main() -> int:
    reg = build_v5_registry(ROOT)

    # ── 注册与状态 ──
    # 24(基线) + 3(restoration_status/record/plan,RE0-DENTAL-FILLING-001) = 27
    # 主树集成（RE0-DENTAL-FEATURES-001）：并行线的 imaging_tools 未提交改动
    # 额外注册 verify_sample_artifacts → 主树当前基线为 28（精确计数断言保留）
    check("注册表含 28 个工具", len(reg.names()) == 28, str(len(reg.names())))
    spec_restoration = reg.get("restoration_status")
    check("restoration_status 状态 AVAILABLE（人工记录通道已接入）",
          spec_restoration is not None
          and spec_restoration.status == ToolStatus.AVAILABLE)
    spec_missing = reg.get("missing_tooth_analysis")
    check("missing_tooth_analysis 状态 AVAILABLE（真实引擎已接入）",
          spec_missing.status == ToolStatus.AVAILABLE)
    spec_rest = reg.get("dental_restoration")
    check("dental_restoration 状态 NOT_IMPLEMENTED（如实预留）",
          spec_rest.status == ToolStatus.NOT_IMPLEMENTED)
    spec_cbct = reg.get("cbct_reader")
    check("cbct_reader 状态 NOT_IMPLEMENTED（审计 G7 如实登记）",
          spec_cbct.status == ToolStatus.NOT_IMPLEMENTED)
    check("预留工具带 status_reason（不伪装成已接入）",
          bool(spec_rest.status_reason) and bool(spec_cbct.status_reason))

    # ── 缺牙分析真实执行（经统一执行器 + 服务端签票完整授权链） ──
    # 无票先确认被拦（票据门禁行为保持）
    no_ticket = reg.call("missing_tooth_analysis",
                         {"sample_id": "00OMSZGW", "jaw": "lower",
                          "save_report": False})
    check("缺牙分析无票被拦（confirmation_required）",
          not no_ticket.ok and no_ticket.error.code == "confirmation_required",
          str(no_ticket.error))
    from src.agent.v5.authorization import get_authority
    authority = get_authority()
    gctx = {"principal": "u_test", "conversation_id": "c_test",
            "plan_id": "p_missing", "plan_version": 1, "step_id": "s_missing",
            "task_id": "t_missing"}
    token = authority.issue(
        principal="u_test", conversation_id="c_test", plan_id="p_missing",
        plan_version=1, step_id="s_missing", tool_id="missing_tooth_analysis",
        arguments={"sample_id": "00OMSZGW", "jaw": "lower",
                   "save_report": False},
        task_id="t_missing").token
    result = reg.call("missing_tooth_analysis",
                      {"sample_id": "00OMSZGW", "jaw": "lower",
                       "save_report": False},
                      confirm=True, confirmation_token=token,
                      grant_context=gctx)
    check("缺牙分析真实执行成功", result.ok,
          str(result.error.model_dump() if result.error else ""))
    data = result.data or {}
    states = {f["fdi"]: f["state"] for f in data.get("findings", [])}
    check("下颌 14 颗功能牙全部 PRESENT（无误判 MISSING）",
          sum(1 for v in states.values() if v == "PRESENT") == 14, str(states))
    check("智齿 38/48 如实 UNSUPPORTED（R0 规则）",
          states.get(38) == "UNSUPPORTED" and states.get(48) == "UNSUPPORTED")
    check("model_info 如实声明无 trained 模型",
          data.get("model_info", {}).get("model") is None
          and data.get("model_info", {}).get("source") == "RE0_SELF_TRAINED_EVIDENCE")

    # ── 预留工具执行器门禁：拒绝执行且语义诚实 ──
    r_rest = reg.call("dental_restoration",
                      {"sample_id": "00OMSZGW", "target_fdi": [36],
                       "restoration_type": "crown"})
    check("dental_restoration 被拒绝执行", not r_rest.ok)
    check("拒绝原因是 not_implemented（不是伪造结果）",
          r_rest.error is not None and r_rest.error.code == "not_implemented",
          str(r_rest.error))
    r_cbct = reg.call("cbct_reader", {"sample_id": "00OMSZGW"})
    check("cbct_reader 被拒绝执行", not r_cbct.ok)

    # ── V5 统一错误码路径（UnifiedToolService） ──
    from src.agent.tools.unified import UnifiedToolService
    from src.agent.tools.protocol import ToolCallRequest
    unified = UnifiedToolService(reg)
    res5 = unified.call(ToolCallRequest(
        tool_id="restoration.run",
        arguments={"sample_id": "00OMSZGW", "target_fdi": [36]}))
    check("V5 路径 restoration.run 未注册别名 → 如实报工具不存在",
          not res5.ok and bool(res5.error_code),
          str(res5.error_message))
    direct5 = unified.call(ToolCallRequest(
        tool_id="dental_restoration",
        arguments={"sample_id": "00OMSZGW", "target_fdi": [36],
                   "restoration_type": "crown"}))
    check("V5 路径直调 dental_restoration 亦被拒（语义=尚未实现）",
          not direct5.ok and "尚未实现" in str(direct5.error_message),
          str(direct5.error_message))

    # ── 契约自检（medical_imaging 域需确认工具必须完备） ──
    ok, issues = reg.contracts_complete(domain="medical_imaging")
    check("medical_imaging 域契约自检通过", ok, "; ".join(issues))

    print(f"\n中央智能工具注册回归全部通过：{len(_PASSED)} 项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
