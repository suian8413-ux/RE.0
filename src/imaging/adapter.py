"""医学影像适配层编排（纯库，无工具注册 / 无 HTTP / 无授权旁路）。

流程：输入校验 → 读取 V4 Manifest（唯一事实源）→ 扫描产物 →
      Artifact 登记 → 双向一致性 → 四类 QC → viewport manifest 生成。

失败不伪造成功：任何契约问题都写入 ImagingResult.diagnostics 并把 status 置 failed。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from .artifacts import ArtifactStore, scan_sample
from .contracts import ImagingResult
from .inputs import validate_input
from .manifest_adapter import build_viewport_manifest, validate_viewport_manifest
from .paths import IsolationError, safe_join
from .qc_adapter import assert_no_downgrade, qc_summary, run_all_qc


class ImagingAdapterError(RuntimeError):
    """契约级错误（路径越界 / schema 损坏）。"""


def default_url_builder(rel_path: str) -> str:
    """后端给定的 URL：映射到隔离测试资产目录中的副本。

    生产环境应由 Artifact 服务签发 URL，本函数只用于 M2-B 隔离测试。
    """
    p = Path(rel_path)
    return f"/m2-assets/{p.parent.name}_{p.name}"


class ImagingAdapter:
    def __init__(self, root: str | Path, db_path: str | Path,
                 *, url_builder: Callable[[str], str] | None = None,
                 sample_kind: str = "synthetic"):
        self.root = Path(root).expanduser().resolve()
        self.sample_kind = sample_kind
        self.url_builder = url_builder or default_url_builder
        self.store = ArtifactStore(db_path)

    def validate(self, input_rel: str) -> dict[str, Any]:
        return validate_input(input_rel, self.root).to_dict()

    def process_sample(self, sample_id: str,
                       input_path: str | Path | None = None) -> ImagingResult:
        diagnostics: list[str] = []
        try:
            sample_dir = safe_join(self.root, f"output/{sample_id}")
        except IsolationError as exc:
            raise ImagingAdapterError(str(exc)) from exc

        manifest_path = sample_dir / "manifest.json"
        if not sample_dir.is_dir() or not manifest_path.is_file():
            return ImagingResult(
                sample_id=sample_id, status="failed", sample_kind=self.sample_kind,
                diagnostics=[f"产物目录或 manifest.json 缺失：{sample_dir}"])

        from src.agent.schemas import Manifest  # V4 只读复用

        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = Manifest.model_validate(data)
        except Exception as exc:  # noqa: BLE001
            return ImagingResult(
                sample_id=sample_id, status="failed", sample_kind=self.sample_kind,
                diagnostics=[f"manifest 无法按 V4 schema 解析：{exc}"])

        if manifest.status != "success":
            diagnostics.append(
                f"manifest.status={manifest.status}（失败任务不得记录为成功）")

        artifacts = scan_sample(sample_dir, self.root, self.url_builder)
        self.store.register(artifacts)

        consistency = self.store.verify_consistency(self.root, sample_id)
        if not consistency.ok:
            diagnostics.append(f"产物/记录一致性异常：{json.dumps(consistency.to_dict(), ensure_ascii=False)}")

        qc_records = []
        if input_path is not None:
            qc_records = run_all_qc(input_path, sample_id, self.root)
            for rec in qc_records:
                self.store.save_qc(rec)
            violations = assert_no_downgrade(qc_records)
            diagnostics.extend(violations)
        else:
            diagnostics.append("input_qc 未执行：未提供 input_path")

        summary = qc_summary(qc_records)
        viewport = build_viewport_manifest(
            manifest, artifacts,
            url_builder=self.url_builder,
            sample_kind=self.sample_kind,
            qc_summary=summary,
        )
        for issue in viewport.get("validation_issues", []):
            diagnostics.append(f"viewport manifest: {issue}")
        problems = validate_viewport_manifest(viewport)
        diagnostics.extend(problems)

        if viewport["qc_summary"]["overall"] in ("WARNING", "FAIL"):
            diagnostics.append(
                f"QC 结论如实保留：{viewport['qc_summary']['overall']}（不得改为 PASS；"
                "QC PASS 也不等于医学诊断正确）")

        # status 表示「适配处理是否契约完整」，不代表分割质量或医学正确性
        blocking = [d for d in diagnostics
                    if d.startswith("viewport manifest:")
                    or "一致性异常" in d
                    or "manifest.status" in d
                    or "overall 却是 PASS" in d
                    or "不一致" in d
                    or problems.count(d) > 0]
        status = "failed" if blocking else "success"

        return ImagingResult(
            sample_id=sample_id, status=status,
            jaw=manifest.jaw, mode=manifest.mode,
            warnings=list(manifest.warnings), sample_kind=self.sample_kind,
            artifacts=artifacts, qc_reports=qc_records,
            viewport_manifest=viewport, consistency=consistency.to_dict(),
            diagnostics=diagnostics,
        )
