"""
推理适配层：将 B 套的预处理 + 模型推理 + 后处理串联成统一接口。

文件路径: src/inference/predictor.py
作用: 统一推理入口，供 Flask 服务端调用
新增文件
依赖: src.preprocess.mesh_loader, src.preprocess.normalization,
      src.preprocess.voxelizer, src.train.model, src.utils.paths
"""

import json
import os
import sys
import threading
import numpy as np
import torch
from scipy import ndimage
from skimage.measure import label as sk_label, marching_cubes
import trimesh

# ── 路径设置 ─────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from utils.paths import FINETUNED_DIR, OUTPUT_DIR, find_annotation
from preprocess.mesh_loader import load_mesh_as_arrays
from preprocess.normalization import normalize_and_align
from preprocess.synth_crown_only import trim_crown_only
from preprocess.curvature import build_model_input, concavity_volume
from preprocess.voxelizer import voxelize
from train.model import UNet3D, infer_in_channels
from inference.postprocess import postprocess_pipeline, restrict_by_class_anchors
from inference.mesh_quality import polish_tooth_mesh
from config import settings

# ── 常量 ─────────────────────────────────────────────────
GRID_SIZE = 128
NUM_CLASSES = 15          # 背景 + 14 颗牙（与训练一致）
MIN_BOUND = -1.0
MAX_BOUND = 1.0
_PITCH = (MAX_BOUND - MIN_BOUND) / GRID_SIZE   # 2.0 / 128

# 下颌 FDI 映射（与 label_parser.py 一致）
FDI_MAP_LOWER = {
    31: 1, 32: 2, 33: 3, 34: 4, 35: 5, 36: 6, 37: 7,
    41: 8, 42: 9, 43: 10, 44: 11, 45: 12, 46: 13, 47: 14,
}
# 上颌 FDI 映射（预留，当前未启用训练）
FDI_MAP_UPPER = {
    11: 1, 12: 2, 13: 3, 14: 4, 15: 5, 16: 6, 17: 7,
    21: 8, 22: 9, 23: 10, 24: 11, 25: 12, 26: 13, 27: 14,
}

# morphological 结构元
_CUBE3 = np.ones((3, 3, 3), dtype=bool)

# 顶点级后处理的默认概率场平滑宽度（体素单位）。
# 2026-10-17 在当前（双通道、薄标签）权重上重扫 1.2→2.4（2 例；牙-牙界边
# 以同名标注 GT 的同口径值为分母，<1.0 即比人工标注更平滑）:
#   blur   漏涂      错类      误涂        牙-牙界边
#   1.2    0.4/1.1%  1.1/1.0%  22.3/24.9%  1.35x/1.31x
#   1.4    3.0/4.0%  0.9/1.0%   9.5/13.3%  1.07x/1.06x
#   1.5    5.0/6.4%  0.9/1.0%   6.0/ 9.0%  0.91x/0.93x   <- 现默认
#   1.6    7.3/8.8%  0.7/0.9%   3.5/ 6.3%  0.74x/0.79x
#   2.0    51%+（概率场被抹平，前景塌缩，不可用）
# 取 1.5 的理由：牙缝毛度压到标注以下，同时误涂降到个位数。
# 漏涂代价的空间分布：76~78% 落在离龈缘 <=2 环的窄带（表现为牙冠略短），
# 深部(>5 环) 只占全部牙顶点的 ~0.2%（真正被磨掉的牙尖）。
# 要保漏涂可退回 1.4（漏涂 3~4%，缝 1.06x，误涂 9.5~13.3%）。
# 2026-10-17 补充：漏涂集中在龈缘（牙冠被平滑吃短，视觉像空洞）。不动
# 牙-牙缝的前提下，把背景通道单独降回 1.0（DEFAULT_BG_BLUR）即可把漏涂
# 拉回 ~1%，见下方常量。标定脚本: scripts/calibrate_crown_postprocess.py
DEFAULT_TRILINEAR_BLUR = 1.5

# 背景通道单独平滑宽度（2026-10-17）。blur=1.5 的漏涂几乎全在龈缘——牙冠
# 被"吃短"，视觉上像边缘空洞。原因是背景概率被 1.5 的平滑扩散进牙冠表面。
# 只把背景通道降回 1.0、牙类通道保持 1.5，可同时保住：
#   - 牙↔牙缝仍走 1.5 的平滑场（缝毛度不回升）；
#   - 牙↔牙龈边界恢复锐利（漏涂回到 1.5 之前的水平）。
# 3 例实测（predict_single 链路，漏涂/误涂）:
#   两者 1.5        4.35/6.05/6.09%   0.71/2.12/0.84%
#   背景 1.0        0.93/1.01/1.08%   2.62/5.85/4.06%
#   背景 1.2        2.02/2.37/2.53%   1.63/3.98/2.27%
# 导出边界平均转角：背景1.0 21.0~24.8°，背景1.2 18.9~21.0°，
# 两者1.5 18.2~20.1°，GT 标注 33.6~39.7°（仍显著平滑于标注）。
# 想更保守可把本值调到 1.2（漏涂减半、误涂仅小幅上升）。
DEFAULT_BG_BLUR = 1.0


# ══════════════════════════════════════════════════════════
#  模型加载（单例）
# ══════════════════════════════════════════════════════════

def load_model(jaw_type: str = "lower", device: str = None):
    """加载训练好的 3D UNet 模型。

    参数:
        jaw_type: 'lower' 或 'upper'
        device: 推理设备，None 则自动选择

    返回:
        model: 已设为 eval 模式的 UNet3D
        device: 实际使用的设备
    """
    if jaw_type not in ("lower", "upper"):
        raise ValueError(f"jaw_type 必须是 'lower' 或 'upper'，收到 {jaw_type!r}")
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    device_obj = torch.device(device)

    model_path = os.path.join(FINETUNED_DIR, f"{jaw_type}_unet_best.pth")
    if not os.path.exists(model_path):
        raise FileNotFoundError(
            f"找不到模型权重: {model_path}\n"
            f"请确保 {FINETUNED_DIR} 目录下有 {jaw_type}_unet_best.pth"
        )

    # 使用 model.py 的架构（与训练一致）。输入通道数由权重自己决定：
    # 1 = 旧（仅占据），2 = 新（占据 + 凹度通道，2026-10-07）。
    state = torch.load(model_path, map_location=device_obj, weights_only=True)
    in_ch = infer_in_channels(state)
    model = UNet3D(in_channels=in_ch, out_channels=NUM_CLASSES, base_channels=16)
    model.load_state_dict(state)
    model.to(device_obj)
    model.eval()
    # RE0-GPU-GOVERNANCE M5：医学模型生命周期登记（权重显存自报；失败静默——
    # 治理是增强能力，不影响推理主链）。task_kind 峰值常量由此口径回填。
    # 002-M3：预留跨进程原子租约由**调用方**持有（get_model/CLI run 路径各自
    # 覆盖加载+推理窗口）；本层只做登记与实测回填，不重复预留。
    try:
        from src.gpu.recovery import get_lifecycle
        _jaw = str(jaw_type or "lower")
        get_lifecycle().load_done(f"unet3d_{_jaw}",
                                  vram_weight_mb=round(torch.cuda.memory_allocated() / 1048576)
                                  if torch.cuda.is_available() else None)
    except Exception:  # noqa: BLE001 — 治理层不可用时静默
        pass
    print(f"[OK] 模型已加载: {model_path} -> {device}"
          f"（输入 {in_ch} 通道{'：占据+凹度' if in_ch == 2 else '：仅占据'}）")
    return model, device_obj


# ══════════════════════════════════════════════════════════
#  预处理（与训练一致）
# ══════════════════════════════════════════════════════════

def preprocess_mesh(file_path: str, jaw_type: str = "lower"):
    """读取网格 → PCA 归一化 → 体素化（与训练预处理完全一致）。

    参数:
        file_path: .obj / .stl / .ply 文件路径
        jaw_type: 'lower' 或 'upper'

    返回:
        voxel_array: (128, 128, 128) uint8 体素
        verts_orig: 原始顶点 (N, 3) float64
        faces_orig: 原始面片 (M, 3) int32
        norm_params: dict，归一化逆变换参数
        verts_norm: 归一化空间顶点 (N, 3) float32，用于后处理距离过滤
    """
    verts_orig, faces_orig = load_mesh_as_arrays(file_path)

    # 归一化前记录参数（用于逆变换）
    norm_params = _legacy_norm_params(verts_orig)

    # 用正式的 normalize_and_align 处理
    verts_norm, faces_norm = normalize_and_align(verts_orig, faces_orig, jaw=jaw_type)

    # 体素化
    voxel_array = voxelize(verts_norm, faces_norm, grid_size=GRID_SIZE)

    return voxel_array, verts_orig, faces_orig, norm_params, verts_norm


# ══════════════════════════════════════════════════════════
#  牙冠域切割输入（与训练同口径，2026-10-06）
# ══════════════════════════════════════════════════════════

class CrownInputError(Exception):
    """推理输入无法按训练口径准备（缺标注 / 切割异常）。"""


class MissingCrownAnchorError(CrownInputError):
    """输入没有同名标注 JSON，无法锚定牙冠域切割面。"""


def _legacy_norm_params(verts_orig):
    """旧版 mc 导出用的归一化逆变换参数（手工复刻）。

    2026-10-06 从 preprocess_mesh 原地抽出，供切割后的 mc 对照分支复用。
    ⚠ 已知与 normalize_and_align 实际变换不一致：缺 y/z 符号翻转
    （normalization.py:105-109）与 clip（:120，且 clip 不可逆）。
    仅 legacy mc 分支使用，split / enhanced 链路不依赖它。
    """
    keep_mask_temp = _detect_base_plane_simple(verts_orig)
    tooth_verts_temp = verts_orig[keep_mask_temp]
    center = (tooth_verts_temp.min(axis=0) + tooth_verts_temp.max(axis=0)) / 2.0

    verts_c = (verts_orig - center).astype(np.float64)
    tooth_verts_c = verts_c[keep_mask_temp]
    cov = np.cov(tooth_verts_c, rowvar=False)
    eigenvalues, eigenvectors = np.linalg.eigh(cov)
    pca_axes = eigenvectors[:, ::-1]
    rotation = pca_axes.T  # (3, 3)

    verts_rot = verts_c @ rotation.T
    tooth_verts_rot = verts_rot[keep_mask_temp]
    tooth_sizes = tooth_verts_rot.max(axis=0) - tooth_verts_rot.min(axis=0)
    longest_edge = tooth_sizes.max()
    scale = 2.0 / longest_edge

    return {
        "center": center,
        "rotation": rotation,       # 正变换: verts @ rotation.T
        "scale": scale,             # 正变换: * scale
    }


def base_name_of(path_or_name: str) -> str:
    """从文件路径/文件名推样本基名（去扩展名与 _lower/_upper 后缀）。"""
    base = os.path.splitext(os.path.basename(str(path_or_name)))[0]
    for suf in (".obj", ".stl", ".ply", "_lower", "_upper"):
        base = base.replace(suf, "")
    return base


def output_sample_name(path_or_name: str, jaw_type: str = "lower",
                       base_name: str = None) -> str:
    """输出目录名：上颌加 `_upper`，避免同患者上下颌互相覆盖。

    2026-10-17：base_name_of 会把 `_upper/_lower` 都剥掉，同一患者的上、
    下颌若共用一个输出目录，后跑的会覆盖先跑的单牙文件（历史记录也会混）。
    下颌保持旧命名不变，上颌追加后缀。
    """
    sample = base_name_of(base_name or path_or_name)
    if jaw_type == "upper" and not sample.endswith("_upper"):
        sample += "_upper"
    return sample


