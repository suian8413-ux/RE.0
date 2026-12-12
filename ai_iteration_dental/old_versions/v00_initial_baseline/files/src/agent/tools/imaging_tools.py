# -*- coding: utf-8 -*-
"""M3-B2：医学影像工具接入（RE.0 Tool Registry 正式接入）。

设计原则（计划书 §4.4）：

  1. **不复制业务逻辑**：分割走既有 ``SegmentationBackend``，解析走
     ``src/imaging/inputs.validate_input``，QC 走 ``src/agent/qc.py``，
     manifest 走 ``src/imaging/manifest_adapter``。
  2. **不绕过统一 Executor**：本模块只产出 ``ToolSpec``；权限、确认票据、
     超时、审计、输出契约校验全部由 ``ToolExecutor`` 统一处理。
  3. **不拼接未经验证的路径**：所有客户端传入路径都经
     ``src/imaging/paths.safe_join`` 约束在 ``imaging_root`` 内。
  4. **不伪造成功**：任何契约/一致性/完整性异常都抛 ``ToolExecutionError``，
     由执行器转成 ``ok=False``。

工具清单（与 §4.4 候选的对应关系见 M3B_TOOL_SPEC_CONTRACT.md）：

  - validate_imaging_input   READ          输入文件校验（格式/存在/尺寸/几何）
  - collect_imaging_result   SAFE_ACTION✓  分割后处理：产物扫描→登记→QC→manifest
  - list_artifacts           READ          产物列表查询
  - get_artifact             READ          单产物元信息 + 文件存在性/哈希校验
  - get_qc_report            READ          持久化 QC 报告查询（四态不降级）
  - get_viewport_manifest    READ          后端生成的视口 manifest 读取
  - export_artifacts         SAFE_ACTION✓  artifact_id 粒度安全导出（zip）

``run_segmentation`` 已由 V4 注册（``project_tools.py``），本模块**不重复注册**；
``classify_jaw`` 与 ``inspect_imaging_file`` 分别与既有 ``detect_jaw`` /
``check_mesh`` 重复，按 §4.4 也不重复创建。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import zipfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

from src.agent.tools.protocol import PermissionLevel, ToolExecutionError
from src.agent.tools.registry import ToolRegistry, ToolSpec
from src.imaging.artifacts import ArtifactStore
from src.imaging.contracts import VIEWPORT_MANIFEST_REL
from src.imaging.inputs import validate_input
from src.imaging.manifest_adapter import validate_viewport_manifest
from src.imaging.paths import IsolationError, ensure_within, rel_to, safe_join

__all__ = [
    "ImagingToolbox",
    "register_imaging_tools",
    "VIEWPORT_MANIFEST_REL",
]

# 与 V4 `project_tools._SAMPLE_ID_RE` 保持同一约束口径
_SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_EXPORT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")

EXPORTS_DIR = "_exports"


# ── 参数模型 ────────────────────────────────────────────────────────

class ValidateImagingInputArgs(BaseModel):
    path: str = Field(description="相对 imaging_root 的输入网格路径（.obj/.stl/.ply）")
    max_mb: float = Field(default=512.0, gt=0, le=8192,
                          description="文件大小上限（MB）；超限判失败")


class CollectImagingResultArgs(BaseModel):
    sample_id: str = Field(description="已完成分割的病例/样本目录名")
    input_path: str | None = Field(
        default=None,
        description="可选：相对 imaging_root 的输入网格路径；提供后才执行 input QC")


class ListArtifactsArgs(BaseModel):
    sample_id: str | None = Field(default=None, description="按样本过滤；缺省查全部")
    kind: str | None = Field(default=None,
                             description="按产物类型过滤：tooth_stl / tooth_glb / manifest / qc")
    fdi_id: int | None = Field(
        default=None, ge=11, le=48,
        description="按牙位（FDI）过滤；仅在 sample_id 下有意义")
    limit: int = Field(default=200, ge=1, le=1000)
    offset: int = Field(default=0, ge=0,
                        description="跳过前 N 条；配合 total 实现翻页")


class GetArtifactArgs(BaseModel):
    artifact_id: str = Field(min_length=1, max_length=128)


class GetQcReportArgs(BaseModel):
    sample_id: str = Field(description="样本目录名")
    overall: str | None = Field(default=None,
                                description="按结论过滤：PASS / WARNING / FAIL / NOT_EVALUATED")


class VerifySampleArtifactsArgs(BaseModel):
    """G-3A 结果自检：磁盘级复核，不产任何新数据。"""
    sample_id: str = Field(description="已完成分割的病例/样本目录名")


class GetViewportManifestArgs(BaseModel):
    sample_id: str = Field(description="样本目录名")


class ExportArtifactsArgs(BaseModel):
    artifact_ids: list[str] = Field(default_factory=list, max_length=500,
                                    description="服务端登记的 artifact_id 列表")
    sample_id: str | None = Field(
        default=None,
        description="按样本导出该样本全部已登记产物（与 artifact_ids 二选一）")
    dest_name: str | None = Field(
        default=None, max_length=80,
        description="zip 文件名（仅字母数字 . _ -，自动补 .zip）；不接受目录")

    @model_validator(mode="after")
    def _need_target(self):
        if not self.artifact_ids and not self.sample_id:
            raise ValueError("必须提供 artifact_ids 或 sample_id 之一")
        return self


# ── 输出契约（§4.3 output_schema） ──────────────────────────────────

_VALIDATE_OUTPUT = {
    "type": "object",
    "required": ["ok", "rel_path", "format", "size_bytes", "sha256"],
    "properties": {
        "ok": {"type": "boolean"},
        "rel_path": {"type": "string"},
        "format": {"type": "string"},
        "size_bytes": {"type": "integer"},
        "sha256": {"type": "string"},
        "vertices": {"type": ["integer", "null"]},
        "faces": {"type": ["integer", "null"]},
        "extents": {"type": "array"},
    },
}

_COLLECT_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "status", "artifact_count", "qc",
                 "viewport_manifest"],
    "properties": {
        "sample_id": {"type": "string"},
        "status": {"type": "string"},
        "artifact_count": {"type": "integer"},
        "artifacts": {"type": "array"},
        "qc": {"type": "object"},
        "viewport_manifest": {"type": "object"},
        "consistency": {"type": "object"},
        "diagnostics": {"type": "array"},
    },
}

_LIST_OUTPUT = {
    "type": "object",
    "required": ["count", "total", "artifacts"],
    "properties": {
        "count": {"type": "integer"},
        "total": {"type": "integer"},
        "limit": {"type": "integer"},
        "offset": {"type": "integer"},
        "has_more": {"type": "boolean"},
        "artifacts": {"type": "array"},
    },
}

_GET_ARTIFACT_OUTPUT = {
    "type": "object",
    "required": ["artifact", "file_exists", "sha256_matches"],
    "properties": {
        "artifact": {"type": "object"},
        "file_exists": {"type": "boolean"},
        "sha256_matches": {"type": "boolean"},
    },
}

_VERIFY_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "ok", "teeth_in_manifest", "pairs_complete",
                 "consistency_ok"],
    "properties": {
        "sample_id": {"type": "string"},
        "ok": {"type": "boolean"},
        "teeth_in_manifest": {"type": "integer"},
        "fdi_ids": {"type": "array"},
        "pairs_complete": {"type": "boolean"},
        "stl_missing": {"type": "array"},
        "glb_missing": {"type": "array"},
        "stl_invalid": {"type": "array"},
        "glb_invalid": {"type": "array"},
        "consistency_ok": {"type": "boolean"},
        "consistency": {"type": "object"},
        "tooth_count_note": {"type": ["string", "null"]},
        "problems": {"type": "array"},
    },
}

_QC_OUTPUT = {
    "type": "object",
    "required": ["sample_id", "overall", "count", "reports"],
    "properties": {
        "sample_id": {"type": "string"},
        "overall": {"type": "string"},
        "count": {"type": "integer"},
        "reports": {"type": "array"},
        "types": {"type": "object"},
    },
}

_MANIFEST_OUTPUT = {
    "type": "object",
    "required": ["schema", "sample_id", "object_count", "manifest"],
    "properties": {
        "schema": {"type": "string"},
        "sample_id": {"type": "string"},
        "object_count": {"type": "integer"},
        "manifest": {"type": "object"},
        "validation_issues": {"type": "array"},
    },
}

_EXPORT_OUTPUT = {
    "type": "object",
    "required": ["zip_rel_path", "zip_sha256", "size_bytes", "count"],
    "properties": {
        "zip_rel_path": {"type": "string"},
        "zip_sha256": {"type": "string"},
        "size_bytes": {"type": "integer"},
        "count": {"type": "integer"},
        "items": {"type": "array"},
    },
}


# ── 工具实现 ────────────────────────────────────────────────────────

class ImagingToolbox:
    """把医学影像能力包装成 ToolSpec 并注册进既有 ToolRegistry。"""

    def __init__(self, root_dir: str | Path | None = None,
                 *, db_path: str | Path | None = None,
                 sample_kind: str = "synthetic") -> None:
        self.root = Path(
            root_dir or Path(__file__).resolve().parents[3]).expanduser().resolve()
        self.db_path = Path(
            db_path or self.root / "artifacts" / "artifact_registry.sqlite3"
        ).expanduser().resolve()
        self.sample_kind = sample_kind
        self._store: ArtifactStore | None = None

    # ── 基础设施 ─────────────────────────────────────────

    @property
    def store(self) -> ArtifactStore:
        if self._store is None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._store = ArtifactStore(self.db_path)
        return self._store

    def _sample_id(self, sample_id: str) -> str:
        if not _SAMPLE_ID_RE.match(sample_id) or sample_id in (".", ".."):
            raise ToolExecutionError(
                "invalid_sample_id",
                f"非法 sample_id：{sample_id!r}；只允许字母数字 . _ -")
        return sample_id

    def _resolve(self, rel: str, *, must_exist: bool = True) -> Path:
        try:
            path = safe_join(self.root, rel)
        except IsolationError as exc:
            raise ToolExecutionError("path_escape", str(exc)) from exc
        if must_exist and not path.exists():
            raise ToolExecutionError("not_found", f"路径不存在：{rel}")
        return path

    def _sample_dir(self, sample_id: str) -> Path:
        try:
            return safe_join(self.root, f"output/{self._sample_id(sample_id)}")
        except IsolationError as exc:
            raise ToolExecutionError("path_escape", str(exc)) from exc

    def _record_by_id(self, artifact_id: str) -> dict[str, Any]:
        row = self.store.get_artifact(artifact_id)
        if row is None:
            raise ToolExecutionError(
                "artifact_not_found", f"未登记的 artifact_id：{artifact_id}")
        return row

    # ── READ ─────────────────────────────────────────────

    def _validate_imaging_input(self, args: ValidateImagingInputArgs) -> dict[str, Any]:
        target = self._resolve(args.path)
        size_mb = target.stat().st_size / (1024 * 1024)
        if size_mb > args.max_mb:
            raise ToolExecutionError(
                "file_too_large",
                f"文件 {size_mb:.1f} MB 超过上限 {args.max_mb} MB")
        descriptor = validate_input(args.path, self.root)
        payload = descriptor.to_dict()
        if not descriptor.ok:
            raise ToolExecutionError(
                descriptor.error_code or "invalid_input",
                descriptor.detail or "输入校验失败")
        payload["max_mb"] = args.max_mb
        return payload

    def _collect_imaging_result(self, args: CollectImagingResultArgs) -> dict[str, Any]:
        sample_id = self._sample_id(args.sample_id)
        sample_dir = self._sample_dir(sample_id)
        if not (sample_dir / "manifest.json").is_file():
            raise ToolExecutionError(
                "manifest_missing",
                f"sample_id={sample_id} 下没有 manifest.json；"
                "请先执行 run_segmentation 并确认其真实成功")

        input_abs: Path | None = None
        if args.input_path:
            input_abs = self._resolve(args.input_path)

        from src.imaging.adapter import ImagingAdapter, ImagingAdapterError
        from src.imaging.contracts import artifact_file_url

        # M4-C：生产路径必须按 artifact_id 签受控端点。默认的
        # ``default_url_builder`` 指向 /m2-assets/，那是隔离服务器才有的路由，
        # 主服务上签出来的每一个 URL 都是 404（G0 已实测）。
        adapter = ImagingAdapter(
            self.root, self.db_path, sample_kind=self.sample_kind,
            url_from_artifact=lambda a: artifact_file_url(a.artifact_id))
        try:
            result = adapter.process_sample(sample_id, input_abs)
        except ImagingAdapterError as exc:
            raise ToolExecutionError("imaging_adapter_error", str(exc)) from exc

        if result.status != "success":
            raise ToolExecutionError(
                "imaging_result_incomplete",
                "；".join(result.diagnostics[:5]) or "适配层判定结果不完整")

        # M4-A3：viewport manifest 已由 adapter.persist_result 在**落库之前**
        # 写好（文件先于库）。这里不再重复写盘，只确认它确实存在。
        manifest_path = sample_dir / VIEWPORT_MANIFEST_REL
        if not manifest_path.is_file():
            raise ToolExecutionError(
                "viewport_manifest_missing",
                f"适配层返回成功但 {VIEWPORT_MANIFEST_REL} 未落盘，拒绝登记")

        artifacts = [
            {
                "artifact_id": a.artifact_id, "kind": a.kind, "fdi_id": a.fdi_id,
                "format": a.format, "rel_path": a.rel_path,
                "size_bytes": a.size_bytes, "sha256": a.sha256,
            }
            for a in result.artifacts
        ]
        viewport = result.viewport_manifest or {}
        return {
            "sample_id": sample_id,
            "status": result.status,
            "sample_kind": result.sample_kind,
            "jaw": result.jaw,
            "mode": result.mode,
            "warnings": list(result.warnings),
            "artifact_count": len(artifacts),
            "artifacts": artifacts,
            "qc": {
                "overall": ((viewport.get("qc_summary") or {}).get("overall")
                            or "NOT_EVALUATED"),
                "types": ((viewport.get("qc_summary") or {}).get("types") or {}),
            },
            "viewport_manifest": {
                "schema": viewport.get("schema"),
                "object_count": len(viewport.get("objects") or []),
                "manifest_rel_path": f"output/{sample_id}/{VIEWPORT_MANIFEST_REL}",
                "validation_issues": list(viewport.get("validation_issues") or []),
            },
            "consistency": result.consistency,
            "diagnostics": list(result.diagnostics),
        }

    def _list_artifacts(self, args: ListArtifactsArgs) -> dict[str, Any]:
        sample_id = self._sample_id(args.sample_id) if args.sample_id else None
        if args.fdi_id is not None:
            # 参数层的 ge/le 只是粗筛；智齿与非法牙位由契约层拒绝，
            # 免得「18 号牙查到空」被误读成「这颗牙没分割」。
            from src.imaging.fdi import FDIError, validate_fdi
            try:
                validate_fdi(int(args.fdi_id))
            except FDIError as exc:
                raise ToolExecutionError("invalid_fdi", str(exc)) from exc
        rows, total = self.store.query_artifacts(
            sample_id=sample_id, kind=args.kind, fdi_id=args.fdi_id,
            limit=args.limit, offset=args.offset)
        return {
            "count": len(rows),
            "total": total,
            "limit": args.limit,
            "offset": args.offset,
            "has_more": args.offset + len(rows) < total,
            "artifacts": rows,
        }

    def _get_artifact(self, args: GetArtifactArgs) -> dict[str, Any]:
        row = self._record_by_id(args.artifact_id)
        rel = str(row.get("rel_path") or "")
        try:
            path = safe_join(self.root, rel)
        except IsolationError as exc:
            # rel 来自产物库记录，不是用户输入：这里越界说明「数据被污染」，
            # 报 path_escape 会误导成用户传了恶意路径。
            raise ToolExecutionError(
                "artifact_record_invalid",
                f"artifact {args.artifact_id} 的登记路径非法（数据不一致）：{rel}"
            ) from exc
        if not path.is_file():
            # 记录指向不存在的文件 = 数据不一致，不能当成功返回
            raise ToolExecutionError(
                "artifact_file_missing",
                f"artifact {args.artifact_id} 登记的文件不存在：{rel}")
        actual = _sha256(path)
        if actual != str(row.get("sha256")):
            raise ToolExecutionError(
                "artifact_integrity_mismatch",
                f"artifact {args.artifact_id} 的 SHA-256 与登记值不一致")
        return {
            "artifact": row,
            "file_exists": True,
            "sha256_matches": True,
            "size_bytes_actual": path.stat().st_size,
        }

    def _get_qc_report(self, args: GetQcReportArgs) -> dict[str, Any]:
        from src.imaging.qc_adapter import qc_summary
        from src.imaging.contracts import QCReportRecord

        sample_id = self._sample_id(args.sample_id)
        rows = self.store.qc_reports(sample_id)
        if args.overall:
            rows = [r for r in rows if str(r.get("overall")) == args.overall]
        if not rows:
            return {
                "sample_id": sample_id, "overall": "NOT_EVALUATED",
                "count": 0, "reports": [], "types": {},
            }
        records = [_to_record(r) for r in rows]
        summary = qc_summary(records)
        return {
            "sample_id": sample_id,
            "overall": summary["overall"],
            "count": len(rows),
            "reports": [r.to_dict() for r in records],
            "types": summary.get("types") or {},
        }

    def _get_viewport_manifest(self, args: GetViewportManifestArgs) -> dict[str, Any]:
        import json

        sample_id = self._sample_id(args.sample_id)
        rel = f"output/{sample_id}/{VIEWPORT_MANIFEST_REL}"
        path = self._resolve(rel)
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise ToolExecutionError(
                "viewport_manifest_invalid", f"无法解析 {rel}：{exc}") from exc
        issues = validate_viewport_manifest(manifest)
        if issues:
            raise ToolExecutionError(
                "viewport_manifest_invalid",
                "；".join(issues[:5]))
        return {
            "schema": manifest.get("schema"),
            "sample_id": sample_id,
            "object_count": len(manifest.get("objects") or []),
            "manifest": manifest,
            "validation_issues": [],
            "rel_path": rel,
        }

    # ── G-3A 结果自检（READ）：磁盘级复核，只读不写 ────────────────

    # 乳牙/混合牙列在此不做医学判断——只按恒牙 FDI 范围核对编号合法性，
    # 牙数合理性只作为「提示」而非「失败」：医学正确性不由程序断言。
    _TOOTH_COUNT_NOTE = {
        "lower": "下颌恒牙常见 12-16 颗（含第三磨牙变异）",
        "upper": "上颌恒牙常见 14-16 颗（含第三磨牙变异）",
    }

    @staticmethod
    def _stl_structure_ok(path: Path) -> bool:
        """二进制 STL：84B 头 + 50B/面；文本 STL 带 facet 即认可。"""
        size = path.stat().st_size
        if size < 84:
            return False
        with open(path, "rb") as f:
            head = f.read(200)
        if head[:5].lower() == b"solid" and b"facet" in head:
            return True
        import struct as _struct
        ntri = _struct.unpack("<I", head[80:84])[0]
        return 84 + 50 * ntri == size

    def _verify_sample_artifacts(
            self, args: VerifySampleArtifactsArgs) -> dict[str, Any]:
        sample_id = self._sample_id(args.sample_id)
        sample_dir = self._sample_dir(sample_id)
        manifest_path = sample_dir / "manifest.json"
        if not manifest_path.is_file():
            raise ToolExecutionError(
                "manifest_missing",
                f"sample_id={sample_id} 下没有 manifest.json；"
                "没有可复核的分割结果，请先执行 run_segmentation")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise ToolExecutionError(
                "manifest_invalid", f"manifest.json 解析失败：{exc}") from exc

        fdi_ids = [str(t) for t in (manifest.get("fdi_ids") or [])]
        problems: list[str] = []

        stl_missing: list[str] = []
        glb_missing: list[str] = []
        stl_invalid: list[str] = []
        glb_invalid: list[str] = []
        for tid in fdi_ids:
            stl = sample_dir / f"tooth_{tid}.stl"
            glb = sample_dir / f"tooth_{tid}.glb"
            if not stl.is_file():
                stl_missing.append(stl.name)
            elif not self._stl_structure_ok(stl):
                stl_invalid.append(stl.name)
            if not glb.is_file():
                glb_missing.append(glb.name)
            else:
                with open(glb, "rb") as f:
                    if f.read(4) != b"glTF":
                        glb_invalid.append(glb.name)

        pairs_complete = not (stl_missing or glb_missing
                              or stl_invalid or glb_invalid)
        if stl_missing or glb_missing:
            problems.append(
                f"产物文件缺失：STL×{len(stl_missing)} GLB×{len(glb_missing)}")
        if stl_invalid or glb_invalid:
            problems.append(
                f"产物文件结构非法：STL×{len(stl_invalid)} GLB×{len(glb_invalid)}")

        consistency = self.store.verify_consistency(self.root, sample_id)
        consistency_ok = bool(consistency.ok)
        if not consistency_ok:
            if consistency.missing_files:
                problems.append(
                    f"登记记录指向不存在的文件 ×{len(consistency.missing_files)}")
            if consistency.hash_mismatch:
                problems.append(
                    f"SHA-256 与登记值不一致 ×{len(consistency.hash_mismatch)}")
            if consistency.unregistered_files:
                problems.append(
                    f"磁盘存在未登记产物 ×{len(consistency.unregistered_files)}")

        if not fdi_ids:
            problems.append("manifest 未列出任何 FDI 编号")
        if (manifest.get("status") or "") != "success":
            problems.append(
                f"manifest.status={manifest.get('status')!r}（非 success）")

        tooth_count_note = None
        teeth = len(fdi_ids)
        jaw = str(manifest.get("jaw") or "")
        expected = self._TOOTH_COUNT_NOTE.get(jaw)
        if expected and teeth and not 11 <= teeth <= 16:
            # 只提示不失败：牙数异常需人工/医学判断，程序不下医学结论
            tooth_count_note = (
                f"分割出 {teeth} 颗牙。{expected}；当前数目在常见范围之外，"
                "建议人工核对三维结果（牙数异常可能源于网格缺失或分割误差）")
        elif expected:
            tooth_count_note = f"分割出 {teeth} 颗牙（{expected}范围内）"

        ok = pairs_complete and consistency_ok and not problems
        return {
            "sample_id": sample_id,
            "ok": ok,
            "teeth_in_manifest": teeth,
            "fdi_ids": fdi_ids,
            "jaw": jaw or None,
            "pairs_complete": pairs_complete,
            "stl_missing": stl_missing,
            "glb_missing": glb_missing,
            "stl_invalid": stl_invalid,
            "glb_invalid": glb_invalid,
            "consistency_ok": consistency_ok,
            "consistency": consistency.to_dict(),
            "tooth_count_note": tooth_count_note,
            "problems": problems,
        }

    # ── SAFE_ACTION ──────────────────────────────────────

    def _export_artifacts(self, args: ExportArtifactsArgs) -> dict[str, Any]:
        requested = list(args.artifact_ids)
        if not requested and args.sample_id:
            sample_id = self._sample_id(args.sample_id)
            rows = self.store.records(sample_id)
            requested = [str(r.get("artifact_id")) for r in rows
                         if r.get("artifact_id")]
            if not requested:
                raise ToolExecutionError(
                    "nothing_to_export",
                    f"sample_id={sample_id} 还没有已登记产物；"
                    "请先执行 collect_imaging_result")
        exported: list[dict[str, Any]] = []
        seen: set[str] = set()
        for artifact_id in requested:
            if artifact_id in seen:
                continue
            seen.add(artifact_id)
            row = self._record_by_id(artifact_id)
            rel = str(row.get("rel_path") or "")
            try:
                path = safe_join(self.root, rel)
                ensure_within(self.root, path)
            except IsolationError as exc:
                raise ToolExecutionError(
                    "artifact_record_invalid",
                    f"artifact {artifact_id} 的登记路径非法（数据不一致）：{rel}"
                ) from exc
            if not path.is_file():
                raise ToolExecutionError(
                    "artifact_file_missing",
                    f"artifact {artifact_id} 登记的文件不存在：{rel}")
            actual = _sha256(path)
            if actual != str(row.get("sha256")):
                raise ToolExecutionError(
                    "artifact_integrity_mismatch",
                    f"artifact {artifact_id} 的 SHA-256 与登记值不一致")
            exported.append({
                "artifact_id": artifact_id, "rel_path": rel,
                "kind": row.get("kind"), "fdi_id": row.get("fdi_id"),
                "sha256": actual, "size_bytes": path.stat().st_size,
                "_abs": path,
            })
        if not exported:
            raise ToolExecutionError("nothing_to_export", "没有可导出的产物")

        name = (args.dest_name or f"artifacts_{time.strftime('%Y%m%d_%H%M%S')}")
        if not _EXPORT_NAME_RE.match(name):
            raise ToolExecutionError(
                "invalid_dest_name",
                "dest_name 只允许字母数字 . _ -（1-80 字符），不接受目录")
        if not name.lower().endswith(".zip"):
            name += ".zip"
        export_dir = safe_join(self.root, f"output/{EXPORTS_DIR}")
        export_dir.mkdir(parents=True, exist_ok=True)
        zip_path = ensure_within(self.root, export_dir / name)
        if zip_path.exists():
            if args.dest_name:
                # 用户点名要的文件名：不擅自改名，明确拒绝
                raise ToolExecutionError(
                    "export_exists",
                    f"导出文件已存在，拒绝覆盖：{rel_to(self.root, zip_path)}")
            # 自动命名用的是秒级时间戳，同一秒内再次导出会撞名。
            # 导出本身是非幂等操作（用户要的就是一份新文件），
            # 因此自增序号：既不覆盖已有文件，也不让用户白跑一次。
            stem = zip_path.stem
            for index in range(2, 100):
                candidate = ensure_within(
                    self.root, export_dir / f"{stem}_{index}.zip")
                if not candidate.exists():
                    zip_path = candidate
                    break
            else:
                raise ToolExecutionError(
                    "export_exists", "同名导出文件过多，请稍后重试")

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in exported:
                arcname = Path(str(item["rel_path"])).name
                if str(item["kind"]) == "tooth_glb":
                    arcname = f"glb/{arcname}"
                elif str(item["kind"]) == "tooth_stl":
                    arcname = f"stl/{arcname}"
                archive.write(item.pop("_abs"), arcname=arcname)

        return {
            "zip_rel_path": rel_to(self.root, zip_path),
            "zip_sha256": _sha256(zip_path),
            "size_bytes": zip_path.stat().st_size,
            "count": len(exported),
            "items": exported,
        }

    # ── 注册 ─────────────────────────────────────────────

    def specs(self) -> list[ToolSpec]:
        audit = {"domain": "medical_imaging", "module": "src/imaging"}
        return [
            ToolSpec(
                "validate_imaging_input",
                "校验医学影像输入文件：路径根约束、格式白名单(.obj/.stl/.ply)、"
                "大小上限、真实网格解析（顶点/面片/包围盒）与 SHA-256",
                PermissionLevel.READ, ValidateImagingInputArgs,
                self._validate_imaging_input,
                timeout_s=120, tags=["imaging", "read", "validate"],
                version="1.0.0", idempotency="pure",
                side_effects=[], dependencies=[],
                output_schema=_VALIDATE_OUTPUT,
                audit_metadata={**audit, "data_class": "mesh"}),
            ToolSpec(
                "collect_imaging_result",
                "分割后处理：扫描 output/<sample_id> 真实产物→登记 Artifact→"
                "四类 QC→生成并持久化 viewport manifest（不重跑分割）",
                PermissionLevel.SAFE_ACTION, CollectImagingResultArgs,
                self._collect_imaging_result,
                requires_confirmation=True,
                timeout_s=300, tags=["imaging", "write", "artifact", "qc"],
                version="1.0.0", idempotency="idempotent",
                side_effects=["writes_artifact_registry",
                              "writes_viewport_manifest"],
                dependencies=["manifest.json", "tooth_*.stl", "tooth_*.glb"],
                output_schema=_COLLECT_OUTPUT,
                audit_metadata={**audit, "data_class": "artifact_metadata"}),
            ToolSpec(
                "list_artifacts",
                "查询已登记的医学影像产物（可按 sample_id / kind 过滤）",
                PermissionLevel.READ, ListArtifactsArgs,
                self._list_artifacts,
                timeout_s=60, tags=["imaging", "read", "artifact"],
                version="1.0.0", idempotency="pure",
                side_effects=[], dependencies=[],
                output_schema=_LIST_OUTPUT,
                audit_metadata={**audit, "data_class": "artifact_metadata"}),
            ToolSpec(
                "get_artifact",
                "查询单个产物元信息，并校验文件存在性与 SHA-256 一致性",
                PermissionLevel.READ, GetArtifactArgs,
                self._get_artifact,
                timeout_s=60, tags=["imaging", "read", "artifact"],
                version="1.0.0", idempotency="pure",
                side_effects=[], dependencies=[],
                output_schema=_GET_ARTIFACT_OUTPUT,
                audit_metadata={**audit, "data_class": "artifact_metadata"}),
            ToolSpec(
                "get_qc_report",
                "查询持久化 QC 报告（input/result/output/task 四类，四态不降级）",
                PermissionLevel.READ, GetQcReportArgs,
                self._get_qc_report,
                timeout_s=60, tags=["imaging", "read", "qc"],
                version="1.0.0", idempotency="pure",
                side_effects=[], dependencies=[],
                output_schema=_QC_OUTPUT,
                audit_metadata={**audit, "data_class": "qc_report"}),
            ToolSpec(
                "get_viewport_manifest",
                "读取后端生成的 re0.viewport.manifest/v1 并按契约校验",
                PermissionLevel.READ, GetViewportManifestArgs,
                self._get_viewport_manifest,
                timeout_s=60, tags=["imaging", "read", "manifest"],
                version="1.0.0", idempotency="pure",
                side_effects=[], dependencies=["collect_imaging_result"],
                output_schema=_MANIFEST_OUTPUT,
                audit_metadata={**audit, "data_class": "manifest"}),
            ToolSpec(
                "verify_sample_artifacts",
                "分割结果自检（只读）：manifest FDI 与磁盘 STL/GLB 成对核验、"
                "STL 结构与 GLB magic 校验、登记库双向一致性（含 SHA-256）、"
                "牙数合理性提示。发现任何不完整即 ok=false 并列出问题清单。"
                "本工具不做医学判断，牙数异常只提示人工核对",
                PermissionLevel.READ, VerifySampleArtifactsArgs,
                self._verify_sample_artifacts,
                timeout_s=120, tags=["imaging", "read", "verify", "qc"],
                version="1.0.0", idempotency="pure",
                side_effects=[],
                dependencies=["manifest.json", "artifact_registry"],
                output_schema=_VERIFY_OUTPUT,
                audit_metadata={**audit, "data_class": "artifact_metadata"}),
            ToolSpec(
                "export_artifacts",
                "按 artifact_id 安全导出产物为 zip：路径根约束 + SHA-256 校验，"
                "不接受客户端目录，拒绝覆盖已有导出",
                PermissionLevel.SAFE_ACTION, ExportArtifactsArgs,
                self._export_artifacts,
                requires_confirmation=True,
                timeout_s=300, tags=["imaging", "write", "artifact", "export"],
                version="1.0.0", idempotency="non_idempotent",
                side_effects=["writes_export_zip"],
                dependencies=["artifact_registry"],
                output_schema=_EXPORT_OUTPUT,
                audit_metadata={**audit, "data_class": "artifact_binary"}),
        ]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _to_record(row: dict[str, Any]):
    """把 ArtifactStore 的行还原成 QCReportRecord（供 qc_summary 复用）。"""
    import json

    from src.imaging.contracts import QCReportRecord

    payload: dict[str, Any] = {}
    raw = row.get("payload_json")
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            payload = parsed if isinstance(parsed, dict) else {"value": parsed}
        except Exception:  # noqa: BLE001 — 解析失败保留原文，不伪造结构
            payload = {"unparsed": raw}
    elif isinstance(raw, dict):
        payload = raw
    return QCReportRecord(
        report_id=str(row.get("report_id", "")),
        sample_id=str(row.get("sample_id", "")),
        qc_type=str(row.get("qc_type", "")),
        overall=str(row.get("overall", "NOT_EVALUATED")),
        payload=payload,
        created_at=str(row.get("created_at", "")),
    )


def register_imaging_tools(registry: ToolRegistry,
                           root_dir: str | Path | None = None,
                           *, db_path: str | Path | None = None,
                           sample_kind: str = "synthetic") -> ImagingToolbox:
    """把医学影像工具注册进既有注册表；重复调用安全（已注册则跳过）。"""
    toolbox = ImagingToolbox(root_dir, db_path=db_path, sample_kind=sample_kind)
    existing = set(registry.names())
    for spec in toolbox.specs():
        if spec.name in existing:
            continue
        registry.register(spec)
    return toolbox
