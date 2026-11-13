# -*- coding: utf-8 -*-
"""RE0-MODEL-PRIORITY-001 守卫：自研模型优先策略。

补丁要求（§七）：
  5. 自动化测试确保默认调用自研模型；
  6. 测试确保自研模型失败时不会未经授权静默切换到外部模型；
  7. 验证任务历史能够追溯实际使用的模型。

本测试全部为静态守卫 + 纯函数断言（不跑推理、不依赖运行时数据），
在任何 worktree 都可运行。运行：python tests/test_model_priority.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_PASSED = 0
_FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _PASSED, _FAILED
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  <- {detail}" if detail and not ok else ""))
    if ok:
        _PASSED += 1
    else:
        _FAILED += 1


EXTERNAL_PATTERNS = re.compile(
    r"toothseg|nnunet|totalsegmentator|totalseg|mmsegmentation|monai",
    re.IGNORECASE)


def main() -> int:
    # ── 步 5a：生产后端的模型路径只允许来自 models/finetuned（自研） ──
    seg_text = (ROOT / "src/agent/backends/segmentation.py").read_text(encoding="utf-8")
    check("后端模型路径 = FINETUNED_DIR/{jaw}_unet_best.pth",
          'Path(FINETUNED_DIR) / f"{jaw}_unet_best.pth"' in seg_text)
    check("后端无外部模型路径字面量",
          EXTERNAL_PATTERNS.search(seg_text) is None,
          str(EXTERNAL_PATTERNS.search(seg_text)))

    from src.utils.paths import FINETUNED_DIR  # noqa: E402
    finetuned = Path(FINETUNED_DIR)
    check("FINETUNED_DIR 指向 models/finetuned",
          finetuned.name == "finetuned" and finetuned.parent.name == "models",
          str(finetuned))

    # ── 步 5b：FDI 词表 = 自研 14 类体系（智齿不在类内 → UNSUPPORTED 语义） ──
    from src.inference.predictor import FDI_MAP_LOWER, FDI_MAP_UPPER  # noqa: E402
    check("下颌 14 类", len(FDI_MAP_LOWER) == 14)
    check("上颌 14 类", len(FDI_MAP_UPPER) == 14)
    wisdom = {18, 28, 38, 48}
    check("智齿不在自研类体系（UNSUPPORTED 语义基础）",
          not (wisdom & set(FDI_MAP_LOWER) or wisdom & set(FDI_MAP_UPPER)))

    # ── 步 6：src 全树零外部模型引用（禁静默切换的结构性保证） ──
    offenders = []
    for py in ROOT.glob("src/**/*.py"):
        if EXTERNAL_PATTERNS.search(py.read_text(encoding="utf-8", errors="ignore")):
            offenders.append(str(py.relative_to(ROOT)))
    check("src/** 零外部模型引用（toothseg/nnunet/totalseg/monai）",
          not offenders, str(offenders))

    # 分割失败路径：权重缺失 → FileNotFoundError 直接上抛；判颌器缺失 →
    # 转显式 AutoNotImplemented 重抛（两种失败都不静默、不切换、不伪造）
    check("模型/判颌失败显式上抛（无静默备用模型分支）",
          "raise FileNotFoundError" in seg_text
          and "raise AutoNotImplemented" in seg_text
          and "fallback" not in seg_text.lower().replace("fallback model none", ""))

    # ── 步 7：任务历史可追溯——manifest 记录来源/路径/sha/代码版本 ──
    check("manifest.model.source 显式登记（RE0_SELF_TRAINED）",
          '"source": "RE0_SELF_TRAINED"' in seg_text)
    check("manifest.model.path + sha256 记录在案",
          '"path": str(model_path.resolve())' in seg_text
          and "sha256_file(model_path)" in seg_text)
    check("manifest.re0_git 记录代码版本", "git_short_hash(self.root_dir)" in seg_text)

    # schema 允许 model.source 字段（dict 类型直通）
    from src.agent.schemas import Manifest  # noqa: E402
    m = Manifest(sample_id="t", jaw="lower", mode="no_cut", status="success",
                 input={}, model={"source": "RE0_SELF_TRAINED", "path": "x",
                                  "sha256": "y"},
                 re0_git="test", fdi_ids=[], teeth=[], warnings=[], detected=None)
    check("Manifest schema 接受 source 字段", m.model.get("source") == "RE0_SELF_TRAINED")

    print("=" * 50)
    print(f"passed: {_PASSED}  failed: {_FAILED}  total: {_PASSED + _FAILED}")
    return 0 if _FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
