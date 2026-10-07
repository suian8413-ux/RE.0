"""
3D UNet 牙齿分割 — OBJ/STL/PLY输入 → 单颗牙齿STL输出

已适配 model.py 的架构（15类、128³、base_channels=16）。
用法: python predict.py sample_lower.obj lower

文件路径: src/train/predict.py
作用: 命令行推理入口（也可被 predictor.py 调用）
修改文件: 适配 model.py 架构，修正 FDI 映射、体素尺寸、类别数
依赖: src.train.model, src.utils.paths
"""

import os
import sys
import numpy as np
import torch
import trimesh
from scipy import ndimage
from skimage.measure import label, marching_cubes

# ── 路径设置 ─────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from train.model import UNet3D, infer_in_channels
from utils.paths import FINETUNED_DIR

# 实心 3×3×3 结构元
_CUBE3 = np.ones((3, 3, 3), dtype=bool)

# ===== FDI映射（与 label_parser.py 一致，14 颗牙/每颌） =====
LOWER_FDI_MAP = {
    31: 1, 32: 2, 33: 3, 34: 4, 35: 5, 36: 6, 37: 7,
    41: 8, 42: 9, 43: 10, 44: 11, 45: 12, 46: 13, 47: 14,
}
UPPER_FDI_MAP = {
    11: 1, 12: 2, 13: 3, 14: 4, 15: 5, 16: 6, 17: 7,
    21: 8, 22: 9, 23: 10, 24: 11, 25: 12, 26: 13, 27: 14,
}
LOWER_ID_TO_FDI = {v: k for k, v in LOWER_FDI_MAP.items()}
UPPER_ID_TO_FDI = {v: k for k, v in UPPER_FDI_MAP.items()}

VOXEL_SIZE = 128         # ← 与训练一致（原为 256）
NUM_CLASSES = 15         # ← 与训练一致（背景 + 14 牙，原为 17）
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'


def load_model(jaw_type='lower'):
    """加载训练好的 3D UNet 模型（使用 model.py 的架构）。

    参数:
        jaw_type: 'lower' 或 'upper'

    返回:
        model: 已设为 eval 模式的 UNet3D
    """
    model_path = os.path.join(FINETUNED_DIR, f'{jaw_type}_unet_best.pth')

    if not os.path.exists(model_path):
        fallback_path = os.path.join(FINETUNED_DIR, f'best_{jaw_type}.pth')
        if os.path.exists(fallback_path):
            model_path = fallback_path
        else:
            raise FileNotFoundError(
                f"找不到模型权重文件！尝试过:\n"
                f"1. {os.path.join(FINETUNED_DIR, f'{jaw_type}_unet_best.pth')}\n"
                f"2. {fallback_path}\n"
                f"请检查 {FINETUNED_DIR} 目录或权重文件是否已正确放置。"
            )

    print(f"[OK] 成功加载模型权重: {model_path}")
    # 使用 model.py 的架构参数（与训练一致）。输入通道数由权重自己决定。
    state = torch.load(model_path, map_location=DEVICE, weights_only=True)
    in_ch = infer_in_channels(state)
    if in_ch != 1:
        raise NotImplementedError(
            f"该权重需要 {in_ch} 个输入通道（占据 + 凹度），本脚本只产单通道输入。"
            f"请改用 src/inference/predictor.py 的 predict_single / "
            f"predict_single_enhanced（它们会拼凹度通道）。")
    model = UNet3D(in_channels=1, out_channels=NUM_CLASSES, base_channels=16)
    model.load_state_dict(state)
    model.to(DEVICE)
    model.eval()
    return model


