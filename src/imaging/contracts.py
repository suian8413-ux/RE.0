"""M2-B 数据契约：Artifact / QCReportRecord / ImagingResult。

事实源原则：产物事实源是 V4 `src.agent.schemas.Manifest`。
本模块只定义「派生登记记录」，不新建平行任务或产物体系。
QCReportRecord 直接序列化 V4 `src.agent.qc.QCReport.to_dict()`，不新建 QC 数据类。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Artifact:
    artifact_id: str
    sample_id: str
    kind: str                      # input / tooth_stl / tooth_glb / manifest / qc_report
    rel_path: str                  # 相对隔离根，POSIX，不含 ..
    format: str
    sha256: str
    size_bytes: int
    fdi_id: int | None = None
    url_hint: str = ""             # 由后端给定，前端不拼路径
    created_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class QCReportRecord:
    report_id: str
    sample_id: str
    qc_type: str                   # input / result / output / task
    overall: str                   # PASS / WARNING / FAIL / NOT_EVALUATED（原样保留）
    payload: dict[str, Any]
    created_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ImagingResult:
    sample_id: str
    status: str                    # success / failed
    jaw: str = ""
    mode: str = ""
    warnings: list[str] = field(default_factory=list)
    sample_kind: str = "synthetic"
    artifacts: list[Artifact] = field(default_factory=list)
    qc_reports: list[QCReportRecord] = field(default_factory=list)
    viewport_manifest: dict[str, Any] | None = None
    consistency: dict[str, Any] = field(default_factory=dict)
    diagnostics: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["artifacts"] = [a.to_dict() if isinstance(a, Artifact) else a
                          for a in self.artifacts]
        d["qc_reports"] = [q.to_dict() if isinstance(q, QCReportRecord) else q
                           for q in self.qc_reports]
        return d
