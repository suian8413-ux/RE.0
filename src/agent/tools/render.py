"""Agent 质检渲染：把 STL/OBJ 网格变成 VLM 能看的多视图 2D 拼图。

设计口径（2026-10-23）：
  - 不追求照片级真实感，优先让几何缺陷可见：
      beauty        低高光、灰白材质，整体形态
      normal_flat   面法线→RGB，破面/硬边/绕向异常
      curvature     逐顶点凹度，牙缝/龈缘/粗糙起伏
      defects       预期牙颈缘（蓝）/额外闭环（红）/开放链（橙）/
                    非流形边（品红）
      distance      生成顶点到参考网格的最近距离
  - 单牙 STL 是开放壳：最大边界环是牙颈缘，不是缺陷；渲染时用蓝色区分。
  - 相机先使用通用 8 方向；P3/P7 再接 RE.0 的上下颌归一化做解剖命名。

本模块依赖 pyvista/trimesh/PIL，不 import torch；可在 Agent 渲染环境中运行：
    D:\\RE.0_agent\\.venv\\Scripts\\python.exe -m src.agent.tools.render \
        --manifest output/_agent_test/01343APK_upper/manifest.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import cKDTree

try:  # 包内运行（python -m src.agent.tools.render）
    from .metrics import (compute_tooth_metrics, load_mesh, save_metrics,
                          topology_info, vertex_concavity, weld_mesh)
except ImportError:  # 直接运行本文件时的兜底
    from metrics import (compute_tooth_metrics, load_mesh, save_metrics,  # type: ignore
                         topology_info, vertex_concavity, weld_mesh)

import pyvista as pv

pv.OFF_SCREEN = True

BACKGROUND = "#202020"
MESH_COLOR = "#d9d9d9"
MARGIN_COLOR = "#2E86FF"      # 预期牙颈缘
HOLE_COLOR = "#FF3B30"        # 额外闭合环
OPEN_CHAIN_COLOR = "#FF9500"  # 开放链/裂缝候选
NON_MANIFOLD_COLOR = "#C724B1"  # 非流形边

BEAUTY_VIEWS = [
    ("pos_x", (1.0, 0.0, 0.0)),
    ("neg_x", (-1.0, 0.0, 0.0)),
    ("pos_y", (0.0, 1.0, 0.0)),
    ("neg_y", (0.0, -1.0, 0.0)),
    ("pos_z", (0.0, 0.0, 1.0)),
    ("neg_z", (0.0, 0.0, -1.0)),
    ("oblique_a", (1.0, 1.0, 0.8)),
    ("oblique_b", (-1.0, 1.0, 0.8)),
]
DIAG_VIEWS = [
    ("pos_z", (0.0, 0.0, 1.0)),
    ("oblique_a", (1.0, 1.0, 0.8)),
    ("oblique_b", (-1.0, 1.0, 0.8)),
]


# ══════════════════════════════════════════════════════════
#  网格 / 相机
# ══════════════════════════════════════════════════════════

def to_polydata(mesh: trimesh.Trimesh) -> pv.PolyData:
    """trimesh -> pyvista PolyData。"""
    points = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    if len(faces) == 0:
        return pv.PolyData(points)
    packed = np.hstack(
        [np.full((len(faces), 1), 3, dtype=np.int64), faces])
    return pv.PolyData(points, packed)


def _camera_for(mesh: trimesh.Trimesh, direction: Iterable[float]) -> dict[str, Any]:
    """正交相机：包围球定中心/尺度，方向做视点。"""
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    bbox_min = verts.min(axis=0)
    bbox_max = verts.max(axis=0)
    center = (bbox_min + bbox_max) / 2.0
    radius = float(np.linalg.norm(bbox_max - bbox_min)) / 2.0
    if radius < 1e-9:
        radius = 1.0

    direction = np.asarray(direction, dtype=np.float64)
    norm = float(np.linalg.norm(direction))
    if norm < 1e-9:
        direction = np.array([0.0, 0.0, 1.0])
    else:
        direction = direction / norm

    up = np.array([0.0, 0.0, 1.0])
    if abs(float(np.dot(direction, up))) > 0.95:
        up = np.array([0.0, 1.0, 0.0])

    return {
        "center": center,
        "position": center + direction * radius * 3.0,
        "up": up,
        "scale": radius * 1.10,
    }


def _new_plotter(size: int) -> pv.Plotter:
    plotter = pv.Plotter(off_screen=True, window_size=(size, size))
    plotter.set_background(BACKGROUND)
    plotter.enable_anti_aliasing("ssaa")
    return plotter


def _apply_camera(plotter: pv.Plotter, camera: dict[str, Any]) -> None:
    plotter.camera_position = [
        tuple(float(v) for v in camera["position"]),
        tuple(float(v) for v in camera["center"]),
        tuple(float(v) for v in camera["up"]),
    ]
    plotter.camera.parallel_projection = True
    plotter.camera.parallel_scale = float(camera["scale"])


# ══════════════════════════════════════════════════════════
#  线条（边界/非流形）
# ══════════════════════════════════════════════════════════

def _line_mesh(points: np.ndarray, edges: np.ndarray) -> pv.PolyData | None:
    if len(edges) == 0:
        return None
    lines = np.hstack(
        [np.full((len(edges), 1), 2, dtype=np.int64), edges]).ravel()
    return pv.PolyData(np.asarray(points, dtype=np.float64), lines=lines)


def _add_edges(plotter: pv.Plotter, points: np.ndarray,
               edges: np.ndarray, color: str, width: float = 4.0) -> None:
    line_mesh = _line_mesh(points, edges)
    if line_mesh is None:
        return
    plotter.add_mesh(
        line_mesh, color=color, line_width=width,
        render_lines_as_tubes=True, lighting=False)


def _defect_edge_groups(mesh: trimesh.Trimesh,
                        detail: dict[str, Any]) -> dict[str, np.ndarray]:
    """按“牙颈缘 / 额外闭环 / 开放链 / 非流形”分组边。

    detail 是 topology_info 的完整返回值；边界细节在 _boundary_detail 里。
    """
    boundary_detail = detail.get("_boundary_detail", {})
    boundary = np.asarray(boundary_detail.get("boundary_edges", []),
                          dtype=np.int64)
    edge_loop = np.asarray(boundary_detail.get("edge_loop", []),
                           dtype=np.int64)
    loops = boundary_detail.get("loops", [])
    non_manifold = np.asarray(detail.get("_non_manifold_edges", []),
                              dtype=np.int64)
    if non_manifold.size == 0:
        unique, _, counts, _ = _edge_table_fallback(mesh)
        non_manifold = unique[counts > 2] if len(unique) else np.zeros((0, 2), np.int64)

    groups: dict[str, list[np.ndarray]] = {
        "margin": [], "holes": [], "open_chains": [], "non_manifold": []
    }
    for loop in loops:
        loop_id = int(loop["id"])
        edges = boundary[edge_loop == loop_id]
        if len(edges) == 0:
            continue
        if loop_id == 0:
            groups["margin"].append(edges)
        elif loop["closed"]:
            groups["holes"].append(edges)
        else:
            groups["open_chains"].append(edges)
    if len(non_manifold):
        groups["non_manifold"].append(non_manifold)

    return {key: (np.vstack(value) if value else np.zeros((0, 2), np.int64))
            for key, value in groups.items()}


def _edge_table_fallback(mesh: trimesh.Trimesh):
    """在 render 内部需要非流形边时的轻量回退。"""
    faces = np.asarray(mesh.faces, dtype=np.int64)
    directed = np.concatenate(
        [faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]], axis=0)
    unique, inverse, counts = np.unique(
        np.sort(directed, axis=1), axis=0, return_inverse=True,
        return_counts=True)
    return unique, inverse.reshape(-1), counts, None


# ══════════════════════════════════════════════════════════
#  单视图渲染
# ══════════════════════════════════════════════════════════

def render_view(mesh: trimesh.Trimesh, camera: dict[str, Any],
                mode: str, out_path: str | Path, size: int = 512,
                detail: dict[str, Any] | None = None,
                concavity: np.ndarray | None = None,
                distances: np.ndarray | None = None) -> Path:
    """渲染单个视角/模式，返回图片路径。"""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    polydata = to_polydata(mesh)
    plotter = _new_plotter(size)

    if mode == "beauty":
        plotter.add_mesh(
            polydata, color=MESH_COLOR, smooth_shading=False,
            show_edges=False, ambient=0.35, diffuse=0.80,
            specular=0.05, specular_power=10,
            metallic=0.0, roughness=0.90)
    elif mode == "normal_flat":
        normals = np.asarray(mesh.face_normals, dtype=np.float64)
        rgb = np.clip((normals + 1.0) / 2.0, 0.0, 1.0)
        polydata.cell_data["normal_rgb"] = rgb
        plotter.add_mesh(
            polydata, scalars="normal_rgb", rgb=True,
            preference="cell", lighting=False, show_scalar_bar=False)
    elif mode == "curvature":
        if concavity is None:
            concavity = vertex_concavity(mesh)
        lo, hi = np.percentile(concavity, [1, 99])
        limit = max(abs(float(lo)), abs(float(hi)), 1e-9)
        polydata.point_data["concavity"] = np.asarray(concavity, dtype=np.float64)
        plotter.add_mesh(
            polydata, scalars="concavity", cmap="coolwarm",
            clim=(-limit, limit), lighting=False, show_scalar_bar=False)
    elif mode == "defects":
        plotter.add_mesh(
            polydata, color=MESH_COLOR, opacity=0.85,
            smooth_shading=False, show_edges=False,
            ambient=0.35, diffuse=0.80)
        if detail is not None:
            groups = _defect_edge_groups(mesh, detail)
            points = np.asarray(mesh.vertices, dtype=np.float64)
            _add_edges(plotter, points, groups["margin"], MARGIN_COLOR)
            _add_edges(plotter, points, groups["holes"], HOLE_COLOR)
            _add_edges(plotter, points, groups["open_chains"], OPEN_CHAIN_COLOR)
            _add_edges(plotter, points, groups["non_manifold"], NON_MANIFOLD_COLOR)
        plotter.add_text(
            "blue=margin  red=hole  orange=open  magenta=non-manifold",
            position="upper_left", font_size=7, color="white")
    elif mode == "distance":
        if distances is None:
            plotter.add_mesh(
                polydata, color=MESH_COLOR, smooth_shading=False,
                show_edges=False, ambient=0.35, diffuse=0.80)
            plotter.add_text("distance unavailable", position="upper_left",
                             font_size=10, color="white")
        else:
            values = np.asarray(distances, dtype=np.float64)
            top = float(np.percentile(values, 99))
            top = max(top, 1e-6)
            polydata.point_data["distance"] = values
            plotter.add_mesh(
                polydata, scalars="distance", cmap="viridis",
                clim=(0.0, top), lighting=False, show_scalar_bar=False)
            plotter.add_text(
                f"distance p99={top:.3f} (mesh units)",
                position="upper_left", font_size=8, color="white")
    else:
        plotter.close()
        raise ValueError(f"未知渲染模式：{mode}")

    _apply_camera(plotter, camera)
    plotter.screenshot(str(out_path), return_img=False)
    plotter.close()
    return out_path


# ══════════════════════════════════════════════════════════
#  拼图
# ══════════════════════════════════════════════════════════

def _font(size: int):
    for candidate in ("C:/Windows/Fonts/msyh.ttc",
                      "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def build_collage(image_paths: list[Path], labels: list[str],
                  out_path: str | Path, cols: int = 4,
                  title: str = "", tile: int = 512) -> Path:
    """把多张同尺寸图拼成带标签的拼图。"""
    if not image_paths:
        raise ValueError("没有可拼图的图片")
    if len(image_paths) != len(labels):
        raise ValueError("图片数与标签数不一致")

    header = 40 if title else 0
    label_h = 26
    rows = int(np.ceil(len(image_paths) / cols))
    canvas = Image.new(
        "RGB", (cols * tile, header + rows * (tile + label_h)), (20, 20, 20))
    draw = ImageDraw.Draw(canvas)
    font = _font(18)
    small = _font(15)

    if title:
        draw.text((10, 8), title, font=font, fill=(240, 240, 240))

    for index, (path, label) in enumerate(zip(image_paths, labels)):
        row, col = divmod(index, cols)
        x = col * tile
        y = header + row * (tile + label_h)
        image = Image.open(path).convert("RGB")
        if image.size != (tile, tile):
            image = image.resize((tile, tile), Image.Resampling.LANCZOS)
        draw.rectangle([x, y, x + tile, y + label_h], fill=(35, 35, 35))
        draw.text((x + 6, y + 4), label, font=small, fill=(235, 235, 235))
        canvas.paste(image, (x, y + label_h))

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    return out_path


# ══════════════════════════════════════════════════════════
#  牙齿 / 样本级入口
# ══════════════════════════════════════════════════════════

def _vertex_distances(mesh: trimesh.Trimesh,
                      reference: trimesh.Trimesh | None) -> np.ndarray | None:
    if reference is None or len(reference.vertices) == 0:
        return None
    tree = cKDTree(np.asarray(reference.vertices, dtype=np.float64))
    distances, _ = tree.query(
        np.asarray(mesh.vertices, dtype=np.float64), k=1, workers=-1)
    return np.asarray(distances, dtype=np.float64)


def render_tooth(mesh: trimesh.Trimesh, out_dir: str | Path,
                 fdi_id: int, reference: trimesh.Trimesh | None = None,
                 size: int = 512) -> dict[str, Any]:
    """渲染一颗牙的 beauty/诊断视图 + 拼图，返回路径与拓扑摘要。"""
    out_dir = Path(out_dir)
    tooth_dir = out_dir / f"tooth_{fdi_id}"
    tooth_dir.mkdir(parents=True, exist_ok=True)

    detail = topology_info(mesh)
    concavity = vertex_concavity(mesh)
    distances = _vertex_distances(mesh, reference)

    beauty_paths: list[Path] = []
    beauty_labels: list[str] = []
    for view_name, direction in BEAUTY_VIEWS:
        camera = _camera_for(mesh, direction)
        path = render_view(
            mesh, camera, "beauty",
            tooth_dir / f"beauty_{view_name}.png", size=size)
        beauty_paths.append(path)
        beauty_labels.append(f"beauty / {view_name}")

    diag_paths: list[Path] = []
    diag_labels: list[str] = []
    for view_name, direction in DIAG_VIEWS:
        camera = _camera_for(mesh, direction)
        for mode in ("normal_flat", "curvature", "defects", "distance"):
            path = render_view(
                mesh, camera, mode,
                tooth_dir / f"{mode}_{view_name}.png", size=size,
                detail=detail, concavity=concavity, distances=distances)
            diag_paths.append(path)
            diag_labels.append(f"{mode} / {view_name}")

    beauty_collage = build_collage(
        beauty_paths, beauty_labels,
        tooth_dir / "collage_beauty.png", cols=4, tile=size,
        title=f"FDI {fdi_id} - beauty")
    diag_collage = build_collage(
        diag_paths, diag_labels,
        tooth_dir / "collage_diag.png", cols=4, tile=size,
        title=f"FDI {fdi_id} - diagnostic")

    return {
        "fdi_id": fdi_id,
        "tooth_dir": str(tooth_dir.resolve()),
        "collage_beauty": str(beauty_collage.resolve()),
        "collage_diag": str(diag_collage.resolve()),
        "boundary_loops": detail["boundary_loops"],
        "extra_boundary_loops": detail["extra_boundary_loops"],
        "open_boundary_chains": detail["open_boundary_chains"],
        "non_manifold_edges": detail["non_manifold_edges"],
        "largest_loop_is_margin": detail["largest_loop_is_margin"],
        "distance_p99": (float(np.percentile(distances, 99))
                         if distances is not None else None),
    }


def render_sample(manifest_path: str | Path,
                  out_root: str | Path | None = None,
                  size: int = 512,
                  max_teeth: int | None = None) -> dict[str, Any]:
    """读取 manifest，渲染参考网格 + 每颗牙，写 render_summary.json。"""
    manifest_path = Path(manifest_path).resolve()
    with open(manifest_path, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)

    manifest_dir = manifest_path.parent
    output_root = Path(out_root).resolve() if out_root else manifest_dir / "agent"
    renders_dir = output_root / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    input_path = manifest.get("input", {}).get("path")
    reference = load_mesh(input_path) if input_path and Path(input_path).is_file() else None

    # 参考网格：只渲 beauty，用于和生成单牙对照
    reference_paths: list[Path] = []
    reference_labels: list[str] = []
    if reference is not None:
        ref_dir = renders_dir / "reference"
        for view_name, direction in BEAUTY_VIEWS:
            camera = _camera_for(reference, direction)
            path = render_view(
                reference, camera, "beauty",
                ref_dir / f"beauty_{view_name}.png", size=size)
            reference_paths.append(path)
            reference_labels.append(f"reference / {view_name}")
        build_collage(
            reference_paths, reference_labels,
            ref_dir / "collage_beauty.png", cols=4, tile=size,
            title=f"{manifest.get('sample_id')} - reference")

    teeth = manifest.get("teeth", [])
    if max_teeth:
        teeth = teeth[:max_teeth]

    tooth_results = []
    metrics_teeth = []
    for item in teeth:
        fdi_id = int(item["fdi_id"])
        stl_path = item["stl_path"]
        mesh = weld_mesh(load_mesh(stl_path, weld=False))
        rendered = render_tooth(
            mesh, renders_dir, fdi_id, reference=reference, size=size)
        tooth_results.append(rendered)

        metrics_teeth.append(compute_tooth_metrics(
            stl_path, reference=reference, fdi_id=fdi_id))

    summary = {
        "schema_version": "1.0",
        "sample_id": manifest.get("sample_id"),
        "jaw": manifest.get("jaw"),
        "manifest_path": str(manifest_path),
        "output_root": str(output_root.resolve()),
        "reference": {
            "path": input_path,
            "rendered": bool(reference_paths),
            "collage": (str((renders_dir / "reference" / "collage_beauty.png").resolve())
                        if reference_paths else None),
        },
        "teeth": tooth_results,
        "metrics": {
            "tooth_count": len(metrics_teeth),
            "teeth_with_extra_loops": [
                t["fdi_id"] for t in metrics_teeth
                if t["extra_boundary_loops"] > 0
            ],
            "teeth_with_non_manifold": [
                t["fdi_id"] for t in metrics_teeth
                if t["non_manifold_edges"] > 0
            ],
        },
    }
    summary_path = output_root / "render_summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")

    # 同时写一份完整 metrics.json，供后续 VLM/报告使用
    metrics_payload = {
        "schema_version": "1.0",
        "sample_id": manifest.get("sample_id"),
        "jaw": manifest.get("jaw"),
        "reference": summary["reference"],
        "teeth": metrics_teeth,
        "summary": summary["metrics"],
    }
    save_metrics(metrics_payload, output_root / "metrics.json")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="RE.0 Agent 多视图质检渲染")
    parser.add_argument("--manifest", required=True, help="Backend 生成的 manifest.json")
    parser.add_argument("--out", default=None, help="输出根目录（默认 manifest 同级 agent/）")
    parser.add_argument("--size", type=int, default=512, help="单视图尺寸")
    parser.add_argument("--max-teeth", type=int, default=None, help="只渲前 N 颗牙（调试）")
    args = parser.parse_args()

    summary = render_sample(
        args.manifest, out_root=args.out, size=args.size,
        max_teeth=args.max_teeth)
    print(json.dumps({
        "sample_id": summary["sample_id"],
        "output_root": summary["output_root"],
        "tooth_count": summary["metrics"]["tooth_count"],
        "teeth_with_extra_loops": summary["metrics"]["teeth_with_extra_loops"],
        "teeth_with_non_manifold": summary["metrics"]["teeth_with_non_manifold"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
