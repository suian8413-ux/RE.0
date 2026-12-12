"""3D U-Net 训练器：Focal + Tversky Loss，适配 128³ 极稀疏前景。"""

import os
os.environ.setdefault("PYTORCH_ALLOC_CONF", "expandable_segments:True")
import sys
import time
import argparse

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.amp import GradScaler, autocast
from torch.utils.data import DataLoader
from tqdm import tqdm

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJECT_ROOT)

from src.train.dataset import ToothDataset
from src.train.model import UNet3D
from src.utils.paths import FINETUNED_DIR, SPLITS_DIR, TRAIN_PROCESSED_DIR


# ---------- 损失函数 ----------
class FocalLoss(nn.Module):
    """Focal Loss，专注难分样本。"""
    def __init__(self, weight=None, gamma=2.0):
        super().__init__()
        self.weight = weight
        self.gamma = gamma

    def forward(self, logits, targets):
        ce = F.cross_entropy(logits, targets, weight=self.weight, reduction='none')
        pt = torch.exp(-ce)
        focal = ((1 - pt) ** self.gamma) * ce
        return focal.mean()


class TverskyLoss(nn.Module):
    """Tversky Loss，小目标友好。beta > alpha 强调召回率。"""
    def __init__(self, num_classes=15, alpha=0.3, beta=0.7, smooth=1e-5):
        super().__init__()
        self.num_classes = num_classes
        self.alpha = alpha
        self.beta = beta
        self.smooth = smooth

    def forward(self, logits, targets):
        probs = F.softmax(logits, dim=1)
        target_onehot = torch.zeros_like(probs)
        target_onehot.scatter_(1, targets.unsqueeze(1), 1)

        probs_fg = probs[:, 1:]
        target_fg = target_onehot[:, 1:]

        tp = (probs_fg * target_fg).sum(dim=(0, 2, 3, 4))
        fp = (probs_fg * (1 - target_fg)).sum(dim=(0, 2, 3, 4))
        fn = ((1 - probs_fg) * target_fg).sum(dim=(0, 2, 3, 4))

        valid = target_fg.sum(dim=(0, 2, 3, 4)) > 0
        if valid.sum() == 0:
            return logits.sum() * 0.0

        tversky = (tp[valid] + self.smooth) / (
            tp[valid] + self.alpha * fp[valid] + self.beta * fn[valid] + self.smooth
        )
        return 1 - tversky.mean()


@torch.no_grad()
def compute_dice(logits, targets, num_classes=15, smooth=1e-5):
    """宏平均 Dice（2026-10-03 口径修正）：只统计真值中出现的类。

    旧口径把"真值缺该类但预测涂了"记 0.0 并入均值——缺牙例（37/47 缺失
    ~1/3）的幻影类会把宏平均系统性拖低 0.1~0.2，掩盖真实学习水平。
    幻影类是误报问题，单列返回 phantom 计数（每例幻影类个数），不混进 Dice。
    """
    preds = logits.argmax(dim=1)
    dice_per_class = []
    phantom = 0
    for cls in range(1, num_classes):
        pred_mask = (preds == cls).float()
        true_mask = (targets == cls).float()
        if true_mask.sum() == 0:
            if pred_mask.sum() > 0:
                phantom += 1
            continue
        inter = (pred_mask * true_mask).sum()
        card = pred_mask.sum() + true_mask.sum()
        dice_per_class.append(((2.0 * inter + smooth) / (card + smooth)).item())
    dice = sum(dice_per_class) / len(dice_per_class) if dice_per_class else 0.0
    return dice, phantom


def load_patient_ids(txt_path):
    if not os.path.exists(txt_path):
        return []
    with open(txt_path, "r", encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]


def load_patient_ids_for_jaw(txt_path, jaw):
    """split 文件里是裸 ID（如 4OPR2WF4），数据文件名带 _lower/_upper 后缀。
    补全后缀，否则 ToothDataset 匹配到 0 个样本（2026-10 修）。"""
    ids = load_patient_ids(txt_path)
    suffix = f"_{jaw}"
    return [x if x.endswith(suffix) else x + suffix for x in ids]


