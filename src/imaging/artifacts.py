"""产物扫描与 Artifact 登记（独立 SQLite，生产库零连接）。

事实源：V4 `src.agent.schemas.Manifest` + 磁盘真实文件。
满足计划书 §3.4 原则 5/6：产物存在⇔有业务记录，记录⇔文件存在。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .contracts import Artifact, QCReportRecord
from .paths import ensure_within, rel_to

FDI_PATTERN = re.compile(r"^tooth_(\d+)\.(stl|glb)$", re.IGNORECASE)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id TEXT PRIMARY KEY,
    sample_id   TEXT NOT NULL,
    kind        TEXT NOT NULL,
    rel_path    TEXT NOT NULL,
    format      TEXT NOT NULL,
    sha256      TEXT NOT NULL,
    size_bytes  INTEGER NOT NULL,
    fdi_id      INTEGER,
    url_hint    TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS qc_reports (
    report_id  TEXT PRIMARY KEY,
    sample_id  TEXT NOT NULL,
    qc_type    TEXT NOT NULL,
    overall    TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_artifacts_sample ON artifacts(sample_id);
CREATE INDEX IF NOT EXISTS idx_qc_sample ON qc_reports(sample_id);
"""


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _artifact_id(sample_id: str, kind: str, fdi: int | None, fmt: str,
                 rel: str) -> str:
    raw = f"{sample_id}:{kind}:{fdi}:{fmt}:{rel}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class ConsistencyReport:
    ok: bool
    checked_records: int = 0
    checked_files: int = 0
    missing_files: list[str] = field(default_factory=list)
    hash_mismatch: list[str] = field(default_factory=list)
    unregistered_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok, "checked_records": self.checked_records,
            "checked_files": self.checked_files,
            "missing_files": self.missing_files,
            "hash_mismatch": self.hash_mismatch,
            "unregistered_files": self.unregistered_files,
        }


def scan_sample(sample_dir: str | Path, root: str | Path,
                url_builder=None) -> list[Artifact]:
    """扫描单个样本目录，返回真实存在的产物记录（不读取 Manifest 之外的臆测数据）。"""
    base = Path(root)
    sample = ensure_within(base, sample_dir)
    sample_id = sample.name
    out: list[Artifact] = []

    manifest = sample / "manifest.json"
    if manifest.is_file():
        out.append(_make_artifact(base, sample_id, "manifest", None, "json", manifest,
                                  url_builder))

    for path in sorted(sample.iterdir()):
        if not path.is_file():
            continue
        m = FDI_PATTERN.match(path.name)
        if not m:
            continue
        fdi = int(m.group(1))
        fmt = m.group(2).lower()
        kind = "tooth_stl" if fmt == "stl" else "tooth_glb"
        out.append(_make_artifact(base, sample_id, kind, fdi, fmt, path, url_builder))
    return out


def _make_artifact(base: Path, sample_id: str, kind: str, fdi: int | None,
                   fmt: str, path: Path, url_builder) -> Artifact:
    rel = rel_to(base, path)
    url = url_builder(rel) if url_builder else ""
    return Artifact(
        artifact_id=_artifact_id(sample_id, kind, fdi, fmt, rel),
        sample_id=sample_id, kind=kind, rel_path=rel, format=fmt,
        sha256=_sha256(path), size_bytes=path.stat().st_size,
        fdi_id=fdi, url_hint=url,
    )


class ArtifactStore:
    """独立 SQLite；db_path 必须位于隔离测试目录内。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def clear(self) -> None:
        """清空登记表用于可重复测试；只删记录，不删文件（避免 Windows 文件锁/删除策略）。"""
        with self._connect() as conn:
            conn.execute("DELETE FROM artifacts")
            conn.execute("DELETE FROM qc_reports")

    def register(self, artifacts: Iterable[Artifact]) -> int:
        rows = [a for a in artifacts]
        with self._connect() as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO artifacts
                   (artifact_id, sample_id, kind, rel_path, format, sha256,
                    size_bytes, fdi_id, url_hint, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                [(a.artifact_id, a.sample_id, a.kind, a.rel_path, a.format,
                  a.sha256, a.size_bytes, a.fdi_id, a.url_hint, a.created_at)
                 for a in rows])
        return len(rows)

    def save_qc(self, record: QCReportRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO qc_reports
                   (report_id, sample_id, qc_type, overall, payload_json, created_at)
                   VALUES (?,?,?,?,?,?)""",
                (record.report_id, record.sample_id, record.qc_type,
                 record.overall, json.dumps(record.payload, ensure_ascii=False),
                 record.created_at))

    def qc_reports(self, sample_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM qc_reports WHERE sample_id=? ORDER BY qc_type",
                (sample_id,)).fetchall()
        return [dict(r) for r in rows]

    def records(self, sample_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if sample_id:
                rows = conn.execute("SELECT * FROM artifacts WHERE sample_id=?",
                                    (sample_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM artifacts").fetchall()
        return [dict(r) for r in rows]

    def verify_consistency(self, root: str | Path,
                           sample_id: str | None = None) -> ConsistencyReport:
        """双向校验：记录→文件 / 文件→记录，并复核 SHA-256。"""
        base = Path(root)
        recs = self.records(sample_id)
        rep = ConsistencyReport(ok=True, checked_records=len(recs))
        registered: set[str] = set()

        for r in recs:
            registered.add(r["rel_path"])
            p = base / r["rel_path"]
            if not p.is_file():
                rep.missing_files.append(r["rel_path"])
                continue
            if _sha256(p) != r["sha256"]:
                rep.hash_mismatch.append(r["rel_path"])

        # 反向：磁盘上的单牙产物与 manifest 都必须有记录
        scan_roots = ([base / "output" / sample_id] if sample_id
                      else sorted((base / "output").glob("*")))
        candidates: list[Path] = []
        for d in scan_roots:
            if not d.is_dir():
                continue
            if (d / "manifest.json").is_file():
                candidates.append(d / "manifest.json")
            candidates.extend(p for p in d.iterdir()
                              if p.is_file() and FDI_PATTERN.match(p.name))
        rep.checked_files = len(candidates)
        for p in candidates:
            if rel_to(base, p) not in registered:
                rep.unregistered_files.append(rel_to(base, p))

        rep.ok = not (rep.missing_files or rep.hash_mismatch
                      or rep.unregistered_files)
        return rep
