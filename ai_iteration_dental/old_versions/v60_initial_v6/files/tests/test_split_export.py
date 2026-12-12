"""按顶点标签切分原始网格导出的单元测试（2026-10 导出改造）。

运行: python tests/test_split_export.py
"""
import os
import sys

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import (split_mesh_by_vertex_labels,  # noqa: E402
                                 weld_mesh_vertices, _boundary_loop_info)


def _make_two_blobs():
    """两个不相邻的 1x1x1 立方体，左块标 class1，右块标 class2，其余 0。"""
    verts = []
    faces = []
    for bx, label_shift in ((0.0, 0), (5.0, 8)):
        base = len(verts)
        for dz in (0.0, 1.0):
            for dy in (0.0, 1.0):
                for dx in (0.0, 1.0):
                    verts.append([bx + dx, dy, dz])
        # 立方体 12 个三角面（顶点布局: x 最快, 然后 y, 然后 z）
        v = lambda i, j, k: base + k * 4 + j * 2 + i  # noqa: E731
        quads = [
            ((0,0,0),(1,0,0),(1,1,0),(0,1,0)),
            ((0,0,1),(1,0,1),(1,1,1),(0,1,1)),
            ((0,0,0),(1,0,0),(1,0,1),(0,0,1)),
            ((0,1,0),(1,1,0),(1,1,1),(0,1,1)),
            ((0,0,0),(0,1,0),(0,1,1),(0,0,1)),
            ((1,0,0),(1,1,0),(1,1,1),(1,0,1)),
        ]
        for a, b, c, d in quads:
            faces.append([v(*a), v(*b), v(*c)])
            faces.append([v(*a), v(*c), v(*d)])

    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    labels = np.zeros(len(verts), dtype=np.int64)
    labels[:8] = 1
    labels[8:] = 2
    return verts, faces, labels


def test_split_two_classes():
    """两个立方体应切成 class1 和 class2 两块，坐标原样保留。"""
    verts, faces, labels = _make_two_blobs()
    parts = split_mesh_by_vertex_labels(verts, faces, labels)

    assert set(parts.keys()) == {1, 2}, f"应有 class 1/2, got {sorted(parts)}"
    v1, f1 = parts[1]
    v2, f2 = parts[2]
    assert len(f1) == 12 and len(f2) == 12, f"各 12 面, got {len(f1)}/{len(f2)}"
    assert len(v1) == 8 and len(v2) == 8
    # 顶点坐标必须与原网格一致（纹理保留的核心保证）
    assert np.allclose(v1, verts[:8])
    assert np.allclose(v2, verts[8:])
    # 面索引越界检查
    assert f1.max() < len(v1) and f2.max() < len(v2)


def test_boundary_face_majority():
    """2 顶点同类 + 1 顶点异类 -> 面归多数类；1-1-1 歧义面丢弃。"""
    verts = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 1, 3]], dtype=np.int64)

    # 面0 = 顶点(0:3, 1:4, 2:4) -> class4 多数票
    # 面1 = 顶点(0:3, 1:4, 3:5) -> 1-1-1 歧义，丢弃
    labels = np.array([3, 4, 4, 5], dtype=np.int64)
    parts = split_mesh_by_vertex_labels(verts, faces, labels)
    assert set(parts.keys()) == {4}, f"面0 应归 class4, got {sorted(parts)}"
    assert len(parts[4][1]) == 1


def test_single_vertex_tooth_wins_background():
    """恰 1 顶点为牙、其余为 0 -> 归该牙（牙缘边界环不掉面）。"""
    verts = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0]], dtype=np.float64)
    faces = np.array([[0, 1, 2]], dtype=np.int64)
    labels = np.array([7, 0, 0], dtype=np.int64)
    parts = split_mesh_by_vertex_labels(verts, faces, labels)
    assert set(parts.keys()) == {7}, f"单牙顶点面应归 class7, got {sorted(parts)}"

    # 反例: 1 牙 + 2 异牙 -> 歧义，丢弃
    labels2 = np.array([7, 8, 0], dtype=np.int64)
    parts2 = split_mesh_by_vertex_labels(verts, faces, labels2)
    assert parts2 == {}, f"1-1-0 歧义面应丢弃, got {sorted(parts2)}"


def test_subvertex_cut_moves_boundary_onto_contour():
    """给出逐顶点概率时，切缝应落在 p_A=p_B 的交点，而不是整顶点归属。

    两个共边三角形 (0,1,2)/(1,3,2)，v0 是牙、其余为牙龈。整顶点切法会把
    整个 face0 归牙（1-0-0 规则）；亚顶点切法只保留 v0 附近的一个角三角形，
    两条切口分别落在边 (0,1) 与 (2,0) 的概率交点上。
    """
    verts = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], dtype=np.float64)
    faces = np.array([[0, 1, 2], [1, 3, 2]], dtype=np.int64)
    labels = np.array([1, 0, 0, 0], dtype=np.int64)

    probs = np.zeros((4, 15), dtype=np.float64)
    probs[:, 1] = [0.9, 0.2, 0.2, 0.1]
    probs[:, 0] = [0.1, 0.8, 0.8, 0.9]

    # 旧行为（无概率）：1-0-0 规则 -> face0 整个归 class1
    old = split_mesh_by_vertex_labels(verts, faces, labels)
    assert set(old.keys()) == {1} and len(old[1][1]) == 1
    assert len(old[1][0]) == 3, f"整面归属应有 3 顶点, got {len(old[1][0])}"

    # 亚顶点：face0 被切成角三角形 + 四边形，牙只留角；face1 全是背景
    new = split_mesh_by_vertex_labels(verts, faces, labels, vert_probs=probs)
    assert set(new.keys()) == {1}, f"应只有 class1, got {sorted(new.keys())}"
    v1, f1 = new[1]
    assert len(f1) == 1, f"牙侧应只剩 1 个角三角形, got {len(f1)}"
    assert len(v1) == 3
    # 两个新顶点应落在两条边的 p_A=p_B 交点上: t = 0.8/(0.8+0.6) ≈ 0.5714
    t = 0.8 / 1.4
    coords = sorted(v1.tolist())
    assert any(abs(p[0] - t) < 1e-6 and abs(p[1]) < 1e-9 for p in coords), coords
    assert any(abs(p[1] - t) < 1e-6 and abs(p[0]) < 1e-9 for p in coords), coords


