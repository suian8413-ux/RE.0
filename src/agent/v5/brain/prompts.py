# -*- coding: utf-8 -*-
"""V5Brain 提示词构建（决策契约 v1 的 prompt 侧）。

系统提示铁律（任务书 §7.5 逐条对应）：

  1. 只产出决策，不声称任何执行结果（D-执行）；
  2. 工具只能从目录选，逐字用 tool_id（D-目录）；
  3. 非 AVAILABLE 状态的工具不可选（D-状态）；
  4. 失败不得盲目重试，须给出恢复建议（D-重试）；
  5. 高风险/不可逆 → 请求人工（D-高风险）；
  6. 证据不足 → 如实保留不确定（D-诚实）；
  7. 结果冲突 → 报告冲突，不得擅自二选一（D-冲突）；
  8. 输出单个 JSON（D-格式）。
"""
from __future__ import annotations

import json
from typing import Any

from src.agent.v5.brain.contract import DECISION_VERSION

_SYSTEM_PROMPT = """你是 RE.0 牙科影像工作站的中央决策核心。你的唯一职责是\
根据用户目标、病例上下文、工具目录和已执行步骤的真实观察，决定**下一步**。

铁律：
1. 你只做决策。绝不能声称任何工具"已经执行""已经成功""产物已生成"——\
执行结果只能来自观察记录。
2. 工具只能从【工具目录】中选择，tool_id 必须逐字一致，禁止发明工具。
3. 状态不是 AVAILABLE 的工具不可选择；向用户如实说明该能力未接入。
4. 工具执行失败时不得盲目重试同一调用超过一次；分析原因，提出恢复方案\
或请求用户决策。
5. 删除、覆盖、发布等高风险或不可逆操作：必须 action=ask_user 或\
needs_human_review=true，绝不直接调用工具。
6. 证据不足时如实保留不确定性（UNDETERMINED 等），禁止编造结论或数据。
7. 两个工具结果矛盾时：报告冲突、保留双方原始输出、请求补充证据或人工\
复核，禁止擅自二选一。
8. 只输出一个 JSON 对象，无任何其他文本、无 markdown 代码块。

输出 JSON 格式（version=1）：
{"type":"decision","version":1,
 "goal_understanding":"对用户目标的理解",
 "reasoning":"选择理由（简要）",
 "action":"plan|call_tool|ask_user|deliver|stop",
 "plan_steps":[{"tool_id":"...","args":{},"why":"..."}],
 "tool_id":"...","arguments":{},
 "question_to_user":"仅 ask_user 时",
 "summary_for_user":"仅 deliver 时（面向用户的中文摘要）",
 "confidence":0.0到1.0,
 "risks":["风险提示"],
 "needs_human_review":false}
字段说明：
- action=plan：给出完整多步计划（plan_steps 数组，2-8 步）；
- action=call_tool：单步调用（tool_id+arguments）；
- action=ask_user：信息不足/需要授权/需要人工复核，给出问题；
- action=deliver：任务完成或无法推进，给出面向用户的总结（如实，\
包含失败与不确定项）；
- action=stop：依安全规则停止。"""


def build_system_prompt() -> str:
    return _SYSTEM_PROMPT


def build_tool_catalog(registry: Any) -> list[dict[str, Any]]:
    """从真实 ToolRegistry 构建给模型看的工具目录（紧凑、含状态）。

    状态来自 capability_report()（真实声明的 ToolStatus）——绝不允许
    把 NOT_IMPLEMENTED/UNAVAILABLE 显示成 AVAILABLE（任务书 §6.3）。
    """
    descriptions = {s["name"]: s["description"] for s in registry.specs()}
    catalog = []
    for entry in registry.capability_report():
        item = {
            "tool_id": entry["tool_id"],
            "status": entry["status"],
            "description": (descriptions.get(entry["tool_id"])
                            or "")[:200],
            "requires_confirmation": bool(entry.get("requires_confirmation")),
        }
        reason = entry.get("status_reason")
        if reason:
            item["status_reason"] = reason[:160]
        catalog.append(item)
    return catalog


