"""阶段二：RE.0 项目检索系统（只读、标准库实现）。

对外 API（供阶段四 MCP Server 与阶段五 Agent Router 复用）：
    guard.is_allowed / guard.resolve / guard.read_text
    list_files / search_code / search_symbols
    extract_outline / read_lines
    ProjectIndex（mtime 失效与刷新）
    Evidence（统一 path:line 证据引用）
"""

from . import guard
from .evidence import Evidence, format_citations, from_hit
from .index import ProjectIndex
from .outline import extract_outline, find_symbols
from .reader import read_lines
from .search import list_files, search_code, search_symbols

__all__ = [
    "Evidence", "ProjectIndex", "extract_outline", "find_symbols",
    "format_citations", "from_hit", "guard", "list_files", "read_lines",
    "search_code", "search_symbols",
]