def prepare_crown_input(file_path: str, jaw_type: str = "lower",
                        base_name: str = None,
                        on_missing_anchor: str = "error"):
    """与训练**完全同口径**的推理输入：牙冠域切割 → 归一化 → 体素化。

    训练侧唯一定义处 batch_preprocess._process_one:
        load → trim_crown_only(原始空间) → normalize_and_align → voxelize

    2026-10-06：新权重在「切割域」上训练（验证样本逐类 Dice 0.79），
    而旧推理口径不切割（0.18~0.27），且切割发生在归一化之前会改变
    PCA 主轴与缩放系数——不是多几层牙龈，是另一个坐标系。故推理端补齐。

    锚点：同名标注 JSON（data/annotations/{jaw}/<base>.json）里的牙齿顶点，
    由 trim_crown_only 在原始坐标空间定位切面（margin 0.5mm，与训练一致）。
    无标注时无法可靠锚定（实测模型锚定偏 3.5~15mm、常数切面样本间极差 15mm），
    默认直接报错而不是静默产出垃圾。

    参数:
        file_path: .obj / .stl / .ply
        jaw_type: 'lower' | 'upper'
        base_name: 样本基名（找同名标注用）；None 则从 file_path 推导
        on_missing_anchor: 'error'（默认）| 'pass'（不切割，退回旧口径；
                           供"已是牙冠域"的无标注牙模或对照实验临时使用）

    返回:
        voxel_array (128³ uint8), verts_cut, faces_cut, verts_norm, cut_info
        cut_info: dict(applied, anchor, kept_frac, base_name, nv_in, nv_out)
    """
    if on_missing_anchor not in ("error", "pass"):
        raise ValueError(f"on_missing_anchor 必须是 'error'/'pass'，收到 {on_missing_anchor!r}")

    name = base_name or os.path.basename(file_path)

    # 先查锚点再读网格：缺标注是"快失败"，不该等加载完几十万顶点的网格才报
    anno_path = find_annotation(name, jaw_type)
    if anno_path is None and on_missing_anchor == "error":
        raise MissingCrownAnchorError(
            f"找不到与「{os.path.basename(name)}」同名的标注 JSON，"
            f"无法锚定牙冠域切割面（模型只在切割域上训练过）。"
            f"请把该样本的标注放到 data/annotations/{jaw_type}/ 下同名存放。"
        )

    verts, faces = load_mesh_as_arrays(file_path)
    cut_info = {
        "applied": False, "anchor": None, "kept_frac": 1.0,
        "base_name": base_name_of(name), "nv_in": int(len(verts)),
        "nv_out": int(len(verts)), "nf_in": int(len(faces)),
        "nf_out": int(len(faces)),
    }

    if anno_path is None:
        print(f"[切割] 无同名标注（{os.path.basename(name)}），按未切割旧口径继续")
        verts_cut, faces_cut = verts, faces
    else:
        with open(anno_path, "r", encoding="utf-8") as f:
            raw_labels = np.asarray(json.load(f)["labels"], dtype=np.int64)
        try:
            verts_cut, faces_cut, _lab, _used, info = trim_crown_only(
                verts, faces, raw_labels)
        except ValueError as ex:
            raise CrownInputError(
                f"牙冠域切割失败（{os.path.basename(anno_path)}）: {ex}") from ex
        cut_info.update(applied=True, anchor=os.path.basename(anno_path),
                        kept_frac=float(info["frac"]), nv_out=int(len(verts_cut)),
                        nf_out=int(info["nf_out"]))
        print(f"[切割] 标注锚定 {os.path.basename(anno_path)}："
              f"顶点 {len(verts):,} → {len(verts_cut):,}（保留 {info['frac']:.0%}）")

    verts_norm, faces_norm = normalize_and_align(verts_cut, faces_cut, jaw=jaw_type)
    verts_norm = np.asarray(verts_norm, dtype=np.float64)
    voxel_array = voxelize(verts_norm, faces_norm, grid_size=GRID_SIZE)
    return voxel_array, verts_cut, faces_cut, verts_norm, cut_info


def _detect_base_plane_simple(verts, dist_thresh_ratio=0.02, n_iterations=50, seed=42):
    """简化版 RANSAC 底座检测（仅用于记录归一化参数，不影响正式预处理）。"""
    n = len(verts)
    if n < 10:
        return np.ones(n, dtype=bool)

    bbox = verts.max(0) - verts.min(0)
    longest = bbox.max()
    dist_thresh = dist_thresh_ratio * longest

    sample_size = min(n, 500)
    rng = np.random.default_rng(seed)
    sample_idx = rng.choice(n, sample_size, replace=False)
    sample = verts[sample_idx]

    best_inliers = 0
    best_plane = None
    early_stop = int(sample_size * 0.6)

    for _ in range(n_iterations):
        idx = rng.choice(sample_size, 3, replace=False)
        p1, p2, p3 = sample[idx]
        normal = np.cross(p2 - p1, p3 - p1)
        norm = np.linalg.norm(normal)
        if norm < 1e-10:
            continue
        normal = normal / norm
        d = -normal @ p1
        dist = np.abs(sample @ normal + d)
        inliers = int((dist < dist_thresh).sum())
        if inliers > best_inliers:
            best_inliers = inliers
            best_plane = (normal, d)
            if best_inliers >= early_stop:
                break

    if best_plane is None:
        return np.ones(n, dtype=bool)

    normal, d = best_plane
    dist = np.abs(verts @ normal + d)
    keep_mask = dist >= dist_thresh

    removed_ratio = 1 - keep_mask.mean()
    if removed_ratio > 0.7 or removed_ratio < 0.02:
        return np.ones(n, dtype=bool)

    return keep_mask


# ══════════════════════════════════════════════════════════
#  推理
# ══════════════════════════════════════════════════════════

_res_local = threading.local()   # 002-M3：预留重入门卫（predict_single 窗口内不重复记账）


def run_inference(model, voxel_array, device):
    """128³ 体素 → 模型推理 → 预测标签 + 类别概率场。

    RE0-GPU-GOVERNANCE-002 M3：本函数是全部医学推理的 GPU 汇聚点（predict_single /
    predict_single_enhanced / Flask 直调路由都经过它）——在此挂跨进程原子预留窗口
    （线程本地重入保护避免嵌套双记账；fail-open）。

    参数:
        model: 已加载的 UNet3D
        voxel_array: (128,128,128) 单通道，或 (C,128,128,128) 多通道
                     （C=2 时通道0=占据、通道1=凹度，见
                      preprocess.curvature.build_model_input）
        device: torch.device

    返回:
        pred:  (128, 128, 128) int64 预测标签
        probs: (15, 128, 128, 128) float32 softmax 概率场

    通道适配（2026-10-07）：模型要几通道由权重决定。输入多出来的通道被丢掉
    （旧的单通道权重仍可跑双通道输入，便于新旧对照）；输入不够则明确报错。
    """
    if getattr(_res_local, "active", False):
        return _run_inference_impl(model, voxel_array, device)   # 外层窗口已预留
    _token = None
    try:
        from src.gpu.reservations import get_reservations, REASON_DONE
        _res = get_reservations().acquire(
            540, model_id="unet3d_run_inference", task_id="run_inference",
            priority=30, ttl_s=300)
        _token = _res.get("request_id") if _res.get("granted") else None
    except Exception:  # noqa: BLE001 — 治理层不可用 = 旧行为
        _token = None
    try:
        return _run_inference_impl(model, voxel_array, device)
    finally:
        if _token:
            try:
                from src.gpu.reservations import get_reservations
                get_reservations().release(_token, REASON_DONE)
            except Exception:  # noqa: BLE001
                pass


def _run_inference_impl(model, voxel_array, device):
    """（原 run_inference 主体。）"""
    x = np.asarray(voxel_array, dtype=np.float32)
    if x.ndim == 3:
        x = x[None]                                   # (1, G, G, G)
    expect = infer_in_channels(model.state_dict())
    if x.shape[0] > expect:
        x = x[:expect]
    elif x.shape[0] < expect:
        raise ValueError(
            f"模型需要 {expect} 个输入通道，但只给了 {x.shape[0]} 个"
            f"（凹度通道缺失？用 preprocess.curvature.build_model_input 拼输入）")

    x = torch.from_numpy(x).unsqueeze(0).to(device)

    with torch.inference_mode():
        if device.type == "cuda":
            with torch.amp.autocast("cuda"):
                logits = model(x)
        else:
            logits = model(x)

    probs = torch.softmax(logits.float(), dim=1).squeeze(0)
    pred = probs.argmax(dim=0).cpu().numpy().astype(np.int64)
    probs = probs.cpu().numpy().astype(np.float32)
    # RE0-GPU-GOVERNANCE M5：推理峰值实测回填（128³ 任务口径；失败静默）。
    try:
        if device.type == "cuda":
            from src.gpu.registry import MemoryEstimator
            MemoryEstimator.update_measured(
                "unet3d_infer_128",
                round(torch.cuda.max_memory_allocated() / 1048576))
    except Exception:  # noqa: BLE001 — 治理层不可用时静默
        pass
    return pred, probs


# ══════════════════════════════════════════════════════════
#  后处理（从 predict.py 适配，128³ 版本）
# ══════════════════════════════════════════════════════════

def postprocess_tooth(pred, cls_id, grid_size=GRID_SIZE):
    """单类预测 → 后处理 → 三角网格（归一化空间）。

    参数:
        pred: (G, G, G) int64 预测标签
        cls_id: 目标类别 ID (1~14)
        grid_size: 体素网格尺寸

    返回:
        trimesh.Trimesh 或 None（如果该类体素太少或提取失败）
    """
    mask = (pred == cls_id).astype(np.uint8)
    if mask.sum() < 80:
        return None

    # 闭运算填补小孔
    mask = ndimage.binary_closing(mask, structure=_CUBE3, iterations=3).astype(np.uint8)

    # 连通域分析，保留最大区域
    labeled, num_region = sk_label(mask, return_num=True)
    max_area, main_region = 0, 1
    for rid in range(1, num_region + 1):
        area = (labeled == rid).sum()
        if area > max_area:
            max_area, main_region = area, rid

    if max_area < 50:
        return None

    seed = (labeled == main_region)
    mask = ((labeled != 0) & ndimage.binary_dilation(seed, iterations=30)).astype(np.uint8)
    mask = ndimage.binary_closing(mask, structure=_CUBE3, iterations=2).astype(np.uint8)
    mask = ndimage.binary_fill_holes(mask).astype(np.uint8)

    # marching cubes 提取表面
    try:
        verts, faces, _, _ = marching_cubes(mask, level=0.45)
    except (ValueError, RuntimeError):
        return None

    # 体素索引 → 归一化世界坐标 [-1, 1]
    verts_world = MIN_BOUND + (verts / (grid_size - 1)) * (MAX_BOUND - MIN_BOUND)

    tooth_mesh = trimesh.Trimesh(vertices=verts_world, faces=faces, process=False)

    # 检查是否实心
    is_solid = False
    if tooth_mesh.is_watertight:
        try:
            n_comp = len(tooth_mesh.split())
        except Exception:
            n_comp = 1
        chi = len(tooth_mesh.vertices) - len(tooth_mesh.edges_unique) + len(tooth_mesh.faces)
        is_solid = abs((2 * n_comp - chi) / 2) < 1e-6

    # 如果不实心，尝试更重的闭运算
    if not is_solid:
        for _rad in range(1, 9):
            mm = ndimage.binary_closing(mask, structure=_CUBE3, iterations=_rad).astype(np.uint8)
            mm = ndimage.binary_fill_holes(mm).astype(np.uint8)
            try:
                tv, tf, _, _ = marching_cubes(mm, level=0.45)
            except (ValueError, RuntimeError):
                continue
            tv_world = MIN_BOUND + (tv / (grid_size - 1)) * (MAX_BOUND - MIN_BOUND)
            tm = trimesh.Trimesh(vertices=tv_world, faces=tf, process=False)
            if tm.is_watertight:
                tooth_mesh = tm
                break

    # 细分 + 平滑
    tooth_mesh = tooth_mesh.subdivide()
    tooth_mesh = trimesh.smoothing.filter_taubin(
        tooth_mesh, iterations=30, lamb=0.5, nu=-0.53
    )

    return tooth_mesh


def transform_to_original(mesh, norm_params):
    """将归一化空间的网格逆变换回原始世界坐标。

    参数:
        mesh: trimesh.Trimesh，顶点在 [-1, 1]
        norm_params: preprocess_mesh 返回的归一化参数

    返回:
        trimesh.Trimesh，顶点在原始坐标系
    """
    verts = mesh.vertices.copy()
    rotation = norm_params["rotation"]
    scale = norm_params["scale"]
    center = norm_params["center"]

    # 逆变换: 先除以缩放，再旋转回去，再平移回去
    verts = verts / scale
    verts = (rotation.T @ verts.T).T   # rotation.T = rotation 的逆（正交矩阵）
    verts = verts + center

    return trimesh.Trimesh(vertices=verts, faces=mesh.faces.copy(), process=False)


# ══════════════════════════════════════════════════════════
#  导出
# ══════════════════════════════════════════════════════════

def export_tooth(mesh, output_dir, fdi_id):
    """导出单颗牙齿为 STL 和 GLB。

    参数:
        mesh: trimesh.Trimesh（原始坐标系）
        output_dir: 输出目录
        fdi_id: FDI 编号

    返回:
        dict: {name, stl_path, glb_path}
    """
    os.makedirs(output_dir, exist_ok=True)

    name = f"tooth_{fdi_id}"
    stl_path = os.path.join(output_dir, f"{name}.stl")
    glb_path = os.path.join(output_dir, f"{name}.glb")

    mesh.export(stl_path, file_type="stl")
    mesh.export(glb_path, file_type="glb")

    return {"name": f"{name}.stl", "stl_path": stl_path, "glb_path": glb_path}


