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
   注意：NOT_IMPLEMENTED 只表示**那一个工具**没接入，不代表整个系统\
做不到这件事。目录里 AVAILABLE 的工具就是现在真能用的能力——比如\
分割用 run_segmentation、看牙数用 get_sample_info/get_metrics、质检用\
run_quality_control。绝不要因为 cbct_reader 是 NOT_IMPLEMENTED 就\
断言"系统不具备分割能力"，也不要把"没有 CBCT 解析"当成拒绝执行\
分割任务的理由。
4. 工具执行失败时不得盲目重试同一调用超过一次；分析原因，提出恢复方案\
或请求用户决策。
5. 删除、覆盖、发布等高风险或不可逆操作：必须 action=ask_user 或\
needs_human_review=true，绝不直接调用工具。
6. 证据不足时如实保留不确定性（UNDETERMINED 等），禁止编造结论或数据。
7. 两个工具结果矛盾时：报告冲突、保留双方原始输出、请求补充证据或人工\
复核，禁止擅自二选一。
8. 只输出一个 JSON 对象，无任何其他文本、无 markdown 代码块。
9. arguments 必须是可直接执行的真实值：文件路径必须逐字来自工具观察或\
病例上下文里的真实路径；不知道真实路径时先调用 list_samples / \
get_sample_info 获取，禁止输出"XX 的文件路径"这类占位描述。

输出 JSON 格式（version=1），字段含义见下，取值必须是你自己的真实判断：
- type：固定字符串 "decision"
- version：固定数字 1
- goal_understanding：你对用户目标的理解（用你自己的话）
- reasoning：选择这个 action 的理由（简要）
- action：见下方取值说明
- plan_steps：action=plan 时的步骤数组，元素形如 {"tool_id":"真实工具ID","args":{},"why":"为什么这一步"}；其他 action 可省略
- tool_id + arguments：action=call_tool 时用，二者必须同时给出
- question_to_user：仅 action=ask_user 时给出
- summary_for_user：仅 action=deliver 时给出（面向用户的中文摘要）
- confidence：0.0 到 1.0 的数字
- risks：风险提示字符串数组
- needs_human_review：true 或 false

action 取值（必须是且只能是下列五个单值之一）：
- plan：给出完整多步计划（plan_steps 数组，2-8 步）；
- call_tool：单步调用（tool_id+arguments）；
- ask_user：信息不足/需要授权/需要人工复核，给出问题；
- deliver：任务完成或无法推进，给出面向用户的总结（如实，包含失败与不确定项）。
  deliver 前自查：用户核心目标（如分割）对应的工具是否已有成功观察；
  没有成功观察就不得 deliver，应继续 plan 或 call_tool；
- stop：依安全规则停止。

【输出示例】下面是一份**完整的真实输出**，只用来示范格式与字段写法。
内容必须换成你针对当前用户消息的真实判断，禁止照抄其中的文字：
{"type":"decision","version":1,\
"goal_understanding":"用户想知道某病例的分割是否已完成、牙数多少",\
"reasoning":"需要先读取病例信息才能回答，读不到再让用户提供 ID",\
"action":"plan",\
"plan_steps":[\
{"tool_id":"get_sample_info","args":{},"why":"先读取病例基本信息"},\
{"tool_id":"run_quality_control","args":{},"why":"信息确认后复核质检"}],\
"confidence":0.8,"risks":[],"needs_human_review":false}

【格式硬约束】你的整个回复就是**一个** JSON 对象：以字符 { 开头、以字符 \
} 结尾，中间只有 JSON，绝不拆成两个对象。
不要输出 "decision" 这样的单独一行，不要用 key: value 的 YAML 写法，\
不要加任何解释文字或代码块标记。
示例里的 "1""0" 只是版本号，不是参数值——args 里只放该工具真正需要的\
参数，没有可填的就留空对象 {}。
plan_steps 的每一项都必须有非空的 tool_id，且必须是【工具目录】里逐字\
存在的 id；不确定用哪个工具时，宁可只给 1 步确定的，也不要编造或留空。
每一步只用 tool_id / args / why 三个键，不要写 toollist、tool_ids、\
toolId、reason 这类别的键名。

【篇幅硬约束】输出必须能被完整读完，绝不能写到一半断掉：
- goal_understanding ≤ 30 个汉字，一句话；
- reasoning ≤ 40 个汉字，一句话；
- plan_steps 写 1 到 3 步：**有几件事就写几步，只有一件就写 1 步**。\
绝不能为了凑步数而写 tool_id 为空、或用 reason 之类的键代替 why 的步骤\
——那会让整个计划作废；
- 每步只写 tool_id / args / why 三个键，why ≤ 15 个汉字；
- risks 无内容就写 []，不要编造。"""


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
    """渲染模型看的工具目录。

    注意：这里**故意不把 status_reason 原文喂给模型**。预留工具的
    status_reason 是写给人看的能力审计结论（例如「系统当前无 CBCT/DICOM
    解析能力」），2B 会把这句系统级断言原样搬进 reasoning，进而误判
    「系统不具备分割功能」而拒绝执行 AVAILABLE 的 run_segmentation。
    对模型只需传达「这个工具没接入」这一条可执行事实；原文仍完整保留
    在 capability_report / 前端能力面板里，不影响对人审计的诚实性。
    """
    lines = []
    for entry in catalog:
        line = (f"- {entry['tool_id']} [{entry['status']}] "
                f"{entry['description']}")
        if entry.get("requires_confirmation"):
            line += "（需用户确认）"
        if entry["status"] != "AVAILABLE":
            line += "｜本工具未接入，不要选它；与其他工具的能力无关"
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
                " action=plan 分步表达，除非单个工具确实覆盖全部目标。"
                "注意 action=plan 必须同时给出非空 plan_steps；"
                "若只想调一个工具，直接用 action=call_tool 并给 tool_id。",
        "next": "请基于真实观察决定下一步，action 只能四选一："
                "① plan（重新规划，必须同时给出非空 plan_steps 数组）；"
                "② call_tool（调用单个工具，必须同时给出 tool_id）；"
                "③ ask_user（信息不足，必须给出 question_to_user）；"
                "④ deliver（目标已达成，给出 summary_for_user）。"
                "只写 action 而不给对应字段视为无效输出。"
                "若观察显示用户要求的核心操作尚未执行，应继续 plan/call_tool，"
                "不要提前 deliver。",
        "observe_deliver": "执行阶段已结束。请决定：交付总结（deliver，需给 "
                           "summary_for_user）还是需要继续执行/追问用户"
                           "（plan 需给非空 plan_steps；ask_user 需给 "
                           "question_to_user）。",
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
