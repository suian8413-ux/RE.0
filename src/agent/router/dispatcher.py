"""Skill 调度器：参数验证、执行、失败恢复与用户确认。

状态机（任务书阶段五）：
  classified → 参数验证（缺失 → blocked）
             → 执行 Skill（needs_confirmation → 用户确认回调
                           blocked/failed → 恢复建议）
             → 结果整理（步骤/证据/警告透传，不编造）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from src.agent.skills.base import SkillContext, SkillRegistry

ConfirmCallback = Callable[[str, dict[str, Any]], bool]

# 失败恢复建议：按 SkillResult.warnings / data 中的错误码给出下一步。
# 键为 ToolResult.error.code（见 tools/registry.py）或 Skill 内部标记。
RECOVERY_BY_CODE: dict[str, str] = {
    "no_registry": "未提供 ToolRegistry；请以 registry=<ToolRegistry> 重试",
    "missing_input": "缺少输入；请按 required_inputs 补齐后重试",
    "unknown_tool": "工具未注册；请检查 tool_dependencies",
    "invalid_args": "参数未通过 schema 校验；请按工具定义修正",
    "not_found": "输入文件/病例不存在；可用 list_project_files 或"
                 " read_training_metrics 先确认存在的名称",
    "permission_denied": "权限不足；DANGEROUS 工具默认不注册",
    "confirmation_required": "该工具需要用户确认后才能执行",
    # 融合统一授权（P4）：门禁拒绝/跨实例票据的可恢复提示
    "authorization_denied": "确认票据无效、已过期或与绑定上下文不匹配；"
                            "请重新走确认流程获取服务端票据",
    "ticket_from_other_instance": "票据由其他实例签发；请在本实例重新确认",
}

_INPUT_KEY_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)")


def required_keys(skill_registry: SkillRegistry, skill_name: str) -> list[str]:
    """从 SkillSpec.required_inputs 提取参数键名（"sample_id" /
    "input_path（.obj...）" → ["sample_id", "input_path"]）。

    声明里含「默认」的条目（如 "jaw（auto/upper/lower，默认 auto）"）
    在 Skill.run 内有缺省值，不算必需输入。
    """
    spec = skill_registry.get(skill_name).spec
    keys = []
    for raw in spec.required_inputs:
        if "默认" in raw:
            continue
        m = _INPUT_KEY_RE.match(raw)
        if m:
            keys.append(m.group(1))
    return keys


@dataclass
class DispatchOutcome:
    """调度结果：status 与 SkillResult 四态对齐，另加 cancelled。"""

    status: str                    # completed / needs_confirmation / blocked / failed / cancelled
    skill: str
    result: Any | None = None      # SkillResult（cancelled 时为 None）
    missing_inputs: list[str] = field(default_factory=list)
    recovery: list[str] = field(default_factory=list)


def validate_params(skill_registry: SkillRegistry, skill_name: str,
                    params: dict[str, Any]) -> list[str]:
    """返回缺失的必需输入键名列表（值为空字符串/None 视为缺失）。"""
    missing = []
    for key in required_keys(skill_registry, skill_name):
        value = params.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(key)
    return missing


def run_skill(skill_registry: SkillRegistry, skill_name: str, root_dir,
              params: dict[str, Any], *,
              registry: Any | None = None, confirm: bool = False,
              confirm_callback: ConfirmCallback | None = None) -> DispatchOutcome:
    """执行一个 Skill 并处理其四态。"""
    missing = validate_params(skill_registry, skill_name, params)
    if missing:
        return DispatchOutcome(
            status="blocked", skill=skill_name, missing_inputs=missing,
            recovery=[RECOVERY_BY_CODE["missing_input"]])

    ctx = SkillContext(root_dir=root_dir, registry=registry,
                       confirm=confirm, params=params)
    result = skill_registry.get(skill_name).run(ctx)

    if result.status == "needs_confirmation":
        # 用户确认闭环：有回调则询问，未确认不执行写操作。
        if confirm_callback is not None:
            approved = bool(confirm_callback(skill_name, params))
            if not approved:
                return DispatchOutcome(
                    status="cancelled", skill=skill_name, result=result,
                    recovery=["用户未确认；任务已取消，未产生任何写操作"])
            # 用户批准后以 confirm=True 重跑一次。
            # 融合统一授权（P4）：回调批准是「人的批准时刻」——置位
            # human_approved，技能层据此按真实参数签发一次性服务端票据；
            # 纯布尔 confirm（无回调）不置位，门禁依旧拒绝。
            ctx = SkillContext(root_dir=root_dir, registry=registry,
                               confirm=True, human_approved=True,
                               grant_scope=str(skill_name), params=params)
            result = skill_registry.get(skill_name).run(ctx)
        else:
            return DispatchOutcome(
                status="needs_confirmation", skill=skill_name, result=result,
                recovery=["该任务包含 SAFE_ACTION 写操作；"
                          "请提供确认后重试（confirm=True 或确认回调）"])

    if result.status in ("blocked", "failed"):
        codes = []
        for warning in result.warnings:
            for code in RECOVERY_BY_CODE:
                if code in warning:
                    codes.append(code)
                    break
        if result.data.get("error_code"):
            codes.append(str(result.data["error_code"]))
        recovery = [RECOVERY_BY_CODE[c] for c in dict.fromkeys(codes) if c]
        return DispatchOutcome(status=result.status, skill=skill_name,
                               result=result, recovery=recovery)

    return DispatchOutcome(status="completed", skill=skill_name, result=result)
