"""自动判颌分类器：32³ 占据栅格 + 小 3D CNN。

用途（Day 4 / P3）：
  输入一个未切割的 OBJ/STL/PLY 网格，输出 `upper` / `lower` 及置信度，
  供 SegmentationBackend 的 `jaw="auto"` 使用。

设计口径：
  - **不使用** `normalize_and_align(jaw=...)`：那会带进 jaw-specific 的
    y/z 翻转，等于把标签泄漏进预处理。
  - 预处理是 jaw-agnostic 的：bbox 中心 + PCA 主轴 + 统一缩放 + 32³ 占据。
  - PCA 主轴符号有歧义：训练时随机翻转/旋转增广，推理时 8 个 dihedral
    变换做 TTA，平均概率。
  - 只依赖 numpy/trimesh/torch，不依赖 pyvista；可在项目 `.venv` 运行。

训练入口见 `scripts/train_jaw_classifier.py`。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn
import trimesh

CLASS_MAP = {"lower": 0, "upper": 1}
CLASS_NAMES = {0: "lower", 1: "upper"}
_LOAD_CACHE: dict[tuple[str, str, int | None], "JawClassifier"] = {}
_LOAD_LOCK = threading.Lock()
DEFAULT_GRID_SIZE = 32
# 训练脚本实际只保存 latest 断点；默认直接指向它，避免依赖回退分支。
# 回退逻辑（load() 中）仍保留，兼容显式传入旧路径的调用方。
DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parents[3] / "models" / "agent"
    / "jaw_classifier_latest.pth"
)
# 默认读取策略的根：仓库根。真实调用方（工具/backend）会传入更精确的
# 策略；这里只保证「没人传策略时也不会去读磁盘任意位置」（M4-A5）。
_PROJECT_ROOT = Path(__file__).resolve().parents[3]


# ══════════════════════════════════════════════════════════
#  预处理（训练/推理共用）
# ══════════════════════════════════════════════════════════

def load_mesh_for_classifier(
        path_or_mesh: str | Path | trimesh.Trimesh,
        *, policy: Any = None) -> trimesh.Trimesh:
    """读取并焊接网格；STL 三角汤必须焊接后再算点。

    传路径时**在本函数内**做路径与类型校验（M4-A5 / R-M3B-09）：这是
    detect_jaw 的真实读取边界，不能指望调用方先校验。校验通过后从已
    校验的句柄解析，不再按路径二次打开。
    """
    if isinstance(path_or_mesh, trimesh.Trimesh):
        mesh = path_or_mesh.copy()
    else:
        from src.agent.security.path_guard import (
            policy_from_env, resolve_input)
        effective = policy if policy is not None else policy_from_env(
            _PROJECT_ROOT, label="jaw-classifier")
        verified = resolve_input(path_or_mesh, policy=effective,
                                 base=_PROJECT_ROOT)
        file_type = {"stl-ascii": "stl", "stl-binary": "stl",
                     "ply": "ply", "obj": "obj"}.get(verified.fmt, "stl")
        with verified.open() as handle:
            mesh = trimesh.load(handle, file_type=file_type,
                                process=False, force="mesh")
        if isinstance(mesh, trimesh.Scene):
            geoms = [g for g in mesh.geometry.values()
                     if isinstance(g, trimesh.Trimesh)]
            if not geoms:
                raise ValueError(f"Scene 中没有可用的 Trimesh: {path_or_mesh}")
            mesh = trimesh.util.concatenate(geoms)
        mesh = mesh.copy()
    mesh.merge_vertices()
    if len(mesh.faces) == 0:
        raise ValueError("网格没有面片，无法判颌")
    return mesh


def mesh_surface_points(mesh: trimesh.Trimesh) -> np.ndarray:
    """顶点 + 三角面中心；足够填满 32³ 表面栅格，避免只有顶点导致空洞。"""
    points = [np.asarray(mesh.vertices, dtype=np.float64)]
    centers = np.asarray(mesh.triangles_center, dtype=np.float64)
    if len(centers):
        points.append(centers)
    return np.vstack(points)


def pca_align(points: np.ndarray) -> np.ndarray:
    """bbox 中心 + PCA 主轴 + 统一缩放到约 [-0.5, 0.5]。

    签名歧义不在这一步处理；训练增广 / 推理 TTA 负责朝向。
    """
    center = (points.min(axis=0) + points.max(axis=0)) / 2.0
    centered = points - center
    covariance = centered.T @ centered / max(len(centered), 1)
    eigenvalues, eigenvectors = np.linalg.eigh(covariance)
    order = np.argsort(eigenvalues)[::-1]
    rotation = eigenvectors[:, order]
    aligned = centered @ rotation
    # 旋转后重新居中并统一缩放
    aligned -= (aligned.min(axis=0) + aligned.max(axis=0)) / 2.0
    scale = float(np.ptp(aligned, axis=0).max())
    if scale < 1e-9:
        scale = 1.0
    return aligned / scale


def points_to_grid(points: np.ndarray, size: int = DEFAULT_GRID_SIZE) -> np.ndarray:
    """把 [-0.5, 0.5] 附近的点打入 size³ 栅格，返回 0/1 占据。"""
    index = np.floor((points + 0.5) * size).astype(np.int64)
    index = np.clip(index, 0, size - 1)
    grid = np.zeros((size, size, size), dtype=np.float32)
    np.add.at(grid, (index[:, 0], index[:, 1], index[:, 2]), 1.0)
    return (grid > 0).astype(np.float32)


def mesh_to_grid(mesh_or_path: str | Path | trimesh.Trimesh,
                 size: int = DEFAULT_GRID_SIZE) -> np.ndarray:
    """网格 → PCA 对齐 → 32³ 占据栅格。训练/推理唯一入口。"""
    mesh = load_mesh_for_classifier(mesh_or_path)
    points = pca_align(mesh_surface_points(mesh))
    return points_to_grid(points, size=size)


def dihedral_transforms(grid: np.ndarray) -> list[np.ndarray]:
    """8 个水平面 dihedral 变换（0/90/180/270° × 左右翻转）。

    垂直轴保持不变；覆盖 PCA 主轴符号/水平旋转的不确定性。
    """
    outputs: list[np.ndarray] = []
    for k in range(4):
        rotated = np.rot90(grid, k=k, axes=(0, 1))
        outputs.append(np.ascontiguousarray(rotated))
        outputs.append(np.ascontiguousarray(np.flip(rotated, axis=0)))
    return outputs


def augment_grid(grid: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """训练增广：随机翻转 x/y/z + 随机 90° 旋转。"""
    output = grid
    for axis in (0, 1, 2):
        if rng.random() < 0.5:
            output = np.flip(output, axis=axis)
    if rng.random() < 0.75:
        output = np.rot90(output, k=int(rng.integers(0, 4)), axes=(0, 1))
    return np.ascontiguousarray(output)


# ══════════════════════════════════════════════════════════
#  模型
# ══════════════════════════════════════════════════════════

class JawNet3D(nn.Module):
    """小 3D CNN：约 10 万参数，输出 1 个 logit（0=lower, 1=upper）。"""

    def __init__(self, in_channels: int = 1, base_channels: int = 16,
                 dropout: float = 0.2) -> None:
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv3d(in_channels, base_channels, 3, padding=1),
            nn.BatchNorm3d(base_channels),
            nn.ReLU(inplace=True),
            nn.MaxPool3d(2),

            nn.Conv3d(base_channels, base_channels * 2, 3, padding=1),
            nn.BatchNorm3d(base_channels * 2),
            nn.ReLU(inplace=True),
            nn.MaxPool3d(2),

            nn.Conv3d(base_channels * 2, base_channels * 4, 3, padding=1),
            nn.BatchNorm3d(base_channels * 4),
            nn.ReLU(inplace=True),

            nn.AdaptiveAvgPool3d(1),
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(base_channels * 4, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.features(x)


# ══════════════════════════════════════════════════════════
#  推理
# ══════════════════════════════════════════════════════════

class JawClassifier:
    """加载训练好的判颌权重，输出 jaw/confidence。"""

    def __init__(self, model: JawNet3D, config: dict[str, Any],
                 device: torch.device | str | None = None) -> None:
        self.model = model
        self.config = dict(config)
        self.grid_size = int(self.config.get("input_size", DEFAULT_GRID_SIZE))
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        self.model.to(self.device)
        self.model.eval()

    @classmethod
    def load(cls, path: str | Path = DEFAULT_MODEL_PATH,
             device: str | None = None,
             input_size: int | None = None) -> "JawClassifier":
        path = Path(path)
        if not path.is_file() and path == Path(DEFAULT_MODEL_PATH):
            # 训练脚本可能只留下 latest 断点；best_state 同样是可用权重。
            fallback = path.with_name("jaw_classifier_latest.pth")
            if fallback.is_file():
                path = fallback
        if not path.is_file():
            raise FileNotFoundError(
                f"判颌模型不存在：{path}。请先运行 "
                f"`python scripts/train_jaw_classifier.py` 训练。")

        cache_key = (str(path.resolve()), str(device or ""), input_size)
        with _LOAD_LOCK:
            cached = _LOAD_CACHE.get(cache_key)
        if cached is not None:
            return cached

        checkpoint = torch.load(path, map_location="cpu", weights_only=False)
        config = dict(checkpoint.get("config", {})) if isinstance(checkpoint, dict) else {}

        # 兼容多种保存格式：
        #   {"state_dict": ...} / {"best_state": ...} / {"model_state_dict": ...}
        #   / 直接是 state_dict
        state = None
        if isinstance(checkpoint, dict):
            for key in ("state_dict", "best_state", "model_state_dict"):
                candidate = checkpoint.get(key)
                if isinstance(candidate, dict):
                    state = candidate
                    break
        if state is None:
            state = checkpoint

        if "base_channels" not in config and isinstance(state, dict) \
                and "features.0.weight" in state:
            config["base_channels"] = int(state["features.0.weight"].shape[0])
        if input_size is not None:
            config["input_size"] = int(input_size)
        config.setdefault("input_size", DEFAULT_GRID_SIZE)
        config.setdefault("base_channels", 16)
        config.setdefault("dropout", 0.2)

        model = JawNet3D(
            in_channels=1,
            base_channels=int(config["base_channels"]),
            dropout=float(config["dropout"]),
        )
        model.load_state_dict(state)
        instance = cls(model, config, device=device)
        with _LOAD_LOCK:
            _LOAD_CACHE[cache_key] = instance
        return instance

    def predict_grid(self, grid: np.ndarray, tta: bool = True) -> dict[str, Any]:
        """单个 32³ 栅格 → jaw/confidence；默认 8 变换 TTA。"""
        grid = np.asarray(grid, dtype=np.float32)
        if grid.shape != (self.grid_size, self.grid_size, self.grid_size):
            raise ValueError(
                f"栅格形状 {grid.shape} 与模型输入 "
                f"{self.grid_size}³ 不一致")

        transforms = dihedral_transforms(grid) if tta else [grid]
        batch = torch.from_numpy(
            np.stack(transforms)[:, None, :, :, :]).to(self.device)
        with torch.inference_mode():
            logits = self.model(batch).squeeze(1)
            probabilities = torch.sigmoid(logits).cpu().numpy()

        prob_upper = float(probabilities.mean())
        prob_lower = 1.0 - prob_upper
        jaw = "upper" if prob_upper >= 0.5 else "lower"
        confidence = max(prob_upper, prob_lower)
        return {
            "jaw": jaw,
            "confidence": round(confidence, 6),
            "probabilities": {
                "lower": round(prob_lower, 6),
                "upper": round(prob_upper, 6),
            },
            "tta": len(transforms),
        }

    def predict_mesh(self, mesh: trimesh.Trimesh,
                     tta: bool = True) -> dict[str, Any]:
        grid = mesh_to_grid(mesh, size=self.grid_size)
        return self.predict_grid(grid, tta=tta)

    def predict_file(self, path: str | Path, tta: bool = True,
                     *, policy: Any = None) -> dict[str, Any]:
        """对文件判颌；路径约束在 ``load_mesh_for_classifier`` 内执行。"""
        return self.predict_mesh(
            load_mesh_for_classifier(path, policy=policy), tta=tta)


def resolve_auto_jaw(input_path: str | Path,
                     model_path: str | Path = DEFAULT_MODEL_PATH,
                     confidence_threshold: float = 0.70,
                     *, policy: Any = None) -> dict[str, Any]:
    """Backend 的便捷入口：返回预测并标记是否低置信度。"""
    classifier = JawClassifier.load(model_path)
    result = classifier.predict_file(input_path, policy=policy)
    result["low_confidence"] = result["confidence"] < float(confidence_threshold)
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="自动判颌（upper/lower）")
    parser.add_argument("input", help="OBJ/STL/PLY 路径")
    parser.add_argument("--model", default=str(DEFAULT_MODEL_PATH))
    parser.add_argument("--no-tta", action="store_true")
    args = parser.parse_args()

    result = JawClassifier.load(args.model).predict_file(
        args.input, tta=not args.no_tta)
    print(json.dumps(result, ensure_ascii=False, indent=2))
