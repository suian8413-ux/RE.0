# -*- coding: utf-8 -*-
"""V5.0 Phase 1.2 统一工具协议（Tool Protocol）。

设计约束（phase1_implementation_plan_v1_2.md §4.3/§4.4.2）：
  - 现有 ToolResult envelope {ok, tool, data, warnings, error, audit_id} 不变；
  - ToolCallRequest / ToolCallResult 为新增结构，必须提供与 ToolResult 的
    明确双向映射，不得破坏旧消费者；
  - 能力状态四态：AVAILABLE / DEGRADED / UNAVAILABLE / NOT_IMPLEMENTED；
  - 状态必须来自真实检测或明确配置，不允许仅凭注册就认定 AVAILABLE
    （本模块的默认 AVAILABLE 仅用于 V4.3.1 已真实验收的 14 个存量工具，
    新工具必须显式声明状态）。

本模块同时承载原 registry.py 的共享原语（PermissionLevel / ToolError /
ToolResult / ToolExecutionError / ToolTimeout / 超时执行器），registry.py
通过 re-export 保持既有导入路径兼容（chat/agent.py 等消费者零改动）。
"""
from __future__ import annotations

import queue
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, Field

from src.agent.io.audit import new_audit_id

# ---------------------------------------------------------------------------
# 既有原语（自 registry.py 迁移，语义零改动）
# ---------------------------------------------------------------------------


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


def call_with_timeout(handler: Callable[[Any], Any], parsed: Any,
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


# ---------------------------------------------------------------------------
# V5 新增：能力状态
# ---------------------------------------------------------------------------


class ToolStatus(str, Enum):
    """V5 统一能力四态。禁止由"是否注册"推导；必须显式声明或真实检测。"""

    AVAILABLE = "AVAILABLE"          # 依赖、配置和能力检查全部通过
    DEGRADED = "DEGRADED"            # 可执行但存在已登记限制（须附原因）
    UNAVAILABLE = "UNAVAILABLE"      # 已实现但当前环境不可用（如模型缺失）
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"  # 尚未实现


# ---------------------------------------------------------------------------
# V5 新增：统一错误码（v1.2 方案 §4.6 建议类别）
# ---------------------------------------------------------------------------

V5_ERROR_CODES = {
    "TOOL_NOT_FOUND",
    "TOOL_UNAVAILABLE",
    "TOOL_DEGRADED",
    "INVALID_ARGUMENT",
    "PERMISSION_DENIED",
    "CONFIRMATION_REQUIRED",
    "TOOL_TIMEOUT",
    "TOOL_EXECUTION_FAILED",
    "DEPENDENCY_MISSING",
    "RESULT_INVALID",
    "TASK_CANCELLED",
}

# V4 错误码 → V5 统一错误码映射（ToolResult.error.code 为旧词表）
_LEGACY_CODE_MAP = {
    "unknown_tool": "TOOL_NOT_FOUND",
    "tool_not_available": "TOOL_UNAVAILABLE",
    "invalid_arguments": "INVALID_ARGUMENT",
    "confirmation_required": "CONFIRMATION_REQUIRED",
    "timeout": "TOOL_TIMEOUT",
    "tool_error": "TOOL_EXECUTION_FAILED",
    "not_found": "TOOL_EXECUTION_FAILED",
    "permission_denied": "PERMISSION_DENIED",
    "unavailable": "TOOL_UNAVAILABLE",
    "not_implemented": "TOOL_EXECUTION_FAILED",
}


def map_error_code(legacy_code: str) -> str:
    """V4 错误码 → V5 统一错误码；未知码原样保留（不静默改写）。"""
    return _LEGACY_CODE_MAP.get(legacy_code, legacy_code)


# ---------------------------------------------------------------------------
# V5 新增：统一调用请求 / 结果
# ---------------------------------------------------------------------------


@dataclass
class ToolCallRequest:
    """统一工具调用请求（v1.2 方案 §4.5 结构建议）。"""

    tool_id: str
    arguments: dict[str, Any] = field(default_factory=dict)
    task_id: str | None = None
    caller: str = "agent"
    confirm: bool = False  # 兼容字段；M3-A 起**不再构成授权**
    confirmation_token: str | None = None
    # M3-A：服务端授权上下文（principal/conversation_id/plan_id/
    # plan_version/step_id/task_id）。只能由服务端构造，客户端字段一律忽略。
    grant_context: dict[str, Any] | None = None


@dataclass
class ToolCallResult:
    """统一工具调用结果；与 ToolResult 存在明确双向映射。"""

    ok: bool
    tool_id: str
    data: Any = None
    error_code: str | None = None      # V5 统一错误码（映射自 ToolError.code）
    error_message: str | None = None
    warnings: list[str] = field(default_factory=list)
    audit_id: str = ""
    task_id: str | None = None
    caller: str = "agent"
    duration_ms: float | None = None
    status: str | None = None          # 命中工具的 ToolStatus（可空）

    # ---- 与既有 ToolResult envelope 的映射（v1.2 方案 §4.4.2 表格） ----

    def to_tool_result(self) -> ToolResult:
        """映射为既有 envelope；旧消费者可零改动消费。"""
        error = None
        if not self.ok:
            error = ToolError(code=self.error_code or "TOOL_EXECUTION_FAILED",
                              message=self.error_message or "")
        return ToolResult(ok=self.ok, tool=self.tool_id, data=self.data,
                          warnings=list(self.warnings), error=error,
                          audit_id=self.audit_id)

    @classmethod
    def from_tool_result(cls, result: ToolResult, *,
                         task_id: str | None = None,
                         caller: str = "agent",
                         duration_ms: float | None = None,
                         status: str | None = None) -> "ToolCallResult":
        """自既有 envelope 构造；tool 字段即 V5 tool_id（别名注册表中两者一致）。"""
        return cls(
            ok=result.ok,
            tool_id=result.tool,
            data=result.data,
            error_code=(map_error_code(result.error.code)
                        if result.error else None),
            error_message=(result.error.message if result.error else None),
            warnings=list(result.warnings),
            audit_id=result.audit_id,
            task_id=task_id,
            caller=caller,
            duration_ms=duration_ms,
            status=status,
        )
