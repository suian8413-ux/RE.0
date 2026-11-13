<<<<<<< HEAD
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
from typing import TYPE_CHECKING, Any

from src.agent.persistence import (
    MigrationError,
    connect,
    migrate_context,
    prune_backups,
    raw_connect,
    transaction,
)

if TYPE_CHECKING:
    from src.agent.persistence import MigrationReport

# 表结构已迁移到 src/agent/persistence/context_schema.py 的版本化迁移链
# （M4-A1）。此处不再保留 _SCHEMA 常量：`CREATE TABLE IF NOT EXISTS` 对已存在
# 的表不生效，新加列永远不会出现在旧库里，这正是 M4-A 要修的缺陷。


def now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class _BaseStore:
    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()
        self.db_path = self.root / "output" / "agent" / "agent_context.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_dir = self.db_path.parent / "backups"
        self._init_lock = threading.Lock()
        self.last_migration: "MigrationReport | None" = None
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        # busy_timeout / WAL / foreign_keys 统一由 persistence.connect 设置
        return connect(self.db_path)

    @contextmanager
    def _session(self):
        """提交并强制关闭连接；sqlite3 的连接上下文不会自动 close。"""
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def _strict_write(self):
        """严格写事务：事务一开始就取写锁，把「读-算-写」变成不可分割的一段。

        为什么需要：业务连接用的是 Python 默认的延迟事务，`SELECT` 不开启
        写事务。于是「先读 MAX(seq) 再 INSERT」这类写法在并发下会读到同一个
        值，撞上唯一索引。ADR-007 允许 `raw_connect + transaction` 用于这种
        小范围严格原子块——这里正是。
        """
        connection = raw_connect(self.db_path)
        try:
            with transaction(connection, "IMMEDIATE"):
                yield connection
        finally:
            connection.close()

    def _ensure_schema(self) -> None:
        """版本化迁移（ADR-006/008），可反复调用。

        旧库（user_version=0）按表结构探测真实版本，不会被误标成最新。
        有数据的库在变更前自动 VACUUM INTO 备份。

        迁移报告**必须被消费**：`run_migrations` 失败会直接抛异常，走到
        这里还拿到 `ok=False` 只可能是新的失败路径——那也不能当作「库是
        好的」继续用。
        """
        with self._init_lock:
            report = migrate_context(
                self.db_path, backup_dir=self.backup_dir)
            self.last_migration = report
            if not report.ok or not report.data_preserved:
                raise MigrationError(
                    f"事实库迁移未通过完整性校验：{report.error or '未知原因'}；"
                    f"报告={report.to_dict()}")
            prune_backups(self.backup_dir)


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
               worker_id: str = "", sample_id: str = "",
               issuer_instance_id: str = "") -> dict[str, Any]:
        """创建任务记录。

        ``issuer_instance_id``（M4-A4）：创建该任务的进程实例。票据不落盘
        （ADR-004），重启后旧票必然失效——这个字段让启动恢复能区分
        「本实例上次留下的待确认任务」与「别的实例留下的」，
        从而给出可操作的提示而不是一句含糊的「票据无效」。
        """
        stamp = now_text()

        def _do_insert() -> None:
            with self._session() as connection:
                connection.execute(
                    "INSERT INTO tasks (task_id, conversation_id, file_id,"
                    " goal, kind, status, plan_version, plan_json, error,"
                    " worker_id, sample_id, issuer_instance_id,"
                    " created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (task_id, conversation_id, file_id, goal, kind, status,
                     int(plan_version),
                     json.dumps(plan, ensure_ascii=False, default=str),
                     "", worker_id, sample_id, issuer_instance_id,
                     stamp, stamp))

        self._retry_write(_do_insert)
        self.add_event(task_id, "task_created", status=status, detail=goal)
        return self.get(task_id) or {}

    def update(self, task_id: str, *, status: str | None = None,
               plan: dict[str, Any] | None = None,
               error: str | None = None,
               plan_version: int | None = None,
               sample_id: str | None = None) -> None:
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
        if sample_id is not None:
            fields.append("sample_id=?")
            values.append(sample_id)
        fields.append("updated_at=?")
        values.append(now_text())
        values.append(task_id)

        def _do() -> None:
            with self._session() as connection:
                connection.execute(
                    f"UPDATE tasks SET {', '.join(fields)} WHERE task_id=?",
                    tuple(values))

        self._retry_write(_do)

    # ── 任务 ↔ 产物显式关联（M4-A2）─────────────────────────────────
    # artifact_id 是**跨库逻辑引用**：产物库可整体重建，因此不能设外键。
    # task_id 是同库引用，设了外键并级联删除。

    def link_artifacts(self, task_id: str, sample_id: str,
                       artifact_ids: list[str],
                       step_id: str = "") -> int:
        """幂等登记：重复关联不报错、不产生重复行。"""
        rows = [(task_id, str(aid), sample_id, step_id, now_text())
                for aid in artifact_ids if aid]
        if not rows:
            return 0

        def _do() -> int:
            with self._session() as connection:
                exists = connection.execute(
                    "SELECT 1 FROM tasks WHERE task_id=?", (task_id,)).fetchone()
                if not exists:
                    # 显式报错：外键会抛 "FOREIGN KEY constraint failed"，
                    # 对调用方而言信息量不足，无法判断是哪个前提没满足
                    raise LookupError(f"任务 {task_id} 不存在，无法关联产物")
                before = connection.execute(
                    "SELECT COUNT(*) FROM task_artifacts WHERE task_id=?",
                    (task_id,)).fetchone()[0]
                connection.executemany(
                    "INSERT OR IGNORE INTO task_artifacts"
                    " (task_id, artifact_id, sample_id, step_id, created_at)"
                    " VALUES (?,?,?,?,?)", rows)
                after = connection.execute(
                    "SELECT COUNT(*) FROM task_artifacts WHERE task_id=?",
                    (task_id,)).fetchone()[0]
                return int(after) - int(before)

        return self._retry_write(_do)

    def artifacts_of_task(self, task_id: str) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM task_artifacts WHERE task_id=?"
                " ORDER BY created_at, artifact_id", (task_id,)).fetchall()
        return [dict(row) for row in rows]

    def tasks_of_sample(self, sample_id: str,
                        limit: int = 50) -> list[dict[str, Any]]:
        """某个样本由哪些任务产出（M4-B 详情页用）。

        按 task_id 去重：一个任务可能关联同一批里的多个产物。
        """
        with self._session() as connection:
            rows = connection.execute(
                "SELECT task_id, MIN(created_at) AS created_at,"
                " COUNT(*) AS artifact_count"
                " FROM task_artifacts WHERE sample_id=?"
                " GROUP BY task_id ORDER BY created_at DESC LIMIT ?",
                (sample_id, int(limit))).fetchall()
        return [dict(row) for row in rows]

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


