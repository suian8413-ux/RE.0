# -*- coding: utf-8 -*-
"""缺牙识别七态数据结构（07 设计书 §2 逐字落地）。

全部为不可变结构（frozen dataclass）——与 src/character/models.py 同一
设计纪律：跨线程共享不被就地篡改，分析结果可哈希可快照。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

__all__ = [
    "ToothState",
    "ToothEvidence",
    "ToothFinding",
    "SUPPORTED_FDI",
    "WISDOM_FDI",
    "ANALYSIS_SCHEMA_VERSION",
]

ANALYSIS_SCHEMA_VERSION = "1.0"

# 自研模型 14 类覆盖（与 src/inference/predictor.py FDI_MAP 同源语义）
SUPPORTED_FDI: tuple[int, ...] = (
    31, 32, 33, 34, 35, 36, 37,
    41, 42, 43, 44, 45, 46, 47,
)
# 上颌 14 类（v1.1 颌位感知扩展；与 label_parser FDI_TO_CLASS_UPPER 同源语义）
SUPPORTED_FDI_UPPER: tuple[int, ...] = (
    11, 12, 13, 14, 15, 16, 17,
    21, 22, 23, 24, 25, 26, 27,
)
WISDOM_FDI: tuple[int, ...] = (18, 28, 38, 48)
WISDOM_FDI_LOWER: tuple[int, ...] = (38, 48)
WISDOM_FDI_UPPER: tuple[int, ...] = (18, 28)


def get_supported_fdi(jaw: str) -> tuple[int, ...]:
    """按颌位返回该颌 14 类 FDI（lower→SUPPORTED_FDI；upper→SUPPORTED_FDI_UPPER）。"""
    return SUPPORTED_FDI_UPPER if str(jaw).lower() == "upper" else SUPPORTED_FDI


def get_wisdom_fdi(jaw: str) -> tuple[int, ...]:
    """按颌位返回该颌智齿位（报告中只应出现本颌牙位）。"""
    return WISDOM_FDI_UPPER if str(jaw).lower() == "upper" else WISDOM_FDI_LOWER


class ToothState(str, Enum):
    """FDI 牙位级缺牙状态（计划书 §6.3 统一体系）。"""

    PRESENT = "PRESENT"                              # 确认存在
    MISSING = "MISSING"                              # 有充分证据支持缺失
    SUSPECTED_MISSING = "SUSPECTED_MISSING"          # 疑似缺失（先天倾向）
    UNDETERMINED = "UNDETERMINED"                    # 暂时无法确定
    OUT_OF_SCAN = "OUT_OF_SCAN"                      # 不在扫描/模型范围内
    IMPACTED_OR_UNERUPTED = "IMPACTED_OR_UNERUPTED"  # 阻生或尚未萌出
    UNSUPPORTED = "UNSUPPORTED"                      # 当前体系不支持（智齿等）


@dataclass(frozen=True)
class ToothEvidence:
    """单路证据（07 设计书 §2 / §4）。

    value 语义：0..1，**1=支持"该牙位有牙"**（对缺失类证据取反后登记，
    保证融合公式方向一致）。
    """

    kind: str        # instance/bone/arch_residual/sequence/restoration/impacted/fov/symmetry
    value: float
    source: str      # 产生该证据的代码路径/模型标识（RE0-MODEL-PRIORITY-001 要求可追溯）
    detail: str = ""  # 人读解释，进入分析报告

    def __post_init__(self) -> None:
        if not 0.0 <= float(self.value) <= 1.0:
            raise ValueError(f"evidence value 必须在 0..1：{self.kind}={self.value}")


@dataclass(frozen=True)
class ToothFinding:
    """单个牙位的分析结论（禁止只返回 MISSING 布尔——计划书 §6.4）。"""

    fdi: int
    state: ToothState
    confidence: float
    evidence: tuple[ToothEvidence, ...] = ()
    rationale: str = ""
    position_estimate: dict | None = None   # 缺牙时：{center_mm, arch_t, method, confidence}
    segmentation_ref: str | None = None     # 关联分割实例（仅辅助）

    def to_dict(self) -> dict:
        return {
            "fdi": self.fdi,
            "state": self.state.value,
            "confidence": round(float(self.confidence), 3),
            "evidence": [
                {"kind": e.kind, "value": round(e.value, 3),
                 "source": e.source, "detail": e.detail}
                for e in self.evidence
            ],
            "rationale": self.rationale,
            "position_estimate": self.position_estimate,
            "segmentation_ref": self.segmentation_ref,
        }