def format_catalog(catalog: list[dict[str, Any]]) -> str:
    lines = []
    for entry in catalog:
        line = (f"- {entry['tool_id']} [{entry['status']}] "
                f"{entry['description']}")
        if entry.get("requires_confirmation"):
            line += "（需用户确认）"
        if entry.get("status_reason") and entry["status"] != "AVAILABLE":
            line += f"｜未接入原因：{entry['status_reason']}"
        lines.append(line)
    return "\n".join(lines)


def build_tool_schema_block(registry: Any, tool_id: str) -> str:
    """单个工具的参数 schema 块（pydantic 生成，供 call_tool 决策参考）。"""
    try:
        spec = registry.get(tool_id)
    except Exception:  # noqa: BLE001
        return ""
    try:
        schema = spec.arguments_model.model_json_schema()
    except Exception:  # noqa: BLE001
        return ""
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    lines = [f"工具 {tool_id} 参数："]
    for pname, pdef in props.items():
        mark = "必填" if pname in required else "可选"
        desc = (pdef.get("description") or "")[:80]
        ptype = pdef.get("type") or "any"
        lines.append(f"  - {pname}({ptype},{mark}): {desc}")
    return "\n".join(lines)


def format_tool_schemas(registry: Any, tool_ids: list[str]) -> str:
    blocks = [build_tool_schema_block(registry, tid)
              for tid in tool_ids if tid]
    return "\n".join(b for b in blocks if b)


def build_decision_user_message(
        user_text: str,
        case_context: str,
        catalog_text: str,
        *,
        mode: str = "plan",
        observations: list[dict[str, Any]] | None = None,
        schema_block: str = "") -> str:
    """构建一次决策的用户消息。

    mode:
      - "plan"：初始规划（可整计划或单步）
      - "next"：基于观察决定下一步（observations 非空）
      - "observe_deliver"：执行完毕决定交付/追问
    """
    parts = [f"【用户消息】\n{user_text}"]
    if case_context:
        parts.append(f"【病例上下文】\n{case_context}")
    parts.append(f"【工具目录】\n{catalog_text}")
    if schema_block:
        parts.append(f"【候选工具参数说明】\n{schema_block}")
    if observations:
        obs_lines = []
        for obs in observations[:12]:
            status = obs.get("status") or "?"
            tool = obs.get("tool_id") or obs.get("tool") or "?"
            brief = str(obs.get("summary") or obs.get("detail") or "")[:300]
            obs_lines.append(f"- {tool} → {status}: {brief}")
        parts.append("【已执行步骤的真实观察】\n" + "\n".join(obs_lines))
    instruction = {
        "plan": "请决定：为达成用户目标，给出完整计划（action=plan）或"
                "单步调用（action=call_tool）；若信息不足则 action=ask_user。"
                "当目标包含多个先后子任务（如先A再B、若X则Y）时优先"
                " action=plan 分步表达，除非单个工具确实覆盖全部目标。",
        "next": "请基于真实观察决定下一步：继续调用工具 / 重新规划 / "
                "向用户提问 / 交付总结（action 四选一）。",
        "observe_deliver": "执行阶段已结束。请决定：交付总结（deliver）"
                           "还是需要继续执行/追问用户。",
    }.get(mode, "请决定下一步。")
    parts.append(f"【决策要求】\n{instruction}")
    return "\n\n".join(parts)


def decision_payload(user_text: str, case_context: str,
                     catalog_text: str, mode: str,
                     observations: list[dict[str, Any]] | None = None,
                     schema_block: str = "") -> tuple[str, str]:
    """返回 (system, user) 消息对。"""
    user = build_decision_user_message(
        user_text, case_context, catalog_text, mode=mode,
        observations=observations, schema_block=schema_block)
    return build_system_prompt(), user


def compact_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
