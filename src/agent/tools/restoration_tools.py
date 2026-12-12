# -*- coding: utf-8 -*-
"""修复管理工具接入（RE0-DENTAL-FILLING-001 §7 Agent 工具链）。

包装 ``src/restoration`` 成 ToolSpec（设计纪律与 missing_tools.py 一致）：

  - restoration_status    READ          修复现状/需求清单（只读）
  - restoration_record    SAFE_ACTION   牙位修复记录写入（需确认）
  - restoration_plan      SAFE_ACTION   修复方案记录单生成（需确认）

能力边界如实透传：
  - 充填体自动检测器未研发（DETECTOR_STATUS=NOT_IMPLEMENTED）——
    工具只管理**人工记录**与**方案汇编**，不产生任何"模型识别"结论；
  - 修复 CAD 设计未接入（商业 CAD 集成路线）——方案是记录单，
    不是可执行 CAD 指令。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.agent.tools.protocol import (
    PermissionLevel,
    ToolExecutionError,
    ToolStatus,
)
from src.agent.tools.registry import ToolSpec
from src.imaging.paths import IsolationError, safe_join
from src.restoration.plan import build_plan, build_restoration_report, save_json
from src.restoration.states import (
    COMMON_MATERIALS,
    DETECTOR_STATUS,
    HUMAN_WRITABLE_NEEDS,
    HUMAN_WRITABLE_TYPES,
    RestorationRecord,
)
from src.restoration.store import RestorationStore

_SAMPLE_ID_RE = __import__("re").compile(r"^[A-Za-z0-9._-]{1,80}$")


class RestorationStatusArgs(BaseModel):
    sample_id: str = Field(description="样本目录名")


class RestorationRecordArgs(BaseModel):
    sample_id: str = Field(description="样本目录名")
    fdi: int = Field(description="牙位（FDI 编号）")
    restoration_type: str = Field(
        description=f"修复体类型：{sorted(HUMAN_WRITABLE_TYPES)}")
    need_status: str = Field(
        description=f"补牙需求状态：{sorted(HUMAN_WRITABLE_NEEDS)}")
    material: str = Field(default="", max_length=60,
                          description=f"修复材料（常用：{COMMON_MATERIALS}）")
    surfaces: str = Field(default="", max_length=60,
                          description="面位（如 MO/OD/D，自由文本）")
    note: str = Field(default="", max_length=500, description="备注")


class RestorationPlanArgs(BaseModel):
    sample_id: str = Field(description="样本目录名")


# ── 输出契约（M3-E/G8）──────────────────────────────────────────────
# 三个修复工具此前都没有声明 output_schema；其中 record/plan 是「需确认」
# 工具，按 registry.contracts_complete() 的规则必须声明，否则输出契约
# 无法在 Executor 层被机器核对。
_RESTORATION_STATUS_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "capability", "version", "records", "needs",
                 "advisory_only"],
    "properties": {
        "schema_version": {"type": "string"},
        "sample_id": {"type": "string"},
        "capability": {"type": "object"},
        "generated_at": {"type": "string"},
        "version": {"type": "integer"},
        "records": {"type": "object"},
        "needs": {"type": "object"},
        "advisory_only": {"type": "boolean"},
        "note": {"type": "string"},
    },
}

_RESTORATION_RECORD_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "fdi", "version", "detector_status", "note"],
    "properties": {
        "sample_id": {"type": "string"},
        "fdi": {"type": "integer"},
        "restoration_type": {"type": "string"},
        "need_status": {"type": "string"},
        "version": {"type": "integer"},
        "detector_status": {"type": "string"},
        "note": {"type": "string"},
        "advisory_only": {"type": "boolean"},
    },
}

_RESTORATION_PLAN_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "plan_path", "plan_items", "check_items",
                 "treated_items", "advisory_only"],
    "properties": {
        "sample_id": {"type": "string"},
        "plan_path": {"type": "string"},
        "plan_items": {"type": "array"},
        "check_items": {"type": "array"},
        "treated_items": {"type": "array"},
        "advisory_only": {"type": "boolean"},
        "note": {"type": "string"},
    },
}


class RestorationToolbox:
    """修复管理工具组（记录+方案；不含检测与 CAD）。"""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self.root = Path(
            root_dir or Path(__file__).resolve().parents[3]).expanduser().resolve()

    def _sample_dir(self, sample_id: str) -> Path:
        if not _SAMPLE_ID_RE.match(sample_id) or sample_id in (".", ".."):
            raise ToolExecutionError("invalid_sample_id", f"非法 sample_id：{sample_id!r}")
        try:
            path = safe_join(self.root, f"output/{sample_id}")
        except IsolationError as exc:
            raise ToolExecutionError("path_escape", str(exc)) from exc
        if not path.is_dir():
            raise ToolExecutionError("sample_not_found", f"样本目录不存在：output/{sample_id}")
        return path

    def _store(self, sample_id: str) -> RestorationStore:
        return RestorationStore(self._sample_dir(sample_id) / "restoration")

    def _status(self, args: RestorationStatusArgs) -> dict[str, Any]:
        store = self._store(args.sample_id)
        report = build_restoration_report(args.sample_id)
        records = store.load()
        needs: dict[str, list[int]] = {}
        for fdi, rec in records.items():
            needs.setdefault(rec.need_status, []).append(fdi)
        report.update({
            "version": store.latest_version(),
            "records": {str(k): v.to_dict() for k, v in sorted(records.items())},
            "needs": {k: sorted(v) for k, v in sorted(needs.items())},
            "advisory_only": True,
            "note": "记录来自人工标注/上游导入；无自动检测或 CAD 设计结论，"
                    "不构成临床诊断。",
        })
        return report

    def _record(self, args: RestorationRecordArgs) -> dict[str, Any]:
        if args.restoration_type not in HUMAN_WRITABLE_TYPES:
            raise ToolExecutionError(
                "invalid_restoration_type",
                f"restoration_type 必须为 {sorted(HUMAN_WRITABLE_TYPES)} 之一")
        if args.need_status not in HUMAN_WRITABLE_NEEDS:
            raise ToolExecutionError(
                "invalid_need_status",
                f"need_status 必须为 {sorted(HUMAN_WRITABLE_NEEDS)} 之一")
        store = self._store(args.sample_id)
        try:
            version = store.human_upsert(
                args.fdi, args.restoration_type, args.need_status,
                material=args.material, surfaces=args.surfaces, note=args.note)
        except ValueError as exc:
            raise ToolExecutionError("invalid_record", str(exc)) from exc
        return {"sample_id": args.sample_id, "fdi": args.fdi,
                "restoration_type": args.restoration_type,
                "need_status": args.need_status,
                "version": version, "detector_status": DETECTOR_STATUS,
                "advisory_only": True,
                "note": "记录已版本化；CONFIRMED 层来自本次确认授权"}

    def _plan(self, args: RestorationPlanArgs) -> dict[str, Any]:
        store = self._store(args.sample_id)
        plan = build_plan(args.sample_id, store)
        if not plan["plan_items"]:
            raise ToolExecutionError(
                "no_confirmed_need",
                "无已确认（CONFIRMED_NEED）牙位——方案生成需要医生确认记录，"
                "不自动生成")
        out_dir = self._sample_dir(args.sample_id) / "restoration"
        path = save_json(plan, out_dir, "restoration_plan.json")
        return {"sample_id": args.sample_id, "plan_path": str(path),
                "plan_items": plan["plan_items"],
                "check_items": plan["check_items"],
                "treated_items": plan["treated_items"],
                "advisory_only": True,
                "note": "方案由医生确认记录汇编生成，不是 CAD 指令；"
                        "不构成临床诊断。"}

    def specs(self) -> list[ToolSpec]:
        audit = {"domain": "dental_restoration", "toolbox": "restoration"}
        return [
            ToolSpec(
                "restoration_status",
                "读取病例牙位修复现状与补牙需求清单（人工记录版本链，只读）",
                PermissionLevel.READ, RestorationStatusArgs, self._status,
                timeout_s=30, tags=["restoration", "read"],
                version="1.1.0", idempotency="pure",
                # M3-E/G7：显式声明能力状态（不依赖默认值）。
                status=ToolStatus.AVAILABLE,
                status_reason=f"充填体自动检测器未研发（{DETECTOR_STATUS}）；"
                              "本工具只读人工记录与方案，无模型识别结论",
                side_effects=[], dependencies=["output/<sample>/restoration/"],
                output_schema=_RESTORATION_STATUS_OUTPUT,
                audit_metadata={**audit, "data_class": "restoration_records"}),
            ToolSpec(
                "restoration_record",
                "写入牙位修复记录（现状类型+需求状态+材料/面位）——需医生确认；"
                "记录版本化且不可被自动覆盖",
                PermissionLevel.SAFE_ACTION, RestorationRecordArgs, self._record,
                requires_confirmation=True,
                timeout_s=30, tags=["restoration", "write"],
                version="1.1.0", idempotency="idempotent",
                # M3-E/G7/G8：显式状态 + 输出契约（需确认工具必须声明）。
                status=ToolStatus.AVAILABLE,
                status_reason="人工记录通道；辅助识别不直接确诊"
                              "（CONFIRMED/TREATED 需确认授权）",
                side_effects=["writes_restoration_record"],
                dependencies=["output/<sample>/restoration/"],
                output_schema=_RESTORATION_RECORD_OUTPUT,
                audit_metadata={**audit, "data_class": "restoration_records"}),
            ToolSpec(
                "restoration_plan",
                "由医生确认的修复需求生成修复方案记录单（落盘 "
                "restoration/restoration_plan.json，进入结果包；不是 CAD 指令）",
                PermissionLevel.SAFE_ACTION, RestorationPlanArgs, self._plan,
                requires_confirmation=True,
                timeout_s=30, tags=["restoration", "write", "plan"],
                version="1.1.0", idempotency="idempotent",
                # M3-E/G7/G8：显式状态 + 输出契约（需确认工具必须声明）。
                status=ToolStatus.AVAILABLE,
                status_reason="方案=确认记录的汇编；CAD 设计走商业集成路线",
                side_effects=["writes_restoration_plan"],
                dependencies=["output/<sample>/restoration/"],
                output_schema=_RESTORATION_PLAN_OUTPUT,
                audit_metadata={**audit, "data_class": "restoration_plan"}),
        ]


def register_restoration_tools(registry, root_dir: str | Path | None = None) -> RestorationToolbox:
    """注册修复管理工具；返回 toolbox 供测试复用。"""
    toolbox = RestorationToolbox(root_dir)
    for spec in toolbox.specs():
        registry.register(spec)
    return toolbox
