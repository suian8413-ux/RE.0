"""产物扫描与 Artifact 登记（独立 SQLite，生产库零连接）。

事实源：V4 `src.agent.schemas.Manifest` + 磁盘真实文件。
满足计划书 §3.4 原则 5/6：产物存在⇔有业务记录，记录⇔文件存在。

M4-A1：表结构迁入 `src/agent/persistence/artifact_schema.py` 版本化迁移链；
连接统一走 `persistence.connect`（补 WAL + busy_timeout），会话保证 close。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Any, Iterable

from src.agent.persistence import connect, migrate_artifacts

from .contracts import SAMPLE_STATUS, Artifact, QCReportRecord, SampleRecord
from .paths import ensure_within, rel_to

FDI_PATTERN = re.compile(r"^tooth_(\d+)\.(stl|glb)$", re.IGNORECASE)

# 表结构见 src/agent/persistence/artifact_schema.py（v1~v3）


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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


def sample_from_manifest(sample_dir: str | Path, root: str | Path,
                         *, sample_kind: str = "uploaded",
                         status: str = "registered"
                         ) -> SampleRecord | None:
    """从 `output/<sample_id>/manifest.json` 构建样本记录。

    这是 samples 表能被重建的依据（ADR-002）：manifest 是事实源，
    库里只是它的索引。manifest 缺失或不可解析时返回 None，不猜测。

    注意：这里**不判断产物是否完整**——完整性由 `reconcile()` 判定后
    把 status 改成 incomplete。此处只反映 manifest 自报的状态。
    """
    base = Path(root)
    sample = Path(sample_dir)
    if not sample.is_absolute():
        sample = base / sample
    manifest = sample / "manifest.json"
    if not manifest.is_file():
        return None
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None

    sample_id = str(payload.get("sample_id") or sample.name)
    teeth = payload.get("teeth") or []
    fdi_ids = payload.get("fdi_ids") or []
    tooth_count = len(teeth) if isinstance(teeth, list) else 0
    if not tooth_count and isinstance(fdi_ids, list):
        tooth_count = len(fdi_ids)

    declared = str(payload.get("status") or "").lower()
    final_status = status if declared in ("success", "completed", "ok") \
        else "failed"

    source = ""
    raw_input = payload.get("input")
    if isinstance(raw_input, dict):
        path = str(raw_input.get("path") or "")
        if path:
            try:
                # 只记录项目根内的相对路径；根外路径不落库（避免泄露绝对路径）
                source = rel_to(base, Path(path))
            except Exception:  # noqa: BLE001 — 根外路径不算错误，只是个事实
                source = ""

    return SampleRecord(
        sample_id=sample_id,
        sample_kind=sample_kind,
        jaw=str(payload.get("jaw") or "unknown"),
        mode=str(payload.get("mode") or ""),
        status=final_status,
        tooth_count=int(tooth_count),
        source_path=source,
        manifest_sha=_sha256(manifest),
    )


class ArtifactStore:
    """独立 SQLite；db_path 必须位于隔离测试目录内。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # M4-A1：版本化迁移替代 CREATE TABLE IF NOT EXISTS；
        # 派生库不备份（ADR-001：丢了可 reconcile 重建）
        self.last_migration = migrate_artifacts(self.db_path)

    def _connect(self) -> sqlite3.Connection:
        return connect(self.db_path)

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:
        """提交并**必然关闭**连接。

        原来是 `with self._connect() as conn:`，而 sqlite3 的连接上下文管理器
        只提交/回滚、不关闭，每个方法漏一个 fd。这里补上 finally: close()。
        """
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def clear(self) -> None:
        """清空登记表用于可重复测试；只删记录，不删文件（避免 Windows 文件锁/删除策略）。"""
        with self._session() as conn:
            conn.execute("DELETE FROM artifacts")
            conn.execute("DELETE FROM qc_reports")

    def register(self, artifacts: Iterable[Artifact]) -> int:
        rows = [a for a in artifacts]
        with self._session() as conn:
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
        with self._session() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO qc_reports
                   (report_id, sample_id, qc_type, overall, payload_json, created_at)
                   VALUES (?,?,?,?,?,?)""",
                (record.report_id, record.sample_id, record.qc_type,
                 record.overall, json.dumps(record.payload, ensure_ascii=False),
                 record.created_at))

    def qc_reports(self, sample_id: str) -> list[dict[str, Any]]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT * FROM qc_reports WHERE sample_id=? ORDER BY qc_type",
                (sample_id,)).fetchall()
        return [dict(r) for r in rows]

    def records(self, sample_id: str | None = None) -> list[dict[str, Any]]:
        with self._session() as conn:
            if sample_id:
                rows = conn.execute("SELECT * FROM artifacts WHERE sample_id=?",
                                    (sample_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM artifacts").fetchall()
        return [dict(r) for r in rows]

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        """按主键取单条登记记录，未登记返回 ``None``。

        单独开这个方法是因为 ``records()`` 是全表扫描：视口加载一次 manifest 会
        连发 N 个文件请求（14 颗牙 = 14 个 GLB），每条都扫全表没有必要。
        ``artifact_id`` 是主键，走 SQLite 自带的唯一索引。
        """
        with self._session() as conn:
            row = conn.execute(
                "SELECT * FROM artifacts WHERE artifact_id=?",
                (artifact_id,)).fetchone()
        return dict(row) if row is not None else None

    def query_artifacts(self, *, sample_id: str | None = None,
                        kind: str | None = None,
                        fdi_id: int | None = None,
                        limit: int = 200,
                        offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        """分页 + 过滤查询，返回 ``(rows, total)``。

        为什么另开一个方法而不是让调用方切 ``records()``：
        ``records()`` 是全量拉取再内存过滤，单样本（2×牙数+1 件）尚可，
        但「查全部样本」会拉全表。分页必须在 SQL 里做，才能用上
        v3 的 ``idx_artifacts_kind`` / ``idx_artifacts_fdi``。

        ``total`` 是**过滤后的总数**（不是本页条数），供前端算页数；
        少了它就永远不知道有没有第二页。
        """
        where: list[str] = []
        params: list[Any] = []
        if sample_id:
            where.append("sample_id=?")
            params.append(sample_id)
        if kind:
            where.append("kind=?")
            params.append(kind)
        if fdi_id is not None:
            where.append("fdi_id=?")
            params.append(int(fdi_id))
        clause = (" WHERE " + " AND ".join(where)) if where else ""

        # 排序必须稳定，否则翻页会重复/漏项：
        # 先按样本，再按类型，再按牙位（无牙位的 manifest/qc 排最后），
        # 最后用 artifact_id 兜底——它是主键，保证全序。
        order = (" ORDER BY sample_id, kind,"
                 " COALESCE(fdi_id, 1000000), artifact_id")
        with self._session() as conn:
            total = int(conn.execute(
                f"SELECT COUNT(*) FROM artifacts{clause}",
                params).fetchone()[0])
            rows = conn.execute(
                f"SELECT * FROM artifacts{clause}{order} LIMIT ? OFFSET ?",
                (*params, int(limit), int(offset))).fetchall()
        return [dict(r) for r in rows], total

    # ── 样本索引（ADR-002 / ADR-003）────────────────────────────────
    # 注意用 ON CONFLICT DO UPDATE 而非 INSERT OR REPLACE：
    # 后者语义是 DELETE + INSERT，一旦将来加外键会触发级联删除（R-M4A-02）。

    def upsert_sample(self, record: SampleRecord) -> None:
        with self._session() as conn:
            conn.execute(
                """INSERT INTO samples (sample_id, sample_kind, jaw, mode,
                       status, tooth_count, source_path, manifest_sha,
                       created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(sample_id) DO UPDATE SET
                       sample_kind=excluded.sample_kind,
                       jaw=excluded.jaw,
                       mode=excluded.mode,
                       status=excluded.status,
                       tooth_count=excluded.tooth_count,
                       source_path=excluded.source_path,
                       manifest_sha=excluded.manifest_sha,
                       updated_at=excluded.updated_at""",
                (record.sample_id, record.sample_kind, record.jaw, record.mode,
                 record.status, int(record.tooth_count), record.source_path,
                 record.manifest_sha, record.created_at, record.updated_at))

    def get_sample(self, sample_id: str) -> dict[str, Any] | None:
        if not sample_id:
            return None
        with self._session() as conn:
            row = conn.execute(
                "SELECT * FROM samples WHERE sample_id=?", (sample_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_samples(self, *, status: str | None = None, limit: int = 50,
                     offset: int = 0) -> list[dict[str, Any]]:
        """分页列出样本。排序稳定（updated_at DESC, sample_id ASC）。

        M4-B 的病例列表直接用它，不必扫目录读 JSON。
        """
        query = "SELECT * FROM samples"
        params: list[Any] = []
        if status:
            query += " WHERE status=?"
            params.append(status)
        query += " ORDER BY updated_at DESC, sample_id ASC LIMIT ? OFFSET ?"
        params.extend([int(limit), int(offset)])
        with self._session() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        return [dict(r) for r in rows]

    def count_samples(self, status: str | None = None) -> int:
        query = "SELECT COUNT(*) FROM samples"
        params: list[Any] = []
        if status:
            query += " WHERE status=?"
            params.append(status)
        with self._session() as conn:
            row = conn.execute(query, tuple(params)).fetchone()
        return int(row[0]) if row else 0

    def set_sample_status(self, sample_id: str, status: str) -> int:
        """只改状态，不动其他字段（reconcile 判定 incomplete 时用）。"""
        if status not in SAMPLE_STATUS:
            raise ValueError(f"非法样本状态 {status!r}")
        with self._session() as conn:
            cur = conn.execute(
                "UPDATE samples SET status=?, updated_at=? WHERE sample_id=?",
                (status, _now_iso(), sample_id))
        return int(cur.rowcount)

    def delete_sample(self, sample_id: str) -> int:
        with self._session() as conn:
            cur = conn.execute("DELETE FROM samples WHERE sample_id=?",
                               (sample_id,))
        return int(cur.rowcount)

    # ── 产物维护（reconcile 用）─────────────────────────────────────

    def delete_artifact(self, artifact_id: str) -> int:
        with self._session() as conn:
            cur = conn.execute("DELETE FROM artifacts WHERE artifact_id=?",
                               (artifact_id,))
        return int(cur.rowcount)

    def delete_artifacts_of_sample(self, sample_id: str) -> int:
        with self._session() as conn:
            cur = conn.execute("DELETE FROM artifacts WHERE sample_id=?",
                               (sample_id,))
        return int(cur.rowcount)

    def refresh_artifact(self, artifact_id: str, *, sha256: str,
                         size_bytes: int) -> int:
        """文件被重新生成后同步哈希与大小（内容变了但路径没变）。"""
        with self._session() as conn:
            cur = conn.execute(
                "UPDATE artifacts SET sha256=?, size_bytes=? WHERE artifact_id=?",
                (sha256, int(size_bytes), artifact_id))
        return int(cur.rowcount)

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
