# -*- coding: utf-8 -*-
"""安全基元：文件读取边界的路径约束（M4-A5 / R-M3B-09）。

为什么单独成包：约束必须落在**真正读文件的那一层**，而不是 Agent 的
参数解析层。参数层的校验可以被绕过（换一个调用入口就没了），读边界的
校验绕不过去——文件总要在这里被打开。

十条要求与实现的对应关系见 ``docs/migration/v4_to_v5/M4A5_PATH_SAFETY.md``。
"""
from __future__ import annotations

from src.agent.security.path_guard import (
    ALLOWED_SUFFIXES,
    InputPolicy,
    PathGuardError,
    VerifiedInput,
    detect_mesh_format,
    open_input,
    policy_from_env,
    resolve_input,
)

__all__ = [
    "ALLOWED_SUFFIXES", "InputPolicy", "PathGuardError", "VerifiedInput",
    "detect_mesh_format", "open_input", "policy_from_env", "resolve_input",
]
