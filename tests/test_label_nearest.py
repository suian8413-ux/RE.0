"""voxelize_by_nearest_vertex 最近顶点归属规则的单元测试（2026-10 标签改造）。

运行: python tests/test_label_nearest.py

验证三点：
  1. FDI 遍历顺序交换 -> 标签体完全相同（旧 firstwin 不满足）
  2. 两个 blob 的争议缝按几何中面切
  3. cutoff（>= max_dist 为 0）与 38/48 智齿回归
"""
import json
import os
import sys
import tempfile

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from preprocess.label_parser import (  # noqa: E402
    DEFAULT_MAX_DIST_PITCHES,
    MIN_BOUND,
    PITCH,
    parse_labels,
    voxelize_by_hull,
    voxelize_by_nearest_vertex,
)

MAX_DIST = DEFAULT_MAX_DIST_PITCHES * PITCH  # 0.01875


def _voxel_center(idx):
    """体素 (i,j,k) 的世界坐标中心。"""
    return MIN_BOUND + (np.asarray(idx, dtype=np.float64) + 0.5) * PITCH


def _two_plane_blobs():
    """两片平行顶点面：36 在 x=-0.01，37 在 x=+0.01，yz 网格相同。

    争议体素：x<0 一侧的体素中心到两面距离都 < max_dist（几何对称），
    新规则应按 x=0 的几何中面切开。
    """
    grid = [-0.02, -0.01, 0.0, 0.01, 0.02]
    verts_a = [[-0.01, y, z] for y in grid for z in grid]
    verts_b = [[0.01, y, z] for y in grid for z in grid]
    verts = np.asarray(verts_a + verts_b, dtype=np.float64)
    raw = np.asarray([36] * len(verts_a) + [37] * len(verts_b), dtype=np.int64)
    return verts, raw


MAP_A_FIRST = {36: 6, 37: 7}
MAP_B_FIRST = {37: 7, 36: 6}


def test_order_invariance():
    """FDI 顺序交换 -> 标签体完全相同。"""
    verts, raw = _two_plane_blobs()
    a = voxelize_by_nearest_vertex(verts, raw, MAP_A_FIRST)
    b = voxelize_by_nearest_vertex(verts, raw, MAP_B_FIRST)
    assert np.array_equal(a, b), "最近顶点规则对 fdi_map 顺序敏感（应与顺序无关）"
    assert (a > 0).sum() > 0, "标签体全零，几何没进壳"


def test_seam_at_geometric_midline():
    """争议体素按几何中面 x=0 切：x<0 -> 36 的类，x>0 -> 37 的类。"""
    verts, raw = _two_plane_blobs()
    # 用对新规则"不利"的顺序（37 在前）——旧 firstwin 会把整条争议带给 37
    vol = voxelize_by_nearest_vertex(verts, raw, MAP_B_FIRST)

    fg = np.argwhere(vol > 0)
    centers = MIN_BOUND + (fg.astype(np.float64) + 0.5) * PITCH
    left = centers[:, 0] < 0
    right = ~left
    assert left.any() and right.any(), "中面两侧都应有前景体素"
    assert (vol[fg[left, 0], fg[left, 1], fg[left, 2]] == 6).all(), \
        "x<0 一侧应全归 36 (class 6)"
    assert (vol[fg[right, 0], fg[right, 1], fg[right, 2]] == 7).all(), \
        "x>0 一侧应全归 37 (class 7)"

    # 具体争议体素：(63,64,64) 到 37 仅 0.0181 < max_dist，是争议点
    c = _voxel_center((63, 64, 64))
    d37 = np.linalg.norm(verts[raw == 37] - c, axis=1).min()
    d36 = np.linalg.norm(verts[raw == 36] - c, axis=1).min()
    assert d36 < d37 < MAX_DIST, f"该体素应是争议体素 (d36={d36:.5f} d37={d37:.5f})"
    assert vol[63, 64, 64] == 6, "争议体素应归更近的 36，而不是先到先得的 37"


