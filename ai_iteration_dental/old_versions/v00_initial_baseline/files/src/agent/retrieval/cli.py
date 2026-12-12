"""项目检索 CLI：便于人工验证与阶段四 MCP 工具包装。

用法：
    python -m src.agent.retrieval.cli files --pattern "*.py" --scope src/agent
    python -m src.agent.retrieval.cli code --query "YOUR_QUERY" --scope src
    python -m src.agent.retrieval.cli symbols --name UNet3D --kind class
    python -m src.agent.retrieval.cli outline --path src/train/model.py
    python -m src.agent.retrieval.cli read --path src/train/model.py --start 72 --end 90
    python -m src.agent.retrieval.cli index --rebuild

所有命令输出 JSON；失败时返回 `{"ok": false, "error": ...}` 且退出码非 0。
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import guard
from .index import ProjectIndex
from .outline import extract_outline
from .reader import read_lines
from .search import list_files, search_code, search_symbols


def _emit(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RE.0 只读项目检索")
    sub = parser.add_subparsers(dest="command", required=True)

    p_files = sub.add_parser("files", help="列出授权文件")
    p_files.add_argument("--pattern", default="*")
    p_files.add_argument("--scope", default=None)
    p_files.add_argument("--limit", type=int, default=200)

    p_code = sub.add_parser("code", help="逐行代码/文本检索")
    p_code.add_argument("--query", required=True)
    p_code.add_argument("--scope", default=None)
    p_code.add_argument("--regex", action="store_true")
    p_code.add_argument("--context", type=int, default=2)
    p_code.add_argument("--limit", type=int, default=50)
    p_code.add_argument("--case-sensitive", action="store_true")

    p_sym = sub.add_parser("symbols", help="函数/类/方法结构检索")
    p_sym.add_argument("--name", required=True)
    p_sym.add_argument("--kind", default=None,
                       choices=["function", "class", "method"])
    p_sym.add_argument("--scope", default=None)
    p_sym.add_argument("--limit", type=int, default=50)

    p_out = sub.add_parser("outline", help="提取单文件结构")
    p_out.add_argument("--path", required=True)

    p_read = sub.add_parser("read", help="按行范围读取")
    p_read.add_argument("--path", required=True)
    p_read.add_argument("--start", type=int, default=1)
    p_read.add_argument("--end", type=int, default=None)
    p_read.add_argument("--max-lines", type=int, default=200)

    p_idx = sub.add_parser("index", help="检查/重建索引")
    p_idx.add_argument("--rebuild", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.command == "files":
            _emit(list_files(args.pattern, scope=args.scope, limit=args.limit))
        elif args.command == "code":
            _emit(search_code(
                args.query, scope=args.scope, regex=args.regex,
                context=args.context, limit=args.limit,
                case_sensitive=args.case_sensitive))
        elif args.command == "symbols":
            _emit(search_symbols(args.name, kind=args.kind,
                                 scope=args.scope, limit=args.limit))
        elif args.command == "outline":
            _emit(extract_outline(args.path))
        elif args.command == "read":
            _emit(read_lines(args.path, start=args.start, end=args.end,
                             max_lines=args.max_lines))
        elif args.command == "index":
            idx = ProjectIndex()
            payload = idx.refresh(force=args.rebuild)
            _emit({"ok": True, "index_path": str(idx.index_path),
                   "file_count": payload.payload.get("file_count"),
                   "stale": False})
        else:
            parser.error("未知命令")
    except (guard.RetrievalError, ValueError, OSError) as exc:
        _emit({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
