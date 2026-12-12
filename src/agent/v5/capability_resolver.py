# -*- coding: utf-8 -*-
"""V5 Phase 2-C：能力解析器（Capability Resolver）。

基于 Phase 1.2 的 `ToolRegistry.capability_report()`（四态 + 原因），
回答"系统能不能做 X"并过滤不可用工具——不把理论上能做的事情
宣传为已具备的能力。
"""
from __future__ import annotations

from typing import Any

from src.agent.tools.protocol import ToolStatus

# 语义别名 → 工具名（真实入口，见 phase1_2/tool_capability_mapping.md）
_ACTION_ALIASES: dict[str, str] = {
    "inspect": "get_sample_info",        # model.inspect
    "jaw": "detect_jaw",                 # jaw.classify
    "segment": "run_segmentation",       # segmentation.run
    "qc": "run_quality_control",         # segmentation.qc
    "export": "export_report",           # model.export
    "search": "search_docs",             # project.search
    "render": "render_sample",
    "report": "prepare_report",
    # ---- M3-B/C：医学影像工具别名 ----
    "validate": "validate_imaging_input",     # imaging.validate
    "collect": "collect_imaging_result",      # imaging.collect
    "artifacts": "list_artifacts",            # artifact.list
    "artifact": "get_artifact",               # artifact.get
    "qc_report": "get_qc_report",             # qc.report
    "manifest": "get_viewport_manifest",      # imaging.viewport
    "export_artifacts": "export_artifacts",   # artifact.export
    "task_history": "query_task_history",     # task.query
    # ---- G-3A/3B：结果自检 ----
    "verify": "verify_sample_artifacts",      # imaging.verify
    # ---- M3-E：牙科只读分析（缺牙/跨度/修复几何建议） ----
    "dental_analysis": "dental_case_pipeline",  # dental.pipeline
    # ---- M3-E/scale-out：缺牙七态报告 + 修复记录/方案 ----
    "missing_analysis": "missing_tooth_analysis",   # dental.missing
    "restoration_status": "restoration_status",     # restoration.status
    "restoration_record": "restoration_record",     # restoration.record
    "restoration_plan": "restoration_plan",         # restoration.plan
}

_STATUS_TEXT = {
    ToolStatus.AVAILABLE.value: "可用",
    ToolStatus.DEGRADED.value: "可用但存在限制",
    ToolStatus.UNAVAILABLE.value: "当前环境不可用",
    ToolStatus.NOT_IMPLEMENTED.value: "尚未实现",
}


class CapabilityResolver:
    def __init__(self, registry) -> None:  # registry: ToolRegistry
        self._registry = registry

    def report(self) -> list[dict[str, Any]]:
        return self._registry.capability_report()

    def status_of(self, tool_name: str) -> dict[str, Any] | None:
        for cap in self.report():
            if cap["tool_id"] == tool_name:
                return cap
        return None

    def resolve_action(self, action_alias: str) -> dict[str, Any]:
        """动作别名 → 真实工具能力状态。未知动作如实返回 NOT_IMPLEMENTED。"""
        tool = _ACTION_ALIASES.get(action_alias)
        if tool is None:
            return {"action": action_alias, "tool_id": None,
                    "status": ToolStatus.NOT_IMPLEMENTED.value,
                    "reason": "未知动作，无对应工具"}
        cap = self.status_of(tool)
        if cap is None:  # 理论别名存在但工具未注册
            return {"action": action_alias, "tool_id": tool,
                    "status": ToolStatus.NOT_IMPLEMENTED.value,
                    "reason": f"工具 {tool} 未注册"}
        return {"action": action_alias, "tool_id": tool,
                "status": cap["status"], "reason": cap["status_reason"],
                "requires_confirmation": cap["requires_confirmation"]}

    def is_usable(self, action_alias: str) -> bool:
        state = self.resolve_action(action_alias)
        return state["status"] in (ToolStatus.AVAILABLE.value,
                                   ToolStatus.DEGRADED.value)

    def describe(self) -> str:
        """能力清单的中文摘要（capability_query 直答用）。"""
        lines = []
        for cap in self.report():
            lines.append(
                f"- {cap['tool_id']}：{_STATUS_TEXT.get(cap['status'], cap['status'])}"
                + (f"（{cap['status_reason']}）" if cap["status_reason"] else ""))
        return "\n".join(lines)