# ═══════════════════════════════════════════════════════════════
# V5 Phase 3（A1）：会话消息持久化
# 纪律：同一 agent_context.db 内新增表；不建独立对话数据库；
#       Message 与 Task/Event 职责分离（工具事件不伪装消息）。
# 表结构见 persistence/context_schema.py 的 v6 迁移。
# ═══════════════════════════════════════════════════════════════


class ChatStore(_BaseStore):
    """会话消息表（V5）：seq 会话内严格递增；client_msg_id 幂等。"""

    @staticmethod
    def _retry_write(action, attempts: int = 4) -> Any:
        """SQLite 瞬时 readonly/locked/busy 重试（与 TaskStore 同策略）。"""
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

    def add_message(self, *, conversation_id: str, role: str, content: str,
                    message_type: str = "text", task_id: str = "",
                    metadata: dict[str, Any] | None = None,
                    client_msg_id: str = "") -> dict[str, Any]:
        """写入一条消息；client_msg_id 命中幂等索引时返回既有消息。

        M4：seq 是「读 MAX(seq)+1 再插」算出来的，不是数据库自增。旧的
        写法在延迟事务里读、在提交时写，同会话两个并发写入会算出同一个
        seq，撞上 (conversation_id, seq) 唯一索引抛 IntegrityError；而重试
        白名单只认 OperationalError，于是这条消息直接丢了（调用方看到 500，
        库里查不到）。现在用 BEGIN IMMEDIATE 先取写锁，读-算-写连成一段。

        client_msg_id 的唯一索引是另一回事：撞上说明同一条消息已经写进去
        了，属于幂等命中，返回既有行而不是报错。
        """
        if client_msg_id:
            existing = self.find_by_client_msg_id(client_msg_id)
            if existing:
                return existing
        message_id = f"msg_{uuid.uuid4().hex[:16]}"

        def _do_insert() -> None:
            with self._strict_write() as connection:
                row = connection.execute(
                    "SELECT COALESCE(MAX(seq),0)+1 AS nxt FROM chat_messages"
                    " WHERE conversation_id=?", (conversation_id,)).fetchone()
                connection.execute(
                    "INSERT INTO chat_messages (message_id, client_msg_id,"
                    " conversation_id, seq, role, content, message_type,"
                    " task_id, metadata_json, created_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (message_id, client_msg_id, conversation_id,
                     int(row["nxt"]), role, str(content)[:8000],
                     message_type, task_id,
                     json.dumps(metadata or {}, ensure_ascii=False,
                                default=str),
                     now_text()))

        try:
            self._retry_write(_do_insert)
        except sqlite3.IntegrityError:
            if client_msg_id:
                existing = self.find_by_client_msg_id(client_msg_id)
                if existing:
                    return existing
            raise
        return self.get_message(message_id) or {}

    def find_by_client_msg_id(self, client_msg_id: str) -> dict | None:
        if not client_msg_id:
            return None
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM chat_messages WHERE client_msg_id=?",
                (client_msg_id,)).fetchone()
        return self._to_dict(row) if row else None

    def get_message(self, message_id: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM chat_messages WHERE message_id=?",
                (message_id,)).fetchone()
        return self._to_dict(row) if row else None

    def list_messages(self, conversation_id: str, *,
                      after_seq: int = 0, limit: int = 200
                      ) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM chat_messages WHERE conversation_id=?"
                " AND seq>? ORDER BY seq ASC LIMIT ?",
                (conversation_id, int(after_seq), int(limit))).fetchall()
        return [self._to_dict(row) for row in rows]

    def conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        """最近会话列表（按最后消息时间倒序）。"""
        with self._session() as connection:
            rows = connection.execute(
                "SELECT conversation_id, MAX(seq) AS last_seq,"
                " COUNT(*) AS message_count, MAX(created_at) AS last_at"
                " FROM chat_messages GROUP BY conversation_id"
                " ORDER BY last_at DESC LIMIT ?", (int(limit),)).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _to_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        try:
            item["metadata"] = json.loads(item.get("metadata_json") or "{}")
        except ValueError:
            item["metadata"] = {}
        item.pop("metadata_json", None)
        return item
