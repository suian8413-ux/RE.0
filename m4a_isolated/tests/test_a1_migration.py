# -*- coding: utf-8 -*-
"""M4-A1 迁移框架与统一连接策略验收测试。

运行： <venv-python> m4a_isolated/tests/test_a1_migration.py
输出： m4a_isolated/logs/a1.{log,json}

覆盖（对应 ADR-006 / ADR-007 / ADR-008）：
  T1  新库全量建表到最新版本
  T2  重复执行幂等
  T3  V4.3.1 老库（v1，无 worker_id）升级，旧数据不丢失
  T4  迁移前的备份是有效的 v1 快照
  T5  v2 老库（已有 worker_id）升级，既有值保留
  T6  版本超前拒绝启动
  T7  user_version 与表结构不一致拒绝
  T8  迁移中途异常 → 整条链回滚，user_version 不变
  T9  派生库 v0 → v3
  T10 派生库重复迁移幂等
  T11 session() 异常回滚
  T12 transaction() 嵌套用 SAVEPOINT，内层失败不牵连外层
  T13 业务连接不得用于 transaction()
  T14 连接不泄漏（进程句柄计数）
  T15 静态断言：src/ 下除 persistence 外无裸 sqlite3.connect
  T16 prune_backups 清理过期备份
  T17 迁移报告的数据完整性字段正确

全部在临时目录内进行，不触碰仓库内任何既有库。
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ISO = HERE.parent
REPO = ISO.parent
sys.path.insert(0, str(REPO))

from src.agent.persistence import (  # noqa: E402
    Migration,
    MigrationError,
    connect,
    detect_artifact_version,
    detect_context_version,
    inspect_versions,
    migrate_artifacts,
    migrate_context,
    prune_backups,
    raw_connect,
    run_migrations,
    session,
    table_columns,
    table_names,
    transaction,
)

LOGS = ISO / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

PASS = 0
FAIL = 0
RESULTS: list[dict] = []
TMP = Path(tempfile.mkdtemp(prefix="m4a_a1_"))


def log(message: str) -> None:
    print(message, flush=True)


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        RESULTS.append({"name": name, "ok": True, "detail": detail})
        log(f"PASS  {name}" + (f"  [{detail}]" if detail else ""))
    else:
        FAIL += 1
        RESULTS.append({"name": name, "ok": False, "detail": detail})
        log(f"FAIL  {name}" + (f"  [{detail}]" if detail else ""))


def eq(actual, expected, name: str) -> None:
    check(name, actual == expected, f"实际={actual!r} 期望={expected!r}")


def section(title: str) -> None:
    log("")
    log(f"--- {title} " + "-" * max(0, 58 - len(title)))


# ══════════════════════════════════════════════════════════════
# 构造老库的辅助
# ══════════════════════════════════════════════════════════════

_V1_SQL = """
CREATE TABLE files (
    file_id TEXT PRIMARY KEY, original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL, actual_storage_path TEXT NOT NULL,
    file_type TEXT NOT NULL, file_size INTEGER NOT NULL, sha256 TEXT NOT NULL,
    upload_status TEXT NOT NULL, validation_status TEXT NOT NULL,
    validation_detail TEXT NOT NULL DEFAULT '', conversation_id TEXT NOT NULL,
    upload_timestamp TEXT NOT NULL, available_actions TEXT NOT NULL DEFAULT '[]',
    mesh_json TEXT NOT NULL DEFAULT '{}');
CREATE TABLE conversations (conversation_id TEXT PRIMARY KEY,
    last_file_id TEXT, updated_at TEXT NOT NULL);
CREATE TABLE tasks (
    task_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL DEFAULT '',
    file_id TEXT NOT NULL DEFAULT '', goal TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
    plan_version INTEGER NOT NULL DEFAULT 1, plan_json TEXT NOT NULL DEFAULT '{}',
    error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL);
CREATE TABLE task_events (event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL, ts TEXT NOT NULL, event_type TEXT NOT NULL,
    step_id TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '');
