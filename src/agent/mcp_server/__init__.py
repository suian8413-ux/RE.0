"""只读 MCP Server：`python -m src.agent.mcp_server` 以 stdio 启动。"""

from .server import build_server, main

__all__ = ["build_server", "main"]
