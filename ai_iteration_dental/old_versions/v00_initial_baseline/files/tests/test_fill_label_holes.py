"""fill_label_holes 标签补洞的单元测试（2026-10 导出改造）。

运行: python tests/test_fill_label_holes.py
"""
import os
import sys

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import fill_label_holes  # noqa: E402


def _make_grid(s):
    """s x s 顶点平面网格（2 三角/格），外缘顶点即真实网格外缘。"""
    verts = [[float(i), float(j), 0.0] for j in range(s) for i in range(s)]
    faces = []
    for j in range(s - 1):
        for i in range(s - 1):
            a = j * s + i
            b = a + 1
            c = a + s
            d = c + 1
            faces.append([a, b, d])
            faces.append([a, d, c])
    return np.asarray(verts, dtype=np.float64), np.asarray(faces, dtype=np.int64)


def test_central_patch_filled():
    """内部 3x3 漏涂补丁（边界全是 class1）应整块补回 class1。"""
    s = 7
    _, faces = _make_grid(s)
    labels = np.ones(s * s, dtype=np.int64)
    for j in range(2, 5):
        for i in range(2, 5):
            labels[j * s + i] = 0

    out = fill_label_holes(labels, faces, max_comp_frac=0.5)
    assert (out == 0).sum() == 0, f"中央补丁应全补, 剩余 0 = {(out == 0).sum()}"
    assert (out == 1).all()


def test_inter_tooth_seam_preserved():
    """夹在两牙交界上的牙缝：同时接触两类牙的顶点必须保留为 0（切割线不糊）；
    只接触单侧牙的缝角顶点允许被该侧愈合。"""
    s = 9
    _, faces = _make_grid(s)
    labels = np.ones(s * s, dtype=np.int64)
    for j in range(s):
        for i in range(s):
            if j >= 4:
                labels[j * s + i] = 2
    # 骑在交界上的内部牙缝块（不接触外缘）：行 3~4 × 列 3~5
    for j in (3, 4):
        for i in (3, 4, 5):
            labels[j * s + i] = 0

    out = fill_label_holes(labels, faces, max_comp_frac=0.5)

    # 原始标签下邻居同时含 class1 和 class2 的 0 顶点 = 牙缝核心，必须保留
    from collections import defaultdict
    neigh = defaultdict(set)
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            neigh[u].add(int(labels[v]))
            neigh[v].add(int(labels[u]))
    core = [v for v in range(s * s)
            if labels[v] == 0 and {1, 2} <= neigh[v]]
    assert len(core) > 0, "用例应包含牙缝核心顶点"
    for v in core:
        assert out[v] == 0, f"牙缝核心顶点 {v} 应保留为 0, got {out[v]}"


def test_gingival_edge_band_preserved():
    """与外缘相连的牙龈带（含第 2 列非外缘顶点）一律不补——回归用例：
    旧版阶段 1 无外缘门禁，第 2 列以平票被拉成牙齿并级联吃掉整条带。"""
    s = 7
    _, faces = _make_grid(s)
    labels = np.ones(s * s, dtype=np.int64)
    for j in range(s):
        for i in range(2):
            labels[j * s + i] = 0

    out = fill_label_holes(labels, faces, max_comp_frac=0.5)
    n_zero = int((out == 0).sum())
    assert n_zero == 2 * s, f"牙龈带 {2 * s} 个顶点应全部保留, 剩余 0 = {n_zero}"
    # 第 2 列（非外缘顶点）尤其不能被补
    for j in range(1, s - 1):
        assert out[j * s + 1] == 0, f"牙龈带第 2 列顶点({j},1) 不应补, got {out[j * s + 1]}"


def test_hole_filled_but_band_untouched():
    """组合回归：同一网格既有内部漏涂又有外缘牙龈带——洞要补，牙龈不碰。"""
    s = 7
    _, faces = _make_grid(s)
    labels = np.ones(s * s, dtype=np.int64)
    for j in range(s):
        for i in range(2):
            labels[j * s + i] = 0                     # 牙龈带
    for j in range(2, 5):
        for i in range(3, 6):
            labels[j * s + i] = 0                     # 内部 3x3 漏涂

    out = fill_label_holes(labels, faces, max_comp_frac=0.5)
    band_left = int((out == 0).sum())
    assert band_left == 2 * s, f"牙龈带应保留 {2 * s} 个 0, got {band_left}"
    for j in range(2, 5):
        for i in range(3, 6):
            assert out[j * s + i] == 1, f"内部补丁({j},{i}) 应补成 1, got {out[j * s + i]}"


def main():
    tests = [
        test_central_patch_filled,
        test_inter_tooth_seam_preserved,
        test_gingival_edge_band_preserved,
        test_hole_filled_but_band_untouched,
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
