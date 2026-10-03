"""voxelizer 重映射塌缩回归测试（2026-10-03）。

背景：世界坐标 → 128³ 网格索引的换算原用 `np.round(x - 0.5)`。trimesh
体素栅格原点使偏移恰为半整数（实测 [5.5, 16.5, 36.5] 等，全项目系统性
如此），numpy 银行家舍入把相邻索引并到同一格 → 三轴各 2× 塌缩（斑马格），
输入密度损失 ~7 倍且每个奇数切片全空。
修复：改用 `np.floor(x)`——除 tie 点外与 round(x-0.5) 数学等价，且无碰撞。

运行: python tests/test_voxelizer_remap.py
"""
import os
import sys

import numpy as np
import trimesh

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from preprocess.voxelizer import voxelize  # noqa: E402


def _box_voxel():
    # 0.5 世界单位 ≈ 32 体素边长的实心立方体
    mesh = trimesh.creation.box(extents=(0.5, 0.5, 0.5))
    return voxelize(mesh.vertices, mesh.faces)


def test_no_zebra_collapse():
    """任一轴占用的索引必须两种奇偶都有（塌缩后只剩单一奇偶 = 斑马格）。"""
    v = _box_voxel() > 0
    for ax, name in enumerate("xyz"):
        others = tuple(i for i in range(3) if i != ax)
        occ = np.flatnonzero(v.any(axis=others))
        parities = sorted(set(int(i % 2) for i in occ))
        assert parities == [0, 1], (
            f"{name} 轴占用索引奇偶单一 {parities}（占用 {len(occ)} 片）"
            f"——出现斑马格塌缩，重映射必须无碰撞")


def test_solid_density():
    """实心立方体 ≈ 32³ ≈ 3.3 万体素；塌缩后只剩 ~1/8。"""
    v = _box_voxel()
    assert v.sum() > 20000, f"实心密度异常低: fg={int(v.sum())}（塌缩约 4~5k）"


def test_middle_line_contiguous():
    """过中心的整条轴线必须连续无空洞（塌缩会把它切成隔一个的虚线）。"""
    v = _box_voxel() > 0
    line = v[64, 64, :]
    idx = np.argwhere(line).ravel()
    assert len(idx) > 10, f"中心线占用过少: {len(idx)}"
    assert np.all(v[64, 64, idx[0]: idx[-1] + 1]), "中心线上有空洞——塌缩阻断"


def main():
    tests = [test_no_zebra_collapse, test_solid_density, test_middle_line_contiguous]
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
