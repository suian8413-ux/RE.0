"""判颌分类器回归测试（不需要训练）。

覆盖：
  - 32³ 栅格形状/取值；
  - 8 变换 TTA；
  - 增广；
  - JawNet3D 前向；
  - checkpoint 保存/加载 + 推理输出结构。

运行：
    python tests/test_jaw_classifier.py
"""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch
import trimesh

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from src.agent.tools.jaw_classifier import (  # noqa: E402
    CLASS_MAP,
    DEFAULT_GRID_SIZE,
    JawClassifier,
    JawNet3D,
    augment_grid,
    dihedral_transforms,
    mesh_to_grid,
)


def _box() -> trimesh.Trimesh:
    return trimesh.creation.box(extents=(2.0, 1.0, 0.5))


def test_mesh_to_grid_shape_and_values():
    grid = mesh_to_grid(_box(), size=DEFAULT_GRID_SIZE)
    assert grid.shape == (DEFAULT_GRID_SIZE,) * 3
    assert grid.dtype == np.float32
    assert set(np.unique(grid).tolist()) <= {0.0, 1.0}
    assert grid.sum() > 0


def test_dihedral_transforms_are_8_and_preserve_sum():
    grid = mesh_to_grid(_box())
    transforms = dihedral_transforms(grid)
    assert len(transforms) == 8
    for item in transforms:
        assert item.shape == grid.shape
        assert float(item.sum()) == float(grid.sum())


def test_augment_grid_shape():
    grid = mesh_to_grid(_box())
    rng = np.random.default_rng(0)
    augmented = augment_grid(grid, rng)
    assert augmented.shape == grid.shape
    assert augmented.dtype == np.float32


def test_model_forward_shape():
    model = JawNet3D(base_channels=8)
    output = model(torch.zeros(2, 1, 32, 32, 32))
    assert output.shape == (2, 1)


def test_classifier_predict_and_checkpoint_roundtrip():
    model = JawNet3D(base_channels=8)
    classifier = JawClassifier(
        model,
        {"input_size": DEFAULT_GRID_SIZE, "base_channels": 8, "dropout": 0.2},
        device="cpu",
    )
    grid = mesh_to_grid(_box())
    result = classifier.predict_grid(grid, tta=True)
    assert result["jaw"] in ("lower", "upper")
    assert 0.0 <= result["confidence"] <= 1.0
    assert abs(sum(result["probabilities"].values()) - 1.0) < 1e-5
    assert result["tta"] == 8

    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "jaw_classifier.pth"
        torch.save({
            "state_dict": model.state_dict(),
            "config": {
                "arch": "JawNet3D",
                "input_size": DEFAULT_GRID_SIZE,
                "base_channels": 8,
                "dropout": 0.2,
            },
            "class_map": CLASS_MAP,
        }, path)
        loaded = JawClassifier.load(path, device="cpu")
        result2 = loaded.predict_mesh(_box(), tta=False)
        assert result2["jaw"] in ("lower", "upper")
        assert result2["tta"] == 1


def test_best_state_checkpoint_loads_without_config():
    """兼容只保存 best_state、没有 config 的训练断点。"""
    model = JawNet3D(base_channels=8)
    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "jaw_classifier.pth"
        torch.save({"best_state": model.state_dict(), "best_epoch": 3}, path)
        loaded = JawClassifier.load(path, device="cpu")
        assert loaded.config["base_channels"] == 8
        result = loaded.predict_mesh(_box(), tta=False)
        assert result["jaw"] in ("lower", "upper")


def main():
    tests = [
        test_mesh_to_grid_shape_and_values,
        test_dihedral_transforms_are_8_and_preserve_sum,
        test_augment_grid_shape,
        test_model_forward_shape,
        test_classifier_predict_and_checkpoint_roundtrip,
        test_best_state_checkpoint_loads_without_config,
    ]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  PASS  {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL  {test.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {test.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
