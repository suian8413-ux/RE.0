"""翻转增广与标签壳默认值的单元测试（2026-10 重训阶段 A）。

运行: python tests/test_dataset_flip.py
"""

import os
import sys
import tempfile

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from train.dataset import FLIP_REMAP, ToothDataset  # noqa: E402
from preprocess import label_parser  # noqa: E402


def test_flip_remap_quadrant_swap():
    """1<->8 ... 7<->14 互换，背景 0 不动，且对合（再映射回来等于原值）。"""
    assert FLIP_REMAP.shape == (15,)
    assert FLIP_REMAP[0] == 0
    for i in range(1, 8):
        assert FLIP_REMAP[i] == i + 7, f"class {i} 应映射到 {i + 7}, got {FLIP_REMAP[i]}"
        assert FLIP_REMAP[i + 7] == i
    # 对合
    assert (FLIP_REMAP[FLIP_REMAP] == np.arange(15)).all()


def _make_case(td):
    """合成样本: 左侧(axis0 小) class1 块, 右侧 class8 块。

    同时写凹度通道（2026-10-07 起输入为双通道：占据 + 凹度），
    否则 ToothDataset 会因缺 _curv.npy 跳过该样本。
    """
    rng = np.random.default_rng(0)
    voxel = (rng.random((32, 32, 32)) > 0.5).astype(np.uint8)
    label = np.zeros((32, 32, 32), dtype=np.int64)
    label[2:10, 2:10, 2:10] = 1
    label[22:30, 22:30, 22:30] = 8
    curv = np.zeros((32, 32, 32), dtype=np.float16)
    curv[2:10, 2:10, 2:10] = 0.6          # 与 class1 块同位置，便于验证同步翻转
    np.save(os.path.join(td, "T0001_lower_voxel.npy"), voxel)
    np.save(os.path.join(td, "T0001_lower_label.npy"), label)
    np.save(os.path.join(td, "T0001_lower_curv.npy"), curv)
    return voxel, label, curv


def _forced_getitem(td, rand_value):
    """拦截 np.random.rand 控制是否翻转，调用 __getitem__。"""
    orig_rand = np.random.rand
    np.random.rand = lambda *a: rand_value
    try:
        ds = ToothDataset(td, patient_ids=["T0001_lower"], jaw="lower", augment=True)
        return ds[0]
    finally:
        np.random.rand = orig_rand


def test_augment_flip_remaps_labels():
    """翻转后类号必须随几何互换: 原 class1 -> 翻转位 class8, 原 class8 -> class1。"""
    with tempfile.TemporaryDirectory() as td:
        voxel, label, curv = _make_case(td)

        # rand=0.0 < 0.5 -> 必翻转（只翻 axis 0，y/z 不动）
        v_out, l_out = _forced_getitem(td, 0.0)
        l_out = l_out.numpy()
        x_out = v_out.numpy()          # (2, 32, 32, 32) 双通道
        v_out, c_out = x_out[0], x_out[1]

        # class1 块 [2:10,2:10,2:10] -> x 翻到 [22:30,2:10,2:10]，类号 1->8
        assert (l_out[22:30, 2:10, 2:10] == 8).all(), \
            f"原 class1 翻转后应为 class8, got {np.unique(l_out[22:30, 2:10, 2:10])}"
        # class8 块 [22:30,22:30,22:30] -> x 翻到 [2:10,22:30,22:30]，类号 8->1
        assert (l_out[2:10, 22:30, 22:30] == 1).all(), \
            f"原 class8 翻转后应为 class1, got {np.unique(l_out[2:10, 22:30, 22:30])}"
        # 体素几何同步翻转
        assert (v_out == voxel[::-1].copy()).all()
        # 凹度通道同步翻转（输入通道不做任何重映射，只跟着几何翻）
        assert abs(float(c_out[22:30, 2:10, 2:10].mean()) - 0.6) < 1e-3, \
            "凹度通道没跟着翻转——增广后通道与几何错位"

        # rand=1.0 >= 0.5 -> 不翻转，原样保留
        v2, l2 = _forced_getitem(td, 1.0)
        assert (l2.numpy() == label).all(), "不翻转时标签应原样保留"
        assert (v2.numpy()[0] == voxel).all()


def test_label_shell_default_thin():
    """标签壳默认厚度 1.2 PITCH（2026-10 重训，旧版 2.5）。"""
    assert abs(label_parser.DEFAULT_MAX_DIST_PITCHES - 1.2) < 1e-9
    # voxelize_by_hull 的默认 max_dist 跟随该常量
    import inspect
    src = inspect.getsource(label_parser.voxelize_by_hull)
    assert "DEFAULT_MAX_DIST_PITCHES" in src, "默认壳厚应引用常量而非硬编码"


def main():
    tests = [
        test_flip_remap_quadrant_swap,
        test_augment_flip_remaps_labels,
        test_label_shell_default_thin,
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
