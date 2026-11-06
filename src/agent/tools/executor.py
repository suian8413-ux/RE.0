# -*- coding: utf-8 -*-
"""V5.0 Phase 1.2 统一工具执行器（Tool Executor）。

职责（v1.2 方案 §4.4）：输入校验、权限/确认检查、能力状态检查、
超时管理、工具执行、异常捕获与规范化、审计记录。

与 ToolRegistry 的关系：
  - ToolRegistry.call() 保留为兼容 facade，签名与 ToolResult envelope
    不变，内部委托本执行器的 legacy 路径；
  - V5 统一路径（ToolCallRequest → ToolCallResult）走同一执行内核，
    保证审计与错误语义一致。
"""
from __future__ import annotations

import time
from typing import Any, Callable

from pydantic import ValidationError

from src.agent.io.audit import AuditLogger, new_audit_id
from src.agent.tools.protocol import (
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


class ToolExecutor:
    """统一执行内核。持有工具查找函数，避免依赖具体注册表实现。"""

    def __init__(self, lookup: Callable[[str], Any],
                 audit_logger: AuditLogger | None = None) -> None:
        self._lookup = lookup
        self._audit = audit_logger

    # ------------------------------------------------------------------
    # 内核：执行并产出既有 ToolResult envelope（语义与 V4 完全一致）
    # ------------------------------------------------------------------

    def execute(self, name: str, arguments: dict[str, Any] | None = None,
                confirm: bool = False) -> ToolResult:
        arguments = dict(arguments or {})
        audit_id = new_audit_id()
        started = time.perf_counter()
        spec = None
        try:
            spec = self._lookup(name)
        except KeyError:
            spec = None

        def finish(ok: bool, data: Any = None,
                   error: ToolError | None = None) -> ToolResult:
            duration_ms = (time.perf_counter() - started) * 1000.0
            if self._audit is not None:
                try:
                    self._audit.log(
                        audit_id=audit_id, tool=name,
                        permission=spec.permission.value
                        if spec is not None else "UNKNOWN",
                        arguments=arguments, ok=ok,
                        error=error.model_dump() if error else None,
                        duration_ms=duration_ms)
                except OSError:
                    pass
            return ToolResult(
                ok=ok, tool=name, data=data,
                warnings=[], error=error, audit_id=audit_id)

        if spec is None:
            return finish(False, error=ToolError(
                code="unknown_tool", message=f"未注册的工具：{name}"))

        # 能力状态检查（V5）：NOT_IMPLEMENTED / UNAVAILABLE 不执行
        status = getattr(spec, "status", ToolStatus.AVAILABLE)
        if status == ToolStatus.NOT_IMPLEMENTED:
            return finish(False, error=ToolError(
                code="not_implemented",
                message=f"工具 {name} 尚未实现"
                        + (f"：{spec.status_reason}" if getattr(spec, 'status_reason', '') else "")))
        if status == ToolStatus.UNAVAILABLE:
            return finish(False, error=ToolError(
                code="unavailable",
                message=f"工具 {name} 当前环境不可用"
                        + (f"：{spec.status_reason}" if getattr(spec, 'status_reason', '') else "")))

        try:
            parsed = spec.arguments_model.model_validate(arguments)
        except ValidationError as exc:
            return finish(False, error=ToolError(
                code="invalid_arguments", message=str(exc)))

        if spec.requires_confirmation and not confirm:
            return finish(False, error=ToolError(
                code="confirmation_required",
                message=f"工具 {name} 需要确认；请设置 confirm=True"))

        try:
            if spec.timeout_s:
                data = call_with_timeout(
                    spec.handler, parsed, float(spec.timeout_s))
            else:
                data = spec.handler(parsed)
        except ToolTimeout as exc:
            return finish(False, error=ToolError(
                code="timeout", message=str(exc)))
        except ToolExecutionError as exc:
            return finish(False, error=ToolError(
                code=exc.code, message=exc.message))
        except FileNotFoundError as exc:
            return finish(False, error=ToolError(
                code="not_found", message=str(exc)))
        except PermissionError as exc:
            return finish(False, error=ToolError(
                code="permission_denied", message=str(exc)))
        except Exception as exc:  # noqa: BLE001
            return finish(False, error=ToolError(
                code="tool_error",
                message=f"{type(exc).__name__}: {exc}"))
        return finish(True, data=data)

    # ------------------------------------------------------------------
    # V5 统一路径
    # ------------------------------------------------------------------

    def execute_v5(self, request: ToolCallRequest) -> ToolCallResult:
        spec = None
        try:
            spec = self._lookup(request.tool_id)
        except KeyError:
            spec = None
        status_value = (spec.status.value if spec is not None
                        and getattr(spec, "status", None) is not None
                        else None)
        started = time.perf_counter()
        result = self.execute(request.tool_id, request.arguments,
                              confirm=request.confirm)
        duration_ms = (time.perf_counter() - started) * 1000.0
        out = ToolCallResult.from_tool_result(
            result, task_id=request.task_id, caller=request.caller,
            duration_ms=duration_ms, status=status_value)
        # DEGRADED 属可执行降级：补警告而非报错（区别于 UNAVAILABLE）
        if (result.ok and status_value == ToolStatus.DEGRADED.value):
            reason = getattr(spec, "status_reason", "") or "存在已登记限制"
            out.warnings = list(out.warnings) + [f"TOOL_DEGRADED: {reason}"]
        return out
