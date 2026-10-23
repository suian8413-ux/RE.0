"""知识库切块：Markdown 按标题、代码按 docstring。"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, Iterator


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def iter_markdown_chunks(path: Path, root: Path) -> Iterator[dict[str, Any]]:
    """按 # 标题切块；每块保留 heading 与行号范围。"""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    heading = ""
    start = 1
    buffer: list[str] = []

    def emit(end: int) -> dict[str, Any] | None:
        text = "\n".join(buffer).strip()
        if len(text) < 20:
            return None
        return {
            "kind": "doc",
            "path": _relative(path, root),
            "heading": heading,
            "lines": f"{start}-{end}",
            "text": text,
        }

    for number, line in enumerate(lines, 1):
        if line.startswith("#"):
            chunk = emit(number - 1)
            if chunk:
                yield chunk
            heading = line.lstrip("#").strip()
            start = number
            buffer = [line]
        else:
            buffer.append(line)
    chunk = emit(len(lines))
    if chunk:
        yield chunk


def _code_chunks_from_file(path: Path, root: Path) -> Iterator[dict[str, Any]]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return
    rel = _relative(path, root)

    def walk(node: ast.AST, prefix: str = "") -> Iterator[dict[str, Any]]:
        if isinstance(node, ast.Module):
            doc = ast.get_docstring(node, clean=False)
            if doc and len(doc.strip()) >= 20:
                yield {
                    "kind": "code",
                    "path": rel,
                    "heading": prefix or "module",
                    "lines": f"1-{getattr(node, 'end_lineno', 1) or 1}",
                    "text": doc.strip(),
                }
            for child in ast.iter_child_nodes(node):
                yield from walk(child, prefix)
            return

        if isinstance(node, (ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            name = f"{prefix}.{node.name}" if prefix else node.name
            doc = ast.get_docstring(node, clean=False)
            if doc and len(doc.strip()) >= 20:
                start = getattr(node, "lineno", 1)
                end = getattr(node, "end_lineno", start) or start
                yield {
                    "kind": "code",
                    "path": rel,
                    "heading": name,
                    "lines": f"{start}-{end}",
                    "text": doc.strip(),
                }
            for child in ast.iter_child_nodes(node):
                yield from walk(child, name)
            return

        for child in ast.iter_child_nodes(node):
            yield from walk(child, prefix)

    yield from walk(tree)


def collect_chunks(root_dir: str | Path) -> list[dict[str, Any]]:
    """收集 README/docs 的 Markdown 与 src 的代码 docstring。"""
    root = Path(root_dir).resolve()
    chunks: list[dict[str, Any]] = []

    readme = root / "README.md"
    if readme.is_file():
        chunks.extend(iter_markdown_chunks(readme, root))
    docs_dir = root / "docs"
    if docs_dir.is_dir():
        for path in sorted(docs_dir.rglob("*.md")):
            # docs/notes 是开发日志，默认不进用户问答知识库，避免压过 FAQ。
            if "notes" in path.parts:
                continue
            chunks.extend(iter_markdown_chunks(path, root))

    src_dir = root / "src"
    if src_dir.is_dir():
        for path in sorted(src_dir.rglob("*.py")):
            if path.name == "tempCodeRunnerFile.py" or "__pycache__" in path.parts:
                continue
            chunks.extend(_code_chunks_from_file(path, root))

    # 去重（同一路径/标题/行号只保留一次）
    seen = set()
    unique = []
    for chunk in chunks:
        key = (chunk["path"], chunk["heading"], chunk["lines"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(chunk)
    return unique