def train(jaw="lower", epochs=150, batch_size=4, learning_rate=3e-4, num_workers=4):
    if jaw not in ("lower", "upper"):
        raise ValueError(f"jaw 必须是 'lower' 或 'upper'，收到 '{jaw}'。")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"\n{'='*20} 训练 {jaw.upper()} {'='*20}")
    print(f"设备: {device}")

    train_ids = load_patient_ids_for_jaw(os.path.join(SPLITS_DIR, "base_name_train_fold.txt"), jaw)
    val_ids = load_patient_ids_for_jaw(os.path.join(SPLITS_DIR, "base_name_val_fold.txt"), jaw)
    print(f"训练集: {len(train_ids)} | 验证集: {len(val_ids)}")

    train_ds = ToothDataset(TRAIN_PROCESSED_DIR, patient_ids=train_ids, jaw=jaw, augment=True)
    val_ds = ToothDataset(TRAIN_PROCESSED_DIR, patient_ids=val_ids, jaw=jaw, augment=False)

    # 空数据集会在 DataLoader 里以晦涩错误失败。当前工作副本常见情形：
    # 有 _voxel/_label 但缺 _curv，而 ToothDataset 默认 use_curv=True。
    for name, dataset in (("训练集", train_ds), ("验证集", val_ds)):
        if len(dataset) == 0:
            raise RuntimeError(
                f"[{jaw.upper()}] {name}为空：{TRAIN_PROCESSED_DIR} 下没有可用样本。"
                "最常见原因是 use_curv=True 但缺 *_curv.npy；"
                "请重跑 batch_preprocess 补齐凹度通道，"
                "或在 ToothDataset 显式传 use_curv=False 训练单通道模型。")

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True,
                              num_workers=num_workers, pin_memory=True,
                              persistent_workers=num_workers > 0)
    val_loader = DataLoader(val_ds, batch_size=1, shuffle=False,
                            num_workers=num_workers, pin_memory=True,
                            persistent_workers=num_workers > 0)

    # 输入通道数跟随数据集：有凹度通道就是 2（占据+凹度），否则 1
    in_ch = 2 if train_ds.use_curv else 1
    print(f"模型输入通道: {in_ch}（{'占据+凹度' if in_ch == 2 else '仅占据'}）")
    model = UNet3D(in_channels=in_ch, out_channels=15, base_channels=16).to(device)

    # 背景权重 0.05，前景 5.0（前景太稀疏，重罚前景）
    class_weights = torch.ones(15, dtype=torch.float32)
    class_weights[0] = 0.05
    class_weights[1:] = 5.0
    class_weights = class_weights.to(device)

    focal_loss = FocalLoss(weight=class_weights, gamma=2.0).to(device)
    tversky_loss = TverskyLoss(num_classes=15, alpha=0.3, beta=0.7).to(device)

    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-5)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode='max', patience=5, factor=0.5, min_lr=1e-6
    )
    scaler = GradScaler('cuda')

    os.makedirs(FINETUNED_DIR, exist_ok=True)
    latest_ckpt = os.path.join(FINETUNED_DIR, f"{jaw}_unet_latest.pth")
    best_ckpt = os.path.join(FINETUNED_DIR, f"{jaw}_unet_best.pth")
    log_path = os.path.join(FINETUNED_DIR, f"{jaw}_train_log.txt")

    start_epoch = 0
    best_dice = 0.0
    if os.path.exists(latest_ckpt):
        try:
            ckpt = torch.load(latest_ckpt, map_location=device, weights_only=False)
            model.load_state_dict(ckpt["model_state_dict"])
            optimizer.load_state_dict(ckpt["optimizer_state_dict"])
            scheduler.load_state_dict(ckpt["scheduler_state_dict"])
            scaler.load_state_dict(ckpt["scaler_state_dict"])
            start_epoch = ckpt["epoch"] + 1
            best_dice = ckpt.get("best_dice", 0.0)
            print(f"从 Epoch {start_epoch} 继续，best_dice={best_dice:.4f}")
        except Exception as e:
            print(f"断点读取失败，从头训练：{e}")

    for epoch in range(start_epoch, epochs):
        t0 = time.time()

        # ---------- 训练 ----------
        model.train()
        train_loss_sum, n_batches = 0.0, 0
        pbar = tqdm(train_loader, desc=f"Epoch {epoch} [Train]", ncols=100, leave=False)
        for voxel, label in pbar:
            voxel = voxel.to(device, non_blocking=True)
            label = label.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            try:
                with autocast('cuda'):
                    logits = model(voxel)
                    loss = 0.4 * focal_loss(logits, label) + 0.6 * tversky_loss(logits, label)
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
                scaler.step(optimizer)
                scaler.update()
                train_loss_sum += loss.item()
                n_batches += 1
                pbar.set_postfix({"Loss": f"{loss.item():.4f}"})
            except RuntimeError as e:
                if "out of memory" in str(e).lower():
                    print("\n[警告] 显存不足，跳过当前 batch。")
                    optimizer.zero_grad(set_to_none=True)
                    torch.cuda.empty_cache()
                    continue
                raise
        train_loss = train_loss_sum / max(n_batches, 1)

        # ---------- 验证 ----------
        model.eval()
        val_loss_sum, val_dice_sum, n_val = 0.0, 0.0, 0
        phantom_sum = 0
        pred_classes, true_classes = set(), set()
        with torch.no_grad():
            vbar = tqdm(val_loader, desc=f"Epoch {epoch} [Val]", ncols=100, leave=False)
            for voxel, label in vbar:
                voxel = voxel.to(device, non_blocking=True)
                label = label.to(device, non_blocking=True)
                try:
                    with autocast('cuda'):
                        logits = model(voxel)
                        loss = 0.4 * focal_loss(logits, label) + 0.6 * tversky_loss(logits, label)
                    dice, phantom = compute_dice(logits, label)
                    preds = logits.argmax(dim=1)
                    pred_classes.update(torch.unique(preds).tolist())
                    true_classes.update(torch.unique(label).tolist())
                    val_loss_sum += loss.item()
                    val_dice_sum += dice
                    phantom_sum += phantom
                    n_val += 1
                    vbar.set_postfix({"Dice": f"{dice:.4f}"})
                except RuntimeError as e:
                    if "out of memory" in str(e).lower():
                        torch.cuda.empty_cache()
                        continue
                    raise
        val_loss = val_loss_sum / max(n_val, 1)
        val_dice = val_dice_sum / max(n_val, 1)
        lr = optimizer.param_groups[0]["lr"]
        elapsed = time.time() - t0

        msg = (f"[Epoch {epoch}] Train={train_loss:.4f} | Val={val_loss:.4f} | "
               f"Dice={val_dice:.4f} | 幻影类={phantom_sum} | LR={lr:.2e} | {elapsed:.1f}s")
        print(msg)
        print(f"  [Debug] pred_classes={sorted(pred_classes)}")
        print(f"  [Debug] true_classes={sorted(true_classes)}")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
            f.write(f"  pred={sorted(pred_classes)}  true={sorted(true_classes)}\n")

        scheduler.step(val_dice)

        if val_dice > best_dice:
            best_dice = val_dice
            torch.save(model.state_dict(), best_ckpt)
            print(f"  >>> 保存最佳模型 (Dice={best_dice:.4f})")

        ckpt_data = {
            "epoch": epoch,
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "scheduler_state_dict": scheduler.state_dict(),
            "scaler_state_dict": scaler.state_dict(),
            "best_dice": best_dice,
        }
        tmp = latest_ckpt + ".tmp"
        torch.save(ckpt_data, tmp)
        os.replace(tmp, latest_ckpt)

        torch.cuda.empty_cache()

    print(f"\n[{jaw.upper()}] 训练完成！best_dice={best_dice:.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--jaw", default="lower", choices=["lower", "upper"])
    parser.add_argument("--epochs", type=int, default=150)
    parser.add_argument("--batch_size", type=int, default=4)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    train(jaw=args.jaw, epochs=args.epochs, batch_size=args.batch_size,
          learning_rate=args.lr, num_workers=args.workers)