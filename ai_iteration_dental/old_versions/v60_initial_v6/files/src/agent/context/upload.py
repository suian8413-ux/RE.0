# -*- coding: utf-8 -*-
"""V4.3.1：上传保存与网格校验。

actual_storage_path 由真实保存结果产生；校验失败的文件不进入上下文。
"""
from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path
from typing import Any

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from src.agent.context.store import FileStore
from src.agent.features.registry import available_actions

_ALLOWED = {".obj", ".stl", ".ply"}


class UploadError(RuntimeError):
    def __init__(self, message: str, detail: str = "") -> None:
        self.message = message
        self.detail = detail
        super().__init__(message)


def validate_mesh(path: str | Path) -> dict[str, Any]:
    """真实解析网格；返回 {ok, detail, vertices, faces, extents}。"""
    path = Path(path)
    try:
        import trimesh
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detail": f"trimesh 不可用：{exc}"}
    try:
        mesh = trimesh.load(str(path), force="mesh", process=False)
        if isinstance(mesh, trimesh.Scene):
            geoms = [item for item in mesh.geometry.values()
                     if isinstance(item, trimesh.Trimesh)]
            if not geoms:
                return {"ok": False, "detail": "Scene 中没有可用的 Trimesh"}
            mesh = trimesh.util.concatenate(geoms)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detail": f"网格解析失败：{exc}"}
    vertices = int(len(mesh.vertices))
    faces = int(len(mesh.faces))
    if vertices == 0 or faces == 0:
        return {"ok": False, "detail": "网格为空（顶点或面片为 0）",
                "vertices": vertices, "faces": faces}
    extents = [round(float(value), 6) for value in mesh.extents]
    if max(extents) > 1e6 or max(extents) < 1e-6:
        return {"ok": False,
                "detail": f"坐标范围异常：extents={extents}",
                "vertices": vertices, "faces": faces, "extents": extents}
    return {"ok": True, "detail": "网格可解析",
            "vertices": vertices, "faces": faces, "extents": extents}


def _safe_stem(name: str) -> str:
    stem = secure_filename(Path(name).stem)
    return stem or "upload"


def save_uploaded_file(uploaded: FileStorage, conversation_id: str,
                       root_dir: str | Path,
                       store: FileStore) -> dict[str, Any]:
    """保存上传并登记上下文；失败时清理磁盘并抛 UploadError。"""
    if not uploaded or not uploaded.filename:
        raise UploadError("文件名为空")
    original = os.path.basename(uploaded.filename)
    extension = Path(original).suffix.lower()
    if extension not in _ALLOWED:
        raise UploadError(f"不支持的文件格式: {extension or '无扩展名'}",
                          f"仅支持 {', '.join(sorted(_ALLOWED))}")

    root = Path(root_dir).resolve()
    from src.utils.paths import effective_data_root
    data_root = Path(effective_data_root(root)).resolve()
    token = uuid.uuid4().hex[:12]
    upload_dir = data_root / "data" / "processed" / "agent_uploads" / "v431" / token
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{_safe_stem(original)}{extension}"
    target = upload_dir / stored_name
    try:
        uploaded.save(str(target))
    except OSError as exc:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise UploadError(f"保存失败: {exc}") from exc

    try:
        size = target.stat().st_size
    except OSError as exc:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise UploadError(f"读取上传文件失败: {exc}") from exc
    if size <= 0:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise UploadError("上传文件为空")

    validation = validate_mesh(target)
    if not validation.get("ok"):
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise UploadError("文件未通过网格校验",
                          str(validation.get("detail") or "无法解析网格"))

    digest = FileStore.sha256_of(target)
    record = store.add(
        original_filename=original,
        stored_filename=stored_name,
        actual_storage_path=str(target.resolve()),
        file_size=size,
        sha256=digest,
        conversation_id=conversation_id,
        validation_status="valid",
        validation_detail=str(validation.get("detail") or ""),
        mesh=validation,
        file_type=extension.lstrip("."),
    )
    actions, _ = available_actions(record, root)
    store.update_actions(record["file_id"], actions)
    record["available_actions"] = actions
    return record
