"""训练自动判颌分类器（upper / lower）。

用法（项目根目录，项目 .venv）：
    python scripts/train_jaw_classifier.py
    python scripts/train_jaw_classifier.py --max-samples 100 --epochs 40
    python scripts/train_jaw_classifier.py --folds 5 --fold 0

设计：
  - 32³ 占据栅格（PCA 对齐、bbox 居中、统一缩放）；
  - 患者级 train/val 划分，避免同患者上下颌泄漏；
  - 小 3D CNN（JawNet3D，约 10 万参数）；
  - 训练增广 + 验证 8 变换 TTA；
  - 产出 models/agent/jaw_classifier.pth + metrics/splits JSON。

注意：本脚本只负责训练，不会自动接入 Backend；训练完成后按
`docs/notes/day4_auto_mode.md` 的说明接 `jaw="auto"`。
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import random
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.agent.tools.jaw_classifier import (  # noqa: E402
    CLASS_MAP,
    DEFAULT_GRID_SIZE,
    JawNet3D,
    augment_grid,
    mesh_to_grid,
)


# ══════════════════════════════════════════════════════════
#  数据发现 / 缓存
# ══════════════════════════════════════════════════════════

@dataclass(frozen=True)
class Sample:
    path: Path
    label: int
    patient_id: str


def _files(directory: Path, suffix: str) -> list[Path]:
    allowed = {".obj", ".stl", ".ply"}
    if not directory.is_dir():
        raise FileNotFoundError(f"目录不存在：{directory}")
    return sorted(
        path for path in directory.iterdir()
        if path.is_file()
        and path.suffix.lower() in allowed
        and path.stem.endswith(suffix)
    )


def discover_samples(lower_dir: Path, upper_dir: Path,
                     max_samples: int = 0) -> list[Sample]:
    """发现上下颌样本；max_samples>0 时每类只取前 N 个（快速验证）。"""
    lower = _files(lower_dir, "_lower")
    upper = _files(upper_dir, "_upper")
    if max_samples > 0:
        lower = lower[:max_samples]
        upper = upper[:max_samples]
    if not lower or not upper:
        raise RuntimeError(
            f"样本不足：lower={len(lower)}, upper={len(upper)}")
    samples = [Sample(path, CLASS_MAP["lower"], path.stem[:-6]) for path in lower]
    samples += [Sample(path, CLASS_MAP["upper"], path.stem[:-6]) for path in upper]
    return samples


def cache_grid(sample: Sample, cache_dir: Path, size: int,
               overwrite: bool = False) -> np.ndarray:
    """网格 → 32³ uint8；缓存到 data/processed/agent_jaw_cache。"""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{sample.path.stem}_{sample.label}_{size}.npz"
    if cache_path.is_file() and not overwrite:
        with np.load(cache_path) as payload:
            return payload["grid"].astype(np.uint8)
    grid = mesh_to_grid(sample.path, size=size).astype(np.uint8)
    np.savez_compressed(cache_path, grid=grid)
    return grid


# ══════════════════════════════════════════════════════════
#  患者级划分
# ══════════════════════════════════════════════════════════

def _labels_in(samples: Iterable[Sample], patients: set[str]) -> set[int]:
    return {sample.label for sample in samples
            if sample.patient_id in patients}


def _fix_class_coverage(samples: list[Sample],
                        train: set[str], val: set[str]) -> tuple[set[str], set[str]]:
    """确保 train/val 都同时含 lower 和 upper。"""
    all_labels = {0, 1}
    for _ in range(8):
        changed = False
        for labels, own, other in (
            (_labels_in(samples, train), train, val),
            (_labels_in(samples, val), val, train),
        ):
            missing = all_labels - labels
            if not missing:
                continue
            target_label = next(iter(missing))
            candidates = [
                patient for patient in other
                if any(sample.patient_id == patient
                       and sample.label == target_label for sample in samples)
            ]
            if candidates:
                move = sorted(candidates)[0]
                own.add(move)
                other.remove(move)
                changed = True
        if not changed:
            break
    return train, val


def split_by_patient(samples: list[Sample], val_fraction: float,
                     seed: int) -> tuple[set[str], set[str]]:
    patients = sorted({sample.patient_id for sample in samples})
    if len(patients) < 2:
        raise RuntimeError("至少需要 2 个患者才能划分训练/验证集")
    rng = random.Random(seed)
    rng.shuffle(patients)
    val_count = int(round(len(patients) * val_fraction))
    # 至少 1 个验证患者，且至少给训练集留 1 个患者
    val_count = max(1, min(val_count, len(patients) - 1))
    val = set(patients[:val_count])
    train = set(patients[val_count:])
    return _fix_class_coverage(samples, train, val)


def kfold_patients(samples: list[Sample], folds: int,
                   seed: int) -> list[set[str]]:
    patients = sorted({sample.patient_id for sample in samples})
    if folds < 2:
        raise ValueError("folds 必须 >= 2")
    if len(patients) < folds:
        raise RuntimeError(
            f"患者数 {len(patients)} 少于折数 {folds}，无法做 K 折")
    rng = random.Random(seed)
    rng.shuffle(patients)
    buckets: list[set[str]] = [set() for _ in range(folds)]
    for index, patient in enumerate(patients):
        buckets[index % folds].add(patient)
    return buckets


# ══════════════════════════════════════════════════════════
#  Dataset / 模型
# ══════════════════════════════════════════════════════════

class JawDataset(Dataset):
    def __init__(self, items: list[tuple[np.ndarray, int]],
                 augment: bool, seed: int) -> None:
        self.items = items
        self.augment = augment
        self.rng = np.random.default_rng(seed)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int):
        grid, label = self.items[index]
        grid = grid.astype(np.float32)
        if self.augment:
            grid = augment_grid(grid, self.rng)
        return (torch.from_numpy(grid)[None, :, :, :],
                torch.tensor(float(label), dtype=torch.float32))


def load_items(samples: list[Sample], cache_dir: Path, size: int,
               overwrite: bool) -> list[tuple[np.ndarray, int]]:
    items: list[tuple[np.ndarray, int]] = []
    for index, sample in enumerate(samples, 1):
        grid = cache_grid(sample, cache_dir, size, overwrite=overwrite)
        items.append((grid, sample.label))
        if index % 25 == 0 or index == len(samples):
            print(f"  缓存 {index}/{len(samples)}", flush=True)
    return items


# ══════════════════════════════════════════════════════════
#  指标
# ══════════════════════════════════════════════════════════

def binary_metrics(labels: np.ndarray, probabilities: np.ndarray) -> dict:
    labels = np.asarray(labels, dtype=np.int64)
    probabilities = np.asarray(probabilities, dtype=np.float64)
    predictions = (probabilities >= 0.5).astype(np.int64)
    accuracy = float((predictions == labels).mean())

    recalls = []
    for label in (0, 1):
        mask = labels == label
        if mask.any():
            recalls.append(float((predictions[mask] == label).mean()))
    balanced_accuracy = float(np.mean(recalls)) if recalls else 0.0

    n_pos = int((labels == 1).sum())
    n_neg = int((labels == 0).sum())
    if n_pos and n_neg:
        order = np.argsort(probabilities)
        ranks = np.empty(len(probabilities), dtype=np.float64)
        ranks[order] = np.arange(1, len(probabilities) + 1)
        auc = float(
            (ranks[labels == 1].sum() - n_pos * (n_pos + 1) / 2)
            / (n_pos * n_neg))
    else:
        auc = None

    tn = int(((predictions == 0) & (labels == 0)).sum())
    fp = int(((predictions == 1) & (labels == 0)).sum())
    fn = int(((predictions == 0) & (labels == 1)).sum())
    tp = int(((predictions == 1) & (labels == 1)).sum())
    return {
        "accuracy": round(accuracy, 6),
        "balanced_accuracy": round(balanced_accuracy, 6),
        "auc": round(auc, 6) if auc is not None else None,
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "n": int(len(labels)),
    }


def _tta_probabilities(model: JawNet3D, batch: torch.Tensor) -> torch.Tensor:
    """8 个 dihedral 变换的平均概率。"""
    total = None
    for k in range(4):
        rotated = torch.rot90(batch, k=k, dims=(2, 3)).contiguous()
        for variant in (rotated, torch.flip(rotated, dims=(2,))):
            probability = torch.sigmoid(model(variant)).squeeze(1)
            total = probability if total is None else total + probability
    return total / 8.0


@torch.inference_mode()
def evaluate(model: JawNet3D, loader: DataLoader,
             device: torch.device, tta: bool = False) -> dict:
    model.eval()
    labels: list[int] = []
    probabilities: list[float] = []
    for grids, targets in loader:
        grids = grids.to(device, non_blocking=True)
        if tta:
            probability = _tta_probabilities(model, grids)
        else:
            probability = torch.sigmoid(model(grids)).squeeze(1)
        labels.extend(targets.numpy().astype(int).tolist())
        probabilities.extend(probability.cpu().numpy().tolist())
    return binary_metrics(np.asarray(labels), np.asarray(probabilities))


# ══════════════════════════════════════════════════════════
#  训练
# ══════════════════════════════════════════════════════════

def train_one(args, samples: list[Sample], train_patients: set[str],
              val_patients: set[str], fold_suffix: str = "") -> dict:
    train_samples = [s for s in samples if s.patient_id in train_patients]
    val_samples = [s for s in samples if s.patient_id in val_patients]
    if not train_samples or not val_samples:
        raise RuntimeError("训练集或验证集为空")

    print(f"\n训练样本 {len(train_samples)}，验证样本 {len(val_samples)}")
    train_items = load_items(
        train_samples, Path(args.cache_dir), args.size, args.overwrite_cache)
    val_items = load_items(
        val_samples, Path(args.cache_dir), args.size, args.overwrite_cache)

    train_dataset = JawDataset(train_items, augment=not args.no_augment,
                               seed=args.seed)
    val_dataset = JawDataset(val_items, augment=False, seed=args.seed)
    train_loader = DataLoader(
        train_dataset, batch_size=args.batch_size, shuffle=True,
        num_workers=args.num_workers, pin_memory=torch.cuda.is_available())
    val_loader = DataLoader(
        val_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.num_workers, pin_memory=torch.cuda.is_available())

    device = torch.device(
        args.device if args.device != "auto"
        else ("cuda" if torch.cuda.is_available() else "cpu"))
    print(f"设备：{device}")

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    random.seed(args.seed)

    model = JawNet3D(base_channels=args.base_channels,
                     dropout=args.dropout).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="max", patience=5, factor=0.5, min_lr=1e-6)
    loss_fn = torch.nn.BCEWithLogitsLoss()

    best_state = None
    best_accuracy = -1.0
    best_epoch = -1
    stale = 0

    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        for grids, targets in train_loader:
            grids = grids.to(device, non_blocking=True)
            targets = targets.to(device, non_blocking=True).unsqueeze(1)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(grids), targets)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item())

        val_metrics = evaluate(model, val_loader, device, tta=False)
        scheduler.step(val_metrics["accuracy"])
        print(
            f"Epoch {epoch:03d}  loss={running_loss / max(len(train_loader), 1):.4f}  "
            f"val_acc={val_metrics['accuracy']:.4f}  "
            f"bal_acc={val_metrics['balanced_accuracy']:.4f}  "
            f"auc={val_metrics['auc']}", flush=True)

        if val_metrics["accuracy"] > best_accuracy:
            best_accuracy = val_metrics["accuracy"]
            best_epoch = epoch
            best_state = copy.deepcopy(model.state_dict())
            stale = 0
        else:
            stale += 1
            if stale >= args.patience:
                print(f"早停：{args.patience} 轮无提升")
                break

    if best_state is None:
        raise RuntimeError("训练没有产生有效权重")
    model.load_state_dict(best_state)
    final_metrics = evaluate(model, val_loader, device, tta=True)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_name = (
        f"jaw_classifier{fold_suffix}.pth" if fold_suffix
        else "jaw_classifier.pth")
    checkpoint_path = out_dir / checkpoint_name
    checkpoint = {
        "state_dict": best_state,
        "config": {
            "arch": "JawNet3D",
            "input_size": args.size,
            "base_channels": args.base_channels,
            "dropout": args.dropout,
        },
        "preprocess": {
            "mode": "pca_bbox_grid",
            "points": "vertices+face_centers",
            "size": args.size,
        },
        "class_map": CLASS_MAP,
        "val_metrics_tta": final_metrics,
        "best_epoch": best_epoch,
        "split": {
            "train_patients": sorted(train_patients),
            "val_patients": sorted(val_patients),
        },
        "seed": args.seed,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    torch.save(checkpoint, checkpoint_path)

    metrics_path = out_dir / (
        f"jaw_classifier{fold_suffix}_metrics.json"
        if fold_suffix else "jaw_classifier_metrics.json")
    metrics_path.write_text(
        json.dumps({
            "checkpoint": str(checkpoint_path),
            "best_epoch": best_epoch,
            "val_metrics_tta": final_metrics,
            "train_patients": len(train_patients),
            "val_patients": len(val_patients),
            "train_samples": len(train_samples),
            "val_samples": len(val_samples),
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")

    splits_path = out_dir / (
        f"jaw_classifier{fold_suffix}_splits.json"
        if fold_suffix else "jaw_classifier_splits.json")
    splits_path.write_text(
        json.dumps({
            "train_patients": sorted(train_patients),
            "val_patients": sorted(val_patients),
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")

    print(f"\n最佳 epoch：{best_epoch}")
    print(f"验证（TTA）：{json.dumps(final_metrics, ensure_ascii=False)}")
    print(f"权重：{checkpoint_path}")
    print(f"指标：{metrics_path}")
    print(f"划分：{splits_path}")
    return final_metrics


# ══════════════════════════════════════════════════════════
#  CLI
# ══════════════════════════════════════════════════════════

def main() -> int:
    parser = argparse.ArgumentParser(description="训练自动判颌分类器")
    parser.add_argument("--lower-dir", default="data/raw/train/lower")
    parser.add_argument("--upper-dir", default="data/raw/train/upper")
    parser.add_argument("--out", default="models/agent")
    parser.add_argument("--cache-dir", default="data/processed/agent_jaw_cache")
    parser.add_argument("--size", type=int, default=DEFAULT_GRID_SIZE)
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-3)
    parser.add_argument("--base-channels", type=int, default=16)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--val-fraction", type=float, default=0.2)
    parser.add_argument("--folds", type=int, default=1,
                        help=">1 时按患者做 K 折；配合 --fold 指定验证折")
    parser.add_argument("--fold", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--max-samples", type=int, default=0,
                        help="每类最多 N 个样本（0=全部，用于快速验证）")
    parser.add_argument("--overwrite-cache", action="store_true")
    parser.add_argument("--no-augment", action="store_true")
    parser.add_argument("--device", default="auto",
                        choices=["auto", "cpu", "cuda"])
    args = parser.parse_args()

    samples = discover_samples(
        Path(args.lower_dir), Path(args.upper_dir),
        max_samples=args.max_samples)
    print(f"样本：lower={sum(s.label == 0 for s in samples)}, "
          f"upper={sum(s.label == 1 for s in samples)}")

    if args.folds > 1:
        if not (0 <= args.fold < args.folds):
            raise ValueError("--fold 必须在 [0, folds) 内")
        buckets = kfold_patients(samples, args.folds, args.seed)
        val_patients = buckets[args.fold]
        train_patients = set().union(
            *(b for i, b in enumerate(buckets) if i != args.fold))
        train_patients, val_patients = _fix_class_coverage(
            samples, train_patients, val_patients)
        suffix = f"_fold{args.fold}"
    else:
        train_patients, val_patients = split_by_patient(
            samples, args.val_fraction, args.seed)
        suffix = ""

    train_one(args, samples, train_patients, val_patients, fold_suffix=suffix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
