"""postprocess 顺序回归：距离过滤必须先于 keep_largest（2026-10-06）。

背景（真实事故）：某类（实测 class 4 / FDI 34）在空域里吐了一个 103 万体素的
幻影块，同时把牙齿本身判在贴牙面的 911 个体素上（100% 正确）。原实现
`clean_prediction` 每类只保留**最大连通域** → 幻影块当选，牙齿那一小块被删；
之后 Step 4 的距离过滤再把幻影块清空 → 该类归零，UI 上表现为「完美地漏了一颗牙」。
修复：`postprocess_pipeline` 在 keep_largest 之前先跑一次网格距离过滤。

运行: python tests/test_postprocess_keep_largest.py
"""
import os
import sys

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.postprocess import postprocess_pipeline  # noqa: E402

GRID = 128
PITCH = 2.0 / GRID


def _world(voxel_idx):
    """体素索引 → 归一化世界坐标（体素中心约定，与 voxelizer 一致）。"""
    return -1.0 + (np.asarray(voxel_idx, np.float64) + 0.5) * PITCH


def _build_case():
    pred = np.zeros((GRID, GRID, GRID), np.int64)
    # 幻影块：远处 40³ = 64,000 体素（该类最大连通域）
    pred[5:45, 5:45, 5:45] = 4
    # 牙齿：贴网格的 3³ = 27 体素
    pred[63:66, 63:66, 63:66] = 4
    # 另一类的正常小块（对照）：贴它自己的顶点簇，不该被波及
    pred[69:72, 63:66, 63:66] = 5
    # 网格顶点：两簇，分别聚在 (64,64,64) 与 (70,64,64) 附近
    # （0.005 < max_mesh_distance=0.03 ≈ 1.9 体素，够近）
    c1 = _world([64, 64, 64])
    c2 = _world([70, 64, 64])
    off = np.array([[0, 0, 0], [0.004, 0, 0], [0, 0.004, 0],
                    [0, 0, 0.004], [-0.004, 0, 0]], np.float64)
    verts = np.vstack([c1 + off, c2 + off])
    return pred, verts


def test_near_mesh_component_survives_keep_largest():
    pred, verts = _build_case()
    assert int((pred == 4).sum()) == 64000 + 27, "用例构造有误"

    out = postprocess_pipeline(
        pred, np.zeros_like(pred), verts,
        close_iterations=0, keep_largest=True, fill_holes=False,
        max_mesh_distance=0.03,
    )

    n4 = int((out == 4).sum())
    assert n4 > 0, "class 4 被清空——距离过滤没有先于 keep_largest 执行（漏牙 bug 复现）"
    assert out[64, 64, 64] == 4, "贴牙面的 class 4 体素被删（应保留最小但正确的连通域）"
    assert out[5:45, 5:45, 5:45].sum() == 0, "远处幻影块未被距离过滤清掉"
    assert int((out == 5).sum()) == 27, "对照类受影响"


def test_bug_would_reappear_without_distance_prefilter():
    """把距离过滤关掉（verts_norm=None）时，幻影块仍是最大连通域 → 复现原行为。

    这条不是要求的行为，而是把"为什么必须先距离过滤"的因果钉在测试里：
    没有先验距离信息时，keep_largest 只能盲选最大块。
    """
    pred, _verts = _build_case()
    out = postprocess_pipeline(
        pred, np.zeros_like(pred), None,
        close_iterations=0, keep_largest=True, fill_holes=False,
    )
    assert out[64, 64, 64] == 0, "无距离过滤时贴牙块应被最大连通域挤掉（因果对照）"
    assert int((out == 4).sum()) == 64000


def main():
    tests = [test_near_mesh_component_survives_keep_largest,
             test_bug_would_reappear_without_distance_prefilter]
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
