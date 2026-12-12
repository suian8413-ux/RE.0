# -*- coding: utf-8 -*-
"""缺牙分析工具接入（RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001 Phase 2/5）。

把 ``src/missing``（七态决策引擎 + 几何证据 v1）包装成 ToolSpec：

  - missing_tooth_analysis  SAFE_ACTION✓  证据链缺牙分析（读分割产物 + 原始网格）

设计纪律与 imaging_tools.py 一致：

  1. **不复制业务逻辑**：决策表/弓匹配/骨证据全部委托 ``src/missing``；
  2. **不绕过统一 Executor**：本模块只产出 ``ToolSpec``；
  3. **不伪造能力边界**：v1 证据链限制（修复体/阻生检测器未接入）原样
     透传到 status_reason 与报告 warnings，UNDETERMINED 是诚实结论；
  4. **model_info 如实**：当前没有 trained 缺牙识别模型——分析由自研
     分割产物的几何证据驱动，model_info.model 保持 None。
"""
from __future__ import annotations

import json
import re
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

_SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")

_JAW_ALIASES = {"lower": "lower", "upper": "upper",
                "mandibular": "lower", "maxillary": "upper"}


class MissingToothAnalysisArgs(BaseModel):
    sample_id: str = Field(description="样本目录名（分割产物已存在）")
    jaw: str = Field(
        default="auto",
        description="牙弓：lower / upper / auto（auto=读 manifest.jaw）")
    save_report: bool = Field(
        default=True, description="是否把完整报告持久化到 output/<sample>/missing/")


# ── 输出契约 ────────────────────────────────────────────────────────

_MISSING_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "jaw", "findings", "summary", "advisory_only"],
    "properties": {
        "sample_id": {"type": "string"},
        "jaw": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["fdi", "state", "confidence"],
                "properties": {
                    "fdi": {"type": "integer"},
                    "state": {"type": "string"},
                    "confidence": {"type": "number"},
                    "rationale": {"type": "string"},
                    "position_estimate": {"type": ["object", "null"]},
                },
            },
        },
        "summary": {"type": "object"},
        "report_path": {"type": ["string", "null"]},
        "warnings": {"type": "array", "items": {"type": "string"}},
        "model_info": {"type": "object"},
        "advisory_only": {"type": "boolean"},
        "note": {"type": "string"},
    },
}


