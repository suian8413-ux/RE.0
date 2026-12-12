# -*- coding: utf-8 -*-
"""单牙网格质量：拓扑诊断、孤立碎片清理、退化面清理、颈缘锯齿平滑。

设计红线
--------
* **不改变牙位/标签**：只处理已切分好的单牙几何，不碰模型与 15 类体系；
* **不臆造解剖**：颈缘平滑只在「可测量地降低锯齿度」时才接受，且限制
  单顶点位移上限；原始网格仍是唯一事实源；
* 所有阈值集中在 ``config.settings``，可用 ``RE0_*`` 覆盖。

术语
----
* 孤立碎片：与主体不连通的三角面连通块（切分噪声/浮点裂缝）；
* 退化面：重复顶点索引或零面积三角形；
* 颈缘锯齿度：牙颈缘边界环上相邻边夹角绝对值的均值（度）。越小越平滑。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

__all__ = [
    "MeshQuality", "mesh_topology", "face_components",
    "remove_degenerate_faces", "remove_isolated_fragments",
    "boundary_loops", "cervical_roughness", "smooth_boundary",
    "polish_tooth_mesh",
]

DEFAULT_MIN_FRAGMENT_FRAC = 0.02   # 碎片至少占主体的 2% 才保留
DEFAULT_MIN_FRAGMENT_FACES = 20    # 绝对下限（低于此值的连通块视为噪声）
DEFAULT_SMOOTH_ALPHA = 0.35
DEFAULT_MAX_DISP_MM = 0.25         # 单顶点最大位移（≈扫描精度量级）
DEFAULT_ROUGHNESS_GAIN = 0.02      # 锯齿度至少改善 2% 才接受平滑


@dataclass(frozen=True)
class MeshQuality:
    vertices: int
    faces: int
    components: int
    degenerate_faces: int
    boundary_edges: int
    nonmanifold_edges: int
    watertight: bool
    cervical_roughness_deg: float | None

    def to_dict(self) -> dict:
        return {
            "vertices": self.vertices, "faces": self.faces,
            "components": self.components,
            "degenerate_faces": self.degenerate_faces,
            "boundary_edges": self.boundary_edges,
            "nonmanifold_edges": self.nonmanifold_edges,
            "watertight": self.watertight,
            "cervical_roughness_deg": self.cervical_roughness_deg,
        }


def _edge_counts(faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    f = np.asarray(faces, dtype=np.int64)
    if len(f) == 0:
        return np.zeros((0, 2), dtype=np.int64), np.zeros(0, dtype=np.int64)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=0)
    e = np.sort(e, axis=1)
    uniq, counts = np.unique(e, axis=0, return_counts=True)
    return uniq, counts


def face_components(faces: np.ndarray) -> np.ndarray:
    """每个三角面所属的连通分量 id（基于共享顶点的连通性）。

    使用 scipy 稀疏图，30 万面量级为毫秒级；无 scipy 时退回并查集。
    """
    f = np.asarray(faces, dtype=np.int64)
    if len(f) == 0:
        return np.zeros(0, dtype=np.int64)
    n_verts = int(f.max()) + 1
    try:
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        rows = np.concatenate([f[:, 0], f[:, 1], f[:, 2]])
        cols = np.concatenate([f[:, 1], f[:, 2], f[:, 0]])
        data = np.ones(len(rows), dtype=np.int8)
        graph = coo_matrix((data, (rows, cols)),
                           shape=(n_verts, n_verts)).tocsr()
        _n, labels = connected_components(graph, directed=False)
        return labels[f[:, 0]]
    except ImportError:                     # pragma: no cover - 生产依赖含 scipy
        parent = np.arange(n_verts)

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for a, b, c in f:
            ra, rb, rc = find(int(a)), find(int(b)), find(int(c))
            parent[rb] = ra
            parent[find(rc)] = find(ra)
        roots = np.array([find(int(x)) for x in f[:, 0]])
        return np.unique(roots, return_inverse=True)[1]


def remove_degenerate_faces(verts: np.ndarray, faces: np.ndarray):
    """删除重复索引 / 零面积三角面，返回 (verts, faces, removed)。"""
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if len(f) == 0:
        return v, f, 0
    dup = ((f[:, 0] == f[:, 1]) | (f[:, 1] == f[:, 2]) | (f[:, 0] == f[:, 2]))
    tri = v[f]
    area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0],
                                         tri[:, 2] - tri[:, 0]), axis=1)
    keep = ~(dup | (area <= 1e-12))
    removed = int((~keep).sum())
    if removed:
        used = np.unique(f[keep])
        remap = np.full(len(v), -1, dtype=np.int64)
        remap[used] = np.arange(len(used))
        return v[used], remap[f[keep]], removed
    return v, f, 0


def remove_isolated_fragments(verts: np.ndarray, faces: np.ndarray,
                              min_face_frac: float = DEFAULT_MIN_FRAGMENT_FRAC,
                              min_faces_abs: int = DEFAULT_MIN_FRAGMENT_FACES):
    """剔除面数占比 < min_face_frac 且低于绝对下限的孤立碎片。

    至少保留面数最多的连通分量（即使它本身很小）。
    """
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if len(f) == 0:
        return v, f, {"components": 0, "fragments_removed": 0,
                      "faces_removed": 0}
    labels = face_components(f)
    uniq, counts = np.unique(labels, return_counts=True)
    order = np.argsort(counts)[::-1]
    largest = uniq[order[0]]
    threshold = max(1, int(round(min_face_frac * len(f))))
    keep_labels = {int(largest)}
    for lab, cnt in zip(uniq, counts):
        if int(lab) == int(largest):
            continue
        if int(cnt) >= threshold and int(cnt) >= int(min_faces_abs):
            keep_labels.add(int(lab))
    keep_face = np.isin(labels, list(keep_labels))
    removed_faces = int((~keep_face).sum())
    if removed_faces == 0:
        return v, f, {"components": int(len(uniq)), "fragments_removed": 0,
                      "faces_removed": 0}
    used = np.unique(f[keep_face])
    remap = np.full(len(v), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    return v[used], remap[f[keep_face]], {
        "components": int(len(uniq)),
        "fragments_removed": int(len(uniq) - len(keep_labels)),
        "faces_removed": removed_faces,
    }


def boundary_loops(verts: np.ndarray, faces: np.ndarray) -> list[list[int]]:
    """返回有序边界顶点环（每个环按边首尾相接排序）。

    只处理流形边界（每个边界顶点度 2）；非流形开链会被跳过（不猜拓扑）。
    """
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    edges, counts = _edge_counts(f)
    if len(edges) == 0:
        return []
    boundary = edges[counts == 1]
    if len(boundary) == 0:
        return []
    adj: dict[int, list[int]] = {}
    for a, b in boundary:
        adj.setdefault(int(a), []).append(int(b))
        adj.setdefault(int(b), []).append(int(a))
    if any(len(n) != 2 for n in adj.values()):
        return []                       # 非流形开链：不处理
    loops: list[list[int]] = []
    seen: set[int] = set()
    for start in adj:
        if start in seen:
            continue
        loop = [start]
        seen.add(start)
        prev, cur = None, start
        while True:
            nxts = [n for n in adj[cur] if n != prev]
            if not nxts:
                break
            nxt = nxts[0]
            if nxt == start:
                break
            if nxt in seen:
                break
            loop.append(nxt)
            seen.add(nxt)
            prev, cur = cur, nxt
        if len(loop) >= 3:
            loops.append(loop)
    return loops


def _loop_roughness(verts: np.ndarray, loop: list[int]) -> float | None:
    if len(loop) < 3:
        return None
    pts = np.asarray(verts, dtype=float)[loop]
    prev = np.roll(pts, 1, axis=0)
    nxt = np.roll(pts, -1, axis=0)
    e1 = pts - prev
    e2 = nxt - pts
    n1 = np.linalg.norm(e1, axis=1)
    n2 = np.linalg.norm(e2, axis=1)
    ok = (n1 > 1e-12) & (n2 > 1e-12)
    if not ok.any():
        return None
    cos = np.sum(e1[ok] * e2[ok], axis=1) / (n1[ok] * n2[ok])
    cos = np.clip(cos, -1.0, 1.0)
    angle = np.degrees(np.arccos(cos))
    return float(np.mean(np.abs(angle)))


def cervical_roughness(verts: np.ndarray, faces: np.ndarray) -> float | None:
    """牙颈缘锯齿度：最长边界环的平均转角（度）。无边界环返回 None。"""
    loops = boundary_loops(verts, faces)
    if not loops:
        return None
    v = np.asarray(verts, dtype=float)
    best = max(loops, key=lambda lp: float(
        np.sum(np.linalg.norm(v[np.roll(lp, -1)] - v[lp], axis=1))))
    r = _loop_roughness(v, best)
    return round(r, 4) if r is not None else None


def smooth_boundary(verts: np.ndarray, faces: np.ndarray,
                    alpha: float = DEFAULT_SMOOTH_ALPHA,
                    iterations: int = 1,
                    max_disp: float = DEFAULT_MAX_DISP_MM):
    """对边界环做拉普拉斯平滑（只动边界顶点，内部顶点保持不变）。

    每次迭代把边界顶点向其两个边界邻居的中点移动 ``alpha`` 比例，并把
    总位移限制在 ``max_disp`` 内。返回 (new_verts, info)。
    """
    v = np.asarray(verts, dtype=np.float64).copy()
    loops = boundary_loops(verts, faces)
    if not loops:
        return v, {"smoothed": False, "reason": "no_boundary_loop",
                   "moved_vertices": 0}
    idx = sorted({i for lp in loops for i in lp})
    if not idx:
        return v, {"smoothed": False, "reason": "empty_loop",
                   "moved_vertices": 0}
    idx_arr = np.asarray(idx, dtype=np.int64)
    pos = {int(vi): k for k, vi in enumerate(idx_arr)}
    neigh = {int(vi): [] for vi in idx_arr}
    for lp in loops:
        n = len(lp)
        for k, vi in enumerate(lp):
            neigh[int(vi)] = [int(lp[(k - 1) % n]), int(lp[(k + 1) % n])]
    orig = v[idx_arr].copy()
    cur = v.copy()
    for _ in range(max(1, int(iterations))):
        target = np.array([0.5 * (cur[neigh[int(vi)][0]]
                                  + cur[neigh[int(vi)][1]]) for vi in idx_arr])
        cur[idx_arr] += alpha * (target - cur[idx_arr])
        disp = cur[idx_arr] - orig
        norm = np.linalg.norm(disp, axis=1)
        over = norm > max_disp
        if over.any():
            scale = np.ones_like(norm)
            scale[over] = max_disp / norm[over]
            cur[idx_arr] = orig + disp * scale[:, None]
    moved = int((np.linalg.norm(cur[idx_arr] - orig, axis=1) > 1e-9).sum())
    _ = pos
    return cur, {"smoothed": True, "moved_vertices": moved,
                 "max_disp_allowed": max_disp}


def mesh_topology(verts: np.ndarray, faces: np.ndarray) -> MeshQuality:
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    edges, counts = _edge_counts(f)
    degenerate = 0
    if len(f):
        dup = ((f[:, 0] == f[:, 1]) | (f[:, 1] == f[:, 2])
               | (f[:, 0] == f[:, 2]))
        tri = v[f]
        area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0],
                                             tri[:, 2] - tri[:, 0]), axis=1)
        degenerate = int((dup | (area <= 1e-12)).sum())
    boundary_edges = int((counts == 1).sum())
    nonmanifold = int((counts > 2).sum())
    comps = int(len(np.unique(face_components(f)))) if len(f) else 0
    return MeshQuality(
        vertices=int(len(v)), faces=int(len(f)), components=comps,
        degenerate_faces=degenerate, boundary_edges=boundary_edges,
        nonmanifold_edges=nonmanifold,
        watertight=bool(boundary_edges == 0 and nonmanifold == 0),
        cervical_roughness_deg=cervical_roughness(v, f) if len(f) else None)


def polish_tooth_mesh(verts: np.ndarray, faces: np.ndarray,
                      smooth: bool = True,
                      max_disp: float = DEFAULT_MAX_DISP_MM,
                      min_fragment_frac: float = DEFAULT_MIN_FRAGMENT_FRAC,
                      min_fragment_faces: int = DEFAULT_MIN_FRAGMENT_FACES):
    """单牙导出后处理：退化面 → 孤立碎片 → 颈缘平滑（条件接受）。

    返回 (verts, faces, report)。report 记录每步真实发生的数量与锯齿度变化，
    便于门禁评估；未发生改变时数量为 0，不伪造「已优化」。
    """
    v, f, degen_removed = remove_degenerate_faces(verts, faces)
    v, f, frag = remove_isolated_fragments(v, f, min_fragment_frac,
                                           min_fragment_faces)
    before = cervical_roughness(v, f)
    report = {
        "degenerate_removed": degen_removed,
        "fragments_removed": frag.get("fragments_removed", 0),
        "fragment_faces_removed": frag.get("faces_removed", 0),
        "components_before": frag.get("components", 0),
        "roughness_before_deg": before,
        "roughness_after_deg": before,
        "boundary_smoothing_applied": False,
    }
    if smooth and f is not None and len(f):
        smoothed, info = smooth_boundary(v, f, max_disp=max_disp)
        after = cervical_roughness(smoothed, f)
        if (info.get("smoothed") and before is not None and after is not None
                and after < before * (1.0 - DEFAULT_ROUGHNESS_GAIN)):
            v, report["roughness_after_deg"] = smoothed, after
            report["boundary_smoothing_applied"] = True
            report["boundary_moved_vertices"] = info.get("moved_vertices", 0)
    return v, f, report