def test_firstwin_is_order_dependent():
    """对照：旧规则顺序敏感——证明上面的几何确实构成争议带。"""
    verts, raw = _two_plane_blobs()
    a = voxelize_by_hull(verts, raw, MAP_A_FIRST)
    b = voxelize_by_hull(verts, raw, MAP_B_FIRST)
    assert not np.array_equal(a, b), "旧 firstwin 竟然顺序无关？测试几何不构成争议带"
    assert a[63, 64, 64] == 6 and b[63, 64, 64] == 7, \
        "旧规则把争议体素判给先遍历的牙（这正是要修的偏置）"


def test_tie_break_lower_class_id():
    """严格等距并列 -> 取 class_id 较小者，与顺序无关。"""
    c = _voxel_center((64, 64, 64))
    d = 0.5 * PITCH  # dyadic，浮点精确
    verts = np.asarray([
        [c[0] - d, c[1], c[2]],  # 36 -> class 6
        [c[0] + d, c[1], c[2]],  # 37 -> class 7
    ], dtype=np.float64)
    raw = np.asarray([36, 37], dtype=np.int64)

    assert np.isclose(np.linalg.norm(verts[0] - c),
                      np.linalg.norm(verts[1] - c)), "测试前提：严格等距"

    for fdi_map in (MAP_A_FIRST, MAP_B_FIRST):
        vol = voxelize_by_nearest_vertex(verts, raw, fdi_map)
        assert vol[64, 64, 64] == 6, \
            f"等距并列应取较小 class 6（fdi_map={fdi_map}）"


def test_cutoff_beyond_max_dist_zero():
    """>= max_dist 的体素保持 0；壳内体素非零。"""
    verts, raw = _two_plane_blobs()
    vol = voxelize_by_nearest_vertex(verts, raw, MAP_A_FIRST)

    # (66,64,64) 中心 x=0.039，到 37 面 0.029 > max_dist
    c_far = _voxel_center((66, 64, 64))
    d_far = np.linalg.norm(verts - c_far, axis=1).min()
    assert d_far > MAX_DIST, f"测试前提：该体素在壳外 (d={d_far:.5f})"
    assert vol[66, 64, 64] == 0, "壳外体素应为 0"

    # 壳内且最近顶点距离 < max_dist 的体素必须非零（cutoff 不多删）
    fg = np.argwhere(vol > 0)
    assert len(fg) > 0
    for idx in fg[:: max(1, len(fg) // 20)]:
        c = _voxel_center(idx)
        d = np.linalg.norm(verts - c, axis=1).min()
        assert d < MAX_DIST, f"前景体素 {idx} 的最近顶点距离 {d:.5f} 超过壳厚"


def test_wisdom_38_48_ignored():
    """38/48 智齿顶点按背景忽略：其邻域体素保持 0。"""
    grid = [-0.02, -0.01, 0.0, 0.01, 0.02]
    tooth = [[-0.01, y, z] for y in grid for z in grid]       # 36
    wisdom = [[0.5, 0.5 + w, 0.5] for w in (-0.01, 0.0, 0.01)]  # 38
    verts = np.asarray(tooth + wisdom, dtype=np.float64)
    raw = np.asarray([36] * len(tooth) + [38] * len(wisdom), dtype=np.int64)

    with tempfile.TemporaryDirectory() as td:
        jp = os.path.join(td, "t.json")
        with open(jp, "w", encoding="utf-8") as f:
            json.dump({"labels": raw.tolist()}, f)
        faces = np.asarray([[0, 1, 2]], dtype=np.int32)
        vol = parse_labels(verts, faces, jp, jaw="lower", rule="nearest")

    # 智齿顶点邻域（其最近体素中心）必须是 0
    idx = np.round((np.array([0.5, 0.5, 0.5]) - MIN_BOUND) / PITCH - 0.5).astype(int)
    assert vol[idx[0], idx[1], idx[2]] == 0, "38/48 邻域不应产生标签"
    # 36 的壳体素正常生成
    assert (vol == 6).any(), "36 的标签壳应正常生成"


def main():
    tests = [
        test_order_invariance,
        test_seam_at_geometric_midline,
        test_firstwin_is_order_dependent,
        test_tie_break_lower_class_id,
        test_cutoff_beyond_max_dist_zero,
        test_wisdom_38_48_ignored,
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