class MissingToothToolbox:
    """把缺牙分析引擎包装成 ToolSpec 并注册进既有 ToolRegistry。"""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self.root = Path(
            root_dir or Path(__file__).resolve().parents[3]).expanduser().resolve()

    # ── 基础设施 ─────────────────────────────────────────

    def _sample_id(self, sample_id: str) -> str:
        if not _SAMPLE_ID_RE.match(sample_id) or sample_id in (".", ".."):
            raise ToolExecutionError(
                "invalid_sample_id",
                f"非法 sample_id：{sample_id!r}；只允许字母数字 . _ -")
        return sample_id

    def _sample_dir(self, sample_id: str) -> Path:
        try:
            path = safe_join(self.root, f"output/{sample_id}")
        except IsolationError as exc:
            raise ToolExecutionError("path_escape", str(exc)) from exc
        if not path.is_dir():
            raise ToolExecutionError(
                "sample_not_found",
                f"样本目录不存在：output/{sample_id}")
        return path

    # ── 工具实现 ─────────────────────────────────────────

    def _missing_tooth_analysis(self, args: MissingToothAnalysisArgs) -> dict[str, Any]:
        from src.missing.pipeline import AnalysisInput, load_tooth_centroids, run_analysis, save_report

        sample_id = self._sample_id(args.sample_id)
        sample_dir = self._sample_dir(sample_id)
        manifest_path = sample_dir / "manifest.json"
        if not manifest_path.is_file():
            raise ToolExecutionError(
                "manifest_missing",
                f"sample_id={sample_id} 下没有 manifest.json；"
                "缺牙分析依赖真实分割产物（fdi 质心），请先完成分割并收集")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        jaw = _JAW_ALIASES.get(str(args.jaw).lower())
        if jaw is None and str(args.jaw).lower() == "auto":
            jaw = str(manifest.get("jaw") or "").lower() or None
            if jaw not in ("lower", "upper"):
                raise ToolExecutionError(
                    "jaw_unresolved",
                    "jaw=auto 但 manifest 未记录有效 jaw；请显式传入 lower/upper")
        if jaw not in ("lower", "upper"):
            raise ToolExecutionError(
                "invalid_arguments", f"jaw 必须是 lower/upper/auto，得到 {args.jaw!r}")

        centroids = load_tooth_centroids(str(sample_dir))
        raw_mesh_path = None
        input_ref = (manifest.get("input") or {}).get("path")
        if input_ref:
            candidate = Path(input_ref)
            if not candidate.is_absolute():
                candidate = self.root / input_ref
            if candidate.is_file():
                raw_mesh_path = str(candidate)

        inp = AnalysisInput(
            sample_id=sample_id,
            jaw=jaw,
            tooth_centroids=centroids,
            product_dir=str(sample_dir),
            product_manifest_sha=(manifest.get("input") or {}).get("sha256"),
            raw_mesh_path=raw_mesh_path,
        )
        report = run_analysis(inp)

        report_path = None
        if args.save_report:
            out_dir = sample_dir / "missing"
            report_path = str(save_report(report, out_dir))

        findings = report.get("findings") or []
        return {
            "sample_id": sample_id,
            "jaw": jaw,
            "findings": findings,
            "summary": report.get("summary") or {},
            "report_path": report_path,
            "warnings": report.get("warnings") or [],
            # M3-E：医学结论必须自带「辅助分析」标记。缺了这个字段，
            # 下游（Evaluator / 前端）无法区分「分析结论」与「诊断」，
            # 也无法在契约变化时 fail-closed。
            "advisory_only": True,
            "note": "七态缺牙结论基于自研分割产物与几何证据，"
                    "证据不足如实返回 UNDETERMINED；不构成临床诊断。",
            "model_info": {
                "engine": "src/missing 几何证据引擎 v1（八规则决策表）",
                "model": None,
                "source": "RE0_SELF_TRAINED_EVIDENCE",
                "note": "trained 缺牙识别模型未接入；结论基于自研分割产物"
                        "质心 + 邻间隙 + 嵴顶骨证据的确定性规则",
            },
        }

    # ── 注册 ─────────────────────────────────────────────

    def specs(self) -> list[ToolSpec]:
        audit = {"domain": "dental_missing", "toolbox": "missing_tooth"}
        return [
            ToolSpec(
                "missing_tooth_analysis",
                "对已分割样本执行缺牙分析（七态：PRESENT/MISSING/"
                "SUSPECTED_MISSING/UNDETERMINED/OUT_OF_SCAN/"
                "IMPACTED_OR_UNERUPTED/UNSUPPORTED）；依赖真实分割产物，"
                "不依赖 trained 缺牙模型；证据不足如实返回 UNDETERMINED",
                PermissionLevel.SAFE_ACTION, MissingToothAnalysisArgs,
                self._missing_tooth_analysis,
                requires_confirmation=True,
                timeout_s=120, tags=["missing", "analysis", "write"],
                version="1.1.0", idempotency="idempotent",
                # M3-E/G7：显式声明能力状态（不依赖默认值）。
                status=ToolStatus.AVAILABLE,
                status_reason="v1 几何证据引擎：修复体/阻生检测器未接入，"
                              "UNDETERMINED 占比预期偏高（诚实优先）",
                side_effects=["writes_missing_report"],
                dependencies=["manifest.json", "tooth_*.stl"],
                output_schema=_MISSING_OUTPUT,
                audit_metadata={**audit, "data_class": "analysis_report"}),
        ]


def register_missing_tools(registry, root_dir: str | Path | None = None) -> MissingToothToolbox:
    """注册缺牙分析工具；返回 toolbox 供测试复用。"""
    toolbox = MissingToothToolbox(root_dir)
    for spec in toolbox.specs():
        registry.register(spec)
    return toolbox