=======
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
    """任务记录 + 事件流（为暂停/恢复/取消/SSE 预留字段）。

    事件监听器（RE0-CHARACTER-MIGRATION-001 M3 新增）：
      - add_event 写库**成功后**通知已注册监听器（post-commit），把 task_events
        行以 dict 形式交给下游（Character System 等旁路消费者）；
      - 监听器是**旁路**：回调异常被吞掉、绝不外溢，通知失败不影响写库结果，
        也不改变任何任务语义（顺序/成败判定/事实源地位均不变）；
      - TaskStore 自身不知道任何监听方（Character 是谁与它无关）——
        "Task System 通知 Character System，而不是被它控制"；
      - **同步时延耦合**（审查 F8 登记）：通知在调用方线程内同步执行，当前
        消费者全内存 O(1) 开销可接受；未来接慢消费者时必须改队列异步化，
        届时同步契约同步修订；
      - **禁止监听器内同步写同库**（审查 F-N12）：回调里调用 add_event 会
        形成"写→通知→写"无限递归。监听器契约 = 只读消费 + 外部副作用。
    """

    TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}

    def __init__(self, root_dir: str | Path) -> None:
        super().__init__(root_dir)
        self._event_listeners: list[Any] = []
        self._listener_lock = threading.Lock()

    def add_event_listener(self, listener: Any) -> bool:
        """注册事件监听器；同一监听器重复注册返回 False（幂等）。

        判等用 ``==`` 而非 ``is``：绑定方法每次属性访问都会生成新对象，
        ``is`` 会让 remove/listener 幂等判定永久失效（I-5 集成测试实测）。
        """
        with self._listener_lock:
            if any(existing == listener for existing in self._event_listeners):
                return False
            self._event_listeners.append(listener)
            return True

    def remove_event_listener(self, listener: Any) -> None:
        with self._listener_lock:
            self._event_listeners = [
                existing for existing in self._event_listeners
                if existing != listener]

    def _notify_listeners(self, record: dict[str, Any]) -> None:
        with self._listener_lock:
            listeners = list(self._event_listeners)
        for listener in listeners:
            try:
                listener(record)
            except Exception:
                pass  # 旁路通知：监听器异常绝不外溢（含 KeyboardInterrupt 以外的一切）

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
        stamp = now_text()  # 事件时间戳取首次尝试时刻（重试期间不漂移）
        inserted: list[int] = []  # 成功写入行的自增 event_id（lastrowid）

        def _do() -> None:
            with self._session() as connection:
                cursor = connection.execute(
                    "INSERT INTO task_events (task_id, ts, event_type, step_id,"
                    " status, detail) VALUES (?,?,?,?,?,?)",
                    (task_id, stamp, event_type, step_id, status,
                     str(detail)[:2000]))
                inserted.clear()
                inserted.append(int(cursor.lastrowid or 0))

        self._retry_write(_do)
        # post-commit 旁路通知（M3）：行快照携带真实自增 event_id——Character
        # 协议 dedup_key 优先用 event_id，同秒同型事件不会因秒级 ts 哈希退化
        # 而被误判重复（审查修复 F3）。
        self._notify_listeners({
            "event_id": str(inserted[0]) if inserted else "",
            "task_id": task_id,
            "ts": stamp,
            "event_type": event_type,
            "step_id": step_id,
            "status": status,
            "detail": str(detail)[:2000],
        })

    def recent_events(self, limit: int = 80) -> list[dict[str, Any]]:
        """跨任务最近事件（时间正序）。Character 工作台时间线数据源——
        复用 task_events 事实源，不新建存储（CHAR-AUTO-002.1 §7.5 决策）。"""
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM (SELECT * FROM task_events"
                " ORDER BY event_id DESC LIMIT ?)"
                " ORDER BY event_id ASC", (int(limit),)).fetchall()
        return [dict(r) for r in rows]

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