def mesh_to_volume(mesh, grid_res=None):
    """网格 → 二值体素（trimesh 体素化）。"""
    if grid_res is None:
        grid_res = VOXEL_SIZE

    bounds = mesh.bounds
    center = (bounds[0] + bounds[1]) / 2
    scale = 2.0 / np.max(bounds[1] - bounds[0])
    verts = (mesh.vertices - center) * scale

    normalized_mesh = trimesh.Trimesh(vertices=verts, faces=mesh.faces, process=False)
    pitch = 2.0 / (grid_res - 2)

    try:
        voxel_grid = normalized_mesh.voxelized(pitch=pitch)
        volume = voxel_grid.matrix.astype(np.uint8)
    except Exception as e:
        print(f"  [voxelize] trimesh 体素化失败: {e}")
        return np.zeros((grid_res, grid_res, grid_res), dtype=np.uint8)

    current_shape = volume.shape
    for i in range(3):
        if current_shape[i] > grid_res:
            start = (current_shape[i] - grid_res) // 2
            volume = volume.take(range(start, start + grid_res), axis=i)
            current_shape = volume.shape

    pad_width = []
    for i in range(3):
        diff = grid_res - current_shape[i]
        pad_before = diff // 2
        pad_after = diff - pad_before
        pad_width.append((pad_before, pad_after))
    volume = np.pad(volume, pad_width, mode='constant', constant_values=0)

    if volume.sum() > 0:
        filled = ndimage.binary_fill_holes(volume).astype(np.uint8)
        raw_sum = int(volume.sum())
        filled_sum = int(filled.sum())

        if filled_sum < raw_sum * 2:
            _close_kernel = np.ones((5, 5, 5), dtype=bool)
            volume = ndimage.binary_closing(volume, structure=_close_kernel, iterations=2)
            volume = ndimage.binary_fill_holes(volume).astype(np.uint8)
            print(f'  [voxelize] non-watertight, closing fix: {raw_sum} -> {int(volume.sum())}')
        else:
            volume = filled

    return volume


def simple_predict(model, volume):
    """简单的整块推理（适用于 128³）。

    参数:
        model: UNet3D 模型
        volume: (128, 128, 128) 体素数组

    返回:
        pred: (128, 128, 128) 预测标签
    """
    x = torch.from_numpy(volume.astype(np.float32)).unsqueeze(0).unsqueeze(0).to(DEVICE)
    with torch.inference_mode():
        if DEVICE.startswith('cuda'):
            with torch.amp.autocast('cuda'):
                logits = model(x)
        else:
            logits = model(x)
    return logits.argmax(1).squeeze(0).cpu().numpy()


