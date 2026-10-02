"""按顶点标签切分原始网格导出的单元测试（2026-10 导出改造）。

运行: python tests/test_split_export.py
"""
import os
import sys

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import split_mesh_by_vertex_labels  # noqa: E402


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
