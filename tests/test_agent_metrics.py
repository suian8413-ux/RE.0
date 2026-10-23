"""Agent 网格指标回归测试（Day 3）。

覆盖：
  - 闭合网格：0 边界环；
  - 单孔：1 个边界环，最大环=预期牙颈缘；
  - 双孔：2 个边界环，额外闭环 1；
  - 非流形鳍：non_manifold_edges >= 1；
  - 距离：同一网格 → p99 接近 0；
  - 凹度：长度与顶点数一致且无 NaN。

运行（需要 trimesh/scipy，Agent 渲染环境即可）：
    D:\\RE.0_agent\\.venv\\Scripts\\python.exe tests/test_agent_metrics.py
"""
import os
import sys

import numpy as np
import trimesh

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from src.agent.tools.metrics import (  # noqa: E402
    distance_stats,
    topology_info,
    vertex_concavity,
)


def _sphere_with_holes(points):
    """在单位球上按点半径挖洞，返回 (mesh, 期望孔数)。"""
    sphere = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
    centers = sphere.triangles_center
    keep = np.ones(len(sphere.faces), dtype=bool)
    for point in points:
        keep &= np.linalg.norm(centers - np.asarray(point, float), axis=1) > 0.3
    mesh = trimesh.Trimesh(
        vertices=sphere.vertices, faces=sphere.faces[keep], process=False)
    return mesh, len(points)


def test_closed_mesh_has_no_boundary_loops():
    mesh = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
    info = topology_info(mesh)
    assert info["watertight"] is True
    assert info["boundary_loops"] == 0
    assert info["extra_boundary_loops"] == 0
    assert info["non_manifold_edges"] == 0


def test_single_hole_is_margin_only():
    mesh, _ = _sphere_with_holes([(0.0, 0.0, 1.0)])
    info = topology_info(mesh)
    assert info["boundary_loops"] == 1, info["boundary_loop_lengths"]
    assert info["extra_boundary_loops"] == 0
    assert info["largest_loop_is_margin"] is True


def test_two_holes_produce_one_extra_loop():
    mesh, _ = _sphere_with_holes([(0.0, 0.0, 1.0), (0.0, 0.0, -1.0)])
    info = topology_info(mesh)
    assert info["boundary_loops"] == 2, info["boundary_loop_lengths"]
    assert info["extra_boundary_loops"] == 1
    assert info["largest_loop_is_margin"] is True


def test_non_manifold_fin_detected():
    box = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
    extra_vertex = np.array([[1.5, 1.5, 1.5]])
    vertices = np.vstack([box.vertices, extra_vertex])
    faces = np.vstack([box.faces, [[0, 1, len(box.vertices)]]])
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    info = topology_info(mesh)
    assert info["non_manifold_edges"] >= 1, info["non_manifold_edges"]


def test_distance_to_same_mesh_is_zero():
    mesh = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
    stats = distance_stats(mesh, mesh)
    assert stats["distance_p99"] is not None
    assert stats["distance_p99"] < 1e-9, stats


def test_concavity_shape_and_finiteness():
    mesh = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
    concavity = vertex_concavity(mesh)
    assert concavity.shape == (len(mesh.vertices),)
    assert np.isfinite(concavity).all()


def main():
    tests = [
        test_closed_mesh_has_no_boundary_loops,
        test_single_hole_is_margin_only,
        test_two_holes_produce_one_extra_loop,
        test_non_manifold_fin_detected,
        test_distance_to_same_mesh_is_zero,
        test_concavity_shape_and_finiteness,
    ]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  PASS  {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL  {test.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {test.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
