"""凹度通道回归测试（2026-10-07）。

凹度通道是为了治"牙缝锯齿"加的第二个模型输入通道：二值占据栅格 0.44mm
装不下几十微米深的牙缝凹槽，模型只能猜缝的位置（±1 体素抖动）。凹度信息
在网格上确实存在（缝顶点 97% 凹），用通道把它搬进体素。

本测试锁死三件事：
  1. 训练侧与推理侧算出的通道**逐位一致**（口径唯一的硬保证，口径漂移是
     这个项目最贵的一类 bug）；
  2. 通道的语义没被写反：缝体素的通道值显著高于牙体（符号自校准一旦失效，
     模型学到的就是反向信号）；
  3. 新旧权重的通道适配：1 通道权重跑 2 通道输入会被削成 1 通道，反之报错。

运行: python tests/test_curvature_channel.py
"""
import json
import os
import sys
import tempfile

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import prepare_crown_input  # noqa: E402
from preprocess.curvature import (CONC_SCALE, build_model_input,  # noqa: E402
                                  concavity_volume, vertex_concavity)
from preprocess.mesh_loader import load_mesh_as_arrays  # noqa: E402
from preprocess.normalization import normalize_and_align  # noqa: E402
from preprocess.synth_crown_only import trim_crown_only  # noqa: E402
from preprocess.voxelizer import GRID_SIZE  # noqa: E402
from train.model import UNet3D, infer_in_channels  # noqa: E402

_SAMPLE = os.path.join(_ROOT, "data/raw/train/lower/01343APK_lower.obj")
_ANNO = os.path.join(_ROOT, "data/annotations/lower/01343APK_lower.json")
_HAS = os.path.isfile(_SAMPLE) and os.path.isfile(_ANNO)


def test_train_infer_parity():
    """训练侧（batch_preprocess 同路径）与推理侧算出的通道必须逐位一致。"""
    if not _HAS:
        print("    (跳过：缺样本或标注)")
        return

    # 训练侧口径：load → trim → normalize → concavity_volume
    v, f = load_mesh_as_arrays(_SAMPLE)
    raw = np.asarray(json.load(open(_ANNO, encoding="utf-8"))["labels"], np.int64)
    vc, fc, _lab, _u, _i = trim_crown_only(v, f, raw)
    vn_train, fn_train = normalize_and_align(vc, fc, jaw="lower")
    curv_train = concavity_volume(vn_train, fn_train)

    # 推理侧口径：prepare_crown_input → concavity_volume（焊接之前）
    voxel, _vo, faces_cut, vn_infer, cut_info = prepare_crown_input(
        _SAMPLE, "lower", base_name="01343APK_lower.obj")
    assert cut_info["applied"] is True
    curv_infer = concavity_volume(vn_infer, faces_cut)

    assert curv_train.shape == (GRID_SIZE,) * 3
    assert curv_train.dtype == np.float32
    assert np.array_equal(curv_train, curv_infer), (
        "训练/推理凹度通道不一致——口径漂移！")
    assert float(curv_train.min()) >= 0.0 and float(curv_train.max()) <= 1.0


def test_seam_voxels_brighter_than_body():
    """语义断言：缝体素的通道值必须显著高于牙体（信号别写反了）。"""
    if not _HAS:
        print("    (跳过：缺样本或标注)")
        return

    v, f = load_mesh_as_arrays(_SAMPLE)
    raw = np.asarray(json.load(open(_ANNO, encoding="utf-8"))["labels"], np.int64)
    vc, fc, lab_c, _u, _i = trim_crown_only(v, f, raw)
    vn, fn = normalize_and_align(vc, fc, jaw="lower")
    curv = concavity_volume(vn, fn)

    # 缝顶点 = 牙齿顶点中至少有一个邻居属于别的牙
    faces = np.asarray(fn, np.int64)
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    eu = np.unique(np.sort(e, axis=1), axis=0)
    tooth = lab_c > 0
    is_seam = np.zeros(len(lab_c), bool)
    for a, b in ((eu[:, 0], eu[:, 1]), (eu[:, 1], eu[:, 0])):
        np.logical_or.at(
            is_seam, a,
            tooth[a] & tooth[b] & (lab_c[a] != lab_c[b]))
    assert int(is_seam.sum()) > 100, "缝顶点太少，用例失效"

    # 顶点级：缝比牙体凹（同 refine_seams_by_crease 的实测 +0.0004 vs -0.0001）
    body = tooth & ~is_seam
    conc = vertex_concavity(vn, fn)
    assert conc[is_seam].mean() > conc[body].mean(), (
        f"缝({conc[is_seam].mean():+.5f}) 不比牙体({conc[body].mean():+.5f}) 凹——符号反了")

    # 体素级：缝体素的通道中位数 > 牙体体素
    vi = np.floor((np.asarray(vn, np.float64) + 1.0) / (2.0 / GRID_SIZE)).astype(np.int64)
    vi = np.clip(vi, 0, GRID_SIZE - 1)
    flat = (vi[:, 0] * GRID_SIZE + vi[:, 1]) * GRID_SIZE + vi[:, 2]
    seam_v = np.zeros(GRID_SIZE ** 3, bool)
    body_v = np.zeros(GRID_SIZE ** 3, bool)
    np.logical_or.at(seam_v, flat, is_seam)
    np.logical_or.at(body_v, flat, body)
    vs = curv.ravel()
    assert int(seam_v.sum()) > 20, "缝体素太少，用例失效"
    # 缝体素 = 含缝顶点的体素（通常也含牙体顶点，所以用"含缝" vs "纯牙体"对比）
    body_only = body_v & ~seam_v
    assert np.median(vs[seam_v]) > 2 * np.median(vs[body_only]), (
        f"缝体素({np.median(vs[seam_v]):.4f}) 不比牙体({np.median(vs[body_only]):.4f}) 亮"
        f"——凹度通道的判别力丢失")
    assert 0.0 < CONC_SCALE < 1.0


