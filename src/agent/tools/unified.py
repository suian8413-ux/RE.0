# -*- coding: utf-8 -*-
"""V5.0 Phase 1.2 统一工具服务层（Unified Tool Service）。

定位：在不改动 V4 ToolRegistry 及其消费者（ChatAgent / VLMRouter /
planner / AgentRouter / skills / MCP）的前提下，提供 V5 统一 tool_id
调用面。八个 V5 工具与真实代码入口的映射见
`research/agent_upgrade_v5/phase1_2/tool_capability_mapping.md`。

原则：
  - 别名工具全部委托既有 registry.call()（同一执行内核与审计），
    不复制业务逻辑，不绕过工具系统；
  - `project.search` ↔ `search_docs` 为真实实现，如实映射，
    不得登记为 NOT_IMPLEMENTED；
  - `capability.list` 为新增只读工具，经 side registry 注册为真实
    ToolSpec，走同一 ToolExecutor 语义（校验/审计），读
    registry.capability_report()。
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from src.agent.io.audit import AuditLogger
from src.agent.tools.executor import ToolExecutor
from src.agent.tools.protocol import (
    PermissionLevel,
    ToolCallRequest,
    ToolCallResult,
)
from src.agent.tools.registry import ToolRegistry, ToolSpec


class ModelInspectArgs(BaseModel):
    sample_id: str
    include_mesh_check: bool = Field(
        default=False, description="是否附带程序化网格完整性检查")


class CapabilityListArgs(BaseModel):
    status: str | None = Field(
        default=None, description="按能力状态过滤：AVAILABLE/DEGRADED/"
        "UNAVAILABLE/NOT_IMPLEMENTED")


class _PassThroughArgs(BaseModel):
    """透传底层工具参数；由底层 arguments_model 做真实校验。"""

    model_config = {"extra": "allow"}


class UnifiedToolService:
    """V5 统一 tool_id → V4 真实工具入口的适配层。"""

    def __init__(self, registry: ToolRegistry,
                 audit_logger: AuditLogger | None = None) -> None:
        self._registry = registry
        # M3-E/G5：此前这里构造执行器时没有传审计器，于是 V5 主链的每一次
        # 工具调用都不写 `output/_agent/audit.jsonl`——审计只剩任务事件层，
        # 「谁用什么参数调了哪个工具」缺失。默认复用注册表既有的审计器：
        # 同一存储、同一格式，不新增审计流；注册表未接审计器时保持 None
        # （不伪造审计记录）。
        logger = audit_logger if audit_logger is not None else getattr(
            registry, "audit_logger", None)
        self._executor = ToolExecutor(registry.get, logger)
        self._side = ToolRegistry(audit_logger=logger)
        self._side.register(ToolSpec(
            "capability.list",
            "列出系统当前工具能力状态（四态 + 原因 + 版本）",
            PermissionLevel.READ, CapabilityListArgs, self._capability_list,
            tags=["capability", "read"]))

    # ------------------------------------------------------------------
    # tool_id 映射表（真实入口，全部已在 V4 注册且经 V4.3.1 验收）
    # ------------------------------------------------------------------

    _ALIASES: dict[str, tuple[str, str | None]] = {
        # tool_id -> (底层工具名, 参数适配器说明)
        "model.inspect": ("get_sample_info", "composite_mesh"),
        "jaw.classify": ("detect_jaw", None),
        "segmentation.run": ("run_segmentation", None),
        "segmentation.qc": ("run_quality_control", None),
        "model.export": ("export_report", None),
        "artifact.inspect": ("get_sample_info", None),
        "project.search": ("search_docs", None),
    }

    def tool_ids(self) -> list[str]:
        return sorted(["capability.list", *self._ALIASES])

    # ------------------------------------------------------------------
    # 调用入口
    # ------------------------------------------------------------------

    def call(self, request: ToolCallRequest) -> ToolCallResult:
        tool_id = request.tool_id
        if tool_id == "capability.list":
            result = self._side.call(tool_id, request.arguments)
            return ToolCallResult.from_tool_result(
                result, task_id=request.task_id, caller=request.caller)
        if tool_id not in self._ALIASES:
            # 未知 tool_id 交回主注册表执行器：或为主工具原名，
            # 或如实报 TOOL_NOT_FOUND（V5 统一错误码）
            out = self._executor.execute_v5(request)
            return out
        target, mode = self._ALIASES[tool_id]
        arguments = self._adapt_arguments(tool_id, mode, request.arguments)
        # 经统一执行器执行底层真实工具（同一校验/超时/审计/状态语义）
        out = self._executor.execute_v5(ToolCallRequest(
            tool_id=target, arguments=arguments, task_id=request.task_id,
            caller=request.caller, confirm=request.confirm,
            confirmation_token=request.confirmation_token,
            grant_context=request.grant_context))
        out.tool_id = tool_id  # 对调用方保持 V5 别名标识
        return out

    # ------------------------------------------------------------------
    # 参数适配（复合工具）
    # ------------------------------------------------------------------

    def _adapt_arguments(self, tool_id: str, mode: str | None,
                         arguments: dict[str, Any]) -> dict[str, Any]:
        arguments = dict(arguments or {})
        if mode == "composite_mesh":
            args = ModelInspectArgs.model_validate(arguments)
            out: dict[str, Any] = {"sample_id": args.sample_id}
            if args.include_mesh_check:
                mesh = self._registry.call("check_mesh",
                                           {"sample_id": args.sample_id})
                out["mesh_check"] = (mesh.data if mesh.ok
                                     else {"error": mesh.error.model_dump()
                                           if mesh.error else None})
            return out
        return arguments

    # ------------------------------------------------------------------
    # capability.list 处理器（经 side registry 调用，获得统一审计）
    # ------------------------------------------------------------------

    def _capability_list(self, args: CapabilityListArgs) -> dict[str, Any]:
        report = self._registry.capability_report()
        if args.status:
            report = [c for c in report if c["status"] == args.status]
        return {"capabilities": report, "total": len(report)}
