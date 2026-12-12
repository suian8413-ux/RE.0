# -*- coding: utf-8 -*-
"""r07 性能优化等价性：clean_prediction 包围盒裁剪 vs 全幅原实现。

优化只改变计算范围（包围盒 +1 边距），**不得改变任何体素结果**。
"""
from __future__ import annotations

import os
import sys

import numpy as np
from scipy import ndimage
from skimage.measure import label as sk_label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)

from inference.postprocess import clean_prediction  # noqa: E402


def _reference_clean(pred, close_iterations=2, keep_largest=True,
                     min_component_size=50, fill_holes=True):
    """改造前逐字实现（整幅 128³），作为等价性基准。"""
    pred_clean = np.zeros_like(pred)
    structure = np.ones((3, 3, 3), dtype=bool)
    for cls_id in range(1, 15):
        mask = (pred == cls_id).astype(np.uint8)
        if mask.sum() == 0:
            continue
        if close_iterations > 0:
            mask = ndimage.binary_closing(
                mask, structure=structure,
                iterations=close_iterations).astype(np.uint8)
        if keep_largest or min_component_size > 0:
            labeled_arr, num_comp = sk_label(mask, return_num=True)
            if num_comp > 0:
                sizes = np.bincount(labeled_arr.ravel())
                if keep_largest:
                    sizes[0] = 0
                    best_id = int(sizes.argmax())
                    mask = (labeled_arr == best_id).astype(np.uint8)
                else:
                    keep_ids = np.flatnonzero(sizes >= min_component_size)
                    keep_ids = keep_ids[keep_ids != 0]
                    mask = np.isin(labeled_arr, keep_ids).astype(np.uint8)
        if fill_holes:
            mask = ndimage.binary_fill_holes(mask).astype(np.uint8)
        pred_clean[mask == 1] = cls_id
    return pred_clean


def _synthetic_volume(seed: int, shape=(40, 40, 40)):
    rng = np.random.default_rng(seed)
    vol = np.zeros(shape, dtype=np.int64)
    # 若干带空洞的方块 + 噪点
    for _ in range(6):
        cls = int(rng.integers(1, 15))
        c = rng.integers(4, np.array(shape) - 8)
        size = rng.integers(3, 8)
        sl = tuple(slice(int(c[i]), int(c[i] + size)) for i in range(3))
        block = np.ones([int(size)] * 3, dtype=np.int64) * cls
        block[1, 1, 1] = 0                      # 内部空洞
        vol[sl] = np.where(vol[sl] == 0, block, vol[sl])
    noise = rng.random(shape) < 0.002
    vol[noise] = rng.integers(1, 15, size=int(noise.sum()))
    return vol


def test_equivalence_random_volumes():
    for seed in range(5):
        vol = _synthetic_volume(seed)
        assert np.array_equal(clean_prediction(vol), _reference_clean(vol)), seed


def test_equivalence_keep_all_components():
    vol = _synthetic_volume(11)
    got = clean_prediction(vol, keep_largest=False, min_component_size=10)
    want = _reference_clean(vol, keep_largest=False, min_component_size=10)
    assert np.array_equal(got, want)


def test_equivalence_no_closing_no_fill():
    vol = _synthetic_volume(21)
    got = clean_prediction(vol, close_iterations=0, fill_holes=False)
    want = _reference_clean(vol, close_iterations=0, fill_holes=False)
    assert np.array_equal(got, want)


def test_equivalence_empty_volume():
    vol = np.zeros((32, 32, 32), dtype=np.int64)
    assert np.array_equal(clean_prediction(vol), _reference_clean(vol))


def test_equivalence_single_voxel():
    vol = np.zeros((20, 20, 20), dtype=np.int64)
    vol[10, 10, 10] = 7
    assert np.array_equal(clean_prediction(vol), _reference_clean(vol))
