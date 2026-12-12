# -*- coding: utf-8 -*-
"""RE.0 补牙与修复管理模块（RE0-DENTAL-FILLING-001）。

边界声明：
  - 本模块管理**牙位级修复现状、补牙需求、修复记录与方案**；
  - 充填体自动检测器未研发（DETECTOR_STATUS=NOT_IMPLEMENTED），
    证据来源当前仅人工标注与上游导入——不允许规则占位冒充模型识别；
  - 修复 CAD 设计（边缘线/就位道/冠桥形态）不自研，走商业 CAD 集成
    路线（见 RE0-DENTAL-RESEARCH-001/RESTORATION_SOLUTION.md）；
  - 与分割模块解耦：只读引用既有产物/病例上下文，不修改
    src/inference 与分割权重。
"""
from .states import (  # noqa: F401
    COMMON_MATERIALS,
    DETECTOR_STATUS,
    NeedStatus,
    RestorationEvidence,
    RestorationRecord,
    RestorationType,
    RESTORATION_SCHEMA_VERSION,
)
from .store import RestorationStore  # noqa: F401