# ═══════════════════════════════════════════════════════════════
# V5 Phase 3（A1）：会话消息持久化（A1U3_conversation_persistence_contract）
# 纪律：同一 agent_context.db 内新增表；不建独立对话数据库；
#       Message 与 Task/Event 职责分离（工具事件不伪装消息）。
# ═══════════════════════════════════════════════════════════════

_CHAT_SCHEMA = """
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


class ChatStore(_BaseStore):
    """会话消息表（V5）：seq 会话内严格递增；client_msg_id 幂等。"""

    @staticmethod
    def _retry_write(action, attempts: int = 4) -> Any:
        """SQLite 瞬时 readonly/locked/busy 重试（与 TaskStore 同策略）。"""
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

    def __init__(self, root_dir: str | Path) -> None:
        super().__init__(root_dir)
        with self._init_lock:
            with self._session() as connection:
                connection.executescript(_CHAT_SCHEMA)

    def add_message(self, *, conversation_id: str, role: str, content: str,
                    message_type: str = "text", task_id: str = "",
                    metadata: dict[str, Any] | None = None,
                    client_msg_id: str = "") -> dict[str, Any]:
        """写入一条消息；client_msg_id 命中幂等索引时返回既有消息。"""
        if client_msg_id:
            existing = self.find_by_client_msg_id(client_msg_id)
            if existing:
                return existing
        message_id = f"msg_{uuid.uuid4().hex[:16]}"

        def _do_insert() -> None:
            with self._session() as connection:
                row = connection.execute(
                    "SELECT COALESCE(MAX(seq),0)+1 AS nxt FROM chat_messages"
                    " WHERE conversation_id=?", (conversation_id,)).fetchone()
                connection.execute(
                    "INSERT INTO chat_messages (message_id, client_msg_id,"
                    " conversation_id, seq, role, content, message_type,"
                    " task_id, metadata_json, created_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (message_id, client_msg_id, conversation_id,
                     int(row["nxt"]), role, str(content)[:8000],
                     message_type, task_id,
                     json.dumps(metadata or {}, ensure_ascii=False,
                                default=str),
                     now_text()))

        self._retry_write(_do_insert)
        return self.get_message(message_id) or {}

    def find_by_client_msg_id(self, client_msg_id: str) -> dict | None:
        if not client_msg_id:
            return None
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM chat_messages WHERE client_msg_id=?",
                (client_msg_id,)).fetchone()
        return self._to_dict(row) if row else None

    def get_message(self, message_id: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM chat_messages WHERE message_id=?",
                (message_id,)).fetchone()
        return self._to_dict(row) if row else None

    def list_messages(self, conversation_id: str, *,
                      after_seq: int = 0, limit: int = 200
                      ) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM chat_messages WHERE conversation_id=?"
                " AND seq>? ORDER BY seq ASC LIMIT ?",
                (conversation_id, int(after_seq), int(limit))).fetchall()
        return [self._to_dict(row) for row in rows]

    def conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        """最近会话列表（按最后消息时间倒序）。"""
        with self._session() as connection:
            rows = connection.execute(
                "SELECT conversation_id, MAX(seq) AS last_seq,"
                " COUNT(*) AS message_count, MAX(created_at) AS last_at"
                " FROM chat_messages GROUP BY conversation_id"
                " ORDER BY last_at DESC LIMIT ?", (int(limit),)).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _to_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        try:
            item["metadata"] = json.loads(item.get("metadata_json") or "{}")
        except ValueError:
            item["metadata"] = {}
        item.pop("metadata_json", None)
        return item
>>>>>>> main
