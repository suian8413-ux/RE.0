"""后处理距离过滤 / 连通域清理的回归测试。

背景（2026-10-17）：restrict_by_mesh_distance 对每个前景体素做**无上界**的
精确最近邻查询，幻觉体素多时（12.stl 92.6 万）单次 190s+，占整条推理链
94%。修复：查询带 distance_upper_bound + workers=-1，KDTree 只建一次。

运行: python tests/test_postprocess_distance.py
"""
import os
import sys

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.postprocess import (restrict_by_mesh_distance,  # noqa: E402
                                   clean_prediction)


def _voxel_centers(idx, grid_size, min_bound=-1.0, max_bound=1.0):
    pitch = (max_bound - min_bound) / grid_size
    return min_bound + (idx.astype(np.float64) + 0.5) * pitch


def test_distance_filter_matches_bruteforce():
    """有上界查询与原语义一致：只删距离 > max_distance 的前景体素。"""
    rng = np.random.default_rng(7)
    grid_size = 32
    verts = rng.uniform(-1.0, 1.0, (60, 3))
    pred = np.zeros((grid_size,) * 3, dtype=np.int64)
    idx = rng.integers(0, grid_size, (300, 3))
    pred[idx[:, 0], idx[:, 1], idx[:, 2]] = 1

    out = restrict_by_mesh_distance(
        pred, verts, grid_size=grid_size, max_distance=0.12)

    fg = np.argwhere(pred > 0)
    centers = _voxel_centers(fg, grid_size)
    d2 = ((centers[:, None, :] - verts[None, :, :]) ** 2).sum(axis=2)
    nearest = np.sqrt(d2.min(axis=1))
    expect = pred.copy()
    far = fg[nearest > 0.12]
    expect[far[:, 0], far[:, 1], far[:, 2]] = 0
    assert np.array_equal(out, expect), "有上界查询改变了过滤语义"


def test_distance_query_is_bounded():
    """查询必须带 distance_upper_bound（性能命门：避免全量精确最近邻）。"""
    import inference.postprocess as pp

    real_tree = pp.KDTree
    calls = []

    class RecordingTree:
        def __init__(self, data):
            self._t = real_tree(np.asarray(data))

        def query(self, pts, **kw):
            calls.append(dict(kw))
            return self._t.query(pts, **kw)

    old = pp.KDTree
    pp.KDTree = RecordingTree
    try:
        rng = np.random.default_rng(0)
        verts = rng.uniform(-1.0, 1.0, (20, 3))
        pred = np.zeros((16, 16, 16), dtype=np.int64)
        pred[3, 4, 5] = 1
        pred[10, 10, 10] = 2
        restrict_by_mesh_distance(
            pred, verts, grid_size=16, max_distance=0.1)
    finally:
        pp.KDTree = old

    assert calls, "未调用 KDTree.query"
    kw = calls[0]
    assert kw.get("distance_upper_bound") == 0.1, (
        f"查询必须带 distance_upper_bound=0.1，实际 {kw}")
    assert kw.get("workers") == -1, f"查询应并行 workers=-1，实际 {kw}"


def test_clean_prediction_keep_largest():
    """连通域面积改写后仍只保留最大块（向量化 bincount 回归）。"""
    pred = np.zeros((16, 16, 16), dtype=np.int64)
    # class1: 3x3x3 大块 + 单体素小块
    pred[2:5, 2:5, 2:5] = 1
    pred[10, 10, 10] = 1
    # class2: 4x1x1 细长块（最大） + 2x2x1 块
    pred[7:11, 7, 7] = 2
    pred[12:14, 12:14, 12] = 2

    out = clean_prediction(pred, close_iterations=0, keep_largest=True,
                           fill_holes=False)
    assert int((out == 1).sum()) == 27, f"class1 应只剩 27 体素, got {(out == 1).sum()}"
    assert int((out == 2).sum()) == 4, f"class2 应只剩 4 体素, got {(out == 2).sum()}"
    # 小块位置必须被清掉
    assert out[10, 10, 10] == 0 and out[12, 12, 12] == 0
    # 大块位置保留
    assert out[3, 3, 3] == 1 and out[8, 7, 7] == 2


def test_clean_prediction_min_component_size():
    """keep_largest=False 时按面积阈值保留。"""
    pred = np.zeros((16, 16, 16), dtype=np.int64)
    pred[1:3, 1:3, 1:3] = 3          # 8 体素
    pred[10, 10, 10] = 3             # 1 体素
    out = clean_prediction(pred, close_iterations=0, keep_largest=False,
                           min_component_size=5, fill_holes=False)
    assert int((out == 3).sum()) == 8, f"应保留 8 体素块, got {(out == 3).sum()}"
    assert out[10, 10, 10] == 0


def main():
    tests = [
        test_distance_filter_matches_bruteforce,
        test_distance_query_is_bounded,
        test_clean_prediction_keep_largest,
        test_clean_prediction_min_component_size,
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
