"""3D 牙齿分割数据集。"""

import os
import glob
import numpy as np
import torch
from torch.utils.data import Dataset


# 左右镜像翻转后的类别重映射（2026-10 修增广 bug）。
# 下颌: 31-37 -> 1-7, 41-47 -> 8-14；上颌: 11-17 -> 1-7, 21-27 -> 8-14。
# 翻转 x 轴（牙弓左右轴）后左右区互换，类号必须跟着互换 1<->8 ... 7<->14，
# 否则破坏"类号=牙位"的全数据集规律，教出左右错类（错类率上升）。
FLIP_REMAP = np.array([0, 8, 9, 10, 11, 12, 13, 14, 1, 2, 3, 4, 5, 6, 7], dtype=np.int64)


class ToothDataset(Dataset):
    def __init__(self, data_dir, patient_ids=None, jaw="lower", augment=False,
                 use_curv=True):
        self.data_dir = data_dir
        self.jaw = jaw
        self.augment = augment
        self.use_curv = use_curv

        # patient_ids 优先，否则用 jaw 后缀自动扫描
        if patient_ids is None:
            voxel_files = sorted(glob.glob(
                os.path.join(data_dir, f"*_{jaw}_voxel.npy")
            ))
            patient_ids = [
                os.path.basename(vf).replace("_voxel.npy", "")
                for vf in voxel_files
            ]

        self.pairs = []
        skipped = 0
        for pid in patient_ids:
            # 🔴 pid 已经带 _lower / _upper 后缀，直接拼接
            vf = os.path.join(data_dir, f"{pid}_voxel.npy")
            lf = os.path.join(data_dir, f"{pid}_label.npy")
            cf = os.path.join(data_dir, f"{pid}_curv.npy")
            need = [vf, lf] + ([cf] if self.use_curv else [])
            miss = [os.path.basename(p) for p in need if not os.path.exists(p)]
            if not miss:
                self.pairs.append((vf, lf, cf))
            else:
                skipped += 1
                print(f"警告：{pid} 缺 {miss}，跳过"
                      f"（凹度通道由 batch_preprocess 产出，重跑即可补齐）")

        if not self.pairs and skipped:
            # 保留既有语义：空数据集是合法对象（调用方/测试可检查 len()），
            # 明确的报错放在训练入口 trainer.train() 里，避免晦涩的 DataLoader 失败。
            print(f"[{jaw.upper()}] 警告：{skipped} 个候选样本全部被跳过，"
                  "数据集为空。最常见原因是 use_curv=True 但缺 *_curv.npy；"
                  "请重跑 batch_preprocess 补齐，或显式传 use_curv=False。")

        print(f"[{jaw.upper()}] 加载 {len(self.pairs)} 个样本"
              f"（{'双通道：占据+凹度' if self.use_curv else '单通道：占据'}）")

    def __len__(self):
        return len(self.pairs)

    def __getitem__(self, idx):
        vf, lf, cf = self.pairs[idx]
        voxel = np.load(vf).astype(np.float32)
        label = np.load(lf).astype(np.int64)
        curv = (np.load(cf).astype(np.float32) if self.use_curv
                else np.zeros_like(voxel))

        if self.augment:
            # 仅左右镜像 (axis 0 = 牙弓左右轴，4 样本验证)。
            # 翻转后类号必须按 FLIP_REMAP 重映射；axis 1 是前后轴，
            # 牙弓前后不对称，翻转产生解剖上不存在的样本，已移除。
            # 凹度是输入通道，跟着一起翻即可，不做任何重映射。
            if np.random.rand() < 0.5:
                voxel = np.flip(voxel, axis=0).copy()
                curv = np.flip(curv, axis=0).copy()
                label = FLIP_REMAP[np.flip(label, axis=0)].copy()

        if self.use_curv:
            voxel = np.stack([voxel, curv], axis=0)    # (2, 128, 128, 128)
        else:
            voxel = voxel[None]                        # (1, 128, 128, 128)
        label = torch.from_numpy(label)                # (128, 128, 128)
        return torch.from_numpy(voxel), label