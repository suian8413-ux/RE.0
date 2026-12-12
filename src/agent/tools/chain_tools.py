# -*- coding: utf-8 -*-
"""病例全链路工具（V6）：让中央 Agent 一条工具调用即拿到
「缺牙识别 → 可用跨度 → 修复几何规划 → 邻牙碰撞」的真实结果。

设计纪律（与 missing_tools / restoration_tools 一致）
----------------------------------------------------
1. 不复制业务逻辑：全部委托 ``src.services.dental_chain``；
2. 不绕过统一 Executor：本模块只产出 ``ToolSpec``；
3. 不篡改结论：证据不足时原样透传 UNDETERMINED 与 warnings；
4. 只读：复用已分割产物，不重跑模型、不写记录、不改产物；
5. 双入口一致：返回的 ``ui_link`` 指向与医生手工操作相同的 UI 页面。
"""
from __future__ import annotations

import json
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
from src.services.dental_chain import run_full_chain

_SAMPLE_ID_RE = __import__("re").compile(r"^[A-Za-z0-9._-]{1,80}$")

_JAW_ALIASES = {"lower": "lower", "upper": "upper",
                "mandibular": "lower", "maxillary": "upper"}


# ── 输出契约（M3-E/G8）──────────────────────────────────────────────
# 只声明工具**必然返回**的字段；可选明细（findings/timings 等）不设为必填。
# 声明后由 ToolExecutor 在返回前做结构校验：字段类型不符即判失败，
# 不允许把契约不符的结果当作成功返回。
_PIPELINE_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "jaw", "jaw_source", "tooth_count",
                 "missing_summary", "gaps", "restoration_plans",
                 "advisory_only"],
    "properties": {
        "sample_id": {"type": "string"},
        "jaw": {"type": "string"},
        "jaw_source": {"type": "string"},
        "mode": {"type": "string"},
        "tooth_count": {"type": "integer"},
        "missing_summary": {"type": "object"},
        "gaps": {"type": "array"},
        "restoration_plans": {"type": "array"},
        "collision_rate": {"type": ["number", "null"]},
        "timings": {"type": "object"},
        "ui_link": {"type": "string"},
        "advisory_only": {"type": "boolean"},
        "note": {"type": "string"},
        "warnings": {"type": "array", "items": {"type": "string"}},
        "findings": {"type": "array"},
    },
}


class CasePipelineArgs(BaseModel):
    sample_id: str = Field(description="样本目录名（分割产物已存在）")
    jaw: str = Field(default="auto",
                     description="牙弓：lower / upper / auto（auto=读 manifest.jaw）")
    include_findings: bool = Field(
        default=True, description="是否返回逐牙位证据（默认 true；false 只返回摘要）")


