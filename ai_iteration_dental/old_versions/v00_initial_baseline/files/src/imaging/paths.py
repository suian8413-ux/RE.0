"""隔离路径策略：所有文件操作必须经过根约束。

M2-B 独立实现（不修改 P0 保护区域内的 _validate_input_path / 下载接口）。
"""
from __future__ import annotations

import os
from pathlib import Path


class IsolationError(ValueError):
    """路径越界或被拒绝。"""


def resolve_root(root: str | Path) -> Path:
    return Path(root).expanduser().resolve()


def safe_join(root: str | Path, rel: str | Path) -> Path:
    """把相对路径安全地解析到 root 内；拒绝绝对路径、..、符号链接越界。"""
    base = resolve_root(root)
    candidate = Path(rel)
    if candidate.is_absolute():
        raise IsolationError(f"拒绝绝对路径：{rel}")
    if os.path.isabs(str(rel)) or str(rel).startswith(("/", "\\")):
        raise IsolationError(f"拒绝绝对路径：{rel}")
    if ".." in candidate.parts:
        raise IsolationError(f"拒绝上跳路径：{rel}")
    target = (base / candidate).resolve()
    if target != base and base not in target.parents:
        raise IsolationError(f"路径越出隔离根：{rel} -> {target}")
    return target


def ensure_within(root: str | Path, path: str | Path) -> Path:
    """确认已解析的绝对路径仍在 root 内。"""
    base = resolve_root(root)
    target = Path(path).expanduser().resolve()
    if target != base and base not in target.parents:
        raise IsolationError(f"路径越出隔离根：{path} -> {target}")
    return target


def rel_to(root: str | Path, path: str | Path) -> str:
    """返回相对隔离根的 POSIX 风格相对路径（不含 ..）。"""
    base = resolve_root(root)
    target = ensure_within(root, path)
    rel = target.relative_to(base).as_posix()
    if rel.startswith("..") or rel.startswith("/"):
        raise IsolationError(f"非法相对路径：{rel}")
    return rel


def is_inside(test_root: str | Path, production_root: str | Path) -> bool:
    """隔离证明辅助：确认测试根不在生产目录下。"""
    t = resolve_root(test_root)
    p = resolve_root(production_root)
    return t != p and p not in t.parents