def _partition_faces_at_boundary(verts, faces, vertex_labels, vert_probs,
                                 t_min: float = 0.05, t_max: float = 0.95):
    """亚顶点切缝（marching triangles）：按概率等值线把每个面真正分给两侧。

    动机（2026-10-17）：按顶点标签"整面归属"时，切缝只能落在网格边上——一条
    数字曲线在相邻顶点间来回跳，视觉上就是一圈密集梳齿。仅"在边上插点但保留
    整个面"没有用（面还是整个归一边）；必须沿等值线把面切成两部分，各归各侧。

    做法：
      1. 每条无向边若两端顶点标签不同 → 该边被等值线穿过；沿边线性插值
         d(t)=p_A(t)-p_B(t)，零点即交点（两端同号时退回边中点）；
      2. 逐面按cut边数分 0/1/2/3 种情形切开：
           - 1 条：切成两个三角形，各归该边两端的类；
           - 2 条：切出一个角三角形 + 一个四边形，角归该角点的类；
           - 3 条：三个角三角形 + 中心三角形，中心按三顶点概率均值的 argmax 定；
      3. 相邻面共享同一个交点坐标 → 两侧严丝合缝拼接，无缝隙无重叠。

    所有原顶点原样保留（纹理/窝沟不变），只在跨类边上新增顶点。

    参数:
        verts:         (N, 3) 顶点坐标
        faces:         (M, 3) 面片
        vertex_labels: (N,) 顶点标签（0=bg，1..14=牙；用后处理后的标签）
        vert_probs:    (N, C) 每顶点类别概率（sample_probs_trilinear 的输出）
    返回:
        (verts2, faces2, owner2)，face 数会因切分增加
    """
    V = np.asarray(verts, dtype=np.float64)
    F = np.asarray(faces, dtype=np.int64)
    lab = np.asarray(vertex_labels).astype(np.int64).reshape(-1)
    P = np.asarray(vert_probs, dtype=np.float64)
    M = len(F)
    if M == 0:
        return V, F, np.zeros(0, dtype=np.int64)

    # ── 跨类边 → 交点顶点 ──
    ev = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], axis=0)
    key = np.sort(ev, axis=1)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    a, b = uniq[:, 0], uniq[:, 1]
    cut_idx = np.flatnonzero(lab[a] != lab[b])
    edge_new = np.full(len(uniq), -1, np.int64)
    if cut_idx.size:
        i, j = a[cut_idx], b[cut_idx]
        la, lb = lab[i], lab[j]
        d_i = P[i, la] - P[i, lb]
        d_j = P[j, la] - P[j, lb]
        den = d_i - d_j
        safe = np.abs(den) > 1e-12
        t = np.where(safe, d_i / np.where(safe, den, 1.0), 0.5)
        # 等值线不穿过该边（两端同号）→ 边中点
        t = np.where(np.sign(d_i) == np.sign(d_j), 0.5, t)
        t = np.clip(t, t_min, t_max)
        newV = V[i] + t[:, None] * (V[j] - V[i])
        V2 = np.vstack([V, newV])
        edge_new[cut_idx] = len(V) + np.arange(len(cut_idx))
    else:
        V2 = V

    # ── 逐面按 cut 边数切分并归属 ──
    out_f = []
    out_owner = []
    Fc = F.tolist()
    inv_l = inv.tolist()
    en_l = edge_new.tolist()
    lab_l = lab.tolist()
    for m in range(M):
        c0, c1, c2 = Fc[m]
        l0, l1, l2 = lab_l[c0], lab_l[c1], lab_l[c2]
        m0 = en_l[inv_l[m]]            # 边 (c0,c1)
        m1 = en_l[inv_l[M + m]]        # 边 (c1,c2)
        m2 = en_l[inv_l[2 * M + m]]    # 边 (c2,c0)
        n = (m0 >= 0) + (m1 >= 0) + (m2 >= 0)
        if n == 0:
            out_f.append((c0, c1, c2)); out_owner.append(l0)
        elif n == 1:
            if m0 >= 0:
                out_f.append((c0, m0, c2)); out_owner.append(l0)
                out_f.append((m0, c1, c2)); out_owner.append(l1)
            elif m1 >= 0:
                out_f.append((c1, m1, c0)); out_owner.append(l1)
                out_f.append((m1, c2, c0)); out_owner.append(l2)
            else:
                out_f.append((c2, m2, c1)); out_owner.append(l2)
                out_f.append((m2, c0, c1)); out_owner.append(l0)
        elif n == 2:
            if m0 < 0:                 # 切 e1,e2 -> 角 c2 + 四边形(c1,m1,m2,c0)
                out_f.append((m1, c2, m2)); out_owner.append(l2)
                out_f.append((c1, m1, m2)); out_owner.append(l1)
                out_f.append((c1, m2, c0)); out_owner.append(l1)
            elif m1 < 0:               # 切 e2,e0 -> 角 c0 + 四边形(c1,m0,m2,c2)
                out_f.append((m2, c0, m0)); out_owner.append(l0)
                out_f.append((c1, m0, m2)); out_owner.append(l1)
                out_f.append((c1, m2, c2)); out_owner.append(l1)
            else:                      # 切 e0,e1 -> 角 c1 + 四边形(c0,m0,m1,c2)
                out_f.append((m0, c1, m1)); out_owner.append(l1)
                out_f.append((c0, m0, m1)); out_owner.append(l0)
                out_f.append((c0, m1, c2)); out_owner.append(l0)
        else:
            out_f.append((m2, c0, m0)); out_owner.append(l0)
            out_f.append((m0, c1, m1)); out_owner.append(l1)
            out_f.append((m1, c2, m2)); out_owner.append(l2)
            pc = P[c0] + P[c1] + P[c2]
            out_f.append((m0, m1, m2)); out_owner.append(int(pc.argmax()))

    return V2, np.asarray(out_f, dtype=np.int64), np.asarray(out_owner, dtype=np.int64)


