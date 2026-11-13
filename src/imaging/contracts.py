"""M2-B 数据契约：Artifact / QCReportRecord / ImagingResult。

事实源原则：产物事实源是 V4 `src.agent.schemas.Manifest`。
本模块只定义「派生登记记录」，不新建平行任务或产物体系。
QCReportRecord 直接序列化 V4 `src.agent.qc.QCReport.to_dict()`，不新建 QC 数据类。
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# 视口 manifest 相对**样本目录**的路径。
# 定义在契约层，供 adapter（写）与 tools（读）共用，避免 tools 与 adapter 互相依赖。
VIEWPORT_MANIFEST_REL = "agent/viewport_manifest.json"

# 产物文件访问地址模板（M4-C）。
#
# 为什么写在契约层而不是服务端：manifest 的 ``objects[].url`` 必须由后端给定
# （前端不拼路径），所以「产物怎么被访问」本身就是产物契约的一部分。签发端
# （tools 构造 adapter 时）和服务端（注册路由时）都用这一个模板，避免两边各写
# 一份字面量后悄悄漂移。
#
# 关键设计：URL 里带的是 **artifact_id**，不是文件路径。前端拿到的不是「去哪
# 读文件」，而是「向哪个接口要哪件产物」——路径由后端反查登记记录后自行拼接并
# 校验。这样 manifest 即使被篡改成绝对路径也读不到任意文件（计划书 §5.3）。
ARTIFACT_FILE_URL_TEMPLATE = "/api/v5/artifacts/{artifact_id}/file"

_ARTIFACT_URL_PREFIX, _ARTIFACT_URL_SUFFIX = ARTIFACT_FILE_URL_TEMPLATE.split(
    "{artifact_id}")
# artifact_id 在登记层是 UUID 风格字符串（字母数字 + . _ -），不接受斜杠与点段。
_ARTIFACT_FILE_URL_RE = re.compile(
    "^" + re.escape(_ARTIFACT_URL_PREFIX) + r"[A-Za-z0-9._-]{1,128}"
    + re.escape(_ARTIFACT_URL_SUFFIX) + "$")


def artifact_file_url(artifact_id: str) -> str:
    """按 artifact_id 签发受控文件地址。"""
    return ARTIFACT_FILE_URL_TEMPLATE.format(artifact_id=artifact_id)


def is_artifact_file_url(url: str) -> bool:
    """判断 URL 是不是本系统的受控产物地址。

    存在的理由：受控地址**不带扩展名**（路径由后端反查登记行决定），所以
    「URL 以 .glb 结尾」这条老校验会把合法 manifest 判成非法。而如果因此干脆
    不看 URL 形状，``/etc/passwd`` 这种伪造 URL 就会被放行。判定必须精确到
    「这就是我们签发的那种地址」。
    """
    return bool(_ARTIFACT_FILE_URL_RE.match(url or ""))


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


# 样本状态（ADR-003：查询方必须能看到索引同步状态）
#   registered  —— 磁盘文件与索引一致
#   incomplete  —— 有 manifest 但产物不全 / 索引未完成，**不得当作完整样本**
#   failed      —— manifest 声明失败
SAMPLE_STATUS = frozenset({"registered", "incomplete", "failed"})


@dataclass
class SampleRecord:
    """样本实体（ADR-002：派生数据，可由 manifest + 磁盘文件重建）。

    放在派生库而非事实库：丢了可以 reconcile 重扫，不影响用户上传记录与任务。
    """
    sample_id: str
    sample_kind: str = "uploaded"     # synthetic / uploaded / real
    jaw: str = "unknown"              # lower / upper / unknown
    mode: str = ""                    # cut / no_cut
    status: str = "registered"
    tooth_count: int = 0
    source_path: str = ""             # 原始输入，相对项目根
    manifest_sha: str = ""            # manifest.json 的 SHA-256，用于检测变更
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def __post_init__(self) -> None:
        if self.status not in SAMPLE_STATUS:
            raise ValueError(
                f"非法样本状态 {self.status!r}，允许值：{sorted(SAMPLE_STATUS)}")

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
