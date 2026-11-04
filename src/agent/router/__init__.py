"""Agent Router（阶段五）：分类、调度、检索回退与确认语义。"""

from .classifier import DISAMBIGUATION, Classification, classify
from .dispatcher import (
    DispatchOutcome, RECOVERY_BY_CODE, required_keys, run_skill,
    validate_params)
from .mcp_bridge import MCPBridge
from .router import AgentRouter, RouteResult

__all__ = [
    "DISAMBIGUATION",
    "AgentRouter",
    "Classification",
    "DispatchOutcome",
    "MCPBridge",
    "RECOVERY_BY_CODE",
    "RouteResult",
    "classify",
    "required_keys",
    "run_skill",
    "validate_params",
]
