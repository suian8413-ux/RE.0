# -*- coding: utf-8 -*-
"""预留能力契约注册（RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001 Phase 5）。

注册**尚未研发**的能力占位，状态如实 NOT_IMPLEMENTED：

  - dental_restoration  牙齿修复（冠桥/种植/修复体设计等，模型未研发）
  - cbct_reader         CBCT/DICOM 影像读取（系统当前输入为 OBJ/STL/PLY 网格）

铁律（任务书 §3.2/§9）：

  - 状态绝不允许显示为 AVAILABLE/READY——Executor 状态门禁会在执行前
    拒绝（tools/executor.py:129-139），handler 只是纵深防御；
  - 入参/出参契约按任务书 §9.1/§9.2 预留，未来模型接入时按此注册；
  - 不提供任何测试替身冒充真实模型。
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from src.agent.tools.protocol import PermissionLevel, ToolExecutionError, ToolStatus
from src.agent.tools.registry import ToolSpec


class DentalRestorationArgs(BaseModel):
    """牙齿修复预留契约（任务书 §9.2；字段随真实模型接入再冻结）。"""

    sample_id: str = Field(description="病例/样本目录名")
    target_fdi: list[int] = Field(
        default_factory=list, max_length=32,
        description="目标牙位（FDI 编号）")
    restoration_type: str = Field(
        default="unspecified",
        description="修复任务类型：filling/crown/bridge/implant/"
                    "prosthesis_design/unspecified")
    available_segmentation: bool = Field(
        default=False, description="是否有可用分割结果")
    defect_notes: str | None = Field(
        default=None, max_length=2000, description="缺损描述（人工输入）")


class CbctReaderArgs(BaseModel):
    """CBCT 读取预留契约（任务书 §8 优先级 3；当前无实现）。"""

    sample_id: str = Field(description="病例/样本目录名")
    file_path: str | None = Field(
        default=None, max_length=500,
        description="CBCT/DICOM 文件引用（当前系统无法解析）")


class _ReservedHandler:
    """占位 handler：正常情况下执行器状态门禁先行拒绝（纵深防御）。"""

    @staticmethod
    def _refuse(tool: str) -> dict:
        raise ToolExecutionError(
            "not_configured",
            f"{tool} 尚未接入真实模型/数据管线——本工具当前只是契约预留，"
            "不产生任何分析结果")

    def _dental_restoration(self, args: DentalRestorationArgs) -> dict:
        self._refuse("dental_restoration")

    def _cbct_reader(self, args: CbctReaderArgs) -> dict:
        self._refuse("cbct_reader")


def register_reserved_tools(registry) -> None:
    """注册预留能力契约（NOT_IMPLEMENTED，执行器会诚实拒绝）。"""
    handler = _ReservedHandler()
    audit = {"toolbox": "reserved"}
    registry.register(ToolSpec(
        "dental_restoration",
        "牙齿修复设计（龋损充填/缺失修复/牙冠/固定桥/种植/修复体三维设计）"
        "——预留契约，真实模型未研发",
        PermissionLevel.SAFE_ACTION, DentalRestorationArgs,
        handler._dental_restoration,
        timeout_s=300, tags=["restoration", "reserved"],
        version="0.0.0",
        status=ToolStatus.NOT_IMPLEMENTED,
        status_reason="修复方向模型未研发；业务边界已在契约中调查预留"
                      "（filling/crown/bridge/implant/prosthesis_design）；"
                      "接入前不返回任何修复结果",
        idempotency="unknown",
        side_effects=[], dependencies=[],
        audit_metadata={**audit, "data_class": "reserved"}))
    registry.register(ToolSpec(
        "cbct_reader",
        "读取 CBCT/DICOM 原始影像基础信息（方向/扫描范围/体素）——预留契约，"
        "当前系统影像输入为 OBJ/STL/PLY 网格",
        PermissionLevel.READ, CbctReaderArgs,
        handler._cbct_reader,
        timeout_s=60, tags=["cbct", "imaging", "reserved"],
        version="0.0.0",
        status=ToolStatus.NOT_IMPLEMENTED,
        status_reason="系统当前无 CBCT/DICOM 解析能力（审计 G7）；"
                      "缺牙/修复工具的原始影像引用按此契约预留",
        idempotency="pure",
        side_effects=[], dependencies=[],
        audit_metadata={**audit, "data_class": "reserved"}))