"""


def make_v1_db(path: Path) -> None:
    """V4.3.1 原始库：4 表，tasks 无 worker_id，user_version=0。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(_V1_SQL)
    conn.executemany(
        "INSERT INTO files (file_id, original_filename, stored_filename,"
        " actual_storage_path, file_type, file_size, sha256, upload_status,"
        " validation_status, conversation_id, upload_timestamp)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [(f"f{i}", f"a{i}.stl", f"a{i}.stl", f"/x/a{i}.stl", "stl", 10 + i,
          f"hash{i}", "stored", "ok", "c1", "2026-01-0%d" % (i + 1))
         for i in range(3)])
    conn.executemany(
        "INSERT INTO tasks (task_id, conversation_id, goal, kind, status,"
        " plan_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        [(f"t{i}", "c1", f"目标{i}", "segmentation", "COMPLETED",
          '{"steps": []}', "2026-01-01", "2026-01-01") for i in range(2)])
    conn.executemany(
        "INSERT INTO task_events (task_id, ts, event_type, status)"
        " VALUES (?,?,?,?)",
        [(f"t{i}", "2026-01-01", "task_created", "COMPLETED") for i in range(3)])
    conn.commit()
    conn.close()


def count_rows(path: Path, table: str) -> int:
    conn = sqlite3.connect(path)
    try:
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    except sqlite3.Error:
        return -1
    finally:
        conn.close()


def handle_count() -> int:
    """当前进程句柄数（Windows）。非 Windows 返回 -1。"""
    if os.name != "nt":
        return -1
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    count = ctypes.c_ulong(0)
    ok = kernel32.GetProcessHandleCount(
        kernel32.GetCurrentProcess(), ctypes.byref(count))
    return int(count.value) if ok else -1


# ══════════════════════════════════════════════════════════════
# T1 / T2 新库与幂等
# ══════════════════════════════════════════════════════════════

def t1_new_database() -> None:
    section("T1 新库全量建表")
    path = TMP / "t1" / "agent_context.db"
    report = migrate_context(path)

    eq(report.initial_version, 0, "T1-1 空库起始版本为 0")
    eq(report.final_version, 6, "T1-2 迁移到最新版本 v6")
    eq(len(report.applied), 6, "T1-3 六条迁移全部执行")
    eq(report.ok, True, "T1-4 迁移报告成功")
    eq(report.backup_path, None, "T1-5 空库不产生备份（无可丢数据）")

    conn = sqlite3.connect(path)
    tables = sorted(r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
        " AND name NOT LIKE 'sqlite_%'"))
    uv = conn.execute("PRAGMA user_version").fetchone()[0]
    journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
    conn.close()

    eq(tables, ["chat_messages", "conversations", "files", "task_artifacts",
                "task_events", "tasks"], "T1-6 六张表齐备")
    eq(uv, 6, "T1-7 user_version 落库为 6")
    eq(str(journal).lower(), "wal", "T1-8 新库为 WAL 模式（迁移连接也设 WAL）")

    cols = table_columns(sqlite3.connect(path), "tasks")
    check("T1-9 tasks 具备 M4-A 新列",
          {"worker_id", "sample_id", "issuer_instance_id"} <= cols,
          str(sorted(cols)))


def t2_idempotent() -> None:
    section("T2 重复执行幂等")
    path = TMP / "t1" / "agent_context.db"
    report = migrate_context(path)
    eq(report.applied, [], "T2-1 二次迁移不执行任何迁移")
    eq(report.skipped, 6, "T2-2 六条全部跳过")
    eq(report.final_version, 6, "T2-3 版本不变")
    eq(report.ok, True, "T2-4 二次迁移仍报告成功")

    # 第三次也应稳定
    report3 = migrate_context(path)
    eq(report3.applied, [], "T2-5 三次迁移依然幂等")


# ══════════════════════════════════════════════════════════════
# T3 / T4 V4.3.1 老库
# ══════════════════════════════════════════════════════════════