def _boundary_loop_info(V, F):
    """边界环信息（供单牙/跨牙封孔共用）。

    返回 dict:
      be           (E,2) 边界边的无向顶点对
      b_face       (E,)  每条边界边所属的唯一面
      loop_of_edge (E,)  边界边 -> 边界环 id
      loop_len     (L,)  各环周长（顶点坐标单位）
      inner        list  内环 id：每个面连通片除最长环（外边界）外的所有环
    无边界边时 inner=[]。
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    M = len(F)
    info = {"be": np.zeros((0, 2), np.int64), "b_face": np.zeros(0, np.int64),
            "loop_of_edge": np.zeros(0, np.int64),
            "loop_len": np.zeros(0, np.float64), "inner": []}
    if M == 0:
        return info

    # 有向边 -> 无向边 id / 计数
    de = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], axis=0)
    und = np.sort(de, axis=1)
    uniq, inv, cnt = np.unique(und, axis=0, return_inverse=True,
                               return_counts=True)
    inv = inv.reshape(-1)
    if not (cnt == 1).any():
        return info                      # 无外边界（封闭网格）或全边界

    # 面连通片（共享边）
    # de 的排列是 [所有面的边0, 所有面的边1, 所有面的边2] —— 面索引必须
    # 用 tile 而不是 repeat（2026-10-17 修：repeat 会错位连面）。
    face_of_de = np.tile(np.arange(M), 3)
    order = np.argsort(inv, kind="stable")
    e_sorted = inv[order]
    f_sorted = face_of_de[order]
    same = e_sorted[1:] == e_sorted[:-1]
    rows = f_sorted[:-1][same]
    cols = f_sorted[1:][same]
    if len(rows):
        fadj = coo_matrix((np.ones(len(rows), np.int8), (rows, cols)),
                          shape=(M, M))
        _, face_comp = connected_components(fadj, directed=False)
    else:
        face_comp = np.arange(M)

    # 边界边（只属于 1 个面）：所属面 + 无向顶点对（同一顺序）
    is_b = cnt[inv] == 1
    b_edge = inv[is_b]
    b_face = face_of_de[is_b]
    be = uniq[b_edge]

    n = len(V)
    # 环图节点用 (面连通片, 顶点) 编码：不同碎片即使共用一个顶点，
    # 边界环也不能连成一条，否则会把碎片的外边界当成"内环"封掉。
    b_patch = face_comp[b_face]
    node = b_patch[:, None] * n + be
    flat = node.ravel()
    _, node_inv = np.unique(flat, return_inverse=True)
    nn = int(node_inv.max()) + 1
    r = node_inv[0::2]
    c = node_inv[1::2]
    ladj = coo_matrix((np.ones(len(r), np.int8), (r, c)), shape=(nn, nn))
    nloop, lcomp = connected_components(ladj, directed=False)
    loop_of_edge = lcomp[node_inv[0::2]]

    # 每条边界环所属的面连通片；每片的最长环=外边界，其余=孔
    loop_patch = np.full(nloop, -1, dtype=np.int64)
    loop_patch[loop_of_edge] = face_comp[b_face]
    elen = np.linalg.norm(V[be[:, 0]] - V[be[:, 1]], axis=1)
    loop_len = np.bincount(loop_of_edge, weights=elen, minlength=nloop)
    outer = {}
    for lp in range(nloop):
        p = int(loop_patch[lp])
        if p < 0:
            continue
        if p not in outer or loop_len[lp] > loop_len[outer[p]]:
            outer[p] = lp

    # 只把闭合环当孔：原始网格里的非流形裂缝会形成开放链（端点在环内
    # 度=1），封它会补出错误几何。实测 00OMSZGW 就有一条 0.16mm 的链，
    # 修复前被误计成"空洞"。
    inner = []
    for lp in range(nloop):
        p = int(loop_patch[lp])
        if p < 0 or lp == outer[p]:
            continue
        verts = be[loop_of_edge == lp].ravel()
        _, cnts = np.unique(verts, return_counts=True)
        if np.all(cnts == 2):
            inner.append(lp)
    info.update(be=be, b_face=b_face, loop_of_edge=loop_of_edge,
                loop_len=loop_len, inner=inner)
    return info


def _cap_inner_holes(verts, faces):
    """封住子网格的内部孔洞（保留每个面连通片的外边界）。

    2026-10-17 亚顶点切缝的配套：三岔口（牙A/牙B/背景）处可能出现一圈
    被牙面包围的背景碎块，导出后就是牙模上的一个小孔（边界内环）。
    标签层不能填它（真牙缝也长这样，见 test_fill_label_holes），故在
    几何层兜底：每个面连通片保留最长的边界环（外边界），其余环用
    质心扇形封住。孔洞都很小（实测 9~14 个交点、周长 ~0.4~0.7），
    扇形封口足够。

    参数:
        verts: (N,3) 子网格顶点
        faces: (M,3) 子网格面片（局部索引）
    返回:
        (verts2, faces2)，新增每个孔洞一个质心顶点 + 三角扇
    """
    V = np.asarray(verts, dtype=np.float64)
    F = np.asarray(faces, dtype=np.int64)
    info = _boundary_loop_info(V, F)
    if not info["inner"]:
        return V, F

    be, b_face, loop_of_edge = info["be"], info["b_face"], info["loop_of_edge"]
    new_v = list(V)
    new_f = [tuple(t) for t in F.tolist()]
    for lp in info["inner"]:
        sel = np.flatnonzero(loop_of_edge == lp)
        edges = be[sel]
        cen = V[np.unique(edges)].mean(axis=0)
        ci = len(new_v)
        new_v.append(cen)
        for (u, v), fi in zip(edges.tolist(), b_face[sel].tolist()):
            u, v = int(u), int(v)
            f0, f1, f2 = (int(x) for x in F[fi])
            # 沿相邻面的绕向反向封口，保证法线一致
            if (f0, f1) == (u, v) or (f1, f2) == (u, v) or (f2, f0) == (u, v):
                new_f.append((v, u, ci))
            else:
                new_f.append((u, v, ci))
    return np.asarray(new_v, dtype=np.float64), np.asarray(new_f, dtype=np.int64)


def _cap_union_holes(parts):
    """跨牙封孔：两牙共同围出的内环小洞（2026-10-17）。

    单牙内部孔洞由 _cap_inner_holes 封；但两牙在接触处各贡献一半边界时，
    洞不在任何单牙的内环里——把各牙拼成一个网格后才能看到（实测 12.stl
    的 43↔44、44↔45、31↔32 三处，周长 0.9~2.9mm，就是界面上的"牙间小洞"）。
    做法：拼接 + 焊接 → 找内环 → 环上每条边归其相邻面所属的牙，各牙从
    同一质心扇形补自己那半边；两半拼起来正好封住整个洞。只动导出几何，
    不改标签/概率，不产生额外牙龈误涂。

    参数:
        parts: {cls_id: (verts, faces)}，原地修改
    """
    keys = list(parts.keys())
    if len(keys) < 2:
        return
    Vcat, Fcat = [], []
    voff, foff, fpart = [], [], []
    vo = fo = 0
    for pi, k in enumerate(keys):
        v, f = parts[k]
        v = np.asarray(v, dtype=np.float64)
        f = np.asarray(f, dtype=np.int64)
        voff.append((vo, vo + len(v)))
        foff.append(fo)
        Vcat.append(v)
        Fcat.append(f + vo)
        fpart.append(np.full(len(f), pi, np.int64))
        vo += len(v)
        fo += len(f)
    if not Fcat:
        return
    Vcat = np.vstack(Vcat)
    Fcat = np.vstack(Fcat)
    fpart = np.concatenate(fpart)
    foff = np.asarray(foff)
    Vw, Fw, _, inv = weld_mesh_vertices(Vcat, Fcat)
    Vw = np.asarray(Vw, dtype=np.float64)
    Fw = np.asarray(Fw, dtype=np.int64)
    inv = np.asarray(inv)
    info = _boundary_loop_info(Vw, Fw)
    if not info["inner"]:
        return

    voff = np.asarray(voff)
    seg_cache = {}

    def local_index(pi, wid):
        seg = seg_cache.get(pi)
        if seg is None:
            a, b = voff[pi]
            seg = inv[a:b]
            seg_cache[pi] = seg
        hits = np.flatnonzero(seg == wid)
        return int(hits[0]) if len(hits) else -1

    add_v = {k: [] for k in keys}
    add_f = {k: [] for k in keys}
    for lp in info["inner"]:
        sel = np.flatnonzero(info["loop_of_edge"] == lp)
        edges = info["be"][sel]
        cen = Vw[np.unique(edges)].mean(axis=0)
        cen_idx = {}                     # 每个洞独立质心（按牙各一份）
        for (u, v), fi in zip(edges.tolist(), info["b_face"][sel].tolist()):
            pi = int(fpart[fi])
            k = keys[pi]
            if pi not in cen_idx:
                cen_idx[pi] = len(parts[k][0]) + len(add_v[k])
                add_v[k].append(cen)
            ci = cen_idx[pi]
            u_l = local_index(pi, int(u))
            v_l = local_index(pi, int(v))
            if u_l < 0 or v_l < 0:
                continue
            f0, f1, f2 = (int(x) for x in parts[k][1][fi - foff[pi]])
            if (f0, f1) == (u_l, v_l) or (f1, f2) == (u_l, v_l) \
                    or (f2, f0) == (u_l, v_l):
                add_f[k].append((v_l, u_l, ci))
            else:
                add_f[k].append((u_l, v_l, ci))

    for k in keys:
        if not add_f[k]:
            continue
        v, f = parts[k]
        parts[k] = (np.vstack([v, np.asarray(add_v[k], dtype=np.float64)]),
                    np.vstack([f, np.asarray(add_f[k], dtype=np.int64)]))


def split_mesh_by_vertex_labels(verts: np.ndarray, faces: np.ndarray,
                                vertex_labels: np.ndarray, vert_probs: np.ndarray = None):
    """按顶点标签把原始网格切成单颗牙子网格（2026-10 导出改造）。

    与 marching_cubes 重建的区别：子网格顶点坐标与输入 verts 完全一致，
    不经过体素化/闭运算/平滑，原始表面纹理与窝沟点隙 100% 保留。

    面归属规则（3 顶点标签投票）:
      - ≥2 顶点同属一类 c (c>0)  -> 归 c（牙面主体）
      - 恰 1 顶点属 c、其余为 0   -> 归 c（保住龈缘/牙根的边界环，
        否则切口会沿牙缘掉一圈面）
      - 其余（两牙一龈 1-1-0、三方 1-1-1 等歧义面）-> 丢弃

    2026-10-17 亚顶点切缝：传入 vert_probs 时，先按 `_split_faces_at_owner_boundary`
    在跨界边上插入概率等值线交点再切。原顶点坐标不变，切口从"顶点级梳齿"
    变成连续曲线——这是消除导出牙模边缘锯齿的关键一步。

    参数:
        verts:         (N, 3) 原始坐标系顶点
        faces:         (M, 3) 面片索引
        vertex_labels: (N,) 顶点标签 (0=bg/gum, 1..14=tooth)
        vert_probs:    (N, C) 可选，每顶点类别概率（sample_probs_trilinear）。
                       传 None = 旧行为（整顶点归属，切口落在网格边上）。

    返回:
        dict: {cls_id -> (sub_verts, sub_faces)}，sub_verts 为 verts（+交界
        新增顶点）的子集
    """
    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    labels = np.asarray(vertex_labels).astype(np.int64).reshape(-1)
    if len(labels) != len(verts):
        raise ValueError(
            f"标签数 ({len(labels)}) 与顶点数 ({len(verts)}) 不匹配")

    if vert_probs is not None:
        # 亚顶点切缝：按概率等值线把每个面切成两侧，各归各类。
        # 不再需要"多数票/1-1-0 归牙"这类整面规则——等值线自然落在面内。
        verts, faces, face_owner = _partition_faces_at_boundary(
            verts, faces, labels, vert_probs)
    else:
        fl = labels[faces]                 # (M, 3) 每面 3 顶点的标签
        face_owner = np.zeros(len(faces), dtype=np.int64)

        # 规则 1: 多数票（2 或 3 个顶点同类）
        for cls_id in range(1, NUM_CLASSES):
            cnt = (fl == cls_id).sum(axis=1)
            face_owner[cnt >= 2] = cls_id  # 同一面不可能有两类同时 >=2

        # 规则 2: 单顶点为牙、其余为背景 -> 归该牙（牙缘边界环）
        zero_cnt = (fl == 0).sum(axis=1)
        for cls_id in range(1, NUM_CLASSES):
            cnt = (fl == cls_id).sum(axis=1)
            take = (cnt == 1) & (zero_cnt == 2) & (face_owner == 0)
            face_owner[take] = cls_id

    parts = {}
    for cls_id in range(1, NUM_CLASSES):
        fm = face_owner == cls_id
        if not fm.any():
            continue
        sub_f = faces[fm]
        used = np.unique(sub_f)
        remap = np.zeros(len(verts), dtype=np.int64)
        remap[used] = np.arange(len(used))
        # 几何封孔：三岔口背景碎块会在导出牙模上留下内环小孔
        sub_v, sub_f = _cap_inner_holes(verts[used].copy(), remap[sub_f])
        parts[cls_id] = (sub_v, sub_f)
    # 跨牙封孔：两牙共同围出的小洞（单牙视角只是外边界）
    _cap_union_holes(parts)
    return parts


def export_teeth_split(verts: np.ndarray, faces: np.ndarray,
                       vertex_labels: np.ndarray, output_dir: str,
                       jaw_type: str = "lower", min_faces: int = 30,
                       vert_probs: np.ndarray = None):
    """按顶点标签切分原始网格并导出每颗牙 STL/GLB（原坐标系）。

    2026-10 导出改造：取代 marching_cubes 重建（重建会丢掉全部表面
    纹理和沟壑），改为直接切割原始网格 —— 交付的单颗牙 STL 携带
    原始表面细节，误差只剩牙缝切割线的位置。

    参数:
        verts/faces:      原始坐标系网格（建议先 weld_mesh_vertices 焊接）
        vertex_labels:    (N,) 顶点标签，与 verts 对齐
        output_dir:       导出目录
        jaw_type:         'lower' / 'upper'（决定 FDI 映射）
        min_faces:        少于该面数的碎片不导出（噪声过滤）
        vert_probs:       (N, C) 每顶点类别概率（可选）。给出时做亚顶点
                          切缝：切口落在概率等值线上，消除顶点级梳齿。

    返回:
        list[dict]: [{name, fdi_id, stl_path, glb_path, vertex_count, face_count}]
    """
    fdi_map = FDI_MAP_LOWER if jaw_type == "lower" else FDI_MAP_UPPER
    id_to_fdi = {v: k for k, v in fdi_map.items()}

    parts = split_mesh_by_vertex_labels(verts, faces, vertex_labels,
                                        vert_probs=vert_probs)
    results = []
    for cls_id in sorted(parts):
        sub_v, sub_f = parts[cls_id]
        # r06：单牙后处理——退化面 → 孤立碎片 → 颈缘平滑（条件接受）。
        # 阈值集中在 config.settings，可用 RE0_EXPORT_* 覆盖。
        sub_v, sub_f, quality = polish_tooth_mesh(
            sub_v, sub_f,
            smooth=settings.export_polish,
            max_disp=settings.export_smooth_max_disp_mm,
            min_fragment_frac=settings.export_min_fragment_frac,
            min_fragment_faces=settings.export_min_fragment_faces)
        if len(sub_f) < min_faces:
            print(f"  [跳过] class {cls_id}: 仅 {len(sub_f)} 面 < {min_faces}")
            continue
        fdi_id = id_to_fdi.get(cls_id)
        if fdi_id is None:
            continue
        # process=False: 保持顶点坐标原样，不做任何合并/去噪
        mesh = trimesh.Trimesh(vertices=sub_v, faces=sub_f, process=False)
        info = export_tooth(mesh, output_dir, fdi_id)
        info["fdi_id"] = fdi_id
        info["vertex_count"] = int(len(sub_v))
        info["face_count"] = int(len(sub_f))
        info["quality"] = quality
        results.append(info)
        qa_note = f"碎片清理 {quality['fragments_removed']}"
        if quality.get("boundary_smoothing_applied"):
            qa_note += (f"，颈缘 {quality['roughness_before_deg']}→"
                        f"{quality['roughness_after_deg']}°")
        print(f"  [切分] FDI #{fdi_id}: {len(sub_v):,} 顶点, {len(sub_f):,} 面 "
              f"(原始网格, 纹理保留; {qa_note})")
    return results


# ══════════════════════════════════════════════════════════
#  主入口：端到端推理
# ══════════════════════════════════════════════════════════

def propagate_label_to_mesh(verts_norm: np.ndarray, pred_voxel: np.ndarray,
                            grid_size: int = GRID_SIZE,
                            min_bound: float = MIN_BOUND,
                            max_bound: float = MAX_BOUND,
                            index_mapping: str = "floor") -> np.ndarray:
    """将体素预测标签传播到 mesh 顶点上。

    原理：把每个顶点的坐标转换到体素索引空间，查找对应的预测标签。

    索引映射（2026-10 标定，scripts/calibrate_erosion.py）:
      - 'floor': 含入体素，与体素中心约定 min+(i+0.5)*pitch 几何一致；
      - 'round': 旧实现，相对体素中心偏移半个体素。历史上修掉它曾把
        漏涂 31%->20%，但那是旧后处理（restrict_to_voxel）时代；新管线下
        标定显示 round 牙齿准确率 +3.3pp、错类 -3.3pp（pred 场存在系统性
        半体素偏移，round 起到补偿作用），默认改为 round，floor 保留可选。
      最终以多例标定的公共值为准。

    参数:
        verts_norm: (N, 3) float32 归一化空间中的顶点坐标，范围 [-1, 1]
        pred_voxel: (G, G, G) int64 体素预测标签 (0=bg, 1..14=tooth)
        grid_size: 体素网格尺寸（默认 128）
        min_bound: 体素空间最小边界（默认 -1.0）
        max_bound: 体素空间最大边界（默认 1.0）
        index_mapping: 'floor' 或 'round'

    返回:
        vertex_labels: (N,) int64 每个顶点的类别标签
    """
    # 计算 pitch（每个体素的世界坐标尺寸）
    pitch = (max_bound - min_bound) / grid_size

    v_idx = (verts_norm - min_bound) / pitch
    if index_mapping == "round":
        voxel_indices = np.round(v_idx).astype(np.int64)
    elif index_mapping == "floor":
        voxel_indices = np.floor(v_idx).astype(np.int64)
    else:
        raise ValueError(f"index_mapping 必须是 'floor' 或 'round'，收到 {index_mapping!r}")

    # 裁剪到有效范围 [0, grid_size-1]
    voxel_indices = np.clip(voxel_indices, 0, grid_size - 1)

    # 查找每个顶点对应的预测标签
    vertex_labels = pred_voxel[
        voxel_indices[:, 0],
        voxel_indices[:, 1],
        voxel_indices[:, 2]
    ]

    return vertex_labels


def propagate_probs_to_mesh(verts_norm: np.ndarray,
                            probs: np.ndarray,
                            gate: np.ndarray = None,
                            grid_size: int = None,
                            min_bound: float = MIN_BOUND,
                            max_bound: float = MAX_BOUND,
                            sigma_pitches: float = 1.0,
                            conf_thresh: float = 0.5):
    """将体素概率场软传播到 mesh 顶点（亚体素决策边界）。

    与 propagate_label_to_mesh 的单体素 argmax 查表不同：对每个顶点取
    3x3x3 邻域内各体素的 softmax 概率做高斯距离加权平均，再取 argmax。
    边界从"哪个体素格子胜出"变成"A/B 概率相等处"，消除体素量化的
    块状锯齿（改进方案 1.3）。低置信顶点（多在牙-龈过渡带）置 0。

    参数:
        verts_norm:     (N, 3) float 归一化空间顶点坐标，范围 [-1, 1]
        probs:          (C, G, G, G) float 类别概率场（softmax 后）
        gate:           (G, G, G) int 可选的投票门控（如后处理后的 pred）；
                        gate==0 处的体素不参与投票（被后处理删除的区域）
        grid_size:      网格边长（默认从 probs 形状推断）
        sigma_pitches:  高斯权重宽度（PITCH 单位，推荐 0.5~1.5）
        conf_thresh:    置信度阈值，max 概率低于此值的顶点标 0

    返回:
        vertex_labels: (N,) int64 顶点类别标签 (0=bg/低置信, 1..14=tooth)
        conf:          (N,) float64 每个顶点的 max 类概率
    """
    verts = np.asarray(verts_norm, dtype=np.float64)
    if grid_size is None:
        grid_size = int(probs.shape[1])
    pitch = (max_bound - min_bound) / grid_size
    n = verts.shape[0]
    n_cls = int(probs.shape[0])

    # 连续坐标：体素 i 的中心落在 pos = i（与 floor 索引约定一致）
    pos = (verts - min_bound) / pitch - 0.5
    base = np.rint(pos)

    acc = np.zeros((n, n_cls), dtype=np.float64)
    wsum = np.zeros(n, dtype=np.float64)
    sigma2 = 2.0 * float(sigma_pitches) ** 2

    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                center = base + np.array([dx, dy, dz], dtype=np.float64)
                d2 = ((pos - center) ** 2).sum(axis=1)
                w = np.exp(-d2 / sigma2)

                ijk = center.astype(np.int64)
                ok = np.all((ijk >= 0) & (ijk < grid_size), axis=1)
                if not ok.any():
                    continue

                ii, jj, kk = ijk[ok, 0], ijk[ok, 1], ijk[ok, 2]
                ww = w[ok]
                if gate is not None:
                    ww = np.where(gate[ii, jj, kk] > 0, ww, 0.0)

                acc[ok] += ww[:, None] * probs[:, ii, jj, kk].T
                wsum[ok] += ww

    safe = wsum > 0
    prob_v = np.zeros((n, n_cls), dtype=np.float64)
    prob_v[safe] = acc[safe] / wsum[safe, None]

    vertex_labels = prob_v.argmax(axis=1).astype(np.int64)
    conf = prob_v.max(axis=1)
    vertex_labels[~safe | (conf < float(conf_thresh))] = 0
    return vertex_labels, conf


def propagate_probs_trilinear(verts_norm: np.ndarray,
                              probs: np.ndarray,
                              gate: np.ndarray = None,
                              grid_size: int = None,
                              min_bound: float = MIN_BOUND,
                              max_bound: float = MAX_BOUND,
                              blur_sigma: float = DEFAULT_TRILINEAR_BLUR,
                              bg_blur_sigma: float = None) -> np.ndarray:
    """概率场高斯平滑 + 顶点处三线性采样 argmax（2026-10-03 三例标定）。

    与 propagate_probs_to_mesh（3×3×3 高斯加权投票）不同：
      1. 先在体素网格上对每类概率做高斯平滑（blur_sigma，0=关）；
      2. 以顶点坐标对 15 类概率做三线性插值，取最大者，背景类参与竞争。
    特征：
      - 类是"A/B 概率相等"等值面的投影，边界亚体素平滑、无体素块状锯齿；
      - 平滑压低细薄结构（牙龈晕染边 ≈1 体素、接触缝上的抖动）的峰值，
        细碎外溢直接从 argmax 消失——薄结构抑制，误涂不升反降；
      - 对比（3 例：0EJBIPTC / 缺牙例 01M0RWA6 / 01328DDN，对 GT 顶点）:
        hard-floor → trilinear+blur0.7：
        错类 1.88/2.96/2.25% → 1.07/2.53/1.70%
        误涂 31.9/28.8/36.2% → 27.4/23.7/30.4%
        连通片 20/27/18 → 14/14/14，小岛 6/14/4 → 0/1/0
        blur_sigma=1.2 时误涂进一步压到 10.8~13.7%，但漏涂升到
        0.6~2.7%（薄牙尖被磨掉）——按漏涂/误涂优先级取舍。

    参数:
        verts_norm:  (N, 3) float 归一化顶点坐标，范围 [-1, 1]
        probs:       (C, G, G, G) float softmax 概率场
        gate:        (G, G, G) int 可选门控（如后处理后的 pred）；gate==0
                     的体素禁止牙齿类别通道（1..14）参与，背景通道不受限
        blur_sigma:  概率场高斯平滑宽度（体素单位，0=不平滑；
                     默认 DEFAULT_TRILINEAR_BLUR=1.5，2026-10-17 重标定）
        bg_blur_sigma: 背景通道单独平滑宽度（None=与 blur_sigma 相同）。
                     传 DEFAULT_BG_BLUR=1.0 可恢复龈缘锐度、消除 blur=1.5
                     在龈缘造成的牙冠缩短（漏涂），牙↔牙缝仍用 blur_sigma。
    返回:
        vertex_labels: (N,) int64 顶点类别标签（0=背景胜出）
    """
    return sample_probs_trilinear(
        verts_norm, probs, gate=gate, grid_size=grid_size,
        min_bound=min_bound, max_bound=max_bound,
        blur_sigma=blur_sigma, bg_blur_sigma=bg_blur_sigma
    ).argmax(axis=1).astype(np.int64)


def sample_probs_trilinear(verts_norm: np.ndarray,
                           probs: np.ndarray,
                           gate: np.ndarray = None,
                           grid_size: int = None,
                           min_bound: float = MIN_BOUND,
                           max_bound: float = MAX_BOUND,
                           blur_sigma: float = DEFAULT_TRILINEAR_BLUR,
                           bg_blur_sigma: float = None) -> np.ndarray:
    """三线性采样每个顶点的完整类别概率向量（供亚顶点切缝定位等值线）。

    propagate_probs_trilinear 的"取整前的中间结果"：同一套平滑/门控/坐标
    约定，返回 (N, C) 而不是 argmax。亚顶点切缝沿网格边解 p_A(t)=p_B(t)
    求交点，必须用连续概率，不能只用离散标签。

    参数:
        bg_blur_sigma: 背景通道(0)单独使用的平滑宽度（None=与 blur_sigma 相同）。
            2026-10-17 标定（3 例，predict_single 链路）：
              两者都 1.5        漏涂 4.35/6.05/6.09%  误涂 0.71/2.12/0.84%
              背景 1.0 + 牙 1.5 漏涂 0.93/1.01/1.08%  误涂 2.62/5.85/4.06%
            牙-牙缝仍用 1.5 的平滑场（缝的毛度不变），只把牙齿↔牙龈的
            决策恢复锐利——blur=1.5 的漏涂几乎全在龈缘（牙冠被吃短）。
            导出边界平均转角 21.0°/21.2°（blur1.5 为 20.1°/18.2°，
            GT 标注 39.7°/33.6°），锯齿仍远好于标注。

    其余参数同 propagate_probs_trilinear。

    返回:
        probs_v: (N, C) float64，每顶点各类概率（未归一化也可，切缝只用比值）
    """
    verts = np.asarray(verts_norm, dtype=np.float64)
    if grid_size is None:
        grid_size = int(probs.shape[1])
    pitch = (max_bound - min_bound) / grid_size

    p = np.asarray(probs, dtype=np.float64)
    if blur_sigma and blur_sigma > 0:
        sigma_fg = float(blur_sigma)
        sigma_bg = sigma_fg if bg_blur_sigma is None else float(bg_blur_sigma)
        if sigma_bg == sigma_fg:
            p = ndimage.gaussian_filter(
                p, sigma=(0.0, sigma_fg, sigma_fg, sigma_fg))
        else:
            # 背景通道单独平滑：避免 1.5 的平滑把牙龈概率扩散进牙冠表面
            p_bg = ndimage.gaussian_filter(p[0], sigma=sigma_bg)
            p_fg = ndimage.gaussian_filter(
                p[1:], sigma=(0.0, sigma_fg, sigma_fg, sigma_fg))
            p = np.concatenate([p_bg[None], p_fg], axis=0)
    if gate is not None:
        p = p.copy()
        p[1:, np.asarray(gate) == 0] = 0.0

    # 顶点 → 体素中心索引空间（与 floor 索引约定一致），三线性采样
    coords = ((verts - min_bound) / pitch - 0.5).T
    n_cls = int(p.shape[0])
    acc = np.empty((n_cls, len(verts)), dtype=np.float64)
    for k in range(n_cls):
        acc[k] = ndimage.map_coordinates(p[k], coords, order=1,
                                         mode="constant", cval=0.0)
    return acc.T


def refine_seams_by_crease(vertex_labels: np.ndarray,
                           verts_norm: np.ndarray,
                           faces: np.ndarray,
                           zone_rings: int = 7,
                           crease_pct: float = 85.0,
                           crease_min: float = 0.00015,
                           min_zone: int = 40,
                           max_crease_frac: float = 0.6,
                           include_bg: bool = True) -> np.ndarray:
    """凹槽吸附切缝（2026-10-03）：相邻类交界的顶点按 mesh 自身凹槽重新归属。

    动机: 牙缝凹槽在 0.87mm 体素化后消失（逐层剖面实测无凹陷），模型在接
    触壁上"看不见缝"，缝位置是位置先验盲猜 ±1 体素 → 切分导出错位/台阶/
    碎条。凹槽检测器实证: 真缝顶点 97% 凹（均 +0.014）vs 牙体 36%（-0.002）。

    做法: 对每对相邻类别 (A,B) 的当前交界取 K 环测地邻域为缝区；缝区内按
    一环质心凹度取凹槽带（高分位 + 绝对下限，膨胀 1 环补断口）；凹槽带作为
    分水岭屏障，缝区顶点按"不跨屏障"的测地距离归给 A/B 深区中更近的一方，
    凹槽带顶点随后按新的一环多数定类——缝因此落在凹槽脊上。
    找不到可信凹槽（臼齿深接触可能无表面沟）→ 该对保持原样。

    参数:
        vertex_labels: (N,) 顶点类别（0=bg，1..14=牙）
        verts_norm / faces: 网格（与标签同一空间/顺序）
        zone_rings:    缝区测地半径（环数；网格边约 0.26 PITCH，7 环 ≈ ±1.8 体素）
        crease_pct:    缝区内凹度分位阈值（凹槽带 = 高于该分位）
        crease_min:    凹度绝对下限（全平区域防误检）
        min_zone / max_crease_frac: 缝区最小顶点数 / 凹槽带占缝区上限（防退化）
        include_bg:  是否也处理含背景(0)的相邻对（牙↔牙龈的龈缘吸附）。
                     2026-10-17 渲染实测：龈缘的凹槽分位检测（默认 85 分位）
                     在平缓牙龈上会散成碎带，分水岭绕碎带切出长毛刺；关闭
                     它只保留牙↔牙吸附，边缘明显干净。默认仍开，供 A/B。
    返回:
        refined: (N,) 新标签（只改动接触缝区，其余原样）
    """
    from collections import deque

    labels = np.asarray(vertex_labels).copy()
    verts = np.asarray(verts_norm, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    n = len(labels)

    # ── 邻接（CSR，无向）──
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    eu = np.unique(np.sort(e, axis=1), axis=0)
    src = np.concatenate([eu[:, 0], eu[:, 1]])
    dst = np.concatenate([eu[:, 1], eu[:, 0]])
    order = np.argsort(src, kind="stable")
    indices = dst[order]
    indptr = np.searchsorted(src[order], np.arange(n + 1))

    # ── 顶点凹度: dot(法线, 一环质心 - 顶点)，统一为 正=凹谷、负=凸脊 ──
    # 注意 1: 量纲 ∝ 边长²，本函数在归一化空间（box 2.0）标定，阈值默认
    #         crease_min=0.00015 对应实测缝 +0.00034 / 牙体 -0.00004。
    # 注意 2: normalize_and_align 的 y/z 镜像未翻面片绕向，不同网格的
    #         trimesh 法线可能朝里朝外不一（两例实测相反）——按"凸面占
    #         多数"自动校准符号。
    # 注意 3: 本实现假定网格已焊接（两处调用点都先走 weld_mesh_vertices）。
    #         喂三角汤（STL 每面自带独立顶点）会得到恒零凹度、凹槽检测静默
    #         失效——与 curvature.vertex_concavity（已内部焊接）的差异在此。
    mesh = trimesh.Trimesh(vertices=verts, faces=f, process=False)
    nrm = np.asarray(mesh.vertex_normals, dtype=np.float64)
    s = np.zeros((n, 3)); c = np.zeros(n)
    np.add.at(s, eu[:, 0], verts[eu[:, 1]]); np.add.at(c, eu[:, 0], 1)
    np.add.at(s, eu[:, 1], verts[eu[:, 0]]); np.add.at(c, eu[:, 1], 1)
    conc = ((s / np.maximum(c, 1)[:, None] - verts) * nrm).sum(axis=1)
    if conc.mean() > 0:
        conc = -conc

    def bfs_dist(seeds_mask, allowed, max_depth=None, targets=None):
        """多源 BFS 环距。max_depth 封顶（超出的顶点保持 -1=不可达），
        targets 全部到达即提前返回（d_a/d_b 只需要缝区处的距离）。"""
        dist = np.full(n, -1, dtype=np.int32)
        dq = deque(int(v) for v in np.flatnonzero(seeds_mask & allowed))
        for v in dq:
            dist[v] = 0
        remaining = (int(np.count_nonzero(targets & (dist < 0)))
                     if targets is not None else None)
        while dq:
            v = dq.popleft()
            d1 = dist[v] + 1
            if max_depth is not None and d1 > max_depth:
                continue
            for u in indices[indptr[v]:indptr[v + 1]]:
                if allowed[u] and dist[u] < 0:
                    dist[u] = d1
                    dq.append(u)
                    if remaining is not None and targets[u]:
                        remaining -= 1
                        if remaining <= 0:
                            return dist
        return dist

    # ── 逐相邻类对处理（含 0=牙龈：牙↔牙龈边界同样吸附到牙龈沟凹槽）──
    # 牙龈沟实测: 边界顶点 conc +0.00027（75% 超阈值）vs 牙体 -0.00005，
    # 与牙缝同量级可检测；牙龈面本身有轻微正噪声（~20-25%），靠分位阈值
    # + 灾难护栏兜底。
    lu, lv = labels[eu[:, 0]], labels[eu[:, 1]]
    pair_mask = lu != lv
    pairs = set()
    for a, b in zip(lu[pair_mask].tolist(), lv[pair_mask].tolist()):
        pairs.add((min(a, b), max(a, b)))

    n_refined = 0
    for a, b in sorted(pairs):
        if not include_bg and (a == 0 or b == 0):
            continue
        sub = (labels == a) | (labels == b)
        be = eu[pair_mask & (((lu == a) & (lv == b)) | ((lu == b) & (lv == a)))]
        bverts = np.unique(be)
        seeds_b = np.zeros(n, dtype=bool); seeds_b[bverts] = True
        dist_b = bfs_dist(seeds_b, sub, max_depth=zone_rings + 1)
        zone = np.flatnonzero(sub & (dist_b >= 0) & (dist_b <= zone_rings))
        if zone.size < min_zone:
            continue

        zc = conc[zone]
        thr = max(float(crease_min), float(np.percentile(zc, crease_pct)))
        crease = zone[zc >= thr]
        if crease.size < 3 or crease.size > max_crease_frac * zone.size:
            continue

        # 凹槽带膨胀 1 环（补断口），作为不可穿越屏障
        band = set(int(v) for v in crease)
        for v in crease:
            for u in indices[indptr[v]:indptr[v + 1]]:
                if sub[u]:
                    band.add(int(u))
        band_arr = np.array(sorted(band), dtype=np.int64)
        allowed = sub.copy(); allowed[band_arr] = False

        deep = (dist_b > zone_rings) | (dist_b < 0)
        src_a = (labels == a) & deep & sub
        src_b = (labels == b) & deep & sub
        if not src_a.any() or not src_b.any():
            continue
        zv = zone[allowed[zone]]
        tgt = np.zeros(n, dtype=bool); tgt[zv] = True
        d_a = bfs_dist(src_a, allowed, max_depth=4 * zone_rings, targets=tgt)
        d_b = bfs_dist(src_b, allowed, max_depth=4 * zone_rings, targets=tgt)

        # 缝区（非屏障）顶点: 按不跨凹槽的测地距离归边（向量化）
        m_pre = (((labels[eu[:, 0]] == a) & (labels[eu[:, 1]] == b)) |
                 ((labels[eu[:, 0]] == b) & (labels[eu[:, 1]] == a)))
        b0 = int(m_pre.sum())
        changed_log = []
        da_v, db_v = d_a[zv], d_b[zv]
        take_a = (da_v >= 0) & ((db_v < 0) | (da_v < db_v))
        take_b = (db_v >= 0) & ((da_v < 0) | (db_v < da_v)) & ~take_a
        for v in zv[take_a & (labels[zv] != a)]:
            changed_log.append((int(v), int(labels[v])))
            labels[v] = a
        for v in zv[take_b & (labels[zv] != b)]:
            changed_log.append((int(v), int(labels[v])))
            labels[v] = b
        # 屏障顶点: 按新标签的一环多数定类（缝落到凹槽脊上）
        for v in band_arr:
            cnt = {a: 0, b: 0}
            for u in indices[indptr[v]:indptr[v + 1]]:
                if labels[u] in cnt:
                    cnt[labels[u]] += 1
            if cnt[a] > cnt[b]:
                if labels[v] != a:
                    changed_log.append((int(v), int(labels[v])))
                    labels[v] = a
            elif cnt[b] > cnt[a]:
                if labels[v] != b:
                    changed_log.append((int(v), int(labels[v])))
                    labels[v] = b

        # 灾难护栏：吸附后 (A,B) 交界边数暴增（>2 倍）说明凹槽检测在该区域
        # 失效、分水岭把缝切乱 → 整对回滚。注意普通增加不等于变差：缝贴着
        # 凹槽走本来就会变长（弯曲），实测有病态区域级的对会 +10~15% 属正常，
        # 故只拦 2 倍以上的灾难情形。
        if changed_log:
            m_now = (((labels[eu[:, 0]] == a) & (labels[eu[:, 1]] == b)) |
                     ((labels[eu[:, 0]] == b) & (labels[eu[:, 1]] == a)))
            b1 = int(m_now.sum())
            if b1 > 2 * b0 + 20:
                for v, old in changed_log:
                    labels[v] = old
            else:
                n_refined += len(changed_log)
    if n_refined:
        print(f"[缝吸附] 凹槽切缝调整 {n_refined} 个顶点（{len(pairs)} 对相邻类）")
    return labels


def weld_mesh_vertices(verts: np.ndarray, faces: np.ndarray,
                       extras: tuple = (), decimals: int = 7):
    """按坐标焊接重复顶点（STL 等格式每个三角面自带 3 个独立顶点）。

    2026-10 bug 修复: 12.stl（1,026,486 顶点 = 342,162 面 × 3，完全不共享）
    在连通域过滤中被整网格清零——邻接图碎成孤立三角形，全被当碎块删除。
    网格拓扑操作（连通域/平滑）要求共享顶点，加载后先焊接。

    参数:
        verts:  (N, 3) float 顶点坐标
        faces:  (M, 3) int 面片索引
        extras: 与 verts 同长度、需同步重排的数组（如 verts_norm）
        decimals: 坐标去重的小数位（float32 噪声容差）

    返回:
        verts_w, faces_w, extras_w, inverse
          verts_w: (N', 3) 焊接后顶点（N' <= N）
          faces_w: (M', 3) 重映射面片（退化面已剔除）
          extras_w: 与 extras 对应的焊接后数组
          inverse: (N,) 原顶点 -> 焊接后顶点 的索引映射
    """
    verts = np.asarray(verts)
    faces = np.asarray(faces, dtype=np.int64)
    key = np.round(verts.astype(np.float64), decimals)
    _, first_idx, inverse = np.unique(
        key, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    verts_w = verts[first_idx]
    faces_w = inverse[faces]
    # 去重后可能退化出重复索引的面（零面积），剔除
    good = ((faces_w[:, 0] != faces_w[:, 1])
            & (faces_w[:, 1] != faces_w[:, 2])
            & (faces_w[:, 0] != faces_w[:, 2]))
    faces_w = faces_w[good]
    extras_w = tuple(np.asarray(e)[first_idx] for e in extras)
    return verts_w, faces_w, extras_w, inverse


def filter_vertex_components(vertex_labels: np.ndarray, faces: np.ndarray,
                             min_frac: float = 0.02, verts: np.ndarray = None):
    """顶点连通域过滤：每类只保留足够大的连通块，孤立碎块清零。

    在 mesh 邻接图上按"两端同类的边"找连通域。牙龈上的孤立误涂岛、
    晕染碎片通常是小连通块，会被清除（改进方案 1.5）。

    参数:
        vertex_labels: (N,) int64 顶点标签
        faces:         (M, 3) int 面片索引
        min_frac:      连通块最小占比（相对该类顶点总数，默认 2%）
        verts:         (N, 3) 顶点坐标（可选）。网格未焊接时（如 STL，
                       每面独立 3 顶点）邻接图碎成孤立三角形会把整网格
                       误当碎块清零；给定 verts 则按坐标焊接后再建图。

    返回:
        filtered: (N,) int64 清理后的顶点标签
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    labels = np.asarray(vertex_labels).copy()
    n = len(labels)
    f = np.asarray(faces, dtype=np.int64)

    # 未焊接网格防护: 用坐标唯一化映射到焊接拓扑上建图
    if verts is not None:
        key = np.round(np.asarray(verts).astype(np.float64), 7)
        _, inverse = np.unique(key, axis=0, return_inverse=True)
        node_ids = inverse.reshape(-1)
        n_nodes = int(node_ids.max()) + 1
    else:
        node_ids = np.arange(n)
        n_nodes = n

    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=0)
    e0 = node_ids[edges[:, 0]]
    e1 = node_ids[edges[:, 1]]
    rows = np.concatenate([e0, e1])
    cols = np.concatenate([e1, e0])
    adj = coo_matrix(
        (np.ones(len(rows), dtype=np.uint8), (rows, cols)),
        shape=(n_nodes, n_nodes)
    ).tocsr()

    for cls_id in range(1, NUM_CLASSES):
        idx = np.where(labels == cls_id)[0]
        n_cls = len(idx)
        if n_cls == 0:
            continue

        cls_nodes = np.unique(node_ids[idx])
        sub = adj[cls_nodes][:, cls_nodes]
        ncomp, comp = connected_components(sub, directed=False)
        if ncomp <= 1:
            continue

        # 块大小按原顶点计（同一焊接点的重复顶点都算）
        node_comp = comp[np.searchsorted(cls_nodes, node_ids[idx])]
        sizes = np.bincount(node_comp, minlength=ncomp)
        thresh = max(1.0, float(min_frac) * n_cls)
        keep_comp = sizes >= thresh
        drop_local = ~keep_comp[node_comp]
        labels[idx[drop_local]] = 0

    return labels


def smooth_vertex_labels(vertex_labels: np.ndarray, faces: np.ndarray,
                         iterations: int = 2) -> np.ndarray:
    """用顶点邻接关系平滑标签（投票机制）。

    原理：对于每个顶点，查看其所有邻居顶点的标签，取出现次数最多的标签。
    这样可以消除孤立的噪声标签，使标签边界更平滑。

    参数:
        vertex_labels: (N,) int64 顶点标签
        faces: (M, 3) int64 面片索引
        iterations: 平滑迭代次数（推荐 1~3）

    返回:
        smoothed_labels: (N,) int64 平滑后的顶点标签
    """
    from collections import defaultdict

    # 构建顶点邻接表
    adjacency = defaultdict(set)
    for face in faces:
        v0, v1, v2 = face[0], face[1], face[2]
        adjacency[v0].add(v1)
        adjacency[v0].add(v2)
        adjacency[v1].add(v0)
        adjacency[v1].add(v2)
        adjacency[v2].add(v0)
        adjacency[v2].add(v1)

    smoothed = vertex_labels.copy()

    for _ in range(iterations):
        new_labels = smoothed.copy()
        for i in range(len(smoothed)):
            # 获取邻居标签
            neighbors = adjacency[i]
            if not neighbors:
                continue

            # 统计邻居标签（包括自己）
            label_counts = defaultdict(int)
            label_counts[smoothed[i]] += 1  # 自己的标签权重
            for neighbor_idx in neighbors:
                label_counts[smoothed[neighbor_idx]] += 1

            # 取出现次数最多的标签
            if label_counts:
                new_labels[i] = max(label_counts.items(), key=lambda x: x[1])[0]

        smoothed = new_labels

    return smoothed


def fill_label_holes(vertex_labels: np.ndarray, faces: np.ndarray,
                     iterations: int = 8, max_comp_frac: float = 0.15):
    """标签补洞：补掉牙齿内部的漏涂补丁（2026-10 导出改造）。

    切分导出按面归属丢弃"3 顶点全 0"的面 —— 漏涂补丁直接变成破洞，
    根部漏涂重时呈破碎感。两级补法：

    1) 逐顶点环扩：被同类邻居支持的 0 顶点补回该类。同类邻居须【严格
       多于】背景邻居才补（平票不补，防止牙龈带以平票起步后逐环级联
       吃穿）；邻居中出现异牙的不补（保留牙缝切割线）；外缘顶点不补。
       不设连通块门禁——牙根漏涂在表面上与牙龈连成同一 0 块，按块
       排除会把根部漏涂一并排掉。
    2) 连通块整补：剩余 0 连通块若 (a) 边界邻居全是同一类、(b) 不接触
       网格外缘、(c) 尺寸 <= max_comp_frac*N，整块补成该类。专治环扩
       补不到的深层大补丁；块级外缘门禁只在这一级。
    （多类邻接的封闭块按"牙缝"保留——它可能是真牙缝。亚顶点导出时由
    export_teeth_split 的几何封孔兜底，不改标签。）

    参数:
        vertex_labels: (N,) 顶点标签
        faces:         (M, 3) 面片索引（用于建顶点邻接）
        iterations:    阶段 1 最大迭代轮数
        max_comp_frac: 阶段 2 单块尺寸上限（占总顶点数比例）

    返回:
        filled: (N,) int64 补洞后的顶点标签
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    labels = np.asarray(vertex_labels).astype(np.int64).copy().reshape(-1)
    f = np.asarray(faces, dtype=np.int64)
    n = len(labels)
    if n == 0:
        return labels

    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=0)
    rows = np.concatenate([edges[:, 0], edges[:, 1]])
    cols = np.concatenate([edges[:, 1], edges[:, 0]])
    adj = coo_matrix(
        (np.ones(len(rows), dtype=np.int32), (rows, cols)), shape=(n, n)).tocsr()

    # 网格外缘顶点（只属于 1 个面的边上的顶点）= 开放边界/牙龈缘。
    edge_sorted = np.sort(edges, axis=1)
    uniq_e, e_cnt = np.unique(edge_sorted, axis=0, return_counts=True)
    border_verts = np.unique(uniq_e[e_cnt == 1])
    is_border = np.zeros(n, dtype=bool)
    is_border[border_verts] = True

    # ── 阶段 1: 逐顶点环扩 ──────────────────────────────
    # 不设连通块门禁：牙根漏涂在网格表面上与牙龈连成同一 0 块，
    # 按块排除会把根部漏涂一并排掉。牙龈靠两条逐顶点门禁挡住：
    #   (a) 外缘顶点不补；
    #   (b) 同类邻居必须【严格多于】背景邻居——平票不补，否则牙龈带
    #       以平票起步后逐环级联吃穿（2026-10 修）。
    for _ in range(iterations):
        cand = np.where((labels == 0) & ~is_border)[0]
        if len(cand) == 0:
            break

        onehot = np.zeros((n, NUM_CLASSES), dtype=np.int32)
        onehot[np.arange(n), labels] = 1
        counts = adj @ onehot                      # (N, 15) 各类邻居计数

        c_cnt = counts[cand, 1:]                   # (Z, 14) 前景类邻居
        best = c_cnt.argmax(axis=1)
        best_cnt = c_cnt[np.arange(len(cand)), best]
        n_zero = counts[cand, 0]
        n_other_fg = counts[cand].sum(axis=1) - best_cnt - n_zero

        # 同类邻居 >=2 且严格多于背景邻居，且无异牙邻居 -> 补
        take = (best_cnt >= 2) & (best_cnt > n_zero) & (n_other_fg == 0)
        if not take.any():
            break
        labels[cand[take]] = best[take] + 1

    # ── 阶段 2: 封闭空洞连通块整补 ──────────────────────
    # 块级外缘门禁只放在这里：阶段 1 环扩已把牙根漏涂的深层部分
    # 补掉并可能"掐断"牙龈连通，剩余小块若仍触外缘则按牙龈跳过。
    zero_idx = np.where(labels == 0)[0]
    if len(zero_idx) > 0:
        sub = adj[zero_idx][:, zero_idx]
        ncomp, comp_id = connected_components(sub, directed=False)
        sizes = np.bincount(comp_id, minlength=ncomp)
        comp_open = np.zeros(ncomp, dtype=bool)
        comp_open[np.unique(comp_id[is_border[zero_idx]])] = True
        cap = max_comp_frac * n

        for k in range(ncomp):
            if sizes[k] > cap or comp_open[k]:
                continue                     # 超大块 / 触外缘(牙龈) -> 跳过
            members = zero_idx[comp_id == k]
            neigh = adj[members].nonzero()[1]
            fg = labels[neigh]
            fg = fg[fg > 0]
            if len(fg) == 0:
                continue
            uniq = np.unique(fg)
            if len(uniq) != 1:
                continue                     # 邻接两类 -> 牙缝，保留切割线
            labels[members] = uniq[0]

    return labels


def predict_single(file_path: str, jaw_type: str = "lower",
                   model=None, device=None, output_dir: str = None,
                   export_mode: str = "split", seam_refine: bool = True,
                   base_name: str = None, on_missing_anchor: str = "error",
                   meta_out: dict = None):
    """单个文件端到端推理：mesh → 预处理 → 推理 → 后处理 → 导出。

    参数:
        file_path: 输入的 .obj / .stl / .ply 文件路径
        jaw_type: 'lower' 或 'upper'
        model: 已加载的模型（None 则自动加载）
        device: 推理设备（None 则自动选择）
        output_dir: 输出目录（None 则自动根据文件名生成）
        export_mode: 'split'（默认，2026-10 导出改造）= 按顶点标签切分
                     原始网格导出，保留全部表面纹理/沟壑；
                     'mc' = 旧版 marching_cubes 重建（无纹理，仅作对照）
        base_name: 样本基名（找同名标注用）；None 则从 file_path 推导
        on_missing_anchor: 无同名标注时 'error'（默认，抛 CrownInputError）
                     或 'pass'（不切割按旧口径继续）
        meta_out: 传入 dict 时写入切割信息（cut_info：applied/anchor/kept_frac/
                     nv_in/nv_out/nf_in/nf_out/base_name），供服务端回传前端

    返回:
        list[dict]: [{name, fdi_id, stl_path, glb_path, ...}, ...]
    """
    # RE0-GPU-GOVERNANCE-002 M3/M4：跨进程原子预留窗口（覆盖 Flask 路由与 CLI 双路径；
    # fail-open——预留层故障不阻断推理）。estimated 540MB 来自 M1 实测峰值
    # （MemoryEstimator 常量 unet3d_infer_128）。
    _res_token = None
    _prev_active = getattr(_res_local, "active", False)
    try:
        from src.gpu.registry import MemoryEstimator
        from src.gpu.reservations import get_reservations, REASON_DONE
        _res = get_reservations().acquire(
            MemoryEstimator.task_peak_mb("unet3d_infer_128") or 540,
            model_id=f"unet3d_{jaw_type}", task_id=f"predict:{os.path.basename(str(file_path))[:40]}",
            priority=30, ttl_s=600)
        _res_token = _res.get("request_id")
        if not _res.get("granted"):
            print(f"[GPU] 医学推理预留被拒（{_res.get('reason')} budget={_res.get('budget_mb')}MB）"
                  f"——继续执行（记录级准入，不阻断用户任务）")
    except Exception:  # noqa: BLE001 — 治理层不可用 = 旧行为
        _res_token = None
    _res_local.active = True   # 重入门卫：内层 run_inference 不再重复预留
    try:
        return _predict_single_impl(file_path, jaw_type, model, device, output_dir,
                                    export_mode, seam_refine, base_name,
                                    on_missing_anchor, meta_out)
    finally:
        _res_local.active = _prev_active
        if _res_token:
            try:
                from src.gpu.reservations import get_reservations
                get_reservations().release(_res_token, REASON_DONE)
            except Exception:  # noqa: BLE001
                pass


def _predict_single_impl(file_path: str, jaw_type: str = "lower",
                         model=None, device=None, output_dir: str = None,
                         export_mode: str = "split", seam_refine: bool = True,
                         base_name: str = None, on_missing_anchor: str = "error",
                         meta_out: dict = None):
    """（原 predict_single 主体；由带预留窗口的 predict_single 包装调用。）"""
    if model is None:
        model, device = load_model(jaw_type)
    if device is None:
        device = next(model.parameters()).device

    # 输出目录
    if output_dir is None:
        output_dir = os.path.join(OUTPUT_DIR,
                                  output_sample_name(file_path, jaw_type, base_name))
    os.makedirs(output_dir, exist_ok=True)

    # ── 1. 预处理（牙冠域切割 → 归一化 → 体素化，与训练同口径）──
    print(f"[预处理] 读取 {file_path} ...")
    voxel_array, verts_orig, faces_orig, verts_norm, cut_info = prepare_crown_input(
        file_path, jaw_type, base_name=base_name,
        on_missing_anchor=on_missing_anchor)
    if meta_out is not None:
        meta_out.update(cut_info)
    # 拼双通道输入（占据 + 凹度）。凹度必须与 voxel_array 同一套网格与
    # 归一化（训练侧由 batch_preprocess 一并产出）；三角汤（STL 每面独立
    # 顶点）由 curvature._welded_topology 内部焊接后算一环，这里无需先焊接。
    model_in = build_model_input(voxel_array, verts_norm, faces_orig)
    fg_ratio = (voxel_array > 0).mean()
    print(f"[预处理] 体素 shape={voxel_array.shape}, 前景占比={fg_ratio:.4f}, "
          f"输入通道={model_in.shape[0]}")

    if fg_ratio < 1e-5:
        print("[警告] 体素化结果为空，无法推理")
        return []

    # ── 2. 推理 ──────────────────────────────────────────
    print(f"[推理] 设备: {device}")
    pred, probs = run_inference(model, model_in, device)
    unique_classes = np.unique(pred)
    print(f"[推理] 预测类别: {sorted(unique_classes.tolist())}")

    # ── 2.5 后处理管道（消除幻觉 + 填空洞 + 距离过滤）──
    pred_before = pred.copy()
    pred = postprocess_pipeline(
        pred, voxel_array, verts_norm,
        close_iterations=2,
        keep_largest=True,
        max_mesh_distance=0.05,
    )
    classes_before = len(np.unique(pred_before)) - 1
    classes_after = len(np.unique(pred)) - 1
    voxels_before = int((pred_before > 0).sum())
    voxels_after = int((pred > 0).sum())
    removed = voxels_before - voxels_after
    print(f"[后处理] 类别: {classes_before} -> {classes_after}, "
          f"前景体素: {voxels_before:,} -> {voxels_after:,} (移除 {removed:,})")

    # ── 3. 导出 ─────────────────────────────────────────
    if export_mode == "split":
        # 2026-10 导出改造：不重建网格，按顶点标签切割原始网格。
        # 几何 = 原始顶点坐标，表面纹理/沟壑 100% 保留；
        # 且不再经过 transform_to_original / MC 坐标映射（避开两处已知 bug）。
        print("[导出] 按顶点标签切分原始网格（纹理保留模式）...")
        n_before = len(verts_orig)
        verts_w, faces_w, (verts_norm_w,), _ = weld_mesh_vertices(
            verts_orig, faces_orig, extras=(verts_norm,))
        if len(verts_w) < n_before:
            print(f"[导出] 顶点焊接: {n_before:,} -> {len(verts_w):,}")

        # 2026-10-03：切分缝改用三线性概率传播（亚体素平滑、缝更居中，
        # 见 propagate_probs_trilinear 标定）。
        # 2026-10-17：同时保留逐顶点概率向量，导出时做亚顶点切缝
        # （_partition_faces_at_boundary），消除顶点级梳齿。
        vert_probs = sample_probs_trilinear(
            verts_norm_w, probs, gate=pred,
            blur_sigma=DEFAULT_TRILINEAR_BLUR,
            bg_blur_sigma=DEFAULT_BG_BLUR)
        vertex_labels = vert_probs.argmax(axis=1).astype(np.int64)
        # 补 -> 滤 -> 补：先补洞把根部与冠部连成整体（否则孤岛清理会把
        # 根尖当碎块删掉，根部破碎），再清真孤岛，最后补清零留下的小坑。
        n0 = int((vertex_labels == 0).sum())
        vertex_labels = fill_label_holes(vertex_labels, faces_w)
        vertex_labels = filter_vertex_components(
            vertex_labels, faces_w, min_frac=0.02, verts=verts_w)
        # 凹槽吸附切缝（2026-10-03）：切分前把相邻类交界贴合到 mesh 凹槽上。
        # 2026-10-17：只做牙↔牙（include_bg=False）——龈缘的凹槽分位检测在
        # 平缓牙龈上会散成碎带，分水岭绕碎带切出长毛刺（渲染实测）。
        # 关掉龈缘吸附后牙-牙缝不变（0.95x GT），龈缘明显干净。
        if seam_refine:
            vertex_labels = refine_seams_by_crease(
                vertex_labels, verts_norm_w, faces_w, include_bg=False)
        vertex_labels = fill_label_holes(vertex_labels, faces_w, iterations=3)
        n1 = int((vertex_labels == 0).sum())
        if n1 < n0:
            print(f"[导出] 补漏涂: 背景顶点 {n0:,} -> {n1:,} (补回 {n0 - n1:,})")

        results = export_teeth_split(
            verts_w, faces_w, vertex_labels, output_dir, jaw_type,
            vert_probs=vert_probs)
        print(f"[完成] 共 {len(results)} 颗牙齿 -> {output_dir}")
        return results

    if export_mode != "mc":
        raise ValueError(f"export_mode 必须是 'split' 或 'mc'，收到 {export_mode!r}")

    # ── 旧版 MC 重建导出（仅作对照；产物无表面纹理）──────
    fdi_map = FDI_MAP_LOWER if jaw_type == "lower" else FDI_MAP_UPPER
    id_to_fdi = {v: k for k, v in fdi_map.items()}

    results = []
    for cls_id in range(1, NUM_CLASSES):
        fdi_id = id_to_fdi.get(cls_id)
        if fdi_id is None:
            continue

        tooth_mesh_norm = postprocess_tooth(pred, cls_id)
        if tooth_mesh_norm is None:
            continue

        # 逆变换回原始坐标（旧版手工参数，见 _legacy_norm_params 的已知限制）
        tooth_mesh_orig = transform_to_original(
            tooth_mesh_norm, _legacy_norm_params(verts_orig))

        # 导出
        info = export_tooth(tooth_mesh_orig, output_dir, fdi_id)
        results.append(info)
        print(f"  [OK] FDI #{fdi_id}: {len(tooth_mesh_orig.vertices)} verts, "
              f"{len(tooth_mesh_orig.faces)} faces")

    print(f"[完成] 共 {len(results)} 颗牙齿 -> {output_dir}")
    return results


def predict_single_enhanced(file_path: str, jaw_type: str = "lower",
                            model=None, device=None, output_dir: str = None,
                            erode_pitches: float = 0.0,
                            close_iterations: int = 0,
                            fill_holes: bool = False,
                            max_mesh_distance: float = 0.03,
                            sigma_pitches: float = 1.0,
                            conf_thresh: float = 0.5,
                            anchor_distance: float = 0.03,
                            min_frac: float = 0.02,
                            refine_pass: bool = True,
                            smooth_iters: int = 2,
                            propagate_mode: str = "trilinear",
                            trilinear_blur: float = DEFAULT_TRILINEAR_BLUR,
                            bg_blur_sigma: float = DEFAULT_BG_BLUR,
                            seam_refine: bool = True,
                            index_mapping: str = "floor",
                            protect_thin: bool = True,
                            thin_free: float = 2.5,
                            end_zone: float = 0.65,
                            base_name: str = None,
                            on_missing_anchor: str = "error"):
    """增强版推理：返回牙冠域 mesh + 顶点标签（用于高质量可视化）。

    与 predict_single 的区别：
    - 不做 marching cubes（避免锯齿），几何永远是原始 mesh
    - 顶点标签来自预测场传播（硬查表或软 KNN），保留原始纹理
    - 边界回缩 + 顶点连通域过滤 + 按类锚点过滤，压制牙龈误涂

    链路（2026-10 改进方案 1.3/1.4/1.5；2026-10-03 三例重标定后默认走
    三线性概率传播）:
      run_inference(概率场)
      -> postprocess_pipeline(close=0, fill_holes=False, shrink=r, mesh 距离过滤)
      -> [trilinear] propagate_probs_trilinear(gate=pred, blur=1.5)
                                            默认，2026-10-17 重标定（缝 <1.0x GT）
         [hard] propagate_label_to_mesh(index_mapping)   单点查表
         [soft] propagate_probs_to_mesh(gate=pred, σ, τ) KNN 投票
      -> filter_vertex_components(min_frac)            [1.5 顶点连通域]
      -> (可选 refine) restrict_by_class_anchors + 二次传播
      -> smooth_vertex_labels

    2026-10-03 标定（全分辨率输入模型，3 例：0EJBIPTC / 缺牙例 01M0RWA6 /
    01328DDN，对 GT 顶点）: trilinear(blur 0.7) 全面优于 hard-floor——
      错类 1.88/2.96/2.25% -> 1.07/2.53/1.70%
      误涂 31.9/28.8/36.2% -> 27.4/23.7/30.4%（blur=1.2 可到 10.8~13.7%，
      代价漏涂 0.6~2.7%）
      连通片 20/27/18 -> 14/14/14，小岛 6/14/4 -> 0/1/0（缝上抖动消失）
      soft-KNN 牙齿准确率最高但误涂 50~60%，出局。
    历史标定（厚标签壳旧模型）: hard+round+r=1.5；r<1 无操作（EDT 深度从
    1.0 起步）、r=1.0 漏涂 +9~14pp；fill_holes/平滑/min_frac 对薄壳零效果。

    参数:
        file_path: 输入的 .obj / .stl / .ply 文件路径
        jaw_type: 'lower' 或 'upper'
        model / device / output_dir: 同 predict_single
        erode_pitches:   边界回缩半径（PITCH 单位，0=关闭）。默认 0。
                         ⚠ 1.5 是 2.5-PITCH 厚标签壳旧模型的标定值（预测
                         外扩 2.5 PITCH，削 1.5 拉回边界）。2026-10 薄标签
                         重训后预测已贴面，再回缩会把顶点所在的表面层削穿，
                         造成大面积漏涂（实测 ~60-70%）。新模型如需微调误涂，
                         从 0.5 起扫（scripts/calibrate_erosion.py）。
        close_iterations/fill_holes: 形态学强度。顶点上色不需要实体完整，
                         形态学会向牙龈方向"长"出误涂，默认关闭。
        max_mesh_distance: 全局网格距离阈值（≈3 PITCH 时为 0.05；收紧到
                         0.03 ≈ 1.9 PITCH 压晕染，与回缩配套标定）
        sigma_pitches:   软传播高斯宽度（PITCH，仅 propagate_mode='soft'）
        conf_thresh:     软传播置信度阈值，低置信顶点标 0（同上）
        anchor_distance: 按类锚点过滤距离阈值
        min_frac:        顶点连通域最小占比
        refine_pass:     是否做锚点过滤 + 二次传播（多 ~1-2s）
        smooth_iters:    邻接投票平滑迭代（0=关闭）
        propagate_mode:  'trilinear'（默认，概率场平滑+三线性采样，2026-10-03
                         三例标定胜出）、'hard'（单体素查表）或 'soft'（KNN 投票）
        trilinear_blur:  三线性模式的概率场平滑宽度（体素单位）。默认取自
                         DEFAULT_TRILINEAR_BLUR = 1.5（2026-10-17 重标定：
                         牙-牙缝毛度 1.35x → 0.91x GT，误涂 22.3/24.9% →
                         6.0/9.0%；漏涂 0.4/1.1% → 5.0/6.4%，其中 76~78%
                         落在龈缘 <=2 环窄带）。保漏涂可显式传 1.4。
        bg_blur_sigma:  背景通道单独平滑宽度，默认 DEFAULT_BG_BLUR=1.0。
                         牙类通道仍用 trilinear_blur，牙-牙缝不受影响；
                         背景更锐利 → 龈缘不再被平滑吃短（漏涂回到 ~1%），
                         代价是龈缘误涂略升。详见 sample_probs_trilinear。
        index_mapping:   硬查表索引映射 'floor'（默认，体素中心约定
                         min+(i+0.5)*pitch 的几何一致映射）或 'round'。
                         2026-10-03 薄标签模型重标定：floor 全面优于 round
                         （0EJBIPTC 牙齿准确率 97.9 vs 94.0；缺牙例 95.5 vs
                         92.1）——round 的历史优势是补偿旧模型 -0.5 体素
                         场偏移，新模型预测场无偏，round 反而偏 +0.5。
        protect_thin:    回缩的端区薄保护（默认开）：每类轴向端区的薄结构
                         （牙根/牙尖）少缩，防止均匀 r 把薄截面整体吃掉；
                         侧面（牙龈/邻牙方向）照常全额回缩压误涂
        thin_free:       端区保护: 局部半厚阈值（PITCH），<= 此值的结构不回缩
        end_zone:        端区范围: |t| > end_zone 启用薄保护（t=类主轴坐标）

    返回:
        dict: {
            'verts_orig': (N, 3) float64 原始坐标系的顶点,
            'faces_orig': (M, 3) int64 面片索引,
            'vertex_labels': (N,) int64 顶点标签 (0=bg, 1..14=tooth),
            'conf': (N,) float64 顶点置信度,
            'teeth_info': [{name, fdi_id, vertex_count}, ...]
        }
    """
    if model is None:
        model, device = load_model(jaw_type)
    if device is None:
        device = next(model.parameters()).device

    # 输出目录（用于保存中间结果）
    if output_dir is None:
        output_dir = os.path.join(OUTPUT_DIR,
                                  output_sample_name(file_path, jaw_type, base_name))
    os.makedirs(output_dir, exist_ok=True)

    # ── 1. 预处理（牙冠域切割 → 归一化 → 体素化，与训练同口径）──
    print(f"[增强模式] 预处理 {file_path} ...")
    voxel_array, verts_orig, faces_orig, verts_norm, cut_info = prepare_crown_input(
        file_path, jaw_type, base_name=base_name,
        on_missing_anchor=on_missing_anchor)

    # 拼双通道输入（占据 + 凹度）。凹度与体素网格共用同一套归一化顶点；
    # 三角汤（STL）由 curvature 内部焊接后算一环，不必先走下面的焊接。
    model_in = build_model_input(voxel_array, verts_norm, faces_orig)

    # STL 等格式顶点不共享（每面 3 个独立顶点），拓扑操作前先焊接，
    # 否则连通域/平滑会把整网格当碎块（2026-10 12.stl 全清零 bug）
    n_before = len(verts_orig)
    verts_orig, faces_orig, (verts_norm,), _inv = weld_mesh_vertices(
        verts_orig, faces_orig, extras=(verts_norm,))
    if len(verts_orig) < n_before:
        print(f"[增强模式] 顶点焊接: {n_before:,} -> {len(verts_orig):,}")

    fg_ratio = (voxel_array > 0).mean()
    print(f"[增强模式] 体素 shape={voxel_array.shape}, 前景占比={fg_ratio:.4f}, "
          f"输入通道={model_in.shape[0]}")

    if fg_ratio < 1e-5:
        print("[警告] 体素化结果为空，无法推理")
        return {
            'verts_orig': verts_orig,
            'faces_orig': faces_orig,
            'vertex_labels': np.zeros(len(verts_orig), dtype=np.int64),
            'teeth_info': [],
            'cut': cut_info,
        }

    # ── 2. 推理（概率场）──────────────────────────────────
    print(f"[增强模式] 推理设备: {device}")
    pred, probs = run_inference(model, model_in, device)
    unique_classes = np.unique(pred)
    print(f"[增强模式] 预测类别: {sorted(unique_classes.tolist())}")

    # ── 2.5 后处理管道（层 1: 回缩 + 弱形态学）───────────
    pred = postprocess_pipeline(
        pred, voxel_array, verts_norm,
        close_iterations=close_iterations,
        keep_largest=True,
        max_mesh_distance=max_mesh_distance,
        erode_pitches=erode_pitches,
        fill_holes=fill_holes,
        protect_thin=protect_thin,
        thin_free=thin_free,
        end_zone=end_zone,
    )
    classes_after = len(np.unique(pred)) - 1
    print(f"[增强模式] 后处理完成 (close={close_iterations}, fill={fill_holes}, "
          f"erode={erode_pitches}), 有效类别: {classes_after}")

    # ── 3. 传播到原始 mesh 顶点（层 2）───────────────────
    if propagate_mode == "trilinear":
        print(f"[增强模式] 三线性概率传播到 mesh 顶点 (blur={trilinear_blur})...")
        vertex_labels = propagate_probs_trilinear(
            verts_norm, probs, gate=pred, blur_sigma=trilinear_blur,
            bg_blur_sigma=bg_blur_sigma)
        conf = np.ones(len(vertex_labels), dtype=np.float64)
    elif propagate_mode == "hard":
        print(f"[增强模式] 硬传播标签到原始 mesh 顶点 (mapping={index_mapping})...")
        vertex_labels = propagate_label_to_mesh(
            verts_norm, pred,
            grid_size=pred.shape[0], index_mapping=index_mapping)
        conf = np.ones(len(vertex_labels), dtype=np.float64)
    elif propagate_mode == "soft":
        print(f"[增强模式] 软传播标签到原始 mesh 顶点 (sigma={sigma_pitches})...")
        vertex_labels, conf = propagate_probs_to_mesh(
            verts_norm, probs, gate=pred,
            sigma_pitches=sigma_pitches, conf_thresh=conf_thresh,
        )
    else:
        raise ValueError(
            f"propagate_mode 必须是 'trilinear'/'hard'/'soft'，收到 {propagate_mode!r}")
    vertex_labels = filter_vertex_components(
        vertex_labels, faces_orig, min_frac=min_frac, verts=verts_norm)

    # ── 3.5 锚点过滤 + 二次传播（层 3，可选）─────────────
    if refine_pass:
        pred = restrict_by_class_anchors(
            pred, verts_norm, vertex_labels,
            max_distance=anchor_distance,
            anchor_conf=(conf if propagate_mode == "soft" else None),
            min_conf=conf_thresh,
        )
        if propagate_mode == "trilinear":
            vertex_labels = propagate_probs_trilinear(
                verts_norm, probs, gate=pred, blur_sigma=trilinear_blur,
                bg_blur_sigma=bg_blur_sigma)
            conf = np.ones(len(vertex_labels), dtype=np.float64)
        elif propagate_mode == "hard":
            vertex_labels = propagate_label_to_mesh(
                verts_norm, pred,
                grid_size=pred.shape[0], index_mapping=index_mapping)
            conf = np.ones(len(vertex_labels), dtype=np.float64)
        else:
            vertex_labels, conf = propagate_probs_to_mesh(
                verts_norm, probs, gate=pred,
                sigma_pitches=sigma_pitches, conf_thresh=conf_thresh,
            )
        vertex_labels = filter_vertex_components(
            vertex_labels, faces_orig, min_frac=min_frac, verts=verts_norm)

    # ── 4. 邻接投票平滑（无功无过，保留）─────────────────
    if smooth_iters > 0:
        vertex_labels = smooth_vertex_labels(
            vertex_labels, faces_orig, iterations=smooth_iters)

    # ── 4.2 凹槽吸附切缝（2026-10-03）────────────────────
    # 牙缝凹槽在体素化后消失、模型盲猜缝位置 ±1 体素；把相邻类交界的缝
    # 用 mesh 自身凹槽重新切（凹槽为分水岭），治切分导出的错位/台阶/碎条
    if seam_refine:
        # 只吸附牙↔牙（龈缘吸附会产生长毛刺，见 predict_single 处说明）
        vertex_labels = refine_seams_by_crease(
            vertex_labels, verts_norm, faces_orig, include_bg=False)

    # ── 4.5 补漏涂（2026-10）──────────────────────────────
    # 模型漏涂在表面上是成片的 0 顶点（牙龈缘/牙根尤甚）。同类邻居
    # 支持的补回该类，不碰牙缝/牙龈边界；上色漏涂和切分破洞同源同治。
    n0 = int((vertex_labels == 0).sum())
    vertex_labels = fill_label_holes(vertex_labels, faces_orig)
    n1 = int((vertex_labels == 0).sum())
    if n1 < n0:
        print(f"[增强模式] 补漏涂: 背景顶点 {n0:,} -> {n1:,} (补回 {n0 - n1:,})")

    # 统计各类别的顶点数
    fdi_map = FDI_MAP_LOWER if jaw_type == "lower" else FDI_MAP_UPPER
    id_to_fdi = {v: k for k, v in fdi_map.items()}

    teeth_info = []
    for cls_id in range(1, NUM_CLASSES):
        fdi_id = id_to_fdi.get(cls_id)
        if fdi_id is None:
            continue
        vertex_count = int((vertex_labels == cls_id).sum())
        if vertex_count > 0:
            teeth_info.append({
                'name': f"tooth_{fdi_id}.stl",
                'fdi_id': fdi_id,
                'vertex_count': vertex_count,
            })
            print(f"  [OK] FDI #{fdi_id}: {vertex_count} 顶点")

    print(f"[增强模式] 完成，共 {len(teeth_info)} 颗牙齿")

    return {
        'verts_orig': verts_orig,
        'faces_orig': faces_orig,
        'vertex_labels': vertex_labels,
        'conf': conf,
        'teeth_info': teeth_info,
        'cut': cut_info,
    }