# 保留 full_predict 和 patch_predict 以备将来 256³ 模型使用
def full_predict(model, volume, band=48, margin=8):
    """整块推理（需 CUDA，适用于较大体素）。"""
    n = volume.shape[0]
    if next(model.parameters()).dtype != torch.float16:
        model.half()
    x = torch.from_numpy(volume.astype(np.float32)).unsqueeze(0).unsqueeze(0).half().to(DEVICE)
    with torch.inference_mode():
        x1 = model.inc(x)
        x2 = model.down1(x1)
        x3 = model.down2(x2)
        x4 = model.down3(x3)
        x5 = model.down4(x4)
        u = model.up1(x5, x4)
        del x5
        u = model.up2(u, x3)
        del x4
        u = model.up3(u, x2)
        del x3, x2
        out = torch.empty((1, NUM_CLASSES, n, n, n), device=DEVICE, dtype=torch.float16)
        for z0 in range(0, n, band):
            z1 = min(z0 + band, n)
            sz0 = max(z0 - margin, 0)
            sz1 = min(z1 + margin, n)
            iz0 = max(sz0 // 2 - 1, 0)
            iz1 = min(sz1 // 2 + 1, n // 2)
            us = model.up4.up(u[:, :, iz0:iz1])
            lo = sz0 - 2 * iz0
            hi = sz1 - 2 * iz0
            us = us[:, :, lo:hi]
            x1s = x1[:, :, sz0:sz1]
            fb = model.up4.conv(torch.cat([x1s, us], dim=1))
            o0 = z0 - sz0
            o1 = z1 - sz0
            out[:, :, z0:z1] = model.outc(fb[:, :, o0:o1])
            del us, x1s, fb
    return out.argmax(1).squeeze(0).cpu().numpy()


def patch_predict(model, volume, tile=64, margin=16):
    """分块推理（CPU 回退路径）。"""
    n = volume.shape[0]
    window = tile + 2 * margin
    ramp = np.clip(
        np.minimum(np.arange(window) + 0.5, window - np.arange(window) - 0.5) / margin,
        0, 1
    )
    acc = np.zeros((NUM_CLASSES, n, n, n), dtype=np.float32)
    wsum = np.zeros((n, n, n), dtype=np.float32)
    for sx in (0, tile):
        for sy in (0, tile):
            for sz in (0, tile):
                x0, x1 = sx, min(sx + window, n)
                y0, y1 = sy, min(sy + window, n)
                z0, z1 = sz, min(sz + window, n)
                patch = volume[x0:x1, y0:y1, z0:z1]
                t = torch.from_numpy(patch.astype(np.float32)).unsqueeze(0).unsqueeze(0).to(DEVICE)
                with torch.no_grad():
                    probs = torch.softmax(model(t), dim=1).squeeze(0).cpu().numpy()
                w = (ramp[:x1 - x0, None, None] *
                     ramp[None, :y1 - y0, None] *
                     ramp[None, None, :z1 - z0])
                acc[:, x0:x1, y0:y1, z0:z1] += probs * w
                wsum[x0:x1, y0:y1, z0:z1] += w
    acc /= np.maximum(wsum, 1e-8)[None]
    return acc.argmax(axis=0)


# 所有 6 种轴排列
_ALL_PERMS = [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]


def find_best_orientation(model, verts, faces, center, scale):
    """尝试全部 6 种轴排列，筛选最优朝向。"""
    rot_verts = (verts - center) * scale
    mesh = trimesh.Trimesh(vertices=rot_verts, faces=faces, process=False)
    volume = mesh_to_volume(mesh)
    total = volume.sum()
    if total == 0:
        print('  [警告] 体素化结果为空，返回原始方向')
        return simple_predict(model, volume), np.eye(3)

    scored = []
    for perm in _ALL_PERMS:
        v2 = np.transpose(volume, perm)
        fg_ratio = v2.sum() / total
        scored.append((abs(fg_ratio - 0.15), perm, v2))

    scored.sort(key=lambda x: x[0])
    candidates = scored[:3]
    print(f'  [朝向检测] 候选排列: {[c[1] for c in candidates]}')

    best_score, best_pred, best_perm = -1, None, (0, 1, 2)
    for _, perm, v2 in candidates:
        pred = simple_predict(model, v2)
        n_classes = len(np.unique(pred)) - 1
        fg_count = int((pred > 0).sum())
        score = fg_count + n_classes * 5000
        print(f'    排列{perm}: 前景={fg_count}, 类别={n_classes}, 得分={score}')
        if score > best_score:
            best_score, best_pred, best_perm = score, pred, perm

    R_back = np.zeros((3, 3))
    for i, p in enumerate(best_perm):
        R_back[p, i] = 1.0

    print(f'  [朝向检测] 最优排列: {best_perm}')
    return best_pred, R_back


def predict(model, obj_path, jaw_type='lower', output_dir=None):
    """OBJ/STL/PLY → 单颗牙 STL。

    参数:
        model: 已加载的 UNet3D
        obj_path: 输入文件路径
        jaw_type: 'lower' 或 'upper'
        output_dir: 输出目录（None 则自动）

    返回:
        list[str]: 导出的 STL 文件路径列表
    """
    base = os.path.basename(obj_path)
    for ext in ['.obj', '.stl', '.ply']:
        base = base.replace(f'_{jaw_type}{ext}', '').replace(ext, '')
    sample_name = base
    if output_dir is None:
        output_dir = os.path.join(os.path.dirname(obj_path), sample_name)
    os.makedirs(output_dir, exist_ok=True)

    for old in os.listdir(output_dir):
        if old.startswith('tooth_'):
            try:
                os.remove(os.path.join(output_dir, old))
            except OSError:
                pass

    id_to_fdi = LOWER_ID_TO_FDI if jaw_type == 'lower' else UPPER_ID_TO_FDI

    original_mesh = trimesh.load(obj_path, process=False)

    print(f'  [网格修复] 原始: {len(original_mesh.vertices)} 顶点, {len(original_mesh.faces)} 面')

    if hasattr(original_mesh, 'merge_vertices'):
        original_mesh.merge_vertices()
    trimesh.repair.fix_normals(original_mesh)
    if hasattr(original_mesh, 'remove_degenerate_faces'):
        original_mesh.remove_degenerate_faces()
    if hasattr(original_mesh, 'remove_unreferenced_vertices'):
        original_mesh.remove_unreferenced_vertices()

    if not original_mesh.is_watertight:
        try:
            trimesh.repair.fill_holes(original_mesh)
            print(f'  [网格修复] 已填补孔洞, watertight={original_mesh.is_watertight}')
        except Exception as e:
            print(f'  [网格修复] 填补孔洞失败: {e}')

    print(f'  [网格修复] 修复后: {len(original_mesh.vertices)} 顶点, '
          f'{len(original_mesh.faces)} 面, watertight={original_mesh.is_watertight}')

    verts = original_mesh.vertices.copy()
    faces = original_mesh.faces
    center = (verts.max(axis=0) + verts.min(axis=0)) / 2
    scale = 2.0 / np.max(verts.max(axis=0) - verts.min(axis=0))
    pred, R_back = find_best_orientation(model, verts, faces, center, scale)

    print(f'预测类别: {sorted(np.unique(pred))}')

    stl_files = []

    def _is_solid(mesh):
        if not mesh.is_watertight:
            return False
        try:
            n_comp = len(mesh.split())
        except Exception:
            n_comp = 1
        chi = len(mesh.vertices) - len(mesh.edges_unique) + len(mesh.faces)
        return abs((2 * n_comp - chi) / 2) < 1e-6

    for cls in range(1, NUM_CLASSES):
        mask = (pred == cls).astype(np.uint8)
        voxel_count = mask.sum()

        if voxel_count < 80:
            continue

        mask = ndimage.binary_closing(mask, structure=_CUBE3, iterations=3).astype(np.uint8)
        labeled, num_region = label(mask, return_num=True)
        max_area, main_region = 0, 1
        for rid in range(1, num_region + 1):
            area = (labeled == rid).sum()
            if area > max_area:
                max_area, main_region = area, rid
        if max_area < 50:
            continue
        seed = (labeled == main_region)
        mask = ((labeled != 0) & ndimage.binary_dilation(seed, iterations=30)).astype(np.uint8)
        mask = ndimage.binary_closing(mask, structure=_CUBE3, iterations=2).astype(np.uint8)
        mask = ndimage.binary_fill_holes(mask).astype(np.uint8)
        mask = ndimage.binary_closing(mask, structure=_CUBE3, iterations=1).astype(np.uint8)

        fdi_id = id_to_fdi.get(cls)
        if fdi_id is None:
            continue

        base_mask = mask
        tooth_mesh = None
        warn = ''
        for _rad in range(0, 9):
            mm = base_mask
            if _rad:
                mm = ndimage.binary_closing(mm, structure=_CUBE3, iterations=_rad).astype(np.uint8)
                mm = ndimage.binary_fill_holes(mm).astype(np.uint8)
            try:
                tv, tf, _, _ = marching_cubes(mm, level=0.45)
            except (ValueError, RuntimeError):
                continue
            tv = tv / (VOXEL_SIZE - 1) * 2 - 1
            tv = (R_back.T @ (tv / scale).T).T + center
            tm0 = trimesh.Trimesh(vertices=tv, faces=tf)
            solid = _is_solid(tm0)
            if not solid and _rad < 8:
                continue
            tooth_mesh = tm0.subdivide()
            tooth_mesh = trimesh.smoothing.filter_taubin(tooth_mesh, iterations=30, lamb=0.5, nu=-0.53)
            if solid and _rad:
                warn = f'  (检测到贯通洞, 立方闭运算半径{_rad}修复)'
            elif not solid:
                warn = '  (警告: 立方闭运算半径到8仍非实心, 洞可能未消除)'
            else:
                warn = ''
            break
        if tooth_mesh is None:
            print(f'  [WARN] FDI #{fdi_id}: 体素数={voxel_count}, marching_cubes 失败, 跳过')
            continue

        stl_path = os.path.join(output_dir, f'tooth_{fdi_id}.stl')
        tooth_mesh.export(stl_path)
        stl_files.append(stl_path)
        print(f'  FDI #{fdi_id}: {len(tooth_mesh.vertices)} 顶点, {len(tooth_mesh.faces)} 面{warn}')

    print(f'完成: {len(stl_files)} 颗牙 → {output_dir}')
    return stl_files


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print('用法: python predict.py <obj_path> <upper|lower>')
        sys.exit(1)
    obj_path = sys.argv[1]
    jaw_type = sys.argv[2]
    model = load_model(jaw_type)
    predict(model, obj_path, jaw_type)