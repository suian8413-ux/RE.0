# -*- coding: utf-8 -*-
"""修复体现状与补牙需求数据结构（RE0-DENTAL-FILLING-001 §2）。

设计红线（任务书 §四）：
  - 区分「修复体类型」（口腔现状）与「补牙需求状态」（临床工作流）——
    **检出充填体 ≠ 需要再次补牙**，两者独立建模；
  - 不把辅助识别包装成确定性诊断：所有非人工结论只到 SUSPECTED 层，
    CONFIRMED 必须来自医生确认（source=human）；
  - 充填体自动检测器**尚未研发**（口扫表面网格无材料/色泽信息），
    接口预留但状态如实 NOT_IMPLEMENTED——不允许规则占位冒充模型识别。

七类修复体类型对应任务书 §四.1 概念清单：原生牙体 / 充填体 / 牙冠 /
桥体 / 种植体 / 嵌体 / 其他修复体；+UNKNOWN（信息不足，不强行归类）。
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

__all__ = [
    "RestorationType",
    "NeedStatus",
    "RestorationEvidence",
    "RestorationRecord",
    "RESTORATION_SCHEMA_VERSION",
    "DETECTOR_STATUS",
]

RESTORATION_SCHEMA_VERSION = "1.0"

# 充填体检测器诚实状态：口扫网格上无成熟可用方案（Denti.AI 无 API、
# TotalSegmentator crown/bridge/implant 为 CBCT 类、表面网格无材质信息）。
# 现阶段证据只来自人工标注与上游导入；检测器研发为独立待办。
DETECTOR_STATUS = "NOT_IMPLEMENTED"


class RestorationType(str, Enum):
    """牙位修复体类型（口腔现状层）。"""

    NATURAL = "NATURAL"              # 原生牙体（无修复体证据）
    FILLING = "FILLING"              # 充填体（补牙材料）
    CROWN = "CROWN"                  # 牙冠
    BRIDGE = "BRIDGE"                # 桥体（固定桥组成部分）
    IMPLANT = "IMPLANT"              # 种植体
    INLAY_ONLAY = "INLAY_ONLAY"      # 嵌体/高嵌体
    OTHER = "OTHER"                  # 其他修复体
    UNKNOWN = "UNKNOWN"              # 信息不足（不强行归类）


class NeedStatus(str, Enum):
    """牙位补牙需求状态（临床工作流层；任务书 §四.2 五态）。"""

    NONE = "NONE"                        # 暂无修复需求证据
    SUSPECTED_NEED = "SUSPECTED_NEED"    # 疑似存在缺损或修复需求（待检查）
    CONFIRMED_NEED = "CONFIRMED_NEED"    # 已确认需要补牙（医生确认）
    TREATED = "TREATED"                  # 已完成补牙
    CANNOT_ASSESS = "CANNOT_ASSESS"      # 暂时无法判断（证据不足）


@dataclass(frozen=True)
class RestorationEvidence:
    """单路修复证据（与缺牙 ToothEvidence 同构，保证体系一致）。

    value 语义：0..1，1=支持"该牙位存在该修复体类型"。
    kind 取值：
      - human_annotation  人工标注（value=1.0，最高权威）
      - upstream_import   上游牙位图/PMS 导入（按来源可靠度给值）
      - detection_model   自动检测模型（**当前不可用**——DETECTOR_STATUS）
      - surface_geometry  表面几何线索（**当前不可用**，预留）
    """

    kind: str
    value: float
    source: str          # 产生者标识（可追溯）
    detail: str = ""

    def __post_init__(self) -> None:
        if not 0.0 <= float(self.value) <= 1.0:
            raise ValueError(f"evidence value 必须在 0..1：{self.kind}={self.value}")
        # 检测器未研发（DETECTOR_STATUS）——detection_model/surface_geometry
        # 证据在构造层直接拒绝：防止任何代码路径伪造"模型识别"证据。
        # 检测器落地时在此单点放开。
        if self.kind in ("detection_model", "surface_geometry"):
            raise ValueError(
                f"证据 kind={self.kind} 的检测器尚未研发"
                f"（DETECTOR_STATUS={DETECTOR_STATUS}）——禁止伪造检测证据")
        if self.kind not in ("human_annotation", "upstream_import",
                             "detection_model", "surface_geometry"):
            raise ValueError(f"非法证据 kind：{self.kind}")


# 人工可写的修复体类型（UNKNOWN 不允许人工直写为最终结论——应补证据）
HUMAN_WRITABLE_TYPES = frozenset(t.value for t in RestorationType
                                 if t is not RestorationType.UNKNOWN)
# 人工可写的需求状态（全部五态；CONFIRMED 必须 source=human）
HUMAN_WRITABLE_NEEDS = frozenset(t.value for t in NeedStatus)

# 常用充填材料词表（开放词表，记录用；不参与判定）
COMMON_MATERIALS = (
    "composite", "amalgam", "glass_ionomer", "compomer",
    "ceramic", "zirconia", "gold_alloy", "pmma", "unrecorded",
)


@dataclass(frozen=True)
class RestorationRecord:
    """单牙位修复现状+需求记录（版本链节点）。"""

    fdi: int
    restoration_type: str                 # RestorationType 值
    need_status: str                      # NeedStatus 值
    source: str                           # human / upstream_import / auto_import
    updated_at: str
    material: str = ""                    # 修复材料（自由文本/词表）
    surfaces: str = ""                    # 缺损/充填面位（如 MO/OD，自由文本）
    note: str = ""
    evidence: tuple[RestorationEvidence, ...] = ()
    supersede: str | None = None          # 被替代的版本标识

    def __post_init__(self) -> None:
        # FDI 牙位合法性（恒牙牙位空间：象限 1-4 × 牙位 1-8 → 11..48）；
        # fdi 由 API/工具层 int() 直转，无范围校验时 0/999 等垃圾牙位可入库
        if not (11 <= int(self.fdi) <= 48 and 1 <= self.fdi % 10 <= 8):
            raise ValueError(f"非法 FDI 牙位：{self.fdi}（应为 11-48，个位 1-8）")
        if self.restoration_type not in {t.value for t in RestorationType}:
            raise ValueError(f"非法修复体类型：{self.restoration_type}")
        if self.need_status not in {s.value for s in NeedStatus}:
            raise ValueError(f"非法需求状态：{self.need_status}")
        if self.source not in ("human", "upstream_import", "auto_import"):
            raise ValueError(f"非法 source：{self.source}")
        if len(self.material) > 60 or len(self.surfaces) > 60 or len(self.note) > 500:
            raise ValueError("material/surfaces/note 超长")
        # 铁律：CONFIRMED_NEED / TREATED 必须由人工（或医生复核的上游）写入
        if (self.need_status in (NeedStatus.CONFIRMED_NEED.value,
                                 NeedStatus.TREATED.value)
                and self.source not in ("human", "upstream_import")):
            raise ValueError(
                "CONFIRMED_NEED/TREATED 只允许人工（human）或医生复核的上游"
                "（upstream_import）写入——辅助识别不得直接确诊")

    def to_dict(self) -> dict:
        return {
            "fdi": self.fdi,
            "restoration_type": self.restoration_type,
            "need_status": self.need_status,
            "source": self.source,
            "updated_at": self.updated_at,
            "material": self.material,
            "surfaces": self.surfaces,
            "note": self.note,
            "evidence": [{"kind": e.kind, "value": e.value,
                          "source": e.source, "detail": e.detail}
                         for e in self.evidence],
            "supersede": self.supersede,
        }
