"""Agent Router（阶段五）：分类、调度、检索回退与确认语义。"""

from .classifier import DISAMBIGUATION, Classification, classify
from .dispatcher import (
    DispatchOutcome, RECOVERY_BY_CODE, required_keys, run_skill,
    validate_params)
from .router import AgentRouter, RouteResult

__all__ = [
    "DISAMBIGUATION",
    "AgentRouter",
    "Classification",
    "DispatchOutcome",
    "RECOVERY_BY_CODE",
    "RouteResult",
    "classify",
    "required_keys",
    "run_skill",
    "validate_params",
]


def __getattr__(name: str):
    """MCPBridge 惰性导出：未安装 mcp 时不应让整个 router 包不可导入。"""
    if name == "MCPBridge":
        from .mcp_bridge import MCPBridge
        return MCPBridge
    raise AttributeError(name)