def t3_legacy_v1() -> None:
    section("T3 V4.3.1 老库升级（v1 → v6）")
    path = TMP / "t3" / "agent_context.db"
    make_v1_db(path)
    backups = TMP / "t3" / "backups"

    before_files = count_rows(path, "files")
    before_tasks = count_rows(path, "tasks")
    before_events = count_rows(path, "task_events")

    probe = inspect_versions(path, detect_context_version)
    eq(probe["user_version"], 0, "T3-1 老库 user_version 为 0")
    eq(probe["detected"], 1, "T3-2 按表结构探测出真实版本 v1")
    check("T3-3 老库确实没有 worker_id 列",
          "worker_id" not in table_columns(sqlite3.connect(path), "tasks"))

    report = migrate_context(path, backup_dir=backups)

    eq(report.initial_version, 1, "T3-4 起始版本取自结构探测而非 user_version")
    eq(report.final_version, 6, "T3-5 升级到 v6")
    eq(len(report.applied), 5, "T3-6 只跑 v2~v6 五条")

    eq(count_rows(path, "files"), before_files, "T3-7 files 行数不丢失")
    eq(count_rows(path, "tasks"), before_tasks, "T3-8 tasks 行数不丢失")
    eq(count_rows(path, "task_events"), before_events,
       "T3-9 task_events 行数不丢失")
    eq(report.data_preserved, True, "T3-10 报告标记数据完整")

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM tasks WHERE task_id='t0'").fetchone()
    cols = set(row.keys())
    conn.close()
    check("T3-11 新列已加到老库", {"worker_id", "sample_id",
                                  "issuer_instance_id"} <= cols, str(sorted(cols)))
    eq(row["goal"], "目标0", "T3-12 老数据内容未被改写")
    eq(row["worker_id"], "", "T3-13 新列取默认值")

    check("T3-14 迁移前生成了备份", report.backup_path is not None
          and Path(report.backup_path).is_file(),
          str(report.backup_path))

    # 老库里那条 v1 数据在迁移后仍可按新列查询（真实可用，不是只看列存在）
    conn = sqlite3.connect(path)
    n = conn.execute("SELECT COUNT(*) FROM tasks WHERE sample_id=''").fetchone()[0]
    conn.close()
    eq(n, before_tasks, "T3-15 老行在新列上可按默认值过滤到")


def t4_backup_valid() -> None:
    section("T4 备份是有效的迁移前快照")
    path = TMP / "t3" / "agent_context.db"
    report = migrate_context(path, backup_dir=TMP / "t3" / "backups")
    # 已是最新，不会产生新备份；用上一轮留下的那份
    backups = sorted((TMP / "t3" / "backups").glob("*.bak"))
    check("T4-1 备份文件存在", len(backups) >= 1, f"{len(backups)} 个")

    bak = backups[0]
    conn = sqlite3.connect(bak)
    tables = sorted(r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
        " AND name NOT LIKE 'sqlite_%'"))
    uv = conn.execute("PRAGMA user_version").fetchone()[0]
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
    files = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    conn.close()

    eq(tables, ["conversations", "files", "task_events", "tasks"],
       "T4-2 备份保持 v1 的四表结构")
    eq(uv, 0, "T4-3 备份的 user_version 仍为 0（迁移从未发生）")
    check("T4-4 备份里没有 worker_id 列", "worker_id" not in cols, str(sorted(cols)))
    eq(files, 3, "T4-5 备份数据完整可读")
    check("T4-6 已是最新时不再重复备份", report.backup_path is None,
          str(report.backup_path))


def t5_legacy_v2() -> None:
    section("T5 v2 老库（已有 worker_id）升级")
    path = TMP / "t5" / "agent_context.db"
    make_v1_db(path)
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE tasks ADD COLUMN worker_id TEXT NOT NULL DEFAULT ''")
    conn.execute("UPDATE tasks SET worker_id='w_legacy' WHERE task_id='t0'")
    conn.commit()
    conn.close()

    probe = inspect_versions(path, detect_context_version)
    eq(probe["detected"], 2, "T5-1 探测为 v2")

    report = migrate_context(path)
    eq(report.initial_version, 2, "T5-2 从 v2 起跳")
    eq(len(report.applied), 4, "T5-3 执行 v3~v6 四条")
    eq(count_rows(path, "tasks"), 2, "T5-4 行数不变")

    conn = sqlite3.connect(path)
    w = conn.execute(
        "SELECT worker_id FROM tasks WHERE task_id='t0'").fetchone()[0]
    conn.close()
    eq(w, "w_legacy", "T5-5 既有 worker_id 值保留")


# ══════════════════════════════════════════════════════════════
# T6 / T7 / T8 拒绝与回滚
# ══════════════════════════════════════════════════════════════

