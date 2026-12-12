"""上传文件预检：判颌 + 牙龈/牙冠域启发式提示。

不是训练模型；只用现有几何特征给“仅供参考”的建议：
  - area / convex_hull_volume：完整扫描（含牙龈/底座）通常更低，
    牙冠域开放壳更高；
  - largest_boundary_loop / bbox_diagonal：牙冠域通常更大。
阈值来自 10 例快速观察，必须标注为启发式；最终切冠仍需人工/标注。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import trimesh

from src.agent.tools.jaw_classifier import JawClassifier
from src.agent.tools.metrics import topology_info, weld_mesh


class PreflightError(RuntimeError):
    pass


def _load_mesh(path: str | Path) -> trimesh.Trimesh:
    mesh = trimesh.load(str(path), process=False, force="mesh")
    if isinstance(mesh, trimesh.Scene):
        geoms = [g for g in mesh.geometry.values()
                 if isinstance(g, trimesh.Trimesh)]
        if not geoms:
            raise PreflightError(f"Scene 中没有可用的 Trimesh: {path}")
        mesh = trimesh.util.concatenate(geoms)
    mesh = mesh.copy()
    mesh.merge_vertices()
    return mesh


def preflight_file(path: str | Path,
                   jaw_classifier: JawClassifier | None = None) -> dict[str, Any]:
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise PreflightError(f"文件不存在：{path}")
    mesh = _load_mesh(path)
    if len(mesh.faces) == 0:
        raise PreflightError("文件没有面片")
    welded = weld_mesh(mesh)
    topo = topology_info(welded)

    vertices = welded.vertices
    bbox_diagonal = float(
        np.linalg.norm(vertices.max(axis=0) - vertices.min(axis=0)))
    hull_volume = float(mesh.convex_hull.volume)
    area_hull = float(mesh.area / hull_volume) if hull_volume > 0 else 0.0
    loop_ratio = float(
        topo.get("largest_loop_length", 0.0) / max(bbox_diagonal, 1e-9))

    # 观察阈值：牙冠域 area/hull 更高、最大边界环相对包围盒更大。
    crown_like = area_hull >= 0.13 and loop_ratio >= 2.8
    has_gum_hint = not crown_like

    classifier = jaw_classifier or JawClassifier.load()
    jaw = classifier.predict_file(path)
    return {
        "file_path": str(path),
        "file_name": path.name,
        "jaw": jaw["jaw"],
        "jaw_confidence": jaw["confidence"],
        "jaw_probabilities": jaw.get("probabilities"),
        "has_gum_hint": has_gum_hint,
        "suggest_mode": "no_cut" if crown_like else "cut",
        "method": "heuristic",
        "features": {
            "area_hull_ratio": round(area_hull, 5),
            "largest_loop_ratio": round(loop_ratio, 5),
            "watertight": bool(topo.get("watertight")),
            "components": int(topo.get("components", 0)),
            "vertices": int(len(welded.vertices)),
            "faces": int(len(welded.faces)),
        },
        "note": "牙龈判断是启发式，仅供参考；切冠最终需标注或人工确认。",
    }
