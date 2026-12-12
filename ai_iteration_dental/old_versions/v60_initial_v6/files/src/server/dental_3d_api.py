# -*- coding: utf-8 -*-
"""P7 三维可视化受控模型读取（复用磁盘事实源，不复制病例、不重建结果包）。

仅提供两类只读字节流：
  - 原始口扫网格：manifest.input.path 指向的真实 OBJ/STL/PLY/GLB；
  - 单牙分割网格：output/<sample>/tooth_<FDI>.glb|stl。

路径必须落在当前数据根内，防止任意文件读取；不生成、不修改任何几何。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from flask import Blueprint, jsonify, request, send_file

from src.imaging.artifacts import _sha256
from src.utils.paths import effective_data_root

__all__ = ["register_dental_3d_blueprint"]

_SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_MODEL_SUFFIXES = {".obj", ".stl", ".ply", ".glb"}
_STATE: dict = {}


def _root() -> Path:
    return Path(effective_data_root(_STATE.get("root_dir") or os.getcwd()))


def _sample_dir(sample_id: str) -> Path:
    if not _SAMPLE_ID_RE.match(sample_id or "") or sample_id in (".", ".."):
        raise ValueError(f"非法 sample_id：{sample_id!r}")
    path = _root() / "output" / sample_id
    if not path.is_dir():
        raise FileNotFoundError(f"样例产物目录不存在：{path}")
    return path


def _inside_root(path: Path) -> bool:
    try:
        common = Path(os.path.commonpath([str(_root().resolve()), str(path.resolve())]))
        return common == _root().resolve()
    except (ValueError, OSError):
        return False


def _raw_model(sample_id: str) -> tuple[Path, str]:
    sample_dir = _sample_dir(sample_id)
    manifest = json.loads((sample_dir / "manifest.json").read_text(encoding="utf-8"))
    raw = str(((manifest.get("input") or {}).get("path") or "")).strip()
    if not raw:
        raise FileNotFoundError("manifest.json 未登记 input.path（无原始口扫网格）")
    path = Path(raw)
    if not path.is_absolute():
        path = _root() / path
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(f"原始口扫网格不存在：{path}")
    if path.suffix.lower() not in _MODEL_SUFFIXES:
        raise ValueError(f"不支持的原始网格格式：{path.suffix}")
    if not _inside_root(path):
        raise ValueError("原始网格路径越界，拒绝读取")
    return path, path.suffix.lower().lstrip(".")


def _tooth_model(sample_id: str, fdi: int, prefer: str = "") -> tuple[Path, str]:
    if not (11 <= fdi <= 48 and 1 <= fdi % 10 <= 8):
        raise ValueError(f"非法 FDI 牙位：{fdi}")
    sample_dir = _sample_dir(sample_id)
    order = [prefer.lower()] if prefer in ("glb", "stl") else ["glb", "stl"]
    for fmt in order:
        path = sample_dir / f"tooth_{fdi}.{fmt}"
        if path.is_file():
            return path, fmt
    raise FileNotFoundError(f"FDI {fdi} 没有分割模型（glb/stl）")


def register_dental_3d_blueprint(app, root_dir: str | os.PathLike | None = None) -> None:
    _STATE["root_dir"] = root_dir or os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))
    bp = Blueprint("dental_3d_api", __name__)

    @bp.route("/api/v5/samples/<sample_id>/raw-model-info", methods=["GET"])
    def raw_model_info(sample_id: str):
        try:
            path, fmt = _raw_model(sample_id)
        except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        return jsonify({"ok": True, "sample_id": sample_id, "format": fmt,
                        "size_bytes": path.stat().st_size, "sha256": _sha256(path),
                        "url": f"/api/v5/samples/{sample_id}/raw-model",
                        "source_path": str(path)})

    @bp.route("/api/v5/samples/<sample_id>/raw-model", methods=["GET"])
    def raw_model_file(sample_id: str):
        try:
            path, fmt = _raw_model(sample_id)
        except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        return send_file(path, mimetype={
            "obj": "text/plain", "stl": "model/stl", "ply": "application/octet-stream",
            "glb": "model/gltf-binary"}.get(fmt, "application/octet-stream"))

    @bp.route("/api/v5/samples/<sample_id>/tooth-model-info", methods=["GET"])
    def tooth_model_info(sample_id: str):
        raw = request.args.get("fdis", "")
        try:
            fdis = [int(x) for x in raw.split(",") if x.strip()]
        except ValueError:
            return jsonify({"ok": False, "error": "fdis 非法"}), 400
        out = {}
        for fdi in fdis:
            try:
                path, fmt = _tooth_model(sample_id, fdi)
            except (ValueError, FileNotFoundError):
                continue
            out[str(fdi)] = {
                "format": fmt, "fdi": fdi, "size_bytes": path.stat().st_size,
                "sha256": _sha256(path),
                "url": f"/api/v5/samples/{sample_id}/tooth-model?fdi={fdi}",
            }
        return jsonify({"ok": True, "sample_id": sample_id, "models": out})

    @bp.route("/api/v5/samples/<sample_id>/tooth-model", methods=["GET"])
    def tooth_model_file(sample_id: str):
        try:
            fdi = int(request.args.get("fdi", ""))
        except ValueError:
            return jsonify({"ok": False, "error": "fdi 非法"}), 400
        try:
            path, fmt = _tooth_model(sample_id, fdi,
                                     prefer=str(request.args.get("format") or ""))
        except (ValueError, FileNotFoundError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 404
        return send_file(path, mimetype={
            "glb": "model/gltf-binary", "stl": "model/stl"}.get(fmt, "application/octet-stream"))

    app.register_blueprint(bp)