def t6_future_version() -> None:
    section("T6 版本超前拒绝启动")
    path = TMP / "t6" / "agent_context.db"
    make_v1_db(path)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version=99")
    conn.commit()
    conn.close()

    try:
        migrate_context(path)
        check("T6-1 版本超前被拒绝", False, "未抛异常")
    except MigrationError as exc:
        message = str(exc)
        check("T6-1 版本超前被拒绝", True, message[:60])
        check("T6-2 错误信息指明「由更新版本写入」",
              "更新版本" in message, message[:80])
        check("T6-3 错误信息不含误导性的「结构不一致」",
              "不一致" not in message, message[:80])

    # 拒绝后库必须原样可用
    eq(count_rows(path, "tasks"), 2, "T6-4 拒绝后库仍可读且数据未动")


def t7_mismatch() -> None:
    section("T7 user_version 与表结构不一致")
    path = TMP / "t7" / "agent_context.db"
    migrate_context(path)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version=3")   # 结构是 v6，谎报 v3
    conn.commit()
    conn.close()

    try:
        migrate_context(path)
        check("T7-1 结构不一致被拒绝", False, "未抛异常")
    except MigrationError as exc:
        message = str(exc)
        check("T7-1 结构不一致被拒绝", True, message[:60])
        check("T7-2 错误信息同时给出两个版本号",
              "3" in message and "6" in message, message[:90])


def t8_failure_rollback() -> None:
    section("T8 迁移中途异常 → 整条链回滚")
    path = TMP / "t8" / "agent_context.db"

    def ok_step(conn):
        conn.execute("CREATE TABLE step_one (x INTEGER)")

    def boom(conn):
        conn.execute("CREATE TABLE step_two (x INTEGER)")
        raise RuntimeError("模拟迁移中途失败")

    def never(conn):
        conn.execute("CREATE TABLE step_three (x INTEGER)")

    chain = [
        Migration(1, "ok", ok_step),
        Migration(2, "boom", boom),
        Migration(3, "never", never),
    ]
    try:
        run_migrations(path, chain, detector=lambda c: 0, label="t8")
        check("T8-1 迁移失败抛出 MigrationError", False, "未抛异常")
    except MigrationError as exc:
        check("T8-1 迁移失败抛出 MigrationError", True, str(exc)[:60])
        check("T8-2 错误指明失败的迁移", "boom" in str(exc), str(exc)[:70])

    conn = sqlite3.connect(path)
    tables = sorted(r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
        " AND name NOT LIKE 'sqlite_%'"))
    uv = conn.execute("PRAGMA user_version").fetchone()[0]
    conn.close()

    eq(tables, [], "T8-3 整条链回滚，一张表都没留下")
    eq(uv, 0, "T8-4 user_version 停在迁移前")

    # 回滚后库仍可继续使用（用正确链条重跑应成功）
    good = [Migration(1, "ok", ok_step), Migration(2, "ok2", never)]
    report = run_migrations(path, good, detector=lambda c: 0, label="t8")
    eq(report.final_version, 2, "T8-5 回滚后可用正确链条重新迁移")


# ══════════════════════════════════════════════════════════════
# T9 / T10 派生库
# ══════════════════════════════════════════════════════════════

def t9_artifact_db() -> None:
    section("T9 派生库 v0 → v3")
    path = TMP / "t9" / "artifact_registry.sqlite3"
    report = migrate_artifacts(path)
    eq(report.initial_version, 0, "T9-1 空库起始 0")
    eq(report.final_version, 3, "T9-2 迁移到 v3")
    eq(report.backup_path, None, "T9-3 派生库不备份（ADR-001）")

    conn = sqlite3.connect(path)
    tables = sorted(r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
        " AND name NOT LIKE 'sqlite_%'"))
    idx = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'")}
    journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
    conn.close()

    eq(tables, ["artifacts", "qc_reports", "samples"], "T9-4 三张表齐备")
    check("T9-5 samples 指标索引存在",
          {"idx_samples_status", "idx_samples_created"} <= idx, str(sorted(idx)))
    check("T9-6 查询索引存在",
          {"idx_artifacts_kind", "idx_artifacts_fdi", "idx_qc_type"} <= idx,
          str(sorted(idx)))
    eq(str(journal).lower(), "wal", "T9-7 派生库为 WAL（原先为 delete）")

    cols = table_columns(sqlite3.connect(path), "samples")
    check("T9-8 samples 具备 ADR-002 全部字段",
          {"sample_id", "sample_kind", "jaw", "mode", "status", "tooth_count",
           "source_path", "manifest_sha", "created_at", "updated_at"} <= cols,
          str(sorted(cols)))


