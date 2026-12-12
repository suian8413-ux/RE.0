# -*- coding: utf-8 -*-
"""RE.0 测试公共夹具（DSH 接管后补建）。

背景（DSH_TAKEOVER_001 T1 发现）：
    本仓库多个测试文件最初是「可独立运行的脚本」——测试函数把临时目录当作
    显式位置参数 `tmp: Path` 传入，真实入口是各自的 `main()`
    （`with tempfile.TemporaryDirectory() as raw: tmp = Path(raw)`）。
    这些文件同时被 pytest 收集，于是 pytest 把 `tmp` / `root` 当成**夹具名**
    去查找，因仓库内没有任何 conftest.py 而报
    `fixture 'tmp' not found` / `fixture 'root' not found`（14 个 ERROR）。

    本文件按两种入口的既有语义补齐夹具，**不修改任何测试逻辑**：
      - `tmp`  → 每个测试一个全新的临时目录（对应 main() 的 TemporaryDirectory）
      - `root` → 仓库根目录（对应各文件内的 ROOT = Path(__file__).parents[1]）

    与 main() 的差异（有意为之，更强）：main() 在整块测试间复用一个临时目录，
    这里改为逐测试隔离，避免用例间残留互相污染。
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def tmp() -> Path:
    """临时工作目录（等价于各测试 main() 里的 TemporaryDirectory）。

    预建 `output/` 子目录，对齐 test_v431_execution.main() 的
    `(tmp / "output").mkdir()`，使 pytest 入口与脚本入口行为一致。
    """
    with tempfile.TemporaryDirectory(prefix="re0_test_") as raw:
        base = Path(raw)
        (base / "output").mkdir(exist_ok=True)
        yield base


@pytest.fixture(scope="session")
def root() -> Path:
    """仓库根目录（等价于各测试文件里的 ROOT 常量）。"""
    return _REPO_ROOT


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """`root` 的显式别名，便于新测试表达意图。"""
    return _REPO_ROOT
