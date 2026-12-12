"""输入文件解析适配：复用 V4 `src.agent.context.upload.validate_mesh`（只读）。

V5 `/api/v5/files` 的 `not_validated` 缺口在 M2-B 不通过改后端解决，
而是在隔离适配层补上真实网格校验；生产入口修复归 M4 且需后端改动授权。
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .paths import IsolationError, rel_to, safe_join

ALLOWED_INPUT_SUFFIXES = frozenset({".obj", ".stl", ".ply"})


@dataclass
class InputDescriptor:
    ok: bool
    rel_path: str = ""
    abs_path: str = ""
    format: str = ""
    size_bytes: int = 0
    sha256: str = ""
    vertices: int | None = None
    faces: int | None = None
    extents: list[float] = field(default_factory=list)
    error_code: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_input(path: str | Path, root: str | Path) -> InputDescriptor:
    """在隔离根内做格式白名单 + 真实网格解析。任何失败都明确给出 error_code。"""
    try:
        target = safe_join(root, path)
        rel = rel_to(root, target)
    except IsolationError as exc:
        return InputDescriptor(ok=False, error_code="path_escape", detail=str(exc))

    suffix = target.suffix.lower()
    if suffix not in ALLOWED_INPUT_SUFFIXES:
        return InputDescriptor(
            ok=False, rel_path=rel, abs_path=str(target), format=suffix,
            error_code="unsupported_format",
            detail=f"不支持的格式 {suffix or '(无扩展名)'}；仅 .obj/.stl/.ply")
    if not target.is_file():
        return InputDescriptor(ok=False, rel_path=rel, abs_path=str(target),
                               format=suffix, error_code="not_found",
                               detail="输入文件不存在")

    from src.agent.context.upload import validate_mesh  # V4 只读复用

    parsed = validate_mesh(target)
    desc = InputDescriptor(
        ok=bool(parsed.get("ok")), rel_path=rel, abs_path=str(target),
        format=suffix, size_bytes=target.stat().st_size,
        sha256=_sha256(target),
        vertices=parsed.get("vertices"), faces=parsed.get("faces"),
        extents=parsed.get("extents") or [],
        detail=parsed.get("detail", ""),
    )
    if not desc.ok:
        desc.error_code = "mesh_invalid"
    return desc
