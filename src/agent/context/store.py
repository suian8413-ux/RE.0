# -*- coding: utf-8 -*-
"""V4.3.1：文件上下文与会话关联（SQLite，运行时数据）。

设计约束（任务书 §4.1）：
  - actual_storage_path 必须来自真实保存结果，不根据原始文件名拼接；
  - 每个文件有稳定 file_id，可在后续请求/确认/刷新后重新解析；
  - conversation_id 只用于关联，不作为路径；
  - 运行库位于 output/agent/（.gitignore 已忽略），不进入版本库。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_SCHEMA = """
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
    worker_id TEXT NOT NULL DEFAULT '',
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


def now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class _BaseStore:
    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()
        self.db_path = self.root / "output" / "agent" / "agent_context.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_lock = threading.Lock()
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.db_path), timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    @contextmanager
    def _session(self):
        """提交并强制关闭连接；sqlite3 的连接上下文不会自动 close。"""
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _ensure_schema(self) -> None:
        with self._init_lock:
            with self._session() as connection:
                connection.executescript(_SCHEMA)
                # 兼容 V4.3.1 旧库：补充 worker_id 列（服务重启识别）
                columns = {row["name"] for row in connection.execute(
                    "PRAGMA table_info(tasks)").fetchall()}
                if "worker_id" not in columns:
                    connection.execute(
                        "ALTER TABLE tasks ADD COLUMN worker_id TEXT"
                        " NOT NULL DEFAULT ''")


