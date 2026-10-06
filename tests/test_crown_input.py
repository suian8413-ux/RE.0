"""推理端牙冠域切割（prepare_crown_input）口径回归测试（2026-10-06）。

背景：新权重在「先切割 → 再归一化 → 体素化」的口径上训练，而推理端
`preprocess_mesh` 不切割、直接归一化整弓。切割发生在归一化**之前**，
会连带改变 PCA 主轴与 2.0 缩放系数——实测三例验证样本逐类 Dice 从
0.79 掉到 0.18~0.27，UI 上表现为「大片同色 + 零散色块」，且查看器
显示的是未预处理的整弓。

本测试锁死两件事：
  1. prepare_crown_input 的产物与训练侧（batch_preprocess）**逐元素一致**；
  2. 无同名标注时不静默产出垃圾，而是抛 MissingCrownAnchorError
     （on_missing_anchor='pass' 才退回旧口径）。

运行: python tests/test_crown_input.py
"""
import json
import os
import shutil
import sys
import tempfile

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import (  # noqa: E402
    MissingCrownAnchorError, base_name_of, prepare_crown_input)
from preprocess.mesh_loader import load_mesh_as_arrays  # noqa: E402
from preprocess.normalization import normalize_and_align  # noqa: E402
from preprocess.synth_crown_only import trim_crown_only  # noqa: E402
from preprocess.voxelizer import GRID_SIZE, voxelize  # noqa: E402
from utils.paths import find_annotation  # noqa: E402

_SAMPLE = os.path.join(_ROOT, "data/raw/train/lower/01343APK_lower.obj")


def _have_sample():
    return os.path.isfile(_SAMPLE) and find_annotation("01343APK_lower", "lower")


def _write_cube_obj(path, n=5):
    """生成一个 (n+1)³ 顶点的小方块 OBJ（无同名标注，用于失败路径测试）。"""
    verts, faces = [], []
    for i in range(n + 1):
        for j in range(n + 1):
            for k in range(n + 1):
                verts.append((i / n, j / n, k / n))
    idx = lambda i, j, k: (i * (n + 1) + j) * (n + 1) + k  # noqa: E731
    for i in range(n):
        for j in range(n):
            for k in range(n):
                if (i + j + k) % 3:      # 只铺一部分面，省事且拓扑够用
                    continue
                a, b, c, d = (idx(i, j, k), idx(i + 1, j, k),
                              idx(i + 1, j + 1, k), idx(i, j + 1, k))
                faces += [(a, b, c), (a, c, d)]
    with open(path, "w", encoding="utf-8") as f:
        for v in verts:
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
        for t in faces:
            f.write(f"f {t[0] + 1} {t[1] + 1} {t[2] + 1}\n")


def test_matches_training_pipeline():
    """切割输入必须与 batch_preprocess 同代码路径逐元素一致。"""
    if not _have_sample():
        print("    (跳过：缺 %s 或同名标注)" % _SAMPLE)
        return

    # 训练侧口径（batch_preprocess._process_one 的等价复刻）
    verts, faces = load_mesh_as_arrays(_SAMPLE)
    jp = find_annotation("01343APK_lower", "lower")
    with open(jp, "r", encoding="utf-8") as f:
        raw = np.asarray(json.load(f)["labels"], dtype=np.int64)
    v_cut, f_cut, _lab, _used, info = trim_crown_only(verts, faces, raw)
    vn_ref, fn_ref = normalize_and_align(v_cut, f_cut, jaw="lower")
    vox_ref = voxelize(np.asarray(vn_ref, np.float64), fn_ref, grid_size=GRID_SIZE)

    # 推理侧
    vox, v_new, f_new, vn_new, cut_info = prepare_crown_input(
        _SAMPLE, "lower", base_name="01343APK_lower.obj")

    assert cut_info["applied"] is True, "有同名标注却没切割"
    assert cut_info["nv_out"] == len(v_cut), "切割后顶点数与训练口径不一致"
    assert np.array_equal(np.asarray(v_new), np.asarray(v_cut)), "切割后顶点不一致"
    assert np.array_equal(np.asarray(f_new), np.asarray(f_cut)), "切割后面片不一致"
    assert np.array_equal(vox, vox_ref), "体素与训练口径不一致（口径漂移！）"
    assert abs(cut_info["kept_frac"] - info["frac"]) < 1e-9
    assert 0.05 <= cut_info["kept_frac"] <= 0.98


def test_cut_differs_from_uncut():
    """切割输入必须与未切割输入不同——这正是本次要修的 bug。"""
    if not _have_sample():
        print("    (跳过：缺样本)")
        return
    vox_cut, *_ = prepare_crown_input(_SAMPLE, "lower",
                                      base_name="01343APK_lower.obj")
    verts, faces = load_mesh_as_arrays(_SAMPLE)
    vn, fn = normalize_and_align(verts, faces, jaw="lower")
    vox_raw = voxelize(np.asarray(vn, np.float64), fn, grid_size=GRID_SIZE)
    assert not np.array_equal(vox_cut, vox_raw), "切割与未切割体素相同——切割没生效"
    # 未切割前景应显著大于切割后（训练扫描含牙龈+封底）
    assert (vox_raw > 0).mean() > 3 * (vox_cut > 0).mean(), "切割移除的几何比例异常"


def test_missing_annotation_raises():
    """无同名标注 → 抛 MissingCrownAnchorError，不静默出垃圾。"""
    tmp = tempfile.mkdtemp(prefix="crown_test_")
    try:
        p = os.path.join(tmp, "__no_anno_probe__.obj")
        _write_cube_obj(p)
        assert find_annotation("__no_anno_probe__.obj", "lower") is None
        try:
            prepare_crown_input(p, "lower")
        except MissingCrownAnchorError:
            pass
        else:
            raise AssertionError("无标注时应抛 MissingCrownAnchorError")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_pass_mode_keeps_uncut():
    """on_missing_anchor='pass' → 不切割，退回旧口径（口径 = 未切割归一化体素）。"""
    tmp = tempfile.mkdtemp(prefix="crown_test_")
    try:
        p = os.path.join(tmp, "__no_anno_probe__.obj")
        _write_cube_obj(p)
        vox, v, f, vn, info = prepare_crown_input(
            p, "lower", on_missing_anchor="pass")
        assert info["applied"] is False
        assert info["anchor"] is None
        vn_ref, fn_ref = normalize_and_align(v, f, jaw="lower")
        vox_ref = voxelize(np.asarray(vn_ref, np.float64), fn_ref,
                           grid_size=GRID_SIZE)
        assert np.array_equal(vox, vox_ref), "pass 模式口径不是未切割归一化"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_base_name_helper():
    assert base_name_of("01343APK_lower.obj") == "01343APK"
    assert base_name_of(r"D:\x\12.stl") == "12"
    assert base_name_of("input.obj") == "input"


def main():
    tests = [test_base_name_helper, test_missing_annotation_raises,
             test_pass_mode_keeps_uncut, test_matches_training_pipeline,
             test_cut_differs_from_uncut]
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
