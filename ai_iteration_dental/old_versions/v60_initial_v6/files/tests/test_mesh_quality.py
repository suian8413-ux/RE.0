# -*- coding: utf-8 -*-
"""单牙网格质量（r06）：拓扑诊断 / 碎片清理 / 退化面 / 颈缘锯齿平滑。"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)

from inference.mesh_quality import (boundary_loops, cervical_roughness,  # noqa: E402
                                    face_components, mesh_topology,
                                    polish_tooth_mesh,
                                    remove_degenerate_faces,
                                    remove_isolated_fragments,
                                    smooth_boundary)


def _box(offset=(0.0, 0.0, 0.0), size=1.0):
    o = np.asarray(offset, float)
    verts = np.array([[x, y, z] for z in (0, size) for y in (0, size)
                      for x in (0, size)], float) + o
    v = lambda i, j, k: k * 4 + j * 2 + i  # noqa: E731
    quads = [((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)),
             ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),
             ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)),
             ((0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)),
             ((0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)),
             ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))]
    faces = []
    for a, b, c, d in quads:
        faces.append([v(*a), v(*b), v(*c)])
        faces.append([v(*a), v(*c), v(*d)])
    return verts, np.asarray(faces, dtype=np.int64)


def _disk(n=24, jagged=False):
    """扇形圆盘：边界环 = 外圈顶点（jagged 时半径交替）。"""
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False)
    radii = np.where(np.arange(n) % 2 == 0, 1.0, 1.28) if jagged else np.ones(n)
    ring = np.stack([radii * np.cos(angles), radii * np.sin(angles),
                     np.zeros(n)], axis=1)
    verts = np.vstack([[[0.0, 0.0, 0.0]], ring])
    faces = np.array([[0, i + 1, (i + 1) % n + 1] for i in range(n)],
                     dtype=np.int64)
    return verts, faces


def test_face_components_counts_blobs():
    v1, f1 = _box()
    v2, f2 = _box((5.0, 0.0, 0.0))
    verts = np.vstack([v1, v2])
    faces = np.vstack([f1, f2 + len(v1)])
    comps = face_components(faces)
    assert len(np.unique(comps)) == 2, comps


def test_remove_degenerate_faces():
    verts = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
    faces = np.array([[0, 1, 2], [0, 0, 1], [0, 2, 2]], np.int64)
    v, f, removed = remove_degenerate_faces(verts, faces)
    assert removed == 2, removed
    assert len(f) == 1 and f.max() < len(v)


def test_remove_isolated_fragment():
    v1, f1 = _box()
    v2, f2 = _box((5.0, 0.0, 0.0), size=0.1)
    verts = np.vstack([v1, v2])
    faces = np.vstack([f1, f2 + len(v1)])
    v, f, rep = remove_isolated_fragments(verts, faces)
    assert rep["fragments_removed"] == 1, rep
    assert len(f) == len(f1), (len(f), len(f1))
    assert len(v) == 8, len(v)


def test_boundary_loops_of_disk():
    verts, faces = _disk(12)
    loops = boundary_loops(verts, faces)
    assert len(loops) == 1, loops
    assert len(loops[0]) == 12, len(loops[0])


def test_cervical_roughness_jagged_worse_than_smooth():
    vs, fs = _disk(24, jagged=False)
    vj, fj = _disk(24, jagged=True)
    rs = cervical_roughness(vs, fs)
    rj = cervical_roughness(vj, fj)
    assert rs is not None and rj is not None
    assert rj > rs * 2, (rj, rs)


def test_smooth_boundary_reduces_roughness():
    v, f = _disk(24, jagged=True)
    before = cervical_roughness(v, f)
    smoothed, info = smooth_boundary(v, f, alpha=0.5, iterations=3,
                                     max_disp=1.0)
    after = cervical_roughness(smoothed, f)
    assert info["smoothed"] and info["moved_vertices"] > 0, info
    assert after < before, (after, before)
    # 内部（圆心）顶点不动
    assert np.allclose(smoothed[0], v[0])


def test_smooth_boundary_respects_max_disp():
    v, f = _disk(24, jagged=True)
    out, info = smooth_boundary(v, f, alpha=0.9, iterations=5, max_disp=0.01)
    disp = np.linalg.norm(out - v, axis=1)
    assert disp.max() <= 0.01 + 1e-9, disp.max()


def test_polish_clean_mesh_is_noop():
    v, f = _box()
    pv, pf, rep = polish_tooth_mesh(v, f)
    assert len(pf) == len(f)
    assert np.allclose(pv, v), "洁净网格不应被改动"
    assert rep["degenerate_removed"] == 0
    assert rep["fragments_removed"] == 0


def test_polish_removes_fragment_and_keeps_main():
    v1, f1 = _box()
    v2, f2 = _box((5.0, 0.0, 0.0), size=0.1)
    verts = np.vstack([v1, v2])
    faces = np.vstack([f1, f2 + len(v1)])
    pv, pf, rep = polish_tooth_mesh(verts, faces)
    assert rep["fragments_removed"] == 1, rep
    assert len(pf) == len(f1)
    assert mesh_topology(pv, pf).components == 1


def test_topology_watertight_box():
    v, f = _box()
    topo = mesh_topology(v, f)
    assert topo.watertight is True, topo
    assert topo.boundary_edges == 0 and topo.nonmanifold_edges == 0
    assert topo.components == 1
