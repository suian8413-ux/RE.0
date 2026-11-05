"""Agent 工具注册表：统一权限、参数校验、异常包装与审计。

设计：
  - READ：只读，无需确认；
  - SAFE_ACTION：写文件/跑模型，按工具配置是否需要确认；
  - DANGEROUS：默认拒绝注册，VLM 看不到；
  - 所有工具返回统一 ToolResult envelope，VLM 只看 ok/error.code。

用法：
    registry = ToolRegistry()
    registry.register(ToolSpec(...))
    result = registry.call("list_samples", {"limit": 5}, confirm=False)
"""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError

from src.agent.io.audit import AuditLogger, new_audit_id


class PermissionLevel(str, Enum):
    READ = "READ"
    SAFE_ACTION = "SAFE_ACTION"
    DANGEROUS = "DANGEROUS"


class ToolError(BaseModel):
    code: str
    message: str


class ToolResult(BaseModel):
    ok: bool
    tool: str
    data: Any = None
    warnings: list[str] = Field(default_factory=list)
    error: ToolError | None = None
    audit_id: str


class ToolExecutionError(RuntimeError):
    """工具内部可预期的失败，带错误码。"""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


class ToolTimeout(RuntimeError):
    """V4.3.1：工具执行超过 ToolSpec.timeout_s。"""


def _call_with_timeout(handler: Callable[[Any], Any], parsed: Any,
                       timeout_s: float) -> Any:
    """在守护线程中执行 handler；超时立即返回，避免 HTTP/任务被挂死。

    说明：Python 无法安全强杀线程，超时后后台线程可能继续运行；
    因此超时只作为"调用方不再等待"的边界，必须在任务结果中标记失败。
    """
    outcome: queue.Queue = queue.Queue(maxsize=1)

    def _target() -> None:
        try:
            outcome.put(("ok", handler(parsed)))
        except BaseException as exc:  # noqa: BLE001 — 原样回传给调用线程
            outcome.put(("error", exc))

    worker = threading.Thread(target=_target, daemon=True,
                              name="re0-tool-call")
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise ToolTimeout(f"工具执行超过 {timeout_s}s")
    kind, payload = outcome.get_nowait()
    if kind == "error":
        raise payload
    return payload


@dataclass
class ToolSpec:
    name: str
    description: str
    permission: PermissionLevel
    arguments_model: type[BaseModel]
    handler: Callable[[BaseModel], Any]
    requires_confirmation: bool = False
    timeout_s: float | None = None
    tags: list[str] = field(default_factory=list)


class ToolRegistry:
    def __init__(self, audit_logger: AuditLogger | None = None,
                 allow_dangerous: bool = False) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._audit = audit_logger
        self._allow_dangerous = allow_dangerous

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
        """给 VLM Router / system prompt 用的工具清单。"""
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

    def call(self, name: str, arguments: dict[str, Any] | None = None,
             confirm: bool = False) -> ToolResult:
        arguments = dict(arguments or {})
        audit_id = new_audit_id()
        started = time.perf_counter()

        def finish(ok: bool, data: Any = None,
                   error: ToolError | None = None) -> ToolResult:
            duration_ms = (time.perf_counter() - started) * 1000.0
            if self._audit is not None:
                try:
                    self._audit.log(
                        audit_id=audit_id, tool=name,
                        permission=spec.permission.value
                        if "spec" in locals() else "UNKNOWN",
                        arguments=arguments, ok=ok,
                        error=error.model_dump() if error else None,
                        duration_ms=duration_ms)
                except OSError:
                    pass
            return ToolResult(
                ok=ok, tool=name, data=data,
                warnings=[], error=error, audit_id=audit_id)

        try:
            spec = self.get(name)
        except KeyError:
            return finish(False, error=ToolError(
                code="unknown_tool", message=f"未注册的工具：{name}"))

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
                data = _call_with_timeout(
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