class FileStore(_BaseStore):
    """上传文件注册表 + 会话最近文件。"""

    def add(self, *, original_filename: str, stored_filename: str,
            actual_storage_path: str, file_size: int, sha256: str,
            conversation_id: str, validation_status: str,
            validation_detail: str = "",
            available_actions: list[dict[str, Any]] | None = None,
            mesh: dict[str, Any] | None = None,
            file_type: str = "") -> dict[str, Any]:
        file_id = f"file_{uuid.uuid4().hex[:16]}"
        suffix = Path(original_filename).suffix.lower().lstrip(".")
        record = {
            "file_id": file_id,
            "original_filename": original_filename,
            "stored_filename": stored_filename,
            "actual_storage_path": str(Path(actual_storage_path).resolve()),
            "file_type": file_type or suffix,
            "file_size": int(file_size),
            "sha256": sha256,
            "upload_status": "stored",
            "validation_status": validation_status,
            "validation_detail": validation_detail,
            "conversation_id": conversation_id,
            "upload_timestamp": now_text(),
            "available_actions": available_actions or [],
            "mesh": mesh or {},
        }
        with self._session() as connection:
            connection.execute(
                "INSERT INTO files (file_id, original_filename, stored_filename,"
                " actual_storage_path, file_type, file_size, sha256,"
                " upload_status, validation_status, validation_detail,"
                " conversation_id, upload_timestamp, available_actions,"
                " mesh_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (file_id, original_filename, stored_filename,
                 record["actual_storage_path"], record["file_type"],
                 record["file_size"], sha256, "stored", validation_status,
                 validation_detail, conversation_id,
                 record["upload_timestamp"],
                 json.dumps(record["available_actions"], ensure_ascii=False),
                 json.dumps(mesh, ensure_ascii=False, default=str)))
            connection.execute(
                "INSERT INTO conversations (conversation_id, last_file_id,"
                " updated_at) VALUES (?,?,?)"
                " ON CONFLICT(conversation_id) DO UPDATE SET"
                " last_file_id=excluded.last_file_id,"
                " updated_at=excluded.updated_at",
                (conversation_id, file_id, now_text()))
        return record

    def update_actions(self, file_id: str,
                       actions: list[dict[str, Any]]) -> None:
        with self._session() as connection:
            connection.execute(
                "UPDATE files SET available_actions=? WHERE file_id=?",
                (json.dumps(actions, ensure_ascii=False), file_id))

    def get(self, file_id: str) -> dict[str, Any] | None:
        if not file_id:
            return None
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM files WHERE file_id=?", (file_id,)).fetchone()
        return self._to_dict(row) if row else None

    def get_last_for_conversation(
            self, conversation_id: str) -> dict[str, Any] | None:
        if not conversation_id:
            return None
        with self._session() as connection:
            row = connection.execute(
                "SELECT f.* FROM conversations c JOIN files f"
                " ON f.file_id = c.last_file_id"
                " WHERE c.conversation_id=?", (conversation_id,)).fetchone()
        return self._to_dict(row) if row else None

    @staticmethod
    def _to_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        try:
            item["available_actions"] = json.loads(
                item.get("available_actions") or "[]")
        except ValueError:
            item["available_actions"] = []
        raw_mesh = item.pop("mesh_json", "{}")
        try:
            item["mesh"] = json.loads(raw_mesh or "{}")
        except ValueError:
            item["mesh"] = {}
        return item

    @staticmethod
    def sha256_of(path: str | Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()


class TaskStore(_BaseStore):
    """任务记录 + 事件流（为暂停/恢复/取消/SSE 预留字段）。"""

    TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}

    @staticmethod
    def _retry_write(action, attempts: int = 4) -> Any:
        """SQLite 瞬时 readonly/locked/busy 重试；每次重新开连接。"""
        last: Exception | None = None
        for index in range(attempts):
            try:
                return action()
            except sqlite3.OperationalError as exc:
                message = str(exc).lower()
                if not any(key in message
                           for key in ("readonly", "locked", "busy")):
                    raise
                last = exc
                time.sleep(0.15 * (index + 1))
        assert last is not None
        raise last

    def create(self, *, task_id: str, conversation_id: str, file_id: str,
               goal: str, kind: str, status: str,
               plan: dict[str, Any], plan_version: int = 1,
               worker_id: str = "") -> dict[str, Any]:
        stamp = now_text()

        def _do_insert() -> None:
            with self._session() as connection:
                connection.execute(
                    "INSERT INTO tasks (task_id, conversation_id, file_id,"
                    " goal, kind, status, plan_version, plan_json, error,"
                    " worker_id, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (task_id, conversation_id, file_id, goal, kind, status,
                     int(plan_version),
                     json.dumps(plan, ensure_ascii=False, default=str),
                     "", worker_id, stamp, stamp))

        self._retry_write(_do_insert)
        self.add_event(task_id, "task_created", status=status, detail=goal)
        return self.get(task_id) or {}

    def update(self, task_id: str, *, status: str | None = None,
               plan: dict[str, Any] | None = None,
               error: str | None = None,
               plan_version: int | None = None) -> None:
        fields: list[str] = []
        values: list[Any] = []
        if status is not None:
            fields.append("status=?")
            values.append(status)
        if plan is not None:
            fields.append("plan_json=?")
            values.append(json.dumps(plan, ensure_ascii=False, default=str))
        if error is not None:
            fields.append("error=?")
            values.append(error)
        if plan_version is not None:
            fields.append("plan_version=?")
            values.append(int(plan_version))
        fields.append("updated_at=?")
        values.append(now_text())
        values.append(task_id)

        def _do() -> None:
            with self._session() as connection:
                connection.execute(
                    f"UPDATE tasks SET {', '.join(fields)} WHERE task_id=?",
                    tuple(values))

        self._retry_write(_do)

    def get(self, task_id: str) -> dict[str, Any] | None:
        if not task_id:
            return None
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        try:
            item["plan"] = json.loads(item.get("plan_json") or "{}")
        except ValueError:
            item["plan"] = {}
        item.pop("plan_json", None)
        return item

    def add_event(self, task_id: str, event_type: str, *,
                  step_id: str = "", status: str = "",
                  detail: str = "") -> None:
        def _do() -> None:
            with self._session() as connection:
                connection.execute(
                    "INSERT INTO task_events (task_id, ts, event_type, step_id,"
                    " status, detail) VALUES (?,?,?,?,?,?)",
                    (task_id, now_text(), event_type, step_id, status,
                     str(detail)[:2000]))

        self._retry_write(_do)

    def events(self, task_id: str, limit: int = 300) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM task_events WHERE task_id=?"
                " ORDER BY event_id ASC LIMIT ?", (task_id, int(limit))
            ).fetchall()
        return [dict(row) for row in rows]

    def list(self, *, limit: int = 20,
             status: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM tasks"
        params: list[Any] = []
        if status:
            query += " WHERE status=?"
            params.append(status)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(int(limit))
        with self._session() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            try:
                item["plan"] = json.loads(item.pop("plan_json", "{}") or "{}")
            except ValueError:
                item["plan"] = {}
            items.append(item)
        return items
