# -*- coding: utf-8 -*-
"""事实库 `agent_context.db` 的迁移链（ADR-006 / ADR-008）。

版本历史：
  v1  原始 V4.3.1 四表（tasks 无 worker_id）
  v2  收编既有 ad-hoc 的 ALTER：tasks.worker_id
  v3  tasks.sample_id            —— M4-A2，任务产出哪个样本
  v4  tasks.issuer_instance_id   —— M4-A4，票据签发实例
  v5  task_artifacts             —— M4-A2，任务↔产物显式边
  v6  chat_messages              —— V5 Phase 3 收编进版本管理

v1 有意保留「无 worker_id」的原始结构，让新库与老库走同一条迁移链，
这样任何一条路径都能被测到，而不是「新库直接建成最终形态」的捷径。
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
from .sqlite import table_columns, table_names

_V1_TABLES = """
CREATE TABLE IF NOT EXISTS files (
    file_id TEXT PRIMARY KEY,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    actual_storage_path TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    upload_status TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    validation_detail TEXT NOT NULL DEFAULT '',
    conversation_id TEXT NOT NULL,
    upload_timestamp TEXT NOT NULL,
    available_actions TEXT NOT NULL DEFAULT '[]',
    mesh_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_files_conversation
    ON files(conversation_id, upload_timestamp);

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    last_file_id TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL DEFAULT '',
    file_id TEXT NOT NULL DEFAULT '',
    goal TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    plan_version INTEGER NOT NULL DEFAULT 1,
    plan_json TEXT NOT NULL DEFAULT '{}',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_conversation
    ON tasks(conversation_id, created_at);

CREATE TABLE IF NOT EXISTS task_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    event_type TEXT NOT NULL,
    step_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_events_task ON task_events(task_id, event_id);
"""

_V6_CHAT = """
CREATE TABLE IF NOT EXISTS chat_messages (
    message_id      TEXT PRIMARY KEY,
    client_msg_id   TEXT NOT NULL DEFAULT '',
    conversation_id TEXT NOT NULL,
    seq             INTEGER NOT NULL,
    role            TEXT NOT NULL,
    content         TEXT NOT NULL,
    message_type    TEXT NOT NULL DEFAULT 'text',
    task_id         TEXT NOT NULL DEFAULT '',
    metadata_json   TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_messages_seq
    ON chat_messages(conversation_id, seq);
CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_messages_client
    ON chat_messages(client_msg_id) WHERE client_msg_id != '';
CREATE INDEX IF NOT EXISTS idx_chat_messages_conv
    ON chat_messages(conversation_id, message_id);
"""


def _add_column(conn: sqlite3.Connection, table: str, column: str,
                ddl: str) -> None:
    """幂等加列：只有确实缺列时才 ALTER。"""
    if column in table_columns(conn, table):
        return
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def _v1_baseline(conn: sqlite3.Connection) -> None:
    for statement in _V1_TABLES.split(";"):
        if statement.strip():
            conn.execute(statement)


def _v2_worker_id(conn: sqlite3.Connection) -> None:
    _add_column(conn, "tasks", "worker_id", "TEXT NOT NULL DEFAULT ''")


def _v3_sample_id(conn: sqlite3.Connection) -> None:
    _add_column(conn, "tasks", "sample_id", "TEXT NOT NULL DEFAULT ''")


def _v4_issuer_instance(conn: sqlite3.Connection) -> None:
    _add_column(conn, "tasks", "issuer_instance_id",
                "TEXT NOT NULL DEFAULT ''")


def _v5_task_artifacts(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_artifacts (
            task_id     TEXT NOT NULL,
            artifact_id TEXT NOT NULL,
            sample_id   TEXT NOT NULL,
            step_id     TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL,
            PRIMARY KEY (task_id, artifact_id),
            FOREIGN KEY (task_id) REFERENCES tasks(task_id) ON DELETE CASCADE
        )""")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_task_artifacts_sample"
        " ON task_artifacts(sample_id)")


def _v6_chat_messages(conn: sqlite3.Connection) -> None:
    for statement in _V6_CHAT.split(";"):
        if statement.strip():
            conn.execute(statement)


CONTEXT_MIGRATIONS: list[Migration] = [
    Migration(1, "baseline_v431", _v1_baseline,
              "V4.3.1 四表：files / conversations / tasks / task_events"),
    Migration(2, "tasks.worker_id", _v2_worker_id,
              "服务重启识别 worker（收编原 ad-hoc ALTER）"),
    Migration(3, "tasks.sample_id", _v3_sample_id,
              "任务产出的样本 ID"),
    Migration(4, "tasks.issuer_instance_id", _v4_issuer_instance,
              "票据签发实例，跨实例出示时报明确错误"),
    Migration(5, "task_artifacts", _v5_task_artifacts,
              "任务↔产物显式关联（artifact_id 跨库逻辑引用，无 FK）"),
    Migration(6, "chat_messages", _v6_chat_messages,
              "会话消息表（V5 Phase 3，收编进版本管理）"),
]


# V4.3.1 原始四表。v1 要求四表齐备——只有 tasks 的库不是 v1。
V431_TABLES = frozenset({"files", "conversations", "tasks", "task_events"})


def _has_table(name: str) -> Callable[[sqlite3.Connection], bool]:
    return lambda conn: name in table_names(conn)


def _has_task_column(name: str) -> Callable[[sqlite3.Connection], bool]:
    return lambda conn: name in table_columns(conn, "tasks")


def _v1_ready(conn: sqlite3.Connection) -> bool:
    return V431_TABLES <= table_names(conn)


# 版本 → (描述, 该版本必须存在的结构)。顺序即迁移顺序，必须连续。
CONTEXT_FEATURES: tuple[Feature, ...] = (
    (1, "V4.3.1 四表", _v1_ready),
    (2, "tasks.worker_id", _has_task_column("worker_id")),
    (3, "tasks.sample_id", _has_task_column("sample_id")),
    (4, "tasks.issuer_instance_id", _has_task_column("issuer_instance_id")),
    (5, "task_artifacts 表", _has_table("task_artifacts")),
    (6, "chat_messages 表", _has_table("chat_messages")),
)


def detect_context_version(conn: sqlite3.Connection) -> int:
    """按表结构判断实际版本（ADR-006）。

    **逐级累加**，不是只看最高特征：只有 v1..vN 的结构全部齐备才承认
    vN（见 ``migrations.detect_by_features``）。旧实现「有 chat_messages
    就是 v6」，在「chat_messages 在、task_artifacts 缺」的库上会谎报
    v6，于是 v5 被跳过、task_artifacts 永远补不上。
    """
    return detect_by_features(conn, CONTEXT_FEATURES)


def context_feature_gaps(conn: sqlite3.Connection) -> list[str]:
    """结构上缺了哪些版本特征；给版本不一致的报错提供可操作信息。"""
    return missing_features(conn, CONTEXT_FEATURES)


def migrate_context(db_path, *, backup_dir=None):
    """把事实库升到最新版本。"""
    from .migrations import run_migrations

    return run_migrations(db_path, CONTEXT_MIGRATIONS,
                          detector=detect_context_version,
                          explain=context_feature_gaps,
                          label="agent_context", backup_dir=backup_dir)
