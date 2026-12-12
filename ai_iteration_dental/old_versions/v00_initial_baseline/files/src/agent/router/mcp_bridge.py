"""MCP 桥：Router 对 8 个只读工具的进程内调用入口。

说明（如实）：
  - 阶段四的 MCP Server 通过 stdio 对外暴露这 8 个工具；
  - Router 与 Server 同进程时，直接复用同一批工具函数（src.agent.mcp_server.server），
    行为与 MCP 协议调用一致（同一实现、同一校验），差别只是少了 JSON-RPC 序列化；
  - 协议级正确性已由 tests/test_mcp_server.py 第 [6] 组验证。
"""

from __future__ import annotations

from typing import Any

from src.agent.mcp_server.server import (
    get_file_outline, get_git_diff, get_git_status, list_model_checkpoints,
    list_project_files, read_project_file, read_training_metrics,
    search_project_code)


class MCPBridge:
    """只读工具的进程内门面；每个方法返回与 MCP call_tool 相同的 dict。"""

    def list_files(self, pattern: str = "*", scope: str = "",
                   limit: int = 200) -> dict[str, Any]:
        return list_project_files(pattern, scope, limit)

    def search_code(self, query: str, scope: str = "", regex: bool = False,
                    context: int = 2, limit: int = 50,
                    case_sensitive: bool = False) -> dict[str, Any]:
        return search_project_code(query, scope, regex, context, limit,
                                   case_sensitive)

    def read_file(self, path: str, start: int = 1, end: int = 0,
                  max_lines: int = 200) -> dict[str, Any]:
        return read_project_file(path, start, end, max_lines)

    def outline(self, path: str) -> dict[str, Any]:
        return get_file_outline(path)

    def git_status(self) -> dict[str, Any]:
        return get_git_status()

    def git_diff(self, stat_only: bool = True,
                 unified: int = 3) -> dict[str, Any]:
        return get_git_diff(stat_only, unified)

    def training_metrics(self, sample_id: str = "") -> dict[str, Any]:
        return read_training_metrics(sample_id)

    def checkpoints(self) -> dict[str, Any]:
        return list_model_checkpoints()
