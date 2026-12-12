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


# M3-B1：幂等性声明。只允许这三个值，避免自由文本导致契约不可校验。
IDEMPOTENCY_VALUES = frozenset({"pure", "idempotent", "non_idempotent", "unknown"})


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
    # ---- M3-B1 新增可选字段（契约完备性；默认值保证 14 个旧注册零改动） ----
    # output_schema：JSON Schema 子集（type / required / properties）。
    #   声明后由 ToolExecutor 在返回前做结构校验，不匹配即判失败，
    #   不允许把契约不符的结果当作成功返回。
    output_schema: dict[str, Any] | None = None
    # idempotency：pure（无副作用可重复）/ idempotent（重复执行结果相同）/
    #   non_idempotent（重复执行产生新产物，需显式 overwrite 策略）。
    idempotency: str = "unknown"
    # audit_metadata：写入审计的附加静态信息（数据域 / 合规标记 / 归属模块）。
    audit_metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.idempotency not in IDEMPOTENCY_VALUES:
            raise ValueError(
                f"工具 {self.name} 的 idempotency 非法：{self.idempotency!r}；"
                f"允许 {sorted(IDEMPOTENCY_VALUES)}")

    # 语义等价字段的显式映射（M3-B1 契约 §4.3）：
    #   tool_id      == name
    #   risk_level   == permission.value
    #   permission_tags == tags
    #   input_schema == arguments_model.model_json_schema()
    @property
    def tool_id(self) -> str:
        return self.name

    @property
    def risk_level(self) -> str:
        return self.permission.value

    def input_schema(self) -> dict[str, Any]:
        return self.arguments_model.model_json_schema()

    def schema_contract(self) -> dict[str, Any]:
        """§4.3 十二项契约的机器可读输出（不改变 specs() 冻结契约）。"""
        return {
            "tool_id": self.tool_id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "status": self.status.value,
            "status_reason": self.status_reason,
            "input_schema": self.input_schema(),
            "output_schema": self.output_schema,
            "requires_confirmation": self.requires_confirmation,
            "risk_level": self.risk_level,
            "permission_tags": list(self.tags),
            "timeout_s": self.timeout_s,
            "idempotency": self.idempotency,
            "side_effects": list(self.side_effects),
            "dependencies": list(self.dependencies),
            "audit_metadata": dict(self.audit_metadata),
        }


class ToolRegistry:
    def __init__(self, audit_logger: AuditLogger | None = None,
                 allow_dangerous: bool = False) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._audit = audit_logger
        self._allow_dangerous = allow_dangerous
        self._executor = ToolExecutor(self._lookup, audit_logger)

    def _lookup(self, name: str) -> ToolSpec:
        return self.get(name)

    @property
    def audit_logger(self) -> AuditLogger | None:
        """注册表当前使用的审计器（M3-E：V5 统一服务复用它，不另建审计流）。

        未接入审计器时返回 None——调用方应保持「无审计」语义而不是伪造一条。
        """
        return self._audit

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

    def contract_report(self) -> list[dict[str, Any]]:
        """M3-B1：§4.3 十二项契约报告（独立于 capability_report）。"""
        return [spec.schema_contract()
                for spec in sorted(self._tools.values(), key=lambda i: i.name)]

    def contract_of(self, name: str) -> dict[str, Any]:
        return self.get(name).schema_contract()

    def contracts_complete(self, domain: str | None = None
                           ) -> tuple[bool, list[str]]:
        """契约完备性自检：需确认工具必须声明 output_schema 与 idempotency。

        ``domain`` 用于按 ``audit_metadata["domain"]`` 收窄范围。
        M3-B 只对 ``medical_imaging`` 域做强制要求：V4 既有 14 个工具的
        ``idempotency`` 尚未声明，属已登记的遗留差距（M3-D 决策），
        不为了「契约好看」而去改 V4 工具声明。
        """
        problems: list[str] = []
        for spec in sorted(self._tools.values(), key=lambda i: i.name):
            if domain is not None:
                if (spec.audit_metadata or {}).get("domain") != domain:
                    continue
            if spec.idempotency == "unknown":
                problems.append(f"{spec.name}: 未声明 idempotency")
            if spec.requires_confirmation and not spec.output_schema:
                problems.append(f"{spec.name}: 需确认工具未声明 output_schema")
            if spec.requires_confirmation and spec.idempotency == "pure":
                problems.append(
                    f"{spec.name}: 需确认工具不应声明 pure（有副作用）")
        return (not problems, problems)

    # M3-E/G8：牙科三域契约自检。`contracts_complete(domain=None)` 会把
    # V4 既有 14 个未声明 idempotency 的工具一并算作问题（M3-D 已登记的
    # 遗留差距），因此牙科门禁按域收窄，只对本轮新增的医学工具强制。
    DENTAL_CONTRACT_DOMAINS = ("dental_chain", "dental_missing",
                               "dental_restoration")

    def dental_contracts_complete(self) -> tuple[bool, list[str]]:
        """牙科工具（全链路/缺牙/修复）契约完备性自检。"""
        problems: list[str] = []
        for domain in self.DENTAL_CONTRACT_DOMAINS:
            _, issues = self.contracts_complete(domain=domain)
            problems.extend(issues)
        return (not problems, problems)

    def call(self, name: str, arguments: dict[str, Any] | None = None,
             confirm: bool = False,
             *, confirmation_token: str | None = None,
             grant_context: dict[str, Any] | None = None) -> ToolResult:
        """兼容 facade：既有 3 个位置参数与 V4 完全一致，委托统一执行器。

        M3-B2 追加仅关键字参数 ``confirmation_token`` / ``grant_context``，
        供 V5 票据授权路径使用；不传时行为与 V4 完全相同。
        """
        return self._executor.execute(
            name, arguments, confirm=confirm,
            confirmation_token=confirmation_token,
            grant_context=grant_context)
