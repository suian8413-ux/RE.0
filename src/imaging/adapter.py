"""医学影像适配层编排（纯库，无工具注册 / 无 HTTP / 无授权旁路）。

M4-A3 把写序列拆成两段（ADR-003）：

    prepare_sample()   只读：读 V4 Manifest（唯一事实源）→ 扫描产物 →
                       QC 计算 → 构建 viewport manifest，**不写任何文件或数据库**
    persist_result()   先写文件（agent/viewport_manifest.json），再写库
                       （samples → artifacts → qc_reports）
    process_sample()   兼容入口 = prepare + persist + 双向一致性校验

为什么文件先于库：进程在两步之间崩溃时，磁盘上有完整产物、库里缺索引，
`reconcile()` 能补登记；反过来（库里有记录、磁盘没文件）无法自愈，
只能报错。

失败不伪造成功：任何契约问题都写入 ImagingResult.diagnostics 并把 status 置 failed。
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

from .artifacts import ArtifactStore, sample_from_manifest, scan_sample
from .contracts import VIEWPORT_MANIFEST_REL, Artifact, ImagingResult
from .inputs import validate_input
from .manifest_adapter import build_viewport_manifest, validate_viewport_manifest
from .paths import IsolationError, safe_join
from .qc_adapter import assert_no_downgrade, qc_summary, run_all_qc, run_partial_qc


class ImagingAdapterError(RuntimeError):
    """契约级错误（路径越界 / schema 损坏）。"""


def default_url_builder(rel_path: str) -> str:
    """**仅供 M2 隔离测试**：把产物映射到隔离服务器的 ``/m2-assets/`` 目录。

    生产路径不得使用本函数：``/m2-assets/`` 只在 ``m2_isolated/serve_m2.py``
    里存在，主服务没有该路由，签出去的 URL 全是死链（M4-C 已实测确认）。
    生产请给 ``ImagingAdapter`` 传 ``url_from_artifact``，签
    ``/api/v5/artifacts/<aid>/file`` 受控端点。
    """
    p = Path(rel_path)
    return f"/m2-assets/{p.parent.name}_{p.name}"


class ImagingAdapter:
    def __init__(self, root: str | Path, db_path: str | Path,
                 *, url_builder: Callable[[str], str] | None = None,
                 url_from_artifact: Callable[[Artifact], str] | None = None,
                 sample_kind: str = "synthetic"):
        self.root = Path(root).expanduser().resolve()
        self.sample_kind = sample_kind
        self.url_builder = url_builder or default_url_builder
        self.url_from_artifact = url_from_artifact
        self.store = ArtifactStore(db_path)

    def validate(self, input_rel: str) -> dict[str, Any]:
        return validate_input(input_rel, self.root).to_dict()

    # ------------------------------------------------------------------
    # 阶段一：只读计算
    # ------------------------------------------------------------------

    def prepare_sample(self, sample_id: str,
                       input_path: str | Path | None = None) -> ImagingResult:
        """扫描 + 计算，**不落盘、不落库**。可安全用于预览或试算。"""
        diagnostics: list[str] = []
        try:
            sample_dir = safe_join(self.root, f"output/{sample_id}")
        except IsolationError as exc:
            raise ImagingAdapterError(str(exc)) from exc

        manifest_path = sample_dir / "manifest.json"
        if not sample_dir.is_dir() or not manifest_path.is_file():
            return ImagingResult(
                sample_id=sample_id, status="failed",
                sample_kind=self.sample_kind,
                diagnostics=[f"产物目录或 manifest.json 缺失：{sample_dir}"])

        from src.agent.schemas import Manifest  # V4 只读复用

        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = Manifest.model_validate(data)
        except Exception as exc:  # noqa: BLE001
            return ImagingResult(
                sample_id=sample_id, status="failed",
                sample_kind=self.sample_kind,
                diagnostics=[f"manifest 无法按 V4 schema 解析：{exc}"])

        if manifest.status != "success":
            diagnostics.append(
                f"manifest.status={manifest.status}（失败任务不得记录为成功）")

        artifacts = scan_sample(
            sample_dir, self.root,
            None if self.url_from_artifact else self.url_builder)
        if self.url_from_artifact is not None:
            # ``url_hint`` 会写进派生库并被接口读出来。若这里仍留着
            # ``/m2-assets/...``，接口就会把死链交给前端，等于「后端给了 URL
            # 但那个 URL 不存在」。所以 hint 也换成同一套受控地址。
            artifacts = [replace(a, url_hint=self.url_from_artifact(a))
                         for a in artifacts]

        qc_records = []
        if input_path is not None:
            qc_records = run_all_qc(input_path, sample_id, self.root)
            violations = assert_no_downgrade(qc_records)
            diagnostics.extend(violations)
        else:
            # M5-C 新-01：不再整体跳过。result/output/task 只依赖磁盘
            # 产物与 manifest，照常评估；input 记一条带原因的
            # NOT_EVALUATED——「没跑」和「评估过但不通过」必须可区分。
            qc_records = run_partial_qc(sample_id, self.root)
            diagnostics.append(
                "input QC 未执行（未提供 input_path），已记 NOT_EVALUATED；"
                "result/output/task 三类照常评估")

        summary = qc_summary(qc_records)
        viewport = build_viewport_manifest(
            manifest, artifacts,
            url_builder=self.url_builder,
            url_from_artifact=self.url_from_artifact,
            sample_kind=self.sample_kind,
            qc_summary=summary,
        )
        for issue in viewport.get("validation_issues", []):
            diagnostics.append(f"viewport manifest: {issue}")
        problems = validate_viewport_manifest(viewport)
        diagnostics.extend(problems)

        if viewport["qc_summary"]["overall"] in ("WARNING", "FAIL"):
            diagnostics.append(
                f"QC 结论如实保留：{viewport['qc_summary']['overall']}"
                "（不得改为 PASS；QC PASS 也不等于医学诊断正确）")

        # status 表示「适配处理是否契约完整」，不代表分割质量或医学正确性
        blocking = [d for d in diagnostics
                    if d.startswith("viewport manifest:")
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
            viewport_manifest=viewport, consistency={},
            diagnostics=diagnostics,
        )

    # ------------------------------------------------------------------
    # 阶段二：落盘 + 落库（文件先于库）
    # ------------------------------------------------------------------

    def persist_result(self, result: ImagingResult) -> dict[str, Any]:
        """先写 viewport manifest 文件，再写派生库。

        顺序不可颠倒：崩溃点落在「文件有、库无」时 reconcile 能补；
        落在「库有、文件无」时只能报错。
        """
        if result.viewport_manifest is None:
            raise ImagingAdapterError(
                f"样本 {result.sample_id} 没有 viewport manifest，拒绝落库")

        try:
            sample_dir = safe_join(self.root, f"output/{result.sample_id}")
        except IsolationError as exc:
            raise ImagingAdapterError(str(exc)) from exc

        manifest_path = sample_dir / VIEWPORT_MANIFEST_REL
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(result.viewport_manifest, ensure_ascii=False, indent=2),
            encoding="utf-8")

        self.store.register(result.artifacts)
        for record in result.qc_reports:
            self.store.save_qc(record)

        sample = sample_from_manifest(sample_dir, self.root,
                                     sample_kind=self.sample_kind)
        if sample is not None:
            # result.status 可能因 viewport/qc 问题为 failed，
            # 覆盖 manifest 自报的乐观状态
            if result.status == "failed":
                sample.status = "failed"
            self.store.upsert_sample(sample)

        return {
            "sample_id": result.sample_id,
            "viewport_manifest": str(manifest_path),
            "viewport_manifest_rel": f"output/{result.sample_id}/"
                                     f"{VIEWPORT_MANIFEST_REL}",
            "artifact_count": len(result.artifacts),
            "qc_count": len(result.qc_reports),
        }

    # ------------------------------------------------------------------
    # 兼容入口
    # ------------------------------------------------------------------

    def process_sample(self, sample_id: str,
                       input_path: str | Path | None = None) -> ImagingResult:
        """prepare → persist → 双向一致性校验。行为与 M3 版本一致。"""
        result = self.prepare_sample(sample_id, input_path)
        if result.viewport_manifest is None:
            # 目录或 manifest 缺失：没有任何可落的东西
            return result

        self.persist_result(result)

        consistency = self.store.verify_consistency(self.root, sample_id)
        result.consistency = consistency.to_dict()
        if not consistency.ok:
            result.diagnostics.append(
                "产物/记录一致性异常："
                + json.dumps(consistency.to_dict(), ensure_ascii=False))
            result.status = "failed"
            self.store.set_sample_status(sample_id, "failed")
        return result
