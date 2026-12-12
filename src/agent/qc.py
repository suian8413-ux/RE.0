# -*- coding: utf-8 -*-
"""V3.0 阶段四：程序化质检模块（Quality Control）。

四类质检（任务书 §方向三），统一状态 PASS/WARNING/FAIL/NOT_EVALUATED：
  A run_input_qc(input_path)   文件存在/格式/可解析/非空
  B run_result_qc(sample_id)   牙数一致性/牙位缺失/单牙网格健康（复用 metrics 口径）
  C run_output_qc(sample_id)   manifest/metrics/renders 存在、STL-GLB 成对
  D run_task_qc(sample_id)     manifest.status/re0_git/审计事实

铁律：程序质检 PASS ≠ 医学正确；无法评估的项标 NOT_EVALUATED，不编造。
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from src.agent.security.path_guard import (
    PathGuardError,
    policy_from_env,
    resolve_input,
)
# fusion 线成果（测试数据隔离）：QC 读取产物路径经 RE0_DATA_ROOT 重定向
from src.utils.paths import effective_data_root

PASS, WARNING, FAIL, NOT_EVALUATED = ("PASS", "WARNING", "FAIL",
                                      "NOT_EVALUATED")
_OVERALL_ORDER = {FAIL: 0, WARNING: 1, NOT_EVALUATED: 2, PASS: 3}


@dataclass
class Check:
    name: str
    status: str
    detail: str = ""
    evidence: str = ""
    # 可选检查项：缺失/未执行**不参与** overall 聚合。
    # 例：agent/reports/ 是 export_report 的事后打包产物，一次正常分割
    # 跑完本来就不会有它；把它算进最差值会让每个新样本都必然 WARNING，
    # 告警失去区分度（见 reports/dsh_takeover_001/T6_qc_payloads.json）。
    optional: bool = False


@dataclass
class QCReport:
    target: str
    qc_type: str                     # input/result/output/task
    checks: list[Check] = field(default_factory=list)
    overall: str = NOT_EVALUATED
    created_at: str = ""

    def finalize(self) -> "QCReport":
        # overall 取**参与聚合**的检查项中最差者。optional=True 的项
        # （如 agent/reports/ 这类事后可选产物）仍如实列出、仍可被前端
        # 看到，但不参与最差值计算——否则「可选项缺失」会冒充「质量告警」。
        scored = [c for c in self.checks if not c.optional]
        if not scored:
            self.overall = NOT_EVALUATED
        else:
            worst = min((c.status for c in scored),
                        key=lambda s: _OVERALL_ORDER.get(s, 2))
            self.overall = worst
        return self

    def to_dict(self) -> dict:
        return asdict(self)


def _manifest(sample_dir: Path) -> dict | None:
    p = sample_dir / "manifest.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ── A 输入质检 ──────────────────────────────────────────────

# detect_mesh_format 的细分格式 → trimesh 的 file_type
_TRIMESH_FILE_TYPE = {"stl-ascii": "stl", "stl-binary": "stl",
                      "ply": "ply", "obj": "obj"}


def _trimesh_file_type(fmt: str) -> str:
    return _TRIMESH_FILE_TYPE.get(fmt, "stl")


def run_input_qc(input_path: str | Path, root_dir: str | Path,
                 *, policy: Any = None) -> QCReport:
    """A 类输入质检。

    **本函数是 check_mesh 的真实读取边界**（M4-A5 / R-M3B-09）：路径约束在
    这里执行，而不是指望调用方先校验一遍。``policy`` 为 None 时按「项目根
    + RE0_INPUT_ROOTS」构造，越界输入会被拒绝且**不打开任何文件**。

    与 V4 的兼容：文件不存在时仍产出 ``file_exists`` FAIL（旧调用方/测试
    依赖这个检查名），同时补一条 ``path_guard`` 说明拒绝原因。
    """
    root = Path(root_dir)
    report = QCReport(target=str(input_path), qc_type="input",
                      created_at=__import__("time").strftime(
                          "%Y-%m-%d %H:%M:%S"))

    if policy is None:
        policy = policy_from_env(root, label="qc-input")
    try:
        verified = resolve_input(input_path, policy=policy, base=root)
    except PathGuardError as exc:
        # 越界 / 类型不符 / 文件被换掉：直接给结论，不进解析
        if exc.code == "input_not_found":
            report.checks.append(Check(
                "file_exists", FAIL, "输入文件不存在", exc.detail.get(
                    "resolved", str(input_path))))
        elif exc.code in ("invalid_input_format", "input_type_mismatch",
                          "input_empty"):
            # 这三类都属于「格式不成立」，落在 format 这一项上，
            # 让既有消费方（看 format 判断格式问题）继续有效
            report.checks.append(Check(
                "format", FAIL, exc.message, str(input_path)))
        report.checks.append(Check(
            "path_guard", FAIL, exc.message,
            json.dumps(exc.to_dict(), ensure_ascii=False)))
        return report.finalize()

    report.checks.append(Check("file_exists", PASS, evidence=str(verified.path)))
    report.checks.append(Check("format", PASS, verified.fmt))
    report.checks.append(Check(
        "path_guard", PASS,
        json.dumps(verified.to_dict(), ensure_ascii=False)))
    try:
        import trimesh
        # 从已校验的 fd 读：不再按路径打开，TOCTOU 窗口为零
        with verified.open() as handle:
            mesh = trimesh.load(handle, file_type=_trimesh_file_type(verified.fmt),
                                force="mesh", process=False)
        n_v = int(len(mesh.vertices))
        if n_v == 0:
            report.checks.append(Check("mesh_parse", FAIL, "网格为空"))
        else:
            report.checks.append(Check(
                "mesh_parse", PASS, f"顶点 {n_v}，面 {len(mesh.faces)}"))
            if mesh.bounds is not None and (
                    abs(mesh.extents).max() > 1e6 or
                    abs(mesh.extents).max() < 1e-6):
                report.checks.append(Check(
                    "scale_sanity", WARNING,
                    f"坐标范围异常：extents={mesh.extents.tolist()}"))
            else:
                report.checks.append(Check("scale_sanity", PASS))
    except Exception as exc:
        report.checks.append(Check("mesh_parse", FAIL, f"解析失败：{exc}"))
    return report.finalize()


# ── B/C/D 病例质检 ──────────────────────────────────────────


def run_result_qc(sample_id: str, root_dir: str | Path) -> QCReport:
    report = QCReport(target=sample_id, qc_type="result",
                      created_at=__import__("time").strftime(
                          "%Y-%m-%d %H:%M:%S"))
    sample_dir = Path(effective_data_root(root_dir)) / "output" / sample_id
    manifest = _manifest(sample_dir)
    stls = sorted(sample_dir.glob("tooth_*.stl"))
    glbs = sorted(sample_dir.glob("tooth_*.glb"))
    if manifest is None:
        report.checks.append(Check(
            "manifest", FAIL, "manifest 缺失，无法对照预期牙位"))
        report.checks.append(Check(
            "tooth_count", NOT_EVALUATED,
            f"实际单牙 STL {len(stls)} 颗，但无预期对照"))
        return report.finalize()
    fdi_expected = manifest.get("fdi_ids") or []
    actual = sorted(int(s.stem.split("_")[1]) for s in stls)
    if len(stls) == len(fdi_expected):
        report.checks.append(Check(
            "tooth_count", PASS, f"预期 {len(fdi_expected)} 颗 = 实际 {len(stls)} 颗"))
    else:
        report.checks.append(Check(
            "tooth_count", FAIL,
            f"预期 {len(fdi_expected)} 颗（{fdi_expected}），实际 {len(stls)} 颗"))
    missing = sorted(set(fdi_expected) - set(actual))
    extra = sorted(set(actual) - set(fdi_expected))
    if missing:
        report.checks.append(Check(
            "missing_teeth", WARNING, f"缺失牙位：{missing}"))
    else:
        report.checks.append(Check("missing_teeth", PASS))
    if extra:
        report.checks.append(Check(
            "unexpected_teeth", WARNING, f"预期外牙位：{extra}"))
    # 智齿必须不存在（04_fdi 契约）
    wisdom = [t for t in actual if t in (18, 28, 38, 48)]
    report.checks.append(Check(
        "no_wisdom", PASS if not wisdom else FAIL,
        "智齿不应出现" if not wisdom else f"出现智齿输出：{wisdom}"))
    # 单牙网格健康（可解析、非空）
    import trimesh
    bad: list[str] = []
    for s in stls:
        try:
            m = trimesh.load(str(s), force="mesh", process=False)
            if len(m.vertices) == 0:
                bad.append(f"{s.name}:空网格")
        except Exception as exc:
            bad.append(f"{s.name}:解析失败({exc})")
    if bad:
        report.checks.append(Check("tooth_mesh_health", FAIL,
                                   "；".join(bad[:5])))
    else:
        report.checks.append(Check(
            "tooth_mesh_health", PASS,
            f"{len(stls)} 颗全部可解析（开放壳为正常牙颈缘开口，"
            f"详见 metrics.py 边界环分析）"))
    # STL-GLB 成对
    glb_ids = {int(g.stem.split("_")[1]) for g in glbs}
    missing_glb = sorted(set(actual) - glb_ids)
    report.checks.append(Check(
        "stl_glb_pair", PASS if not missing_glb else WARNING,
        "STL/GLB 成对" if not missing_glb else f"缺 GLB：{missing_glb}"))
    return report.finalize()


def run_output_qc(sample_id: str, root_dir: str | Path) -> QCReport:
    report = QCReport(target=sample_id, qc_type="output",
                      created_at=__import__("time").strftime(
                          "%Y-%m-%d %H:%M:%S"))
    sample_dir = Path(effective_data_root(root_dir)) / "output" / sample_id
    agent_dir = sample_dir / "agent"
    checks = [
        ("output_dir", sample_dir.is_dir()),
        ("manifest.json", (sample_dir / "manifest.json").is_file()),
        ("agent/metrics.json", (agent_dir / "metrics.json").is_file()),
        ("agent/render_summary.json",
         (agent_dir / "render_summary.json").is_file()),
        ("agent/renders/", agent_dir.joinpath("renders").is_dir()),
        ("agent/reports/", agent_dir.joinpath("reports").is_dir()),
    ]
    for name, ok in checks:
        if name == "agent/reports/":
            # 可选产物：export_report 才生成。如实标注、不参与 overall 聚合。
            report.checks.append(Check(
                name, PASS if ok else WARNING,
                "存在" if ok else "尚未导出报告（可选，export_report 生成）",
                optional=True))
        elif name in ("agent/metrics.json", "agent/render_summary.json"):
            # 派生/可选产物：缺失不构成"分割结果无效"，如实标记 WARNING。
            report.checks.append(Check(
                name, PASS if ok else WARNING,
                "存在" if ok else "不存在（跑 render_sample 后生成）"))
        else:
            report.checks.append(Check(
                name, PASS if ok else FAIL,
                "存在" if ok else "缺失"))
    return report.finalize()


def run_task_qc(sample_id: str, root_dir: str | Path) -> QCReport:
    report = QCReport(target=sample_id, qc_type="task",
                      created_at=__import__("time").strftime(
                          "%Y-%m-%d %H:%M:%S"))
    sample_dir = Path(effective_data_root(root_dir)) / "output" / sample_id
    manifest = _manifest(sample_dir)
    if manifest is None:
        report.checks.append(Check(
            "task_record", FAIL, "无 manifest，任务执行事实不可考"))
        return report.finalize()
    status = manifest.get("status")
    report.checks.append(Check(
        "task_status", PASS if status == "success" else FAIL,
        f"manifest.status={status}"))
    report.checks.append(Check(
        "model_version", PASS if manifest.get("model", {}).get("path")
        else WARNING,
        f"model={manifest.get('model', {}).get('path', '未记录')}"))
    report.checks.append(Check(
        "re0_git", PASS if manifest.get("re0_git") else WARNING,
        f"re0_git={manifest.get('re0_git', '未记录')}"))
    report.checks.append(Check(
        "mode", PASS,
        f"mode={manifest.get('mode')}（no_cut 时精度下降属已知限制）"))
    return report.finalize()


def run_full_qc(sample_id: str, root_dir: str | Path,
                input_path: str | Path | None = None) -> dict[str, Any]:
    reports = [run_result_qc(sample_id, root_dir),
               run_output_qc(sample_id, root_dir),
               run_task_qc(sample_id, root_dir)]
    if input_path:
        reports.insert(0, run_input_qc(input_path, root_dir))
    overall = min((r.overall for r in reports),
                  key=lambda s: _OVERALL_ORDER.get(s, 2))
    return {"sample_id": sample_id,
            "overall": overall,
            "note": "程序质检 PASS ≠ 医学正确；视觉判断需独立流程或人工复核",
            "reports": [r.to_dict() for r in reports]}
