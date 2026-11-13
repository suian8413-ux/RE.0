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


_JSON_TYPE_CHECKS: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list, tuple),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}


def _check_json_schema(value: Any, schema: dict[str, Any], path: str) -> list[str]:
    """JSON Schema 子集校验（type / required / properties / items）。

    M3-B1：只做结构性校验，不实现完整 JSON Schema 规范。
    目的是让「工具声称的输出」与「实际返回」可机器核对，
    避免把契约不符的结果当成功返回。
    """
    problems: list[str] = []
    if not isinstance(schema, dict):
        return problems
    declared = schema.get("type")
    if declared:
        types = declared if isinstance(declared, list) else [declared]
        allowed: list[type] = []
        for name in types:
            allowed.extend(_JSON_TYPE_CHECKS.get(str(name), ()))
        if allowed and not isinstance(value, tuple(allowed)):
            problems.append(f"{path}: 期望 {declared}，实际 {type(value).__name__}")
            return problems
    if isinstance(value, dict):
        for key in schema.get("required") or []:
            if key not in value:
                problems.append(f"{path}.{key}: 缺少必填字段")
        for key, sub in (schema.get("properties") or {}).items():
            if key in value:
                problems.extend(
                    _check_json_schema(value[key], sub, f"{path}.{key}"))
    if isinstance(value, (list, tuple)) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            problems.extend(
                _check_json_schema(item, schema["items"], f"{path}[{index}]"))
    return problems


class ToolExecutor:
    """统一执行内核。持有工具查找函数，避免依赖具体注册表实现。"""
    def __init__(self, lookup: Callable[[str], Any],
                 audit_logger: AuditLogger | None = None,
                 authority: Any | None = None) -> None:
        self._lookup = lookup
        self._audit = audit_logger
        # M3-A：统一执行入口持有服务端授权账本；裸 confirm=True 不再放行高风险工具。
        self._authority = authority

    # ------------------------------------------------------------------
    # 内核：执行并产出既有 ToolResult envelope（语义与 V4 完全一致）
    # ------------------------------------------------------------------

    def execute(self, name: str, arguments: dict[str, Any] | None = None,
                confirm: bool = False,
                confirmation_token: str | None = None,
                grant_context: dict[str, Any] | None = None) -> ToolResult:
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

        # ── M3-A 统一授权门禁 ──────────────────────────────────────
        # 高风险工具（requires_confirmation）只接受服务端签发并一次性消费的票据。
        # 裸 confirm=True、客户端 step_id、客户端 token 都不是授权。
        if spec.requires_confirmation:
            if not confirmation_token:
                return finish(False, error=ToolError(
                    code="confirmation_required",
                    message=(f"工具 {name} 需要服务端签发的确认票据；"
                             "裸 confirm 标记不构成授权")))
            authority = self._authority
            if authority is None:
                from src.agent.v5.authorization import get_authority
                authority = get_authority()
            # M4-A4：先判实例归属。别家实例签发的票在本账本里必然不存在，
            # 若不区分，多 worker 部署只会得到含糊的「票据无效」而无从排查。
            accepts = getattr(authority, "accepts", None)
            if callable(accepts) and not accepts(confirmation_token):
                issuer = getattr(authority, "instance_of", lambda t: None)(
                    confirmation_token)
                self_instance = getattr(authority, "instance_id", "?")
                return finish(False, error=ToolError(
                    code="ticket_from_other_instance",
                    message=(f"该确认票据由实例 {issuer} 签发，当前实例为 "
                             f"{self_instance}，无法校验；票据未执行。"
                             "多 worker 部署需启用 sticky session 或"
                             "外置票据账本（见 M4-A ADR-004）")))
            ctx = grant_context or {}
            grant = authority.consume(
                confirmation_token,
                principal=str(ctx.get("principal") or ""),
                conversation_id=str(ctx.get("conversation_id") or ""),
                plan_id=str(ctx.get("plan_id") or ""),
                plan_version=ctx.get("plan_version") or 0,
                step_id=str(ctx.get("step_id") or ""),
                tool_id=name, arguments=arguments,
                task_id=ctx.get("task_id"),
            )
            if grant is None:
                return finish(False, error=ToolError(
                    code="authorization_denied",
                    message=(f"工具 {name} 的确认票据无效、已过期、已使用、"
                             "已撤销或与绑定上下文不匹配")))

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
        # M3-B1：声明了 output_schema 的工具，返回前做结构校验。
        # 契约不符即判失败——不允许把不符契约的数据当作成功结果。
        output_schema = getattr(spec, "output_schema", None)
        if output_schema:
            violations = _check_json_schema(data, output_schema, "$")
            if violations:
                return finish(False, error=ToolError(
                    code="output_contract_violation",
                    message=(f"工具 {name} 的输出不符合声明的 output_schema："
                             + "；".join(violations[:5]))))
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
        result = self.execute(
            request.tool_id, request.arguments,
            confirm=request.confirm,
            confirmation_token=request.confirmation_token,
            grant_context=request.grant_context)
        duration_ms = (time.perf_counter() - started) * 1000.0
        out = ToolCallResult.from_tool_result(
            result, task_id=request.task_id, caller=request.caller,
            duration_ms=duration_ms, status=status_value)
        # DEGRADED 属可执行降级：补警告而非报错（区别于 UNAVAILABLE）
        if (result.ok and status_value == ToolStatus.DEGRADED.value):
            reason = getattr(spec, "status_reason", "") or "存在已登记限制"
            out.warnings = list(out.warnings) + [f"TOOL_DEGRADED: {reason}"]
        return out