class DentalChainToolbox:
    """单工具：病例全链路检查（只读）。"""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self.root = Path(
            root_dir or Path(__file__).resolve().parents[3]).expanduser().resolve()

    def _sample_dir(self, sample_id: str) -> Path:
        if not _SAMPLE_ID_RE.match(sample_id) or sample_id in (".", ".."):
            raise ToolExecutionError("invalid_sample_id",
                                     f"非法 sample_id：{sample_id!r}")
        try:
            path = safe_join(self.root, f"output/{sample_id}")
        except IsolationError as exc:
            raise ToolExecutionError("path_escape", str(exc)) from exc
        if not path.is_dir():
            raise ToolExecutionError("sample_not_found",
                                     f"样本目录不存在：output/{sample_id}")
        return path

    def _manifest(self, sample_dir: Path) -> dict[str, Any]:
        path = sample_dir / "manifest.json"
        if not path.is_file():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _run(self, args: CasePipelineArgs) -> dict[str, Any]:
        sample_dir = self._sample_dir(args.sample_id)
        manifest = self._manifest(sample_dir)
        # M3-E/G9：颌位解析必须 fail-closed。
        # 旧实现「manifest 没有 jaw 就按下颌」会把「不知道」伪装成医学判断：
        # 上颌病例按 lower 跑，缺牙/跨度/修复建议整体错颌位，而报告里没有任何
        # 迹象。现在只接受两种真实来源（显式参数 / manifest 记录），都没有就
        # 明确报错交给调用方补参数。
        requested = str(args.jaw or "").strip().lower()
        jaw = _JAW_ALIASES.get(requested)
        jaw_source = "argument" if jaw else ""
        if jaw is None and requested not in ("", "auto"):
            raise ToolExecutionError(
                "invalid_arguments",
                f"jaw 必须是 lower/upper/auto（或 mandibular/maxillary），"
                f"得到 {args.jaw!r}")
        if jaw is None:
            from_manifest = str(manifest.get("jaw") or "").strip().lower()
            if from_manifest in ("lower", "upper"):
                jaw, jaw_source = from_manifest, "manifest"
        if jaw is None:
            raise ToolExecutionError(
                "jaw_unresolved",
                "该病例 manifest 未记录 jaw，且未显式指定颌位；"
                "缺牙/跨度/修复几何结论依赖颌位，请先说明是上颌(upper)还是"
                "下颌(lower)再重试（不会默认按下颌推断）")
        # 显式参数与病例记录冲突时不允许"以用户为准"：两者都声称是医学事实，
        # 静默选一个就会产出错颌位的整份结论。交给调用方先解决冲突。
        manifest_jaw = str(manifest.get("jaw") or "").strip().lower()
        if (jaw_source == "argument" and manifest_jaw in ("lower", "upper")
                and manifest_jaw != jaw):
            raise ToolExecutionError(
                "jaw_conflict",
                f"请求的颌位 {jaw} 与该病例 manifest 记录的 "
                f"{manifest_jaw} 不一致；请纠正病例记录或改用正确的颌位后重试")
        raw = (manifest.get("input") or {}).get("path") or None
        if raw and not Path(raw).is_file():
            raw = None

        report = run_full_chain(None, jaw_type=jaw,
                                product_dir=str(sample_dir),
                                sample_id=sample_dir.name,
                                raw_mesh_path=raw)
        if not report.get("ok"):
            raise ToolExecutionError(
                report.get("error_code") or "chain_failed",
                report.get("error_message") or "全链路分析失败")

        missing = report.get("missing") or {}
        restoration = report.get("restoration") or {}
        counts = ((missing.get("summary") or {}).get("state_counts") or {})
        gaps = []
        for fdi, span in sorted((missing.get("spans") or {}).items()):
            finding = next((f for f in (missing.get("findings") or [])
                            if str(f.get("fdi")) == str(fdi)), {})
            gaps.append({
                "fdi": int(fdi),
                "state": finding.get("state"),
                "span_state": span.get("state"),
                "available_mm": span.get("available_mm"),
                "expected_mm": span.get("expected_mm"),
                "ratio": span.get("ratio"),
                "neighbor_tilt_deg": span.get("neighbor_tilt_deg"),
            })
        plans = [{
            "fdi": p.get("fdi"),
            "prosthesis_type": p.get("prosthesis_type"),
            "recommendation": p.get("recommendation"),
            "crown_width_mm": (round(float(p["crown"]["axes"][0]) * 2, 2)
                               if p.get("crown") else None),
            "min_clearance_mm": p.get("min_clearance_mm"),
            "occlusal_clearance_mm": p.get("occlusal_clearance_mm"),
            "warnings": p.get("warnings") or [],
        } for p in (restoration.get("plans") or [])]

        out: dict[str, Any] = {
            "sample_id": report.get("sample_id"),
            "jaw": jaw,
            "jaw_source": jaw_source,
            "mode": report.get("mode"),
            "tooth_count": len(report.get("teeth") or []),
            "missing_summary": {
                "missing": counts.get("MISSING", 0),
                "suspected_missing": counts.get("SUSPECTED_MISSING", 0),
                "undetermined": counts.get("UNDETERMINED", 0),
                "out_of_scan": counts.get("OUT_OF_SCAN", 0),
                "present": counts.get("PRESENT", 0),
            },
            "gaps": gaps,
            "restoration_plans": plans,
            "collision_rate": restoration.get("collision_rate"),
            "timings": report.get("timings"),
            "ui_link": (f"/v5/pages/pipeline.html?sample={sample_dir.name}"
                        f"&auto=1&jaw={jaw}"),
            "advisory_only": True,
            "note": "修复建议为几何辅助规划，不构成临床诊断；"
                    "缺牙结论受口扫无骨内信息限制，证据不足时为 UNDETERMINED。",
            "warnings": report.get("warnings") or [],
        }
        if args.include_findings:
            out["findings"] = missing.get("findings") or []
        return out

    def specs(self) -> list[ToolSpec]:
        audit = {"domain": "dental_chain", "toolbox": "dental_chain"}
        return [
            ToolSpec(
                "dental_case_pipeline",
                "病例全链路检查（只读）：复用已分割产物，一次给出缺牙判断、"
                "近远中可用跨度、邻牙倾斜角、修复术式建议、虚拟冠位与邻牙碰撞；"
                "返回可直接打开的 UI 深链。不重跑模型、不写记录。",
                PermissionLevel.READ, CasePipelineArgs, self._run,
                timeout_s=120, tags=["dental", "read", "missing", "restoration"],
                version="1.1.0", idempotency="pure",
                # M3-E/G7：新牙科工具必须**显式**声明能力状态，不依赖
                # ToolSpec.status 的默认 AVAILABLE——否则「假 AVAILABLE」
                # 无法在代码评审中发现（G4 即此类问题的真实案例）。
                status=ToolStatus.AVAILABLE,
                status_reason="几何证据驱动；证据不足如实返回 UNDETERMINED；"
                              "修复建议为辅助规划、不构成临床诊断",
                side_effects=[],
                dependencies=["output/<sample>/tooth_*.stl",
                              "output/<sample>/manifest.json"],
                output_schema=_PIPELINE_OUTPUT,
                audit_metadata={**audit, "data_class": "case_pipeline"}),
        ]


def register_chain_tools(registry, root_dir: str | Path | None = None) -> DentalChainToolbox:
    """注册全链路工具；返回 toolbox 供测试复用。"""
    toolbox = DentalChainToolbox(root_dir)
    for spec in toolbox.specs():
        registry.register(spec)
    return toolbox
