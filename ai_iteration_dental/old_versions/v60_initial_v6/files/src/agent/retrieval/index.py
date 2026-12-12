"""轻量项目索引：文件清单 + Python 结构（outline）+ mtime 失效。

刻意不使用向量数据库（任务书第四节）：只缓存「有哪些文件、每个文件有哪些
符号、行号是多少」，内容检索仍然按需读原文件，保证证据永远来自当前代码。
索引落在 `data/processed/project_retrieval/`，该目录已被 .gitignore 排除。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from . import guard
from .outline import extract_outline

DEFAULT_INDEX_RELATIVE = "data/processed/project_retrieval/index.json"


class ProjectIndex:
    def __init__(self, *, root: str | Path | None = None,
                 index_path: str | Path | None = None) -> None:
        self.root = guard._root(root)
        self.index_path = (
            Path(index_path).resolve() if index_path is not None
            else self.root / DEFAULT_INDEX_RELATIVE)
        self._payload: dict[str, Any] | None = None

    def build(self) -> dict[str, Any]:
        files: list[dict[str, Any]] = []
        for path in guard.iter_source_files(self.root):
            relative = guard.relative_to(path, self.root)
            stat = path.stat()
            entry: dict[str, Any] = {
                "path": relative,
                "size": stat.st_size,
                "mtime": stat.st_mtime,
                "suffix": path.suffix.lower(),
            }
            if relative.endswith(".py"):
                entry["outline"] = extract_outline(relative, root=str(self.root))
            files.append(entry)
        payload = {
            "version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "root": str(self.root),
            "file_count": len(files),
            "files": files,
        }
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.index_path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False),
                             encoding="utf-8")
        temporary.replace(self.index_path)
        self._payload = payload
        return payload

    def is_stale(self) -> bool:
        """索引缺失/损坏，或任一授权源文件比索引新时返回 True。"""
        if not self.index_path.is_file():
            return True
        try:
            payload = json.loads(self.index_path.read_text(encoding="utf-8"))
            if payload.get("version") != 1 or not isinstance(
                    payload.get("files"), list):
                return True
            index_mtime = self.index_path.stat().st_mtime
        except (OSError, ValueError, TypeError):
            return True
        for path in guard.iter_source_files(self.root):
            try:
                if path.stat().st_mtime > index_mtime:
                    return True
            except OSError:
                continue
        return False

    def refresh(self, *, force: bool = False) -> "ProjectIndex":
        if force or self.is_stale():
            self.build()
        else:
            self._payload = json.loads(
                self.index_path.read_text(encoding="utf-8"))
        return self

    @property
    def payload(self) -> dict[str, Any]:
        if self._payload is None:
            self.refresh()
        return self._payload or {}

    def files(self) -> list[dict[str, Any]]:
        return list(self.payload.get("files", []))

    def outlines(self) -> Iterator[tuple[str, dict[str, Any]]]:
        for entry in self.files():
            outline = entry.get("outline")
            if isinstance(outline, dict):
                yield entry["path"], outline

    def get_outline(self, relative: str) -> dict[str, Any] | None:
        target = guard.normalize_relative(relative)
        for path, outline in self.outlines():
            if path == target:
                return outline
        return None
