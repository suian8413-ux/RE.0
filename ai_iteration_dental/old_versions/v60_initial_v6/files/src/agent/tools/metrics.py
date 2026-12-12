"""网格拓扑与几何指标（Agent 质检用，纯 CPU）。

设计口径（2026-10-23）：
  - 单牙 STL 由 RE.0 的 split 导出切出，是**开放壳**：最大边界环 = 牙颈缘，
    属于预期边界，不能计为缺陷；额外的闭合环/开放链才可疑。
  - STL 通常是三角汤（每面 3 个独立顶点），拓扑指标必须先按坐标焊接。
  - 距离单位与输入网格一致（Teeth3DS 为 mm），字段名不再重复单位。

本模块只依赖 numpy/scipy/trimesh，不 import torch，可在 Agent 渲染环境
（D:\\RE.0_agent\\.venv）直接运行。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


# ══════════════════════════════════════════════════════════
#  网格加载与焊接
# ══════════════════════════════════════════════════════════

def load_mesh(path: str | Path, weld: bool = True) -> trimesh.Trimesh:
    """读取 OBJ/STL/PLY，返回 Trimesh；默认按坐标焊接重复顶点。"""
    mesh = trimesh.load(str(path), process=False, force="mesh")
    if isinstance(mesh, trimesh.Scene):
        geoms = [g for g in mesh.geometry.values()
                 if isinstance(g, trimesh.Trimesh)]
        if not geoms:
            raise ValueError(f"Scene 中没有可用的 Trimesh: {path}")
        mesh = trimesh.util.concatenate(geoms)
    if weld:
        mesh = mesh.copy()
        mesh.merge_vertices()
    return mesh


def weld_mesh(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """按坐标焊接顶点（三角汤 → 共享顶点）。"""
    welded = mesh.copy()
    welded.merge_vertices()
    return welded


# ══════════════════════════════════════════════════════════
#  边 / 边界环 / 非流形
# ══════════════════════════════════════════════════════════

def _edge_table(mesh: trimesh.Trimesh):
    """返回 (唯一无向边, 每条有向边->唯一边 id, 唯一边计数, 有向边所属面)。"""
    faces = np.asarray(mesh.faces, dtype=np.int64)
    if len(faces) == 0:
        empty = np.zeros((0, 2), dtype=np.int64)
        return empty, np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)

    directed = np.concatenate(
        [faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]], axis=0)
    undirected = np.sort(directed, axis=1)
    unique, inverse, counts = np.unique(
        undirected, axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.reshape(-1)
    face_of_edge = np.tile(np.arange(len(faces), dtype=np.int64), 3)
    return unique, inverse, counts, face_of_edge


def _normal_inconsistent_edges(mesh: trimesh.Trimesh,
                               unique: np.ndarray, inverse: np.ndarray,
                               counts: np.ndarray,
                               face_of_edge: np.ndarray) -> int:
    """统计共享边上两片面法线方向相反的边数（绕向不一致）。"""
    if len(unique) == 0:
        return 0
    order = np.argsort(inverse, kind="stable")
    inv_sorted = inverse[order]
    face_sorted = face_of_edge[order]

    # 每个唯一 id 在排序数组中的起始位置
    starts = np.flatnonzero(np.r_[True, inv_sorted[1:] != inv_sorted[:-1]])
    first = np.full(len(unique), -1, dtype=np.int64)
    first[inv_sorted[starts]] = starts

    normals = np.asarray(mesh.face_normals, dtype=np.float64)
    bad = 0
    for edge_id in np.flatnonzero(counts == 2):
        pos = int(first[edge_id])
        f0 = int(face_sorted[pos])
        f1 = int(face_sorted[pos + 1])
        if float(np.dot(normals[f0], normals[f1])) < 0.0:
            bad += 1
    return bad


def boundary_loops(mesh: trimesh.Trimesh):
    """边界环分析。

    返回 dict:
      boundary_edges       (B,2) 边界边
      edge_loop            (B,)  每条边界边所属环（按长度降序后的索引）
      loops                list[dict]，按长度降序；含 id/length/edge_count/
                           vertex_count/closed/is_margin
      largest_loop_id      int | None
      largest_loop_is_margin bool
      extra_boundary_loops int  除最大环外的闭合环数
      open_boundary_chains int  非闭合边界链数
    """
    unique, inverse, counts, _ = _edge_table(mesh)
    result = {
        "boundary_edges": np.zeros((0, 2), dtype=np.int64),
        "edge_loop": np.zeros(0, dtype=np.int64),
        "loops": [],
        "largest_loop_id": None,
        "largest_loop_is_margin": False,
        "extra_boundary_loops": 0,
        "open_boundary_chains": 0,
    }
    if len(unique) == 0:
        return result

    boundary = unique[counts == 1]
    if len(boundary) == 0:
        return result

    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    n_vertices = len(vertices)

    rows = np.concatenate([boundary[:, 0], boundary[:, 1]])
    cols = np.concatenate([boundary[:, 1], boundary[:, 0]])
    adjacency = coo_matrix(
        (np.ones(len(rows), dtype=np.int8), (rows, cols)),
        shape=(n_vertices, n_vertices))
    _, component = connected_components(adjacency, directed=False)

    edge_component = component[boundary[:, 0]]
    raw_loops = []
    for comp_id in np.unique(edge_component):
        edges = boundary[edge_component == comp_id]
        verts = np.unique(edges)
        lengths = np.linalg.norm(
            vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1)
        degree = np.bincount(edges.reshape(-1), minlength=n_vertices)
        raw_loops.append({
            "edges": edges,
            "length": float(lengths.sum()),
            "edge_count": int(len(edges)),
            "vertex_count": int(len(verts)),
            "closed": bool(np.all(degree[verts] == 2)),
        })

    raw_loops.sort(key=lambda item: item["length"], reverse=True)
    loops = []
    edge_loop = np.zeros(len(boundary), dtype=np.int64)
    boundary_key = boundary[:, 0] * n_vertices + boundary[:, 1]
    for loop_id, item in enumerate(raw_loops):
        loops.append({
            "id": loop_id,
            "length": round(item["length"], 6),
            "edge_count": item["edge_count"],
            "vertex_count": item["vertex_count"],
            "closed": item["closed"],
            "is_margin": loop_id == 0,
        })
        loop_key = item["edges"][:, 0] * n_vertices + item["edges"][:, 1]
        edge_loop[np.isin(boundary_key, loop_key)] = loop_id

    largest = loops[0] if loops else None
    extra_closed = sum(
        1 for loop in loops[1:] if loop["closed"])
    open_chains = sum(1 for loop in loops if not loop["closed"])

    result.update(
        boundary_edges=boundary,
        edge_loop=edge_loop,
        loops=loops,
        largest_loop_id=largest["id"] if largest else None,
        largest_loop_is_margin=bool(largest and largest["closed"]),
        extra_boundary_loops=int(extra_closed),
        open_boundary_chains=int(open_chains),
    )
    return result


def topology_info(mesh: trimesh.Trimesh) -> dict[str, Any]:
    """一次性计算拓扑指标。mesh 应已焊接。"""
    unique, inverse, counts, face_of_edge = _edge_table(mesh)
    boundary = boundary_loops(mesh)

    non_manifold = unique[counts > 2] if len(unique) else np.zeros((0, 2), np.int64)
    degenerate = int(np.sum(np.asarray(mesh.area_faces) < 1e-12))

    if len(mesh.face_adjacency):
        component_list = trimesh.graph.connected_components(
            mesh.face_adjacency, min_len=1)
        component_sizes = sorted(
            (int(len(item)) for item in component_list), reverse=True)
    else:
        component_sizes = [int(len(mesh.faces))] if len(mesh.faces) else []
    components = len(component_sizes)
    island_count = max(components - 1, 0)
    island_face_count = int(sum(component_sizes[1:]))
    face_count = int(len(mesh.faces))
    island_face_ratio = (island_face_count / face_count) if face_count else 0.0

    return {
        "watertight": bool(mesh.is_watertight),
        "euler_number": int(mesh.euler_number),
        "vertex_count": int(len(mesh.vertices)),
        "face_count": face_count,
        "boundary_edges": int(len(boundary["boundary_edges"])),
        "boundary_loops": int(len(boundary["loops"])),
        "boundary_loop_lengths": [loop["length"] for loop in boundary["loops"]],
        "largest_loop_length": (boundary["loops"][0]["length"]
                                if boundary["loops"] else 0.0),
        "largest_loop_is_margin": boundary["largest_loop_is_margin"],
        "extra_boundary_loops": boundary["extra_boundary_loops"],
        "open_boundary_chains": boundary["open_boundary_chains"],
        "non_manifold_edges": int(len(non_manifold)),
        "components": int(components),
        "island_count": int(island_count),
        "island_face_count": int(island_face_count),
        "island_face_ratio": round(float(island_face_ratio), 6),
        "component_face_sizes": component_sizes[:8],
        "degenerate_faces": degenerate,
        "normal_inconsistent_edges": _normal_inconsistent_edges(
            mesh, unique, inverse, counts, face_of_edge),
        # trimesh 5.1 移除了 is_self_intersecting；先用 None 占位，
        # 后续可接 pymeshfix / 专用三角对相交检测。
        "self_intersections": None,
        "self_intersections_checked": False,
        "_boundary_detail": boundary,
        "_non_manifold_edges": non_manifold,
    }


# ══════════════════════════════════════════════════════════
#  曲率 / 距离
# ══════════════════════════════════════════════════════════

def vertex_concavity(mesh: trimesh.Trimesh) -> np.ndarray:
    """逐顶点凹度：dot(法线, 一环质心 - 顶点)，正=凹谷，负=凸脊。

    与 predictor.refine_seams_by_crease 同式；符号按均值自校准，兼容
    STL/归一化镜像导致的法线朝向不一致。
    """
    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    normals = np.asarray(mesh.vertex_normals, dtype=np.float64)
    edges = np.asarray(mesh.edges_unique, dtype=np.int64)
    if len(edges) == 0:
        return np.zeros(len(vertices), dtype=np.float64)

    neighbor_sum = np.zeros_like(vertices)
    neighbor_count = np.zeros(len(vertices), dtype=np.float64)
    np.add.at(neighbor_sum, edges[:, 0], vertices[edges[:, 1]])
    np.add.at(neighbor_count, edges[:, 0], 1.0)
    np.add.at(neighbor_sum, edges[:, 1], vertices[edges[:, 0]])
    np.add.at(neighbor_count, edges[:, 1], 1.0)

    neighbor_mean = neighbor_sum / np.maximum(neighbor_count, 1.0)[:, None]
    concavity = ((neighbor_mean - vertices) * normals).sum(axis=1)
    if float(concavity.mean()) > 0.0:
        concavity = -concavity
    return concavity


def distance_stats(mesh: trimesh.Trimesh,
                   reference: trimesh.Trimesh | None) -> dict[str, Any]:
    """生成网格顶点到参考网格顶点的最近距离统计（mesh units）。

    这是顶点级 KDTree 近似，不是点到面精确距离；Day 3 用它做快速质检，
    后续可换 trimesh.proximity.signed_distance。
    """
    if reference is None or len(reference.vertices) == 0 or len(mesh.vertices) == 0:
        return {
            "distance_method": "unavailable",
            "distance_unit": "mesh_units",
            "distance_p50": None,
            "distance_p95": None,
            "distance_p99": None,
            "distance_max": None,
        }

    tree = cKDTree(np.asarray(reference.vertices, dtype=np.float64))
    distances, _ = tree.query(
        np.asarray(mesh.vertices, dtype=np.float64), k=1, workers=-1)
    distances = np.asarray(distances, dtype=np.float64)
    return {
        "distance_method": "vertex_kdtree",
        "distance_unit": "mesh_units",
        "distance_p50": round(float(np.percentile(distances, 50)), 6),
        "distance_p95": round(float(np.percentile(distances, 95)), 6),
        "distance_p99": round(float(np.percentile(distances, 99)), 6),
        "distance_max": round(float(distances.max()), 6),
    }


# ══════════════════════════════════════════════════════════
#  单颗牙汇总
# ══════════════════════════════════════════════════════════

def compute_tooth_metrics(stl_path: str | Path,
                          reference: trimesh.Trimesh | None = None,
                          fdi_id: int | None = None) -> dict[str, Any]:
    """读取单牙 STL，焊接后输出拓扑/距离/曲率指标。"""
    raw = load_mesh(stl_path, weld=False)
    welded = weld_mesh(raw)
    topo = topology_info(welded)
    concavity = vertex_concavity(welded)
    distance = distance_stats(welded, reference)

    # 内部辅助字段不写进 JSON
    topo.pop("_boundary_detail", None)
    topo.pop("_non_manifold_edges", None)

    result = {
        "fdi_id": fdi_id,
        "stl_path": str(Path(stl_path).resolve()),
        "raw_vertex_count": int(len(raw.vertices)),
        "welded_vertex_count": int(len(welded.vertices)),
        **topo,
        "concavity_mean": round(float(concavity.mean()), 8),
        "concavity_p01": round(float(np.percentile(concavity, 1)), 8),
        "concavity_p99": round(float(np.percentile(concavity, 99)), 8),
        **distance,
    }
    return result


def build_metrics_report(sample_id: str,
                         jaw: str,
                         reference_path: str | Path | None,
                         tooth_paths: dict[int, str | Path]) -> dict[str, Any]:
    """汇总一个样本的所有牙齿指标，写出 metrics.json 的内容。"""
    reference = load_mesh(reference_path) if reference_path else None
    teeth = [
        compute_tooth_metrics(path, reference=reference, fdi_id=fdi_id)
        for fdi_id, path in sorted(tooth_paths.items())
    ]
    summary = {
        "tooth_count": len(teeth),
        "teeth_with_extra_loops": [
            tooth["fdi_id"] for tooth in teeth
            if tooth["extra_boundary_loops"] > 0
        ],
        "teeth_with_non_manifold": [
            tooth["fdi_id"] for tooth in teeth
            if tooth["non_manifold_edges"] > 0
        ],
        "teeth_with_open_chains": [
            tooth["fdi_id"] for tooth in teeth
            if tooth["open_boundary_chains"] > 0
        ],
        "teeth_with_islands": [
            tooth["fdi_id"] for tooth in teeth
            if tooth.get("island_count", 0) > 0
        ],
    }
    return {
        "schema_version": "1.0",
        "sample_id": sample_id,
        "jaw": jaw,
        "reference": {
            "path": str(Path(reference_path).resolve()) if reference_path else None,
            "vertex_count": int(len(reference.vertices)) if reference else None,
            "face_count": int(len(reference.faces)) if reference else None,
        },
        "teeth": teeth,
        "summary": summary,
    }


def save_metrics(payload: dict[str, Any], out_path: str | Path) -> Path:
    """原子写入 metrics.json。"""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = out_path.with_suffix(out_path.suffix + ".tmp")
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    temporary.replace(out_path)
    return out_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="单牙/样本网格指标")
    parser.add_argument("path", help="STL/OBJ/PLY 路径")
    parser.add_argument("--reference", default=None, help="参考原始网格")
    parser.add_argument("--fdi", type=int, default=None, help="FDI 编号")
    parser.add_argument("--out", default=None, help="metrics.json 输出路径")
    args = parser.parse_args()

    reference = load_mesh(args.reference) if args.reference else None
    payload = compute_tooth_metrics(args.path, reference=reference, fdi_id=args.fdi)
    if args.out:
        save_metrics(payload, args.out)
        print(f"written: {args.out}")
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
