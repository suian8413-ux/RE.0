"""项目检索的只读路径安全边界。

设计原则（任务书第十一节）：
  - 只允许读取授权目录内的文本源文件；
  - 不允许任意 Shell 执行、不允许读取二进制/模型权重/患者数据；
  - 所有路径先规范化再校验，防 `..` 穿越、绝对路径逃逸、符号链接逃逸；
  - 任何拒绝都抛 `PathDenied`，由调用方如实返回，不静默降级。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[3].resolve()

# 允许检索的目录（相对项目根，POSIX 风格）。
ALLOWED_DIRS = (
    "src", "scripts", "tests", "docs", "configs", "api", "frontend",
    "data/llm_sft", "data/splits",
)
# 允许的根级单文件。
ALLOWED_ROOT_FILES = frozenset({
    "README.md", "requirements.txt", "run.py",
})
# 明确拒绝的目录名（含版本库、虚拟环境、缓存、内部记忆）。
DENIED_DIR_NAMES = frozenset({
    ".git", ".venv", ".venv-1", "__pycache__", "node_modules",
    ".workbuddy", ".ssh", ".idea", ".vscode", ".claude", ".pytest_cache",
    "raw", "annotations", "processed", "output", "outputs", "models",
})
# 允许读取的文本后缀；二进制（权重/网格/图片）一律拒绝。
ALLOWED_SUFFIXES = frozenset({
    ".py", ".md", ".txt", ".json", ".jsonl", ".yaml", ".yml",
    ".html", ".htm", ".js", ".css", ".csv", ".tsv", ".cfg", ".ini",
    ".toml",
})
MAX_FILE_BYTES = 512 * 1024
MAX_LINE_CHARS = 4000


class RetrievalError(Exception):
    """检索层基础异常。"""


class PathDenied(RetrievalError):
    """路径不在授权范围，或属于被禁止的类型。"""


class FileTooLarge(RetrievalError):
    """文件超过读取上限。"""


def _root(root: str | Path | None) -> Path:
    return Path(root).resolve() if root is not None else PROJECT_ROOT


def normalize_relative(relative: str | Path) -> str:
    """把用户输入规整为 POSIX 风格相对路径；拒绝明显越界输入。"""
    text = str(relative).strip().replace("\\", "/")
    if not text:
        raise PathDenied("路径为空")
    if text.startswith("/") or text.startswith("~"):
        raise PathDenied(f"不接受绝对路径或 ~：{text}")
    if len(text) >= 2 and text[1] == ":":
        raise PathDenied(f"不接受盘符路径：{text}")
    if text.startswith("//"):
        raise PathDenied(f"不接受 UNC 路径：{text}")
    normalized = os.path.normpath(text).replace("\\", "/")
    if normalized == ".." or normalized.startswith("../"):
        raise PathDenied(f"路径越出项目根：{text}")
    if normalized.startswith("/"):
        raise PathDenied(f"路径越出项目根：{text}")
    return normalized


def is_allowed(relative: str | Path) -> bool:
    """仅做规则判断，不触碰磁盘。"""
    try:
        text = normalize_relative(relative)
    except PathDenied:
        return False
    parts = text.split("/")
    if any(part in DENIED_DIR_NAMES for part in parts[:-1]):
        return False
    if len(parts) == 1:
        if text not in ALLOWED_ROOT_FILES:
            return False
    elif not any(text == d or text.startswith(d + "/") for d in ALLOWED_DIRS):
        return False
    suffix = Path(text).suffix.lower()
    return suffix in ALLOWED_SUFFIXES


def resolve(relative: str | Path, *, root: str | Path | None = None,
            must_exist: bool = False) -> Path:
    """解析并校验路径，返回绝对路径。

    用 realpath 校验符号链接：即使路径字符串在根内，链接指向外部也会被拒。
    """
    text = normalize_relative(relative)
    if not is_allowed(text):
        raise PathDenied(f"路径不在授权范围内：{text}")
    base = _root(root)
    candidate = (base / text).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise PathDenied(f"符号链接或路径逃逸到项目根之外：{text}") from exc
    if must_exist and not candidate.is_file():
        raise PathDenied(f"文件不存在：{text}")
    return candidate


def read_text(relative: str | Path, *, root: str | Path | None = None,
              max_bytes: int = MAX_FILE_BYTES) -> str:
    """读取授权文件文本；超限时抛错而不是截断后当完整内容返回。"""
    path = resolve(relative, root=root, must_exist=True)
    size = path.stat().st_size
    if size > max_bytes:
        raise FileTooLarge(
            f"{relative} 为 {size} 字节，超过 {max_bytes} 上限；"
            "请用 read_lines 分段读取。")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise PathDenied(f"非 UTF-8 文本文件：{relative}") from exc


def iter_source_files(root: str | Path | None = None) -> Iterator[Path]:
    """列出所有允许检索的文本文件（绝对路径，稳定排序）。"""
    base = _root(root)
    found: list[Path] = []
    for name in ALLOWED_ROOT_FILES:
        candidate = base / name
        if candidate.is_file() and is_allowed(name):
            found.append(candidate)
    for directory in ALLOWED_DIRS:
        top = base / directory
        if not top.is_dir():
            continue
        for path in top.rglob("*"):
            if not path.is_file():
                continue
            try:
                rel = path.relative_to(base).as_posix()
            except ValueError:
                continue
            if is_allowed(rel):
                found.append(path)
    for path in sorted(set(found), key=lambda p: p.as_posix().lower()):
        yield path


def relative_to(path: Path, root: str | Path | None = None) -> str:
    """把绝对路径转回用于证据引用的项目相对路径（POSIX）。"""
    return path.resolve().relative_to(_root(root)).as_posix()
