"""QC 适配：复用 V4 `src.agent.qc` 的四类检查与现成 QCReport dataclass。

不改 `qc.py`；只把 `QCReport.to_dict()` 持久化为 QCReportRecord，
并提供「WARNING/FAIL 不得被降级成 PASS」的防伪造校验。
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .contracts import QCReportRecord

QC_ORDER = {"FAIL": 0, "WARNING": 1, "NOT_EVALUATED": 2, "PASS": 3}


def _record(report: Any, sample_id: str) -> QCReportRecord:
    """统一以 sample_id 作为报告归属；V4 的 QCReport.target 可能是输入路径，
    仅保留在 payload 中，不能拿它当样本 ID 持久化。"""
    payload = report.to_dict() if hasattr(report, "to_dict") else dict(report)
    raw = (f"{sample_id}:{payload.get('qc_type')}:{payload.get('created_at')}:"
           f"{payload.get('overall')}:{payload.get('target')}")
    return QCReportRecord(
        report_id=hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
        sample_id=sample_id,
        qc_type=str(payload.get("qc_type", "")),
        overall=str(payload.get("overall", "NOT_EVALUATED")),
        payload=payload,
    )


def run_all_qc(input_path: str | Path, sample_id: str,
               root_dir: str | Path) -> list[QCReportRecord]:
    """root_dir 必须是隔离根；qc.py 会按 <root_dir>/output/<sample_id> 查找产物。"""
    from src.agent import qc  # V4 只读复用

    root = Path(root_dir).expanduser().resolve()
    reports = [
        qc.run_input_qc(input_path, root),
        qc.run_result_qc(sample_id, root),
        qc.run_output_qc(sample_id, root),
        qc.run_task_qc(sample_id, root),
    ]
    return [_record(r, sample_id) for r in reports]


def run_partial_qc(sample_id: str,
                   root_dir: str | Path) -> list[QCReportRecord]:
    """无 input_path 时的 QC：仍然运行不依赖输入文件的三类。

    M5-C 新-01：旧实现把四类**全部**跳过——「没跑」被记成「没有报告」，
    qc_summary 返回空 types，前端无从区分「评估过但不通过」和「根本没评估」。
    现在 result/output/task 照常运行（它们只看磁盘产物与 manifest），
    input 类生成一条带明确原因的 NOT_EVALUATED 记录。

    不允许为了让 QC 看起来更完整而把 NOT_EVALUATED 升级成 PASS。
    """
    from src.agent import qc  # V4 只读复用

    root = Path(root_dir).expanduser().resolve()
    input_report = qc.QCReport(
        target=sample_id, qc_type="input").finalize()
    input_report.checks.append(qc.Check(
        "input_qc", qc.NOT_EVALUATED,
        "未提供 input_path，输入质检未执行（collect 未携带原始输入路径）"))
    reports = [
        input_report.finalize(),
        qc.run_result_qc(sample_id, root),
        qc.run_output_qc(sample_id, root),
        qc.run_task_qc(sample_id, root),
    ]
    return [_record(r, sample_id) for r in reports]


def qc_summary(records: list[QCReportRecord]) -> dict[str, Any]:
    """整体取最差状态；NOT_EVALUATED 不升级为 PASS。"""
    if not records:
        return {"overall": "NOT_EVALUATED", "types": {}}
    overall = min((r.overall for r in records),
                  key=lambda s: QC_ORDER.get(s, 2))
    return {
        "overall": overall,
        "types": {r.qc_type: r.overall for r in records},
        "check_counts": {
            r.qc_type: {s: sum(1 for c in r.payload.get("checks", [])
                               if c.get("status") == s)
                        for s in QC_ORDER}
            for r in records
        },
    }


def assert_no_downgrade(records: list[QCReportRecord]) -> list[str]:
    """防伪造：checks 中出现 WARNING/FAIL/NOT_EVALUATED 时 overall 不得为 PASS。

    返回违规描述列表；调用方应把非空结果视为契约失败。

    optional 检查项（payload 里 optional=True，如 agent/reports/ 这类事后
    可选产物）不参与 overall 聚合，因此也不参与一致性比对——否则「可选
    项缺失」会被误报成伪造。它们仍会出现在 checks 里供前端展示。
    """
    violations: list[str] = []
    for r in records:
        checks = r.payload.get("checks", [])
        scored = [c for c in checks if not c.get("optional")]
        bad = [c for c in scored
               if c.get("status") in ("WARNING", "FAIL", "NOT_EVALUATED")]
        if bad and r.overall == "PASS":
            violations.append(
                f"{r.qc_type}: {len(bad)} 项非 PASS 检查，overall 却是 PASS")
        expected = min((c.get("status", "NOT_EVALUATED") for c in scored),
                       key=lambda s: QC_ORDER.get(s, 2), default="NOT_EVALUATED")
        if scored and r.overall != expected:
            violations.append(
                f"{r.qc_type}: overall={r.overall} 与最差检查 {expected} 不一致")
    return violations
