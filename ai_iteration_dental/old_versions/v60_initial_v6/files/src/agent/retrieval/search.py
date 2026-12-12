"""文件搜索、代码搜索与符号搜索（全部只读）。

所有命中都带项目相对路径与 1-based 行号，可直接交给 evidence.Evidence
生成 `path:line` 引用，并用 reader.read_lines 复核。
"""

from __future__ import annotations

import fnmatch
import re
from typing import Any

from . import guard
from .evidence import Evidence
from .index import ProjectIndex
from .outline import find_symbols


def _in_scope(relative: str, scope: str | None) -> bool:
    if not scope:
        return True
    prefix = scope.strip().replace("\\", "/").rstrip("/")
    return relative == prefix or relative.startswith(prefix + "/")


def list_files(pattern: str = "*", scope: str | None = None,
              limit: int = 200, *, root: str | None = None) -> list[dict[str, Any]]:
    """按文件名/相对路径 glob 列出授权文件。"""
    results: list[dict[str, Any]] = []
    for path in guard.iter_source_files(root):
        relative = guard.relative_to(path, root)
        if not _in_scope(relative, scope):
            continue
        if not (fnmatch.fnmatch(relative, pattern)
                or fnmatch.fnmatch(path.name, pattern)):
            continue
        stat = path.stat()
        results.append({
            "path": relative,
            "size": stat.st_size,
            "suffix": path.suffix.lower(),
        })
        if len(results) >= limit:
            break
    return results


def search_code(query: str, scope: str | None = None, *, regex: bool = False,
                context: int = 2, limit: int = 50,
                case_sensitive: bool = False,
                root: str | None = None) -> dict[str, Any]:
    """逐行检索授权文本；返回命中、上下文、扫描统计与跳过原因。"""
    if not query:
        raise ValueError("query 不能为空")
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        pattern = re.compile(query if regex else re.escape(query), flags)
    except re.error as exc:
        raise ValueError(f"非法正则：{exc}") from exc
    context = max(0, int(context))

    hits: list[dict[str, Any]] = []
    skipped: list[str] = []
    scanned = 0
    truncated = False
    for path in guard.iter_source_files(root):
        relative = guard.relative_to(path, root)
        if not _in_scope(relative, scope):
            continue
        try:
            text = guard.read_text(relative, root=root)
        except guard.FileTooLarge:
            skipped.append(relative)
            continue
        except guard.RetrievalError as exc:
            skipped.append(f"{relative}: {exc}")
            continue
        scanned += 1
        lines = text.splitlines()
        for index, line in enumerate(lines):
            match = pattern.search(line[:guard.MAX_LINE_CHARS])
            if not match:
                continue
            before = [
                {"no": number + 1,
                 "text": lines[number][:guard.MAX_LINE_CHARS]}
                for number in range(max(0, index - context), index)
            ]
            after = [
                {"no": number + 1,
                 "text": lines[number][:guard.MAX_LINE_CHARS]}
                for number in range(index + 1,
                                   min(len(lines), index + 1 + context))
            ]
            body = line[:guard.MAX_LINE_CHARS]
            hits.append({
                "path": relative,
                "line": index + 1,
                "column": match.start() + 1,
                "text": body,
                "before": before,
                "after": after,
                "evidence": Evidence(path=relative, line=index + 1,
                                     kind="code", snippet=body.strip()).cite(),
            })
            if len(hits) >= limit:
                truncated = True
                break
        if truncated:
            break
    return {
        "query": query,
        "regex": regex,
        "scope": scope,
        "hits": hits,
        "scanned_files": scanned,
        "skipped": skipped,
        "truncated": truncated,
    }


def search_symbols(name: str, kind: str | None = None,
                   scope: str | None = None, limit: int = 50,
                   *, index: ProjectIndex | None = None,
                   root: str | None = None) -> list[dict[str, Any]]:
    """在索引的 outline 里按符号名/类型搜索（函数、类、方法）。"""
    if not name:
        raise ValueError("name 不能为空")
    idx = index if index is not None else ProjectIndex(root=root).refresh()
    results: list[dict[str, Any]] = []
    for path, outline in idx.outlines():
        if not _in_scope(path, scope):
            continue
        for item in find_symbols(outline, name, kind):
            line = int(item.get("lineno") or 0)
            end_line = int(item.get("end_lineno") or 0)
            signature = str(item.get("signature") or "")
            results.append({
                "path": path,
                "name": item.get("name"),
                "symbol_kind": item.get("kind"),
                "parent": item.get("parent"),
                "line": line,
                "end_line": end_line,
                "signature": signature,
                "doc": item.get("doc"),
                "text": signature,
                "evidence": Evidence(
                    path=path, line=line, end_line=end_line,
                    kind="symbol", snippet=signature).cite(),
            })
            if len(results) >= limit:
                return results
    return results
