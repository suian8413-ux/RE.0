# -*- coding: utf-8 -*-
"""V5 工具注册表装配（单一入口）。

为什么需要这个模块：
  `ProjectToolbox` 在生产、CLI、MCP、pipeline 共 9 处被直接实例化；
  医学影像工具只应接入 **V5 Agent 路径**（迁移目标），不应改变 V4 CLI /
  MCP / pipeline 的工具表面。因此本模块只在 V5 的三个装配点被调用：

    1. ``src/server/app.py::_get_task_service``（生产唯一入口）
    2. ``src/server/v5_agent_api.py::_get_task_service``（无注入时的测试兜底）
    3. ``src/agent/v5/agent_core.py::_default_registry``（无 registry 时的兜底）

不修改 `project_tools.py` 的注册逻辑，避免影响 V4 既有工具契约。
"""
from __future__ import annotations

import os
from pathlib import Path

from src.agent.tools.registry import ToolRegistry

__all__ = ["build_v5_registry", "resolve_sample_kind"]


def resolve_sample_kind() -> str:
    """样本来源标记：默认 ``uploaded``（用户上传，非医学验证样本）。

    绝不默认成 ``verified``/``clinical`` —— 真实牙颌医学验证尚未完成。
    """
    return os.environ.get("RE0_IMAGING_SAMPLE_KIND", "uploaded").strip() or "uploaded"


def build_v5_registry(root_dir: str | Path | None = None, *,
                      db_path: str | Path | None = None,
                      sample_kind: str | None = None) -> ToolRegistry:
    """构建带 V4 工具 + 医学影像工具 + 缺牙分析 + 修复管理 + 预留契约的 V5 注册表。"""
    from src.agent.tools.imaging_tools import register_imaging_tools
    from src.agent.tools.chain_tools import register_chain_tools
    from src.agent.tools.missing_tools import register_missing_tools
    from src.agent.tools.project_tools import ProjectToolbox
    from src.agent.tools.reserved_tools import register_reserved_tools
    from src.agent.tools.restoration_tools import register_restoration_tools

    registry = ProjectToolbox(root_dir=root_dir).registry
    root = root_dir or Path(__file__).resolve().parents[3]
    register_imaging_tools(
        registry, root,
        db_path=db_path,
        sample_kind=sample_kind or resolve_sample_kind())
    register_missing_tools(registry, root)
    register_restoration_tools(registry, root)
    register_chain_tools(registry, root)
    register_reserved_tools(registry)
    return registry
