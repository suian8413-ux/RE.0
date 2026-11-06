"""Agent 工具注册表：统一权限、参数校验、异常包装与审计。

V5.0 Phase 1.2 重构说明（兼容优先）：
  - 共享原语（PermissionLevel / ToolError / ToolResult / ToolExecutionError /
    ToolTimeout / 超时执行器）迁移至 protocol.py，此处 re-export 保持
    既有导入路径（`from src.agent.tools.registry import ToolResult` 等）不变；
  - 执行职责拆分至 executor.py（ToolExecutor），本类的 call() 保留为
    兼容 facade：签名、ToolResult envelope、审计与异常语义全部不变；
  - ToolSpec 新增 V5 可选字段（version / status / status_reason /
    side_effects / dependencies），全部带默认值，既有 14 个工具注册
    零改动；
  - specs() 输出契约冻结（字段与语义不变），VLM Router / system prompt
    消费方零影响；能力状态经 capability_report() 单独暴露。

用法：
    registry = ToolRegistry()
    registry.register(ToolSpec(...))
    result = registry.call("list_samples", {"limit": 5}, confirm=False)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from src.agent.io.audit import AuditLogger
from src.agent.tools.executor import ToolExecutor
from src.agent.tools.protocol import (  # noqa: F401 — 兼容 re-export
    PermissionLevel,
    ToolCallRequest,
    ToolCallResult,
    ToolError,
    ToolExecutionError,
    ToolResult,
    ToolStatus,
    ToolTimeout,
    call_with_timeout,
)


@dataclass
class ToolSpec:
    name: str
    description: str
    permission: PermissionLevel
    arguments_model: type[BaseModel]
    handler: Any
    requires_confirmation: bool = False
    timeout_s: float | None = None
    tags: list[str] = field(default_factory=list)
    # ---- V5.0 Phase 1.2 新增可选字段（默认值保证旧注册零改动） ----
    version: str = "1.0.0"
    status: ToolStatus = ToolStatus.AVAILABLE
    status_reason: str = ""
    side_effects: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)


class ToolRegistry:
    def __init__(self, audit_logger: AuditLogger | None = None,
                 allow_dangerous: bool = False) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._audit = audit_logger
        self._allow_dangerous = allow_dangerous
        self._executor = ToolExecutor(self._lookup, audit_logger)

    def _lookup(self, name: str) -> ToolSpec:
        return self.get(name)

    def register(self, spec: ToolSpec) -> None:
        if spec.permission == PermissionLevel.DANGEROUS and not self._allow_dangerous:
            raise ValueError(
                f"拒绝注册危险工具 {spec.name}；如确需，显式设置 allow_dangerous=True")
        if spec.name in self._tools:
            raise ValueError(f"工具已注册：{spec.name}")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        if name not in self._tools:
            raise KeyError(name)
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[dict[str, Any]]:
        """给 VLM Router / system prompt 用的工具清单。

        冻结契约（v1.2 方案 §4.6）：字段集合与语义不变，旧消费者
        （ChatAgent._call / VLMRouter / vlm/prompts.py）零影响。
        """
        output = []
        for spec in sorted(self._tools.values(), key=lambda item: item.name):
            output.append({
                "name": spec.name,
                "description": spec.description,
                "permission": spec.permission.value,
                "requires_confirmation": spec.requires_confirmation,
                "arguments_schema": spec.arguments_model.model_json_schema(),
                "tags": list(spec.tags),
            })
        return output

    def capability_report(self) -> list[dict[str, Any]]:
        """V5 能力状态报告（独立于冻结的 specs()）。"""
        report = []
        for spec in sorted(self._tools.values(), key=lambda item: item.name):
            report.append({
                "tool_id": spec.name,
                "version": spec.version,
                "status": spec.status.value,
                "status_reason": spec.status_reason,
                "permission": spec.permission.value,
                "requires_confirmation": spec.requires_confirmation,
                "timeout_s": spec.timeout_s,
                "side_effects": list(spec.side_effects),
                "dependencies": list(spec.dependencies),
            })
        return report

    def call(self, name: str, arguments: dict[str, Any] | None = None,
             confirm: bool = False) -> ToolResult:
        """兼容 facade：签名与语义与 V4 完全一致，委托统一执行器。"""
        return self._executor.execute(name, arguments, confirm=confirm)
