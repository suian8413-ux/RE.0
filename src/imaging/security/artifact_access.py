# -*- coding: utf-8 -*-
"""M3-A 安全产物访问：修复 P0-01 / P0-08 下载接口任意文件读写。

规则：
  - 客户端只能提供服务端登记的 `artifact_id`；
  - 路径由服务端从登记记录解析，绝不拼接客户端提供的目录/文件名；
  - 根约束、绝对路径、`..`、符号链接逃逸、SHA-256 不一致一律拒绝；
  - 目标目录由服务端决定（返回文件流 / 内存 zip），客户端不能指定；
  - 失败返回明确错误，绝不返回虚假成功。
"""
from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path
from typing import Any, Iterable

from ..paths import IsolationError, resolve_root, safe_join


class ArtifactAccessError(PermissionError):
    """产物访问被拒绝。"""


ALLOWED_KINDS = frozenset({"tooth_stl", "tooth_glb", "manifest"})


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_artifact(artifact_id: str, *, store: Any,
                     root: str | Path) -> Path:
    """把服务端登记的 artifact_id 解析为隔离根内的真实文件。"""
    if not artifact_id or not isinstance(artifact_id, str):
        raise ArtifactAccessError("缺少 artifact_id")
    recs = [r for r in store.records() if r.get("artifact_id") == artifact_id]
    if not recs:
        raise ArtifactAccessError("artifact_id 未登记或不存在")
    rec = recs[0]
    if rec.get("kind") not in ALLOWED_KINDS:
        raise ArtifactAccessError(f"产物类型不允许下载：{rec.get('kind')}")
    rel = str(rec.get("rel_path") or "")
    try:
        path = safe_join(root, rel)
    except IsolationError as exc:
        raise ArtifactAccessError(str(exc)) from exc
    base = resolve_root(root)
    real = path.resolve()
    if real != base and base not in real.parents:
        raise ArtifactAccessError("产物路径越出允许根目录")
    if not real.is_file():
        raise ArtifactAccessError("登记的记录指向不存在的文件")
    if _sha256(real) != rec.get("sha256"):
        raise ArtifactAccessError("产物校验值不匹配，拒绝下载")
    return real


def build_artifact_zip(artifact_ids: Iterable[str], *, store: Any,
                       root: str | Path) -> tuple[io.BytesIO, list[str]]:
    """把多个已登记产物打成内存 zip（不写磁盘、不使用客户端目录）。"""
    buf = io.BytesIO()
    names: list[str] = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for aid in artifact_ids:
            path = resolve_artifact(aid, store=store, root=root)
            zf.write(path, arcname=path.name)
            names.append(path.name)
    if not names:
        raise ArtifactAccessError("没有可导出的产物")
    buf.seek(0)
    return buf, names
