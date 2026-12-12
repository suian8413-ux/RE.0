"""RE.0 项目工具：给 Agent/VLM 调用的受控文件与流程操作。

工具分三类（共 11 个，以 `build_registry()` 为准）：
  READ          list_samples / get_sample_info / get_metrics /
                get_render_summary / detect_jaw / explain_fdi / search_docs
  SAFE_ACTION   run_segmentation / render_sample / prepare_report /
                export_report
  DANGEROUS     不注册（删除、重训、改配置等）

统一通过 ToolRegistry 调用，带参数校验、权限与审计。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.agent.io.audit import AuditLogger
from src.agent.security.path_guard import ALLOWED_SUFFIXES
from src.agent.tools.registry import (
    PermissionLevel,
    ToolExecutionError,
    ToolRegistry,
    ToolSpec,
)


# ══════════════════════════════════════════════════════════
#  参数模型
# ══════════════════════════════════════════════════════════

class ListSamplesArgs(BaseModel):
    limit: int = Field(20, ge=1, le=500)
    offset: int = Field(0, ge=0)


class SampleArgs(BaseModel):
    sample_id: str


class TaskQueryArgs(BaseModel):
    status: str = ""
    sample_id: str = ""
    limit: int = 10


class MetricsArgs(BaseModel):
    sample_id: str
    tooth_id: int | None = Field(None, ge=11, le=48)


class DetectJawArgs(BaseModel):
    input_path: str


class MeshCheckArgs(BaseModel):
    input_path: str


class RunSegmentationArgs(BaseModel):
    input_path: str
    jaw: Literal["lower", "upper", "auto"] = "auto"
    mode: Literal["auto", "cut", "no_cut"] = "auto"
    output_dir: str | None = None
    overwrite: bool = False


class RenderSampleArgs(BaseModel):
    sample_id: str
    force: bool = False
    size: int = Field(512, ge=256, le=1024)


class ExportReportArgs(BaseModel):
    sample_id: str
    include_renders: bool = True


class ExplainFdiArgs(BaseModel):
    tooth_id: int = Field(ge=11, le=48)


class SearchDocsArgs(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(5, ge=1, le=20)
    rebuild: bool = False


# ══════════════════════════════════════════════════════════
#  工具实现
# ══════════════════════════════════════════════════════════

_SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# 允许的输入扩展名只有一处定义（path_guard.ALLOWED_SUFFIXES）：
# 扩展名与内容校验必须成对演进，两处各写一份必然漂移。
# 这里保留旧名字是为了 TD-17「各入口三格式统一」的断言仍能生效。
_ALLOWED_INPUT_SUFFIXES = set(ALLOWED_SUFFIXES)

_FDI_POSITION_NAMES = {
    1: "中切牙", 2: "侧切牙", 3: "尖牙",
    4: "第一前磨牙", 5: "第二前磨牙",
    6: "第一磨牙", 7: "第二磨牙", 8: "第三磨牙/智齿",
}
_FDI_ARCH = {1: "upper", 2: "upper", 3: "lower", 4: "lower"}
_FDI_SIDE = {1: "right", 2: "left", 3: "left", 4: "right"}


class ProjectToolbox:
    """绑定项目根/输出根/渲染环境的一组工具。"""

    def __init__(self, root_dir: str | Path | None = None,
                 output_root: str | Path | None = None,
                 agent_python: str | Path | None = None) -> None:
        self.root_dir = Path(
            root_dir or Path(__file__).resolve().parents[3]).resolve()
        self.output_root = Path(
            output_root or self.root_dir / "output").resolve()
        default_python = os.environ.get(
            "RE0_AGENT_PYTHON",
            r"D:\RE.0_agent\.venv\Scripts\python.exe")
        self.agent_python = Path(agent_python or default_python)
        self._jaw_classifier = None
        self._retriever = None
        self._input_policy_cache = None
        self.registry = ToolRegistry(
            audit_logger=AuditLogger(self.output_root))
        self._register_tools()

    # ── 基础设施 ─────────────────────────────────────────

    def _register_tools(self) -> None:
        add = self.registry.register
        add(ToolSpec(
            "list_samples", "列出 output/ 下的病例及牙数/检测结果",
            PermissionLevel.READ, ListSamplesArgs, self._list_samples,
            tags=["project", "read"]))
        add(ToolSpec(
            "get_sample_info", "读取病例 manifest：jaw/mode/detected/teeth/warnings（含网格路径）",
            PermissionLevel.READ, SampleArgs, self._get_sample_info,
            tags=["project", "read"]))
        add(ToolSpec(
            "get_metrics", "读取 agent/metrics.json（整体或单牙指标）",
            PermissionLevel.READ, MetricsArgs, self._get_metrics,
            tags=["qc", "read"]))
        add(ToolSpec(
            "get_render_summary", "读取 agent/render_summary.json（拼图与问题牙）",
            PermissionLevel.READ, SampleArgs, self._get_render_summary,
            tags=["qc", "read"]))
        add(ToolSpec(
            "detect_jaw",
            "自动判断输入网格是上颌还是下颌（input_path 必填=网格文件真实路径；"
            "病例未提供路径时先调 get_sample_info/list_samples 获取，禁止传空字符串）",
            PermissionLevel.READ, DetectJawArgs, self._detect_jaw,
            tags=["mode", "read"]))
        add(ToolSpec(
            "check_mesh",
            "网格完整性检查：可解析/非空/面片数/尺度（程序化，不做医学判断）",
            PermissionLevel.READ, MeshCheckArgs, self._check_mesh,
            tags=["qc", "read"]))
        add(ToolSpec(
            "explain_fdi", "解释 FDI 牙位：象限、牙名、是否在当前模型类别内",
            PermissionLevel.READ, ExplainFdiArgs, self._explain_fdi,
            tags=["knowledge", "read"]))
        add(ToolSpec(
            "search_docs", "项目文档 BM25 检索（带 path/heading/lines 引用）",
            PermissionLevel.READ, SearchDocsArgs, self._search_docs,
            tags=["knowledge", "read"]))
        add(ToolSpec(
            "run_quality_control",
            "程序化质检：结果/输出/任务三类检查，PASS/WARNING/FAIL 四态",
            PermissionLevel.READ, SampleArgs, self._run_quality_control,
            tags=["qc", "read"]))
        add(ToolSpec(
            "query_task_history",
            "查询真实任务记录（状态/病例过滤，来自 tasks.jsonl）",
            PermissionLevel.READ, TaskQueryArgs, self._query_task_history,
            tags=["project", "read"]))
        add(ToolSpec(
            "run_segmentation",
            "对病例执行牙齿分割（本系统核心能力，已接入 UNet3D 真实模型，"
            "输入 .obj/.stl/.ply 网格）：jaw=lower/upper/auto 指定上/下颌，"
            "mode=auto/cut/no_cut；input_path 必填=网格文件真实路径，"
            "病例未提供路径时先调 get_sample_info/list_samples 获取，"
            "禁止传空字符串。用户说“分割/切分/识别牙齿/分牙”时选本工具",
            PermissionLevel.SAFE_ACTION, RunSegmentationArgs,
            self._run_segmentation, requires_confirmation=True,
            # V4.3.1：真实分割在 CPU/GPU 争用下可能超过 5 分钟；
            # 默认 15 分钟，可用 RE0_SEG_TIMEOUT 覆盖。
            timeout_s=float(os.environ.get("RE0_SEG_TIMEOUT", "900")),
            tags=["segmentation", "write"]))
        add(ToolSpec(
            "render_sample", "调用 pyvista 渲染病例多视图与拼图",
            PermissionLevel.SAFE_ACTION, RenderSampleArgs,
            self._render_sample, requires_confirmation=True,
            timeout_s=600, tags=["render", "write"]))
        add(ToolSpec(
            "prepare_report",
            "生成/读取病例三视图总览与指标报告（不渲单牙多视图）",
            PermissionLevel.SAFE_ACTION, SampleArgs, self._prepare_report,
            # M5-C R-M4A-05：可能启动渲染子进程并写入 agent/，
            # 与 render_sample 同类工作，必须经用户确认。
            requires_confirmation=True, timeout_s=300,
            tags=["report", "render", "write"]))
        add(ToolSpec(
            "export_report", "把 manifest/metrics/renders 打包为 zip",
            PermissionLevel.SAFE_ACTION, ExportReportArgs,
            self._export_report,
            # R-M4A-05：每次调用生成新 zip（时间戳命名，非幂等），
            # 属有副作用动作，经确认后执行。
            requires_confirmation=True, timeout_s=120,
            tags=["report", "write"]))

    def _validate_sample_id(self, sample_id: str) -> str:
        if not _SAMPLE_ID_RE.match(sample_id) or sample_id in (".", ".."):
            raise ToolExecutionError(
                "invalid_sample_id",
                f"非法 sample_id：{sample_id!r}；只允许字母数字 . _ -")
        return sample_id

    def _sample_dir(self, sample_id: str) -> Path:
        sample_id = self._validate_sample_id(sample_id)
        candidate = (self.output_root / sample_id).resolve()
        if not candidate.is_relative_to(self.output_root):
            raise ToolExecutionError(
                "invalid_sample_id", "sample_id 越出 output 目录")
        if not candidate.is_dir():
            raise ToolExecutionError(
                "sample_not_found", f"病例不存在：{sample_id}")
        return candidate

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ToolExecutionError(
                "invalid_json", f"JSON 解析失败：{path}：{exc}") from exc

    def _validate_input_path(self, input_path: str) -> Path:
        """Agent 侧输入校验（M4-A5 / R-M3B-09）。

        这一层只做**早期反馈**，不承担安全职责：真正的约束在
        qc.run_input_qc / jaw_classifier / SegmentationBackend 的读取
        边界上执行，换任何入口都绕不过去。这里提前拦一次是为了让模型
        立刻拿到结构化错误码，而不是等到深层才失败。

        策略固定为「项目根 + RE0_INPUT_ROOTS」，不读 RE0_ALLOW_OUTSIDE_INPUT：
        那个开关是给 CLI 用的，Agent 不吃它。
        """
        from src.agent.security.path_guard import (
            PathGuardError, resolve_input)
        try:
            verified = resolve_input(
                input_path, policy=self.input_policy(), base=self.root_dir)
        except PathGuardError as exc:
            raise ToolExecutionError(exc.code, exc.message) from exc
        return verified.path

    def input_policy(self):
        """本工具实例的读取策略（三个影像工具共用同一份）。"""
        from src.agent.security.path_guard import InputPolicy
        if self._input_policy_cache is None:
            self._input_policy_cache = InputPolicy.for_project(
                self.root_dir, label="agent-tools")
        return self._input_policy_cache

    # ── READ ─────────────────────────────────────────────

    def _list_samples(self, args: ListSamplesArgs) -> dict[str, Any]:
        if not self.output_root.is_dir():
            return {"samples": [], "total": 0}
        rows: list[dict[str, Any]] = []
        for directory in self.output_root.iterdir():
            if not directory.is_dir() or directory.name.startswith("."):
                continue
            if directory.name in {"_agent", "_reports", "cut_preview"}:
                continue
            manifest_path = directory / "manifest.json"
            tooth_count = len(list(directory.glob("tooth_*.stl")))
            if not manifest_path.is_file() and tooth_count == 0:
                continue
            manifest = None
            if manifest_path.is_file():
                try:
                    manifest = self._read_json(manifest_path)
                except ToolExecutionError:
                    manifest = None
            rows.append({
                "sample_id": directory.name,
                "jaw": (manifest or {}).get("jaw"),
                "mode": (manifest or {}).get("mode"),
                "detected_jaw": ((manifest or {}).get("detected") or {}).get("jaw"),
                "tooth_count": tooth_count,
                "has_manifest": manifest_path.is_file(),
                "has_metrics": (directory / "agent" / "metrics.json").is_file(),
                "has_renders": (directory / "agent" / "render_summary.json").is_file(),
                "mtime": directory.stat().st_mtime,
            })
        rows.sort(key=lambda item: item["mtime"], reverse=True)
        total = len(rows)
        subset = rows[args.offset: args.offset + args.limit]
        for row in subset:
            row.pop("mtime", None)
        return {"samples": subset, "total": total}

    def _get_sample_info(self, args: SampleArgs) -> dict[str, Any]:
        sample_dir = self._sample_dir(args.sample_id)
        manifest_path = sample_dir / "manifest.json"
        tooth_count = len(list(sample_dir.glob("tooth_*.stl")))
        if not manifest_path.is_file():
            return {
                "sample_id": args.sample_id,
                "sample_dir": str(sample_dir),
                "manifest": None,
                "tooth_count": tooth_count,
                "warnings": ["manifest_missing"],
            }
        manifest = self._read_json(manifest_path)
        return {
            "sample_id": args.sample_id,
            "sample_dir": str(sample_dir),
            "manifest": manifest,
            "tooth_count": tooth_count,
            "has_metrics": (sample_dir / "agent" / "metrics.json").is_file(),
            "has_renders": (sample_dir / "agent" / "render_summary.json").is_file(),
        }

    def _get_metrics(self, args: MetricsArgs) -> dict[str, Any]:
        sample_dir = self._sample_dir(args.sample_id)
        metrics_path = sample_dir / "agent" / "metrics.json"
        if not metrics_path.is_file():
            return {
                "sample_id": args.sample_id,
                "available": False,
                "message": "agent/metrics.json 不存在；先运行 render_sample",
            }
        payload = self._read_json(metrics_path)
        if args.tooth_id is None:
            return {
                "sample_id": args.sample_id,
                "available": True,
                "metrics": payload,
            }
        for tooth in payload.get("teeth", []):
            if int(tooth.get("fdi_id", -1)) == args.tooth_id:
                return {
                    "sample_id": args.sample_id,
                    "available": True,
                    "tooth": tooth,
                    "summary": payload.get("summary"),
                }
        raise ToolExecutionError(
            "tooth_not_found",
            f"metrics 中没有 FDI {args.tooth_id}")

    def _get_render_summary(self, args: SampleArgs) -> dict[str, Any]:
        sample_dir = self._sample_dir(args.sample_id)
        summary_path = sample_dir / "agent" / "render_summary.json"
        if not summary_path.is_file():
            return {
                "sample_id": args.sample_id,
                "available": False,
                "message": "agent/render_summary.json 不存在；先运行 render_sample",
            }
        return {
            "sample_id": args.sample_id,
            "available": True,
            "summary": self._read_json(summary_path),
        }

    def _run_quality_control(self, args: SampleArgs) -> dict[str, Any]:
        """V3.0 阶段四：程序化质检（B 结果/C 输出/D 任务三类）。"""
        from src.agent.qc import run_full_qc
        return run_full_qc(args.sample_id, self.root_dir)

    def _query_task_history(self, args: "TaskQueryArgs") -> dict[str, Any]:
        """V3.0 阶段五：查询真实任务记录（不编造历史）。"""
        from src.agent.taskstore import query_tasks
        return query_tasks(self.root_dir, status=args.status,
                           sample_id=args.sample_id or None,
                           limit=args.limit)

    def _detect_jaw(self, args: DetectJawArgs) -> dict[str, Any]:
        input_path = self._validate_input_path(args.input_path)
        if self._jaw_classifier is None:
            from src.agent.tools.jaw_classifier import JawClassifier
            self._jaw_classifier = JawClassifier.load()
        result = self._jaw_classifier.predict_file(
            input_path, policy=self.input_policy())
        result["input_path"] = str(input_path)
        return result

    def _check_mesh(self, args: MeshCheckArgs) -> dict[str, Any]:
        """V4.3.1：真实解析网格并返回 QC 四态，不伪造通过。

        M4-A5：这里是 check_mesh 的入口，路径约束在 run_input_qc 内部执行
        （那才是真正读文件的地方），并显式传入与另两个工具相同的策略。

        安全拒绝要变成**结构化错误**而不是一条 QC FAIL：QC FAIL 读起来像
        「网格有问题」，会误导模型去建议用户修模型，而实际原因是「这个
        路径不许读」。只有越界/类型不符这类安全码才转异常；普通的不存在、
        解析失败仍按 QC 结论如实返回。
        """
        from src.agent.qc import run_input_qc
        self._validate_input_path(args.input_path)   # 早期反馈，不作为安全边界
        report = run_input_qc(args.input_path, self.root_dir,
                              policy=self.input_policy())
        payload = report.to_dict()
        guard = next((c for c in payload.get("checks") or []
                      if c.get("name") == "path_guard"
                      and c.get("status") == "FAIL"), None)
        if guard is not None:
            evidence = guard.get("evidence") or "{}"
            try:
                detail = json.loads(evidence)
            except (TypeError, ValueError):
                detail = {}
            code = str(detail.get("code") or "input_rejected")
            if code not in ("input_not_found", "input_unreadable",
                            "input_empty"):
                raise ToolExecutionError(code,
                                         str(detail.get("message")
                                             or guard.get("detail") or ""))
        return payload

    def _explain_fdi(self, args: ExplainFdiArgs) -> dict[str, Any]:
        tooth_id = int(args.tooth_id)
        quadrant = tooth_id // 10
        position = tooth_id % 10
        if quadrant not in _FDI_ARCH or position not in _FDI_POSITION_NAMES:
            raise ToolExecutionError(
                "invalid_tooth_id", f"不是合法 FDI 牙位：{tooth_id}")
        supported = (
            11 <= tooth_id <= 17 or 21 <= tooth_id <= 27 or
            31 <= tooth_id <= 37 or 41 <= tooth_id <= 47
        )
        return {
            "tooth_id": tooth_id,
            "quadrant": quadrant,
            "arch": _FDI_ARCH[quadrant],
            "side": _FDI_SIDE[quadrant],
            "position": position,
            "name": _FDI_POSITION_NAMES[position],
            "supported_by_current_model": supported,
            "note": ("当前 14 类分割覆盖 11–17 / 21–27 / 31–37 / 41–47；"
                     "18/28/38/48 智齿未分割"),
        }

    def _search_docs(self, args: SearchDocsArgs) -> dict[str, Any]:
        """BM25 项目知识检索；结果带 path/heading/lines 引用。

        索引缺失或源文件比索引新时自动重建，避免把过期的项目事实回答给用户。
        """
        query = args.query.strip()
        if not query:
            return {"query": query, "results": [], "available": True}
        from src.agent.rag.index import (
            build_index, default_index_path, index_is_stale)
        from src.agent.rag.retriever import RagRetriever
        index_path = default_index_path(self.root_dir)
        stale = index_is_stale(index_path, self.root_dir)
        if self._retriever is None or args.rebuild or stale:
            if args.rebuild or stale:
                build_index(self.root_dir, index_path)
            self._retriever = RagRetriever.load(index_path)
        return self._retriever.search_result(query, top_k=args.top_k)

    # ── SAFE_ACTION ──────────────────────────────────────

    def _run_segmentation(self, args: RunSegmentationArgs) -> dict[str, Any]:
        input_path = self._validate_input_path(args.input_path)
        if args.output_dir:
            output_dir = Path(args.output_dir).expanduser().resolve()
            if not output_dir.is_relative_to(self.output_root):
                raise ToolExecutionError(
                    "invalid_output_dir",
                    f"output_dir 必须位于 {self.output_root} 下")
        from src.agent.backends.segmentation import (
            SegmentationBackend, SegmentationRequest)
        request = SegmentationRequest(
            input_path=str(input_path),
            jaw=args.jaw,
            mode=args.mode,
            output_dir=args.output_dir,
            overwrite=args.overwrite,
        )
        backend = SegmentationBackend(policy=self.input_policy())
        result = backend.run(request)
        payload = result.model_dump(mode="json")
        output_dir = payload.get("output_dir")
        if payload.get("status") == "success" and output_dir:
            # 分割完成后立刻生成三视图 + 指标，供后续“分析效果”直接使用。
            # 失败不影响分割结果本身，只记录 report_error。
            try:
                report = self._prepare_report(
                    SampleArgs(sample_id=Path(output_dir).name))
                metrics = (report.get("summary") or {}).get("metrics") or {}
                payload["report"] = {
                    "overview": (report.get("overview") or {}).get("path"),
                    "metrics_path": report.get("metrics_path"),
                    "render_summary_path": report.get("render_summary_path"),
                    "tooth_count": metrics.get("tooth_count"),
                    "teeth_with_islands": metrics.get("teeth_with_islands", []),
                }
            except ToolExecutionError as exc:
                payload["report_error"] = f"{exc.code}: {exc.message}"
        return payload

    def _run_render_script(self, manifest_path: Path, size: int,
                           overview_only: bool = False) -> None:
        if not self.agent_python.is_file():
            raise ToolExecutionError(
                "render_env_missing",
                f"渲染环境解释器不存在：{self.agent_python}；"
                f"可设置 RE0_AGENT_PYTHON")
        command = [
            str(self.agent_python), "-m", "src.agent.tools.render",
            "--manifest", str(manifest_path),
            "--size", str(size),
        ]
        if overview_only:
            command.append("--overview-only")
        environment = dict(os.environ)
        environment.setdefault("PYTHONIOENCODING", "utf-8")
        try:
            completed = subprocess.run(
                command, cwd=str(self.root_dir),
                capture_output=True, text=True, timeout=600,
                env=environment, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ToolExecutionError(
                "render_timeout", "渲染超时（600s）") from exc
        if completed.returncode != 0:
            tail = (completed.stderr or completed.stdout or "")[-2000:]
            raise ToolExecutionError(
                "render_failed",
                f"渲染失败（exit={completed.returncode}）：{tail}")

    def _prepare_report(self, args: SampleArgs) -> dict[str, Any]:
        """三视图 + 指标报告；已存在则复用（除非文件缺失）。"""
        sample_dir = self._sample_dir(args.sample_id)
        manifest_path = sample_dir / "manifest.json"
        if not manifest_path.is_file():
            raise ToolExecutionError(
                "manifest_missing", f"病例缺少 manifest.json：{args.sample_id}")
        agent_dir = sample_dir / "agent"
        summary_path = agent_dir / "render_summary.json"
        metrics_path = agent_dir / "metrics.json"
        overview_path = agent_dir / "renders" / "overview" / "three_view.png"
        if not (summary_path.is_file() and metrics_path.is_file()
                and overview_path.is_file()):
            self._run_render_script(manifest_path, 512, overview_only=True)
        if not summary_path.is_file():
            raise ToolExecutionError(
                "render_summary_missing",
                "报告进程结束但未生成 render_summary.json")
        summary = self._read_json(summary_path)
        return {
            "sample_id": args.sample_id,
            "sample_dir": str(sample_dir),
            "metrics_path": str(metrics_path),
            "render_summary_path": str(summary_path),
            "overview": summary.get("overview"),
            "summary": summary,
        }

    def _render_sample(self, args: RenderSampleArgs) -> dict[str, Any]:
        sample_dir = self._sample_dir(args.sample_id)
        manifest_path = sample_dir / "manifest.json"
        if not manifest_path.is_file():
            raise ToolExecutionError(
                "manifest_missing",
                f"病例缺少 manifest.json：{args.sample_id}")
        summary_path = sample_dir / "agent" / "render_summary.json"
        if summary_path.is_file() and not args.force:
            existing = self._read_json(summary_path)
            # 分割后自动生成的是 partial（只有三视图+指标），
            # 不能拿它冒充完整的多视图渲染结果。
            if not existing.get("partial"):
                return {
                    "sample_id": args.sample_id,
                    "reused": True,
                    "summary": existing,
                }
        self._run_render_script(manifest_path, args.size)
        if not summary_path.is_file():
            raise ToolExecutionError(
                "render_summary_missing",
                "渲染进程结束但未生成 render_summary.json")
        return {
            "sample_id": args.sample_id,
            "reused": False,
            "summary": self._read_json(summary_path),
        }

    def _export_report(self, args: ExportReportArgs) -> dict[str, Any]:
        sample_dir = self._sample_dir(args.sample_id)
        files: list[Path] = []
        for relative in (
            "manifest.json",
            "agent/metrics.json",
            "agent/render_summary.json",
            "agent/qc_report.json",
            "agent/patient_note.txt",
        ):
            path = sample_dir / relative
            if path.is_file():
                files.append(path)
        if args.include_renders:
            renders_dir = sample_dir / "agent" / "renders"
            if renders_dir.is_dir():
                files.extend(
                    path for path in renders_dir.rglob("*") if path.is_file())
        if not files:
            raise ToolExecutionError(
                "nothing_to_export",
                f"病例没有可导出的报告/渲染文件：{args.sample_id}")
        reports_dir = sample_dir / "agent" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        zip_path = reports_dir / f"{args.sample_id}_report_{stamp}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, arcname=str(path.relative_to(sample_dir)))
        return {
            "sample_id": args.sample_id,
            "zip_path": str(zip_path.resolve()),
            "file_count": len(files),
            "size_bytes": zip_path.stat().st_size,
            "include_renders": args.include_renders,
        }


def build_registry(root_dir: str | Path | None = None,
                   output_root: str | Path | None = None,
                   agent_python: str | Path | None = None) -> ToolRegistry:
    """便捷入口：构建带全部 RE.0 工具的注册表。"""
    return ProjectToolbox(
        root_dir=root_dir, output_root=output_root,
        agent_python=agent_python).registry


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="RE.0 Agent 工具")
    parser.add_argument("tool", nargs="?", help="工具名；缺省列出全部")
    parser.add_argument("--args", default="{}", help="JSON 参数")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()

    registry = build_registry()
    if not args.tool:
        print(json.dumps(registry.specs(), ensure_ascii=False, indent=2))
    else:
        payload = json.loads(args.args)
        print(json.dumps(
            registry.call(args.tool, payload, confirm=args.confirm)
            .model_dump(mode="json"),
            ensure_ascii=False, indent=2))
