# -*- coding: utf-8 -*-
"""V4.3 M2：能力注册表（真实来源聚合，只读，不修改既有模块）。

四态：AVAILABLE / DEGRADED / UNAVAILABLE / NOT_IMPLEMENTED
数据来源（V4.3 §4.2）：ToolRegistry / Skills 注册表 / MCP 注册 /
权限系统 / 模型运行配置 / 测试状态。不根据提示词判断工具是否存在。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

AVAILABLE = "AVAILABLE"
DEGRADED = "DEGRADED"
UNAVAILABLE = "UNAVAILABLE"
NOT_IMPLEMENTED = "NOT_IMPLEMENTED"

_PERMISSION_NOTE = {
    "READ": "只读工具，可直接调用",
    "SAFE_ACTION": "写操作工具，执行前需要用户确认",
}


def _local_tools(root_dir: Path) -> list[dict[str, Any]]:
    """来自 ToolRegistry 真实注册表。

    TD-19（Phase 1.2 修正）：原注释"当前 13 个"过期，实测 14 个
    （tests/test_tool_executor_v5.py 断言数量防漂移）。
    """
    try:
        from src.agent.tools.project_tools import ProjectToolbox
        tb = ProjectToolbox(root_dir=root_dir)
        out = []
        for spec in tb.registry._tools.values():
            status = AVAILABLE
            note = _PERMISSION_NOTE.get(spec.permission.value,
                                        spec.permission.value)
            if spec.permission.value == "SAFE_ACTION":
                status = DEGRADED  # 可用但需确认
            out.append({
                "name": spec.name, "kind": "tool",
                "status": status, "description": spec.description,
                "permission": spec.permission.value, "note": note,
            })
        return out
    except Exception as exc:  # 注册表不可用时如实降级
        return [{"name": "tool_registry", "kind": "tool",
                 "status": UNAVAILABLE,
                 "description": f"工具注册表读取失败：{exc}"}]


def _skills(root_dir: Path) -> list[dict[str, Any]]:
    try:
        from src.agent.skills import build_skill_registry
        reg = build_skill_registry(root_dir)
        out = []
        for name in reg.names():
            spec = reg.get(name)
            out.append({"name": name, "kind": "skill", "status": AVAILABLE,
                        "description": getattr(spec.spec, "description", ""),
                        "note": "触发词自动调度"})
        return out
    except Exception as exc:
        return [{"name": "skills", "kind": "skill", "status": UNAVAILABLE,
                 "description": f"Skills 读取失败：{exc}"}]


def _mcp_tools() -> list[dict[str, Any]]:
    try:
        import asyncio
        from src.agent.mcp_server.server import build_server
        server = build_server()

        async def _collect():
            return await server.list_tools()

        tools = asyncio.run(_collect())
        out = []
        for t in tools:
            ro = bool(t.annotations and t.annotations.read_only_hint) \
                if t.annotations else None
            out.append({
                "name": t.name, "kind": "mcp",
                "status": AVAILABLE,
                "description": (t.description or "")[:100],
                "note": ("stdio 按需拉起，连接状态不适用"
                         if ro else "受限执行（readOnlyHint=False）"),
            })
        return out
    except Exception as exc:
        return [{"name": "mcp", "kind": "mcp", "status": UNAVAILABLE,
                 "description": f"MCP 注册读取失败：{exc}"}]


def _special() -> list[dict[str, Any]]:
    """非工具类能力的真实状态（来源：测试/审计/任务书验收记录）。"""
    return [
        {"name": "visual_diagnosis", "kind": "capability",
         "status": NOT_IMPLEMENTED,
         "description": "直接看图判断牙齿边界/几何缺陷",
         "note": "视觉塔未做针对性训练与验证；质检走程序化指标，"
                 "视觉 QC 需独立模型或人工复核"},
        {"name": "auto_finetune", "kind": "capability",
         "status": UNAVAILABLE,
         "description": "自动启动模型重训",
         "note": "DANGEROUS 权限，必须人工授权；训练前预检可用"
                 "（model-training Skill）"},
        {"name": "dangerous_operations", "kind": "capability",
         "status": UNAVAILABLE,
         "description": "删除数据/覆盖权重/修改权限",
         "note": "权限系统禁止自主执行，需人工授权"},
    ]


def get_capabilities(root_dir: str | Path) -> dict[str, Any]:
    root = Path(root_dir)
    caps = _local_tools(root) + _skills(root) + _mcp_tools() + _special()
    by_status: dict[str, int] = {}
    for c in caps:
        by_status[c["status"]] = by_status.get(c["status"], 0) + 1
    return {"capabilities": caps, "by_status": by_status,
            "total": len(caps)}


def get_capability(name: str, root_dir: str | Path) -> dict[str, Any] | None:
    for c in get_capabilities(root_dir)["capabilities"]:
        if c["name"] == name:
            return c
    return None


def check_capability(name: str, root_dir: str | Path) -> dict[str, Any]:
    """单项能力检查；不存在时明确 NOT_IMPLEMENTED，不编造。"""
    cap = get_capability(name, root_dir)
    if cap is None:
        return {"name": name, "status": NOT_IMPLEMENTED,
                "note": "当前系统未注册该能力，不能执行。"}
    return cap


def get_capability_summary(root_dir: str | Path) -> str:
    """面向用户的中文能力说明（IDENTITY/CAPABILITY 意图使用）。"""
    data = get_capabilities(root_dir)
    tools = [c for c in data["capabilities"] if c["kind"] == "tool"
             and c["status"] in (AVAILABLE, DEGRADED)]
    skills = [c for c in data["capabilities"] if c["kind"] == "skill"
              and c["status"] == AVAILABLE]
    lines = [
        f"当前可用：{len(tools)} 个项目工具、{len(skills)} 个 Skills"
        f"（含列病例/读指标/判颌/FDI 解释/文档检索/分割/渲染/报告）。"]
    lines.append("受限：分割与渲染等写操作执行前需要确认；"
                 "自动重训、删除数据、改权限不可自主执行（需人工授权）。")
    lines.append("未实现：直接看图做视觉诊断（视觉塔未训练；"
                 "质检走程序化指标）。")
    return "\n".join(lines)