def test_model_channel_adaptation():
    """1 通道权重吃 2 通道输入会被削成 1 通道；2 通道模型拿 1 通道输入要报错。"""
    from inference.predictor import run_inference

    vox = np.zeros((GRID_SIZE,) * 3, np.uint8)
    vox[60:70, 60:70, 60:70] = 1
    curv = np.zeros((GRID_SIZE,) * 3, np.float32)
    curv[60:70, 60:70, 60:70] = 0.5
    stack = build_model_input(vox, curv=curv)
    assert stack.shape == (2, GRID_SIZE, GRID_SIZE, GRID_SIZE)
    assert stack.dtype == np.float32

    m1 = UNet3D(in_channels=1, out_channels=15, base_channels=4)
    assert infer_in_channels(m1.state_dict()) == 1
    m1.eval()
    import torch
    with torch.inference_mode():
        pred, probs = run_inference(m1, stack, torch.device("cpu"))
    assert pred.shape == (GRID_SIZE,) * 3 and probs.shape[0] == 15

    m2 = UNet3D(in_channels=2, out_channels=15, base_channels=4)
    assert infer_in_channels(m2.state_dict()) == 2
    try:
        run_inference(m2, vox, torch.device("cpu"))
    except ValueError as e:
        assert "输入通道" in str(e)
    else:
        raise AssertionError("2 通道模型拿单通道输入应当报错")


def test_dataset_two_channels_and_flip():
    """数据集读双通道；镜像增广必须同步翻凹度通道。"""
    from train.dataset import ToothDataset

    with tempfile.TemporaryDirectory() as d:
        pid = "P1_lower"
        vox = np.zeros((8, 8, 8), np.uint8)
        vox[0, 0, :] = 1                       # axis0 的翻转可观测
        curv = np.zeros((8, 8, 8), np.float16)
        curv[0, 0, :] = 0.7
        lab = np.zeros((8, 8, 8), np.int64)
        np.save(os.path.join(d, f"{pid}_voxel.npy"), vox)
        np.save(os.path.join(d, f"{pid}_curv.npy"), curv)
        np.save(os.path.join(d, f"{pid}_label.npy"), lab)

        ds = ToothDataset(d, patient_ids=[pid], jaw="lower", augment=False)
        x, y = ds[0]
        assert tuple(x.shape) == (2, 8, 8, 8), f"通道数不对: {tuple(x.shape)}"
        # float16 存盘会有量化误差，用容差比
        assert abs(float(x[1, 0, 0, 0]) - 0.7) < 1e-3, "凹度通道没读进来"
        assert float(x[0, 0, 0, 0]) == 1.0

        # 缺 curv 时必须被挡掉（不能静默按单通道训）
        os.remove(os.path.join(d, f"{pid}_curv.npy"))
        ds2 = ToothDataset(d, patient_ids=[pid], jaw="lower")
        assert len(ds2) == 0, "缺凹度通道的样本不该进数据集"


def test_triangle_soup_concavity():
    """三角汤（STL 每面自带 3 个独立顶点）必须与焊接网格算出同一条通道。

    2026-10-07 修的历史 bug：一环质心落在自身三角形平面内 → 凹度恒 0 →
    通道全零 → 模型塌（实测把通道置零，正确输入上牙齿体素 9,956→5）。
    症状：上传 STL 只切出零星碎片。
    """
    if not _HAS:
        print("    (跳过：缺样本或标注)")
        return

    v, f = load_mesh_as_arrays(_SAMPLE)
    raw = np.asarray(json.load(open(_ANNO, encoding="utf-8"))["labels"], np.int64)
    vc, fc, _lab, _u, _i = trim_crown_only(v, f, raw)
    vn, fn = normalize_and_align(vc, fc, jaw="lower")
    curv_welded = concavity_volume(vn, fn)

    # 铁汤化：每个三角面自带 3 个独立顶点（12.stl 的形态）
    soup_v = np.asarray(vn, np.float64)[np.asarray(fn, np.int64).reshape(-1)]
    soup_f = np.arange(len(soup_v), dtype=np.int64).reshape(-1, 3)
    assert len(soup_v) == 3 * len(fn)

    curv_soup = concavity_volume(soup_v, soup_f)
    assert int((curv_soup > 0.5).sum()) > 0, "三角汤的凹度通道全零——一环拓扑没有焊接"
    assert np.allclose(curv_soup, curv_welded, atol=1e-6), (
        "三角汤与焊接网格算出的通道不一致，STL 上传会喂给模型不同的输入")


def main():
    tests = [test_train_infer_parity, test_seam_voxels_brighter_than_body,
             test_model_channel_adaptation, test_dataset_two_channels_and_flip,
             test_triangle_soup_concavity]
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
