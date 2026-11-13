# -*- coding: utf-8 -*-
"""Missing Tooth Analysis——缺牙识别独立模块（§6，与牙齿分割平级）。

设计契约：research/missing_tooth/07_algorithm_design_spec.md（v1.0）。
红线（计划书 §6.1/§12 + RE0-MODEL-PRIORITY-001）：
  - 直接读取分割管线的原始输入，走独立证据链；分割输出仅是证据 E1；
  - 分割没有检测到牙齿 ≠ 缺牙；
  - 不修改 src/inference/；不写分割产物目录；
  - 智齿 18/28/38/48 不在自研 14 类体系 → UNSUPPORTED（阻生证据充分时
    仅给 IMPACTED 线索）；
  - 证据不足必须允许 UNDETERMINED（连续缺牙/末端磨牙默认降级，D4）。

七态：PRESENT / MISSING / SUSPECTED_MISSING / UNDETERMINED /
      OUT_OF_SCAN / IMPACTED_OR_UNERUPTED / UNSUPPORTED
"""
from .states import (
    ToothState,
    ToothEvidence,
    ToothFinding,
    SUPPORTED_FDI,
    WISDOM_FDI,
    ANALYSIS_SCHEMA_VERSION,
)

__all__ = [
    "ToothState",
    "ToothEvidence",
    "ToothFinding",
    "SUPPORTED_FDI",
    "WISDOM_FDI",
    "ANALYSIS_SCHEMA_VERSION",
]