def test_inner_hole_capped_outer_kept():
    """内部孔洞（三岔口背景碎块）应被扇形封住；外边界保持开放。"""
    s = 5
    verts = np.asarray([[float(i), float(j), 0.0]
                        for j in range(s) for i in range(s)])
    faces = []
    for j in range(s - 1):
        for i in range(s - 1):
            a = j * s + i
            b, c, d = a + 1, a + s, a + s + 1
            faces.append([a, b, d])
            faces.append([a, d, c])
    faces = np.asarray(faces, dtype=np.int64)

    # 去掉中心格 (2,2) 的两个三角 -> 内部 4 边孔；外边界是大的 16 边环
    cell_idx = 2 * (s - 1) + 2
    hole_faces = {2 * cell_idx, 2 * cell_idx + 1}
    keep = [k for k in range(len(faces)) if k not in hole_faces]
    holed = faces[keep]
    labels = np.ones(len(verts), dtype=np.int64)

    parts = split_mesh_by_vertex_labels(verts, holed, labels)
    v1, f1 = parts[1]
    # 封孔：+1 质心顶点，+4 个扇形三角
    assert len(v1) == s * s + 1, f"应新增 1 个质心顶点, got {len(v1)}"
    assert len(f1) == len(holed) + 4, (
        f"应补 4 个封口三角, got {len(f1)}")
    # 封口后不再有内环：4 个新面 + 外边界
    assert len(v1) == 26 and len(f1) == 34

    # 无孔网格不应被改动
    parts2 = split_mesh_by_vertex_labels(verts, faces, labels)
    v2, f2 = parts2[1]
    assert len(v2) == s * s and len(f2) == len(faces)


def test_union_hole_capped_between_teeth():
    """两牙共同围出的内环小洞（跨牙）应被封住。

    单牙视角下这个洞只是各自外边界的一部分（没有内环），所以单牙封孔
    （_cap_inner_holes）看不到它；必须把两牙拼起来。孔的四条边分属两牙，
    封口时两牙各加一个质心扇形，拼起来正好封住。
    """
    s = 4
    verts = np.asarray([[float(i), float(j), 0.0]
                        for j in range(s) for i in range(s)])
    faces = []
    for j in range(s - 1):
        for i in range(s - 1):
            a = j * s + i
            b, c, d = a + 1, a + s, a + s + 1
            faces.append([a, b, d])
            faces.append([a, d, c])
    faces = np.asarray(faces, dtype=np.int64)
    # 去掉中心格 (1,1) -> 内部 4 边孔；孔边分属左右两半
    cell = 1 * (s - 1) + 1
    keep = [k for k in range(len(faces)) if k not in (2 * cell, 2 * cell + 1)]
    holed = faces[keep]
    labels = np.where(np.arange(s * s) % s <= 1, 1, 2)   # 左两列=class1

    parts = split_mesh_by_vertex_labels(verts, holed, labels)
    assert set(parts.keys()) == {1, 2}, f"应切成两类, got {sorted(parts)}"

    # 合并焊接后不允许还有内环
    Vc, Fc, off = [], [], 0
    for k in sorted(parts):
        v, f = parts[k]
        Vc.append(v)
        Fc.append(f + off)
        off += len(v)
    Vw, Fw, _, _ = weld_mesh_vertices(np.vstack(Vc), np.vstack(Fc))
    info = _boundary_loop_info(np.asarray(Vw), np.asarray(Fw))
    assert info["inner"] == [], f"跨牙封孔后仍有内环: {info['inner']}"
    # 该切法下孔边分属两牙 -> 每牙各加 1 个质心（原始顶点都是整数坐标）
    n_added = sum(int((np.abs(parts[k][0] - np.round(parts[k][0]))
                       .max(axis=1) > 1e-9).sum()) for k in parts)
    assert n_added == 2, f"应在两牙各加 1 个质心, got {n_added}"


def test_empty_labels():
    """全 0 标签 -> 无输出。"""
    verts, faces, _ = _make_two_blobs()
    parts = split_mesh_by_vertex_labels(verts, faces, np.zeros(len(verts), dtype=np.int64))
    assert parts == {}


def main():
    tests = [
        test_split_two_classes,
        test_boundary_face_majority,
        test_single_vertex_tooth_wins_background,
        test_subvertex_cut_moves_boundary_onto_contour,
        test_inner_hole_capped_outer_kept,
        test_union_hole_capped_between_teeth,
        test_empty_labels,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {t.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
