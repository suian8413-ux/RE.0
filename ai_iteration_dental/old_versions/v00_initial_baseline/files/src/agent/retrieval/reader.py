"""按需读取：带 1-based 行号的行范围读取，供证据复核。

逐行流式读取，不把整个文件载入内存；行号与 `search_code` / `outline`
的行号口径一致，可直接用 `path:line` 回查。
"""

from __future__ import annotations

from typing import Any

from . import guard


def read_lines(relative: str, start: int = 1, end: int | None = None,
               max_lines: int = 200, *, root: str | None = None) -> dict[str, Any]:
    """返回 {path, total_lines, start_line, end_line, lines, truncated}。"""
    relative = guard.normalize_relative(relative)
    path = guard.resolve(relative, root=root, must_exist=True)
    start = max(1, int(start))
    if end is not None:
        end = int(end)
        if end < start:
            raise ValueError("end 不能小于 start")
    max_lines = max(1, int(max_lines))

    collected: list[dict[str, Any]] = []
    total_lines = 0
    truncated = False
    try:
        handle = path.open("r", encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise guard.PathDenied(f"非 UTF-8 文本文件：{relative}") from exc
    with handle:
        for number, raw in enumerate(handle, 1):
            total_lines = number
            if number < start:
                continue
            # 继续遍历以得到准确的总行数，但不收集范围外的行。
            # 早期实现在这里 break，导致 total_lines 变成「扫到的行数」而非文件行数。
            if end is not None and number > end:
                continue
            if len(collected) >= max_lines:
                truncated = True
                continue
            collected.append({
                "no": number,
                "text": raw.rstrip("\r\n")[:guard.MAX_LINE_CHARS],
            })
    return {
        "path": relative,
        "total_lines": total_lines,
        "start_line": start,
        "end_line": collected[-1]["no"] if collected else start,
        "lines": collected,
        "truncated": truncated,
    }