def t10_artifact_idempotent() -> None:
    section("T10 派生库重复迁移幂等")
    path = TMP / "t9" / "artifact_registry.sqlite3"
    report = migrate_artifacts(path)
    eq(report.applied, [], "T10-1 二次迁移无动作")
    eq(report.final_version, 3, "T10-2 版本不变")
    eq(migrate_artifacts(path).applied, [], "T10-3 三次迁移仍幂等")


# ══════════════════════════════════════════════════════════════
# T11 / T12 / T13 事务语义
# ══════════════════════════════════════════════════════════════

def t11_session_rollback() -> None:
    section("T11 session() 异常回滚")
    path = TMP / "t11" / "s.db"
    migrate_context(path)

    try:
        with session(path) as conn:
            conn.execute("INSERT INTO tasks (task_id, status, created_at,"
                         " updated_at) VALUES ('tx1','RUNNING','x','x')")
            raise RuntimeError("业务异常")
    except RuntimeError:
        pass

    eq(count_rows(path, "tasks"), 0, "T11-1 异常时插入被回滚")

    with session(path) as conn:
        conn.execute("INSERT INTO tasks (task_id, status, created_at,"
                     " updated_at) VALUES ('tx2','RUNNING','x','x')")
    eq(count_rows(path, "tasks"), 1, "T11-2 正常退出时提交")


def t12_nested_transaction() -> None:
    section("T12 transaction() 嵌套 SAVEPOINT")
    path = TMP / "t12" / "s.db"
    migrate_context(path)
    conn = raw_connect(path)
    try:
        with transaction(conn, "IMMEDIATE"):
            conn.execute("INSERT INTO tasks (task_id, status, created_at,"
                         " updated_at) VALUES ('outer','RUNNING','x','x')")
            try:
                with transaction(conn, "IMMEDIATE"):
                    conn.execute("INSERT INTO tasks (task_id, status, created_at,"
                                 " updated_at) VALUES ('inner','RUNNING','x','x')")
                    raise RuntimeError("内层失败")
            except RuntimeError:
                pass
        remaining = [r[0] for r in conn.execute(
            "SELECT task_id FROM tasks ORDER BY task_id")]
    finally:
        conn.close()

    eq(remaining, ["outer"], "T12-1 内层回滚，外层提交（SAVEPOINT 生效）")

    # 外层失败时内层也不应留下
    conn = raw_connect(path)
    try:
        try:
            with transaction(conn, "IMMEDIATE"):
                conn.execute("INSERT INTO tasks (task_id, status, created_at,"
                             " updated_at) VALUES ('o2','RUNNING','x','x')")
                with transaction(conn, "IMMEDIATE"):
                    conn.execute("INSERT INTO tasks (task_id, status, created_at,"
                                 " updated_at) VALUES ('i2','RUNNING','x','x')")
                raise RuntimeError("外层失败")
        except RuntimeError:
            pass
        after = [r[0] for r in conn.execute(
            "SELECT task_id FROM tasks ORDER BY task_id")]
    finally:
        conn.close()
    eq(after, ["outer"], "T12-2 外层失败时内外层全部回滚")


def t13_transaction_needs_raw() -> None:
    section("T13 业务连接不得用于 transaction()")
    path = TMP / "t13" / "s.db"
    migrate_context(path)
    conn = connect(path)
    try:
        with transaction(conn):
            pass
        check("T13-1 业务连接被拒绝", False, "未抛异常")
    except RuntimeError as exc:
        check("T13-1 业务连接被拒绝", True, str(exc)[:60])
        check("T13-2 错误提示指向 raw_connect",
              "raw_connect" in str(exc), str(exc)[:80])
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════
# T14 / T15 连接不泄漏
# ══════════════════════════════════════════════════════════════

