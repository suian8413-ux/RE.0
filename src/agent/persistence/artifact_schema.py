# -*- coding: utf-8 -*-
"""派生库 `artifact_registry.sqlite3` 的迁移链。

版本历史：
  v1  artifacts + qc_reports（M3-B 原始结构）
  v2  samples —— ADR-002：样本实体，可由 manifest 重建
  v3  查询索引 —— 支撑 M4-B 的分页/过滤/排序

派生库不备份（ADR-001）：丢了可以 reconcile 重扫磁盘重建。
"""
from __future__ import annotations

import sqlite3
from typing import Callable

from .migrations import (
    Migration,
    Feature,
    detect_by_features,
    missing_features,
)
from .sqlite import index_names, table_names

_V1_TABLES = """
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

_V2_SAMPLES = """
CREATE TABLE IF NOT EXISTS samples (
    sample_id    TEXT PRIMARY KEY,
    sample_kind  TEXT NOT NULL DEFAULT 'uploaded',
    jaw          TEXT NOT NULL DEFAULT 'unknown',
    mode         TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'registered',
    tooth_count  INTEGER NOT NULL DEFAULT 0,
    source_path  TEXT NOT NULL DEFAULT '',
    manifest_sha TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_samples_status ON samples(status, updated_at);
CREATE INDEX IF NOT EXISTS idx_samples_created ON samples(created_at);
"""

_V3_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_artifacts_kind ON artifacts(sample_id, kind);
CREATE INDEX IF NOT EXISTS idx_artifacts_fdi ON artifacts(sample_id, fdi_id);
CREATE INDEX IF NOT EXISTS idx_qc_type ON qc_reports(sample_id, qc_type);
"""


def _run_script(conn: sqlite3.Connection, script: str) -> None:
    """逐条执行；不能用 executescript（它会先隐式 COMMIT，破坏事务原子性）。"""
    for statement in script.split(";"):
        if statement.strip():
            conn.execute(statement)


def _v1_baseline(conn: sqlite3.Connection) -> None:
    _run_script(conn, _V1_TABLES)


def _v2_samples(conn: sqlite3.Connection) -> None:
    _run_script(conn, _V2_SAMPLES)


def _v3_indexes(conn: sqlite3.Connection) -> None:
    _run_script(conn, _V3_INDEXES)


ARTIFACT_MIGRATIONS: list[Migration] = [
    Migration(1, "baseline_m3b", _v1_baseline,
              "M3-B 产物与 QC 登记表"),
    Migration(2, "samples", _v2_samples,
              "样本实体（ADR-002：派生数据，可由 manifest 重建）"),
    Migration(3, "query_indexes", _v3_indexes,
              "M4-B 分页/过滤所需索引"),
]

_EXPECTED_INDEXES = ("idx_artifacts_kind", "idx_artifacts_fdi", "idx_qc_type")


def _has_table(name: str) -> Callable[[sqlite3.Connection], bool]:
    return lambda conn: name in table_names(conn)


def _v3_ready(conn: sqlite3.Connection) -> bool:
    names = index_names(conn)
    return all(name in names for name in _EXPECTED_INDEXES)


# 逐级累加：v1 只要求 artifacts，v2 要求 artifacts+samples，
# v3 要求 artifacts+samples+索引——缺 samples 却建了索引的库不会被谎报成 v3。
ARTIFACT_FEATURES: tuple[Feature, ...] = (
    (1, "artifacts 表", _has_table("artifacts")),
    (2, "samples 表", _has_table("samples")),
    (3, "查询索引", _v3_ready),
)


def detect_artifact_version(conn: sqlite3.Connection) -> int:
    return detect_by_features(conn, ARTIFACT_FEATURES)


def artifact_feature_gaps(conn: sqlite3.Connection) -> list[str]:
    return missing_features(conn, ARTIFACT_FEATURES)


def migrate_artifacts(db_path):
    """派生库迁移：不备份（可重建）。"""
    from .migrations import run_migrations

    return run_migrations(db_path, ARTIFACT_MIGRATIONS,
                          detector=detect_artifact_version,
                          explain=artifact_feature_gaps,
                          label="artifact_registry", backup_dir=None)