def t14_no_leak() -> None:
    section("T14 连接不泄漏")
    from src.imaging.artifacts import ArtifactStore

    path = TMP / "t14" / "art.sqlite3"
    store = ArtifactStore(path)
    store.records()          # 预热：首次调用会建 WAL 等
    store.qc_reports("x")

    before = handle_count()
    for _ in range(200):
        store.records()
        store.records("sample")
        store.qc_reports("sample")
    after = handle_count()

    if before < 0:
        check("T14-1 句柄计数不可用（非 Windows），跳过", True, "skip")
    else:
        delta = after - before
        check("T14-1 600 次查询后句柄数不增长",
              delta <= 5, f"before={before} after={after} delta={delta}")

    # 静态层面：artifacts.py 不得再用 `with self._connect() as conn:`
    # （按行首匹配实际语句，避免命中 _session docstring 里的说明文字）
    source = (REPO / "src" / "imaging" / "artifacts.py").read_text(encoding="utf-8")
    leftover = re.findall(r"^\s*with self\._connect\(\)", source, re.MULTILINE)
    check("T14-2 源码不再使用不关闭连接的 with self._connect()",
          not leftover, f"{len(leftover)} 处残留")


def t15_no_raw_connect() -> None:
    section("T15 静态断言：src/ 下无裸 sqlite3.connect")
    offenders: list[str] = []
    persist_dir = REPO / "src" / "agent" / "persistence"
    for path in (REPO / "src").rglob("*.py"):
        if persist_dir in path.parents or path.parent == persist_dir:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in re.finditer(r"sqlite3\.connect\(", text):
            line = text[:match.start()].count("\n") + 1
            offenders.append(f"{path.relative_to(REPO)}:{line}")

    check("T15-1 不存在绕过统一连接策略的裸 sqlite3.connect",
          not offenders, f"{len(offenders)} 处：{offenders[:5]}")


# ══════════════════════════════════════════════════════════════
# T16 / T17 备份清理与报告字段
# ══════════════════════════════════════════════════════════════

def t16_prune() -> None:
    section("T16 prune_backups 清理过期备份")
    directory = TMP / "t16"
    directory.mkdir(parents=True, exist_ok=True)
    old = directory / "agent_context.v1.20200101-000000.bak"
    new = directory / "agent_context.v1.20990101-000000.bak"
    old.write_bytes(b"old")
    new.write_bytes(b"new")
    past = time.time() - 30 * 86400
    os.utime(old, (past, past))

    removed = prune_backups(directory, keep_days=7)
    eq(removed, [old.name], "T16-1 只删过期备份")
    check("T16-2 未过期备份保留", new.is_file())


def t17_report_fields() -> None:
    section("T17 迁移报告字段")
    path = TMP / "t17" / "agent_context.db"
    make_v1_db(path)
    report = migrate_context(path)
    data = report.to_dict()

    check("T17-1 报告含全部 ADR-008 字段",
          {"db_path", "label", "initial_version", "final_version",
           "detected_version", "applied", "skipped", "backup_path",
           "row_counts_before", "row_counts_after", "data_preserved",
           "ok", "error"} <= set(data), str(sorted(data)))
    eq(data["row_counts_before"].get("files"), 3, "T17-2 迁移前行数记录正确")
    eq(data["row_counts_after"].get("files"), 3, "T17-3 迁移后行数记录正确")
    eq(data["data_preserved"], True, "T17-4 数据完整性标记")
    check("T17-5 summary 可读", "→" in report.summary(), report.summary())


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> int:
    started = time.time()
    log("M4-A1 迁移框架与统一连接策略验收")
    log(f"临时目录：{TMP}")

    for fn in (t1_new_database, t2_idempotent, t3_legacy_v1, t4_backup_valid,
               t5_legacy_v2, t6_future_version, t7_mismatch,
               t8_failure_rollback, t9_artifact_db, t10_artifact_idempotent,
               t11_session_rollback, t12_nested_transaction,
               t13_transaction_needs_raw, t14_no_leak, t15_no_raw_connect,
               t16_prune, t17_report_fields):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} 未抛异常", False, f"{type(exc).__name__}: {exc}")

    elapsed = time.time() - started
    log("")
    log(f"=== 合计 PASS={PASS} FAIL={FAIL} 用时 {elapsed:.1f}s ===")

    outcome = {"pass": PASS, "fail": FAIL, "elapsed": round(elapsed, 1),
               "results": RESULTS}
    (LOGS / "a1.json").write_text(
        json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")
    if FAIL == 0:
        shutil.rmtree(TMP, ignore_errors=True)
    else:
        log(f"失败时保留临时目录以便复查：{TMP}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
