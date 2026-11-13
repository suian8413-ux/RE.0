# -*- coding: utf-8 -*-
"""统一 SQLite 连接与事务策略（ADR-007）。

背景：`artifacts.py` 原本用 `with sqlite3.connect(...) as conn:`，而标准库的连接
上下文管理器**只提交/回滚、不关闭连接**，每次调用泄漏一个文件描述符。本模块
提供带 `finally: close()` 的会话，并统一 PRAGMA 设置。

事务语义（必须理解，否则会写出半提交的代码）：

    isolation_level=""（默认，connect() 返回）
        Python 在遇到 INSERT/UPDATE/DELETE 时隐式 BEGIN（DEFERRED），
        在 commit() 时提交。DDL 不触发隐式 BEGIN。
        → 适合业务读写；`with conn:` 捕获异常后回滚。

    isolation_level=None（raw_connect() 返回）
        完全手动。每条语句立即生效，除非显式 BEGIN。
        → 只给迁移和小范围严格原子块使用。
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

DEFAULT_TIMEOUT = 30.0


def _ensure_wal(conn: sqlite3.Connection) -> None:
    """只在库**还不是** WAL 时才切换。

    `journal_mode` 是库级持久设置，写进文件头之后一直有效——所以「重复设置
    是幂等 no-op」这句话对**结果**成立，对**代价**不成立：重复执行
    `PRAGMA journal_mode=WAL` 要拿写锁，并发时会阻塞或失败，在 Windows 上
    还会把输掉竞争的那条连接留在 SQLITE_READONLY 状态，之后它的每次写入都
    报 `attempt to write a readonly database`。

    实测（M4-A 故障注入 F6「两任务并发写产物库」）：两个 worker 同时首次
    建库，约每 3 轮挂 1 轮，报错正是 readonly。先读后写把这条竞争去掉：
    库一旦是 WAL，后续每条连接都只读一次头，不再抢写锁。
    """
    try:
        mode = conn.execute("PRAGMA journal_mode").fetchone()
    except sqlite3.Error:
        return
    if mode and str(mode[0]).lower() == "wal":
        return
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        # 只读介质或网络盘可能不支持 WAL；不阻塞业务，保持原模式
        pass


def connect(path: str | Path, *, wal: bool = True,
            timeout: float = DEFAULT_TIMEOUT,
            foreign_keys: bool = True) -> sqlite3.Connection:
    """业务连接：保留 Python 默认隐式事务语义。

    与旧实现相比只多做三件事：开 WAL、设 busy_timeout、开外键约束。
    这三点都不改变 `with conn:` 的提交/回滚行为，因此对既有 24 处调用点是安全的。
    """
    conn = sqlite3.connect(str(path), timeout=timeout)
    conn.row_factory = sqlite3.Row
    if wal:
        _ensure_wal(conn)
    conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
    if foreign_keys:
        conn.execute("PRAGMA foreign_keys=ON")
    return conn


def raw_connect(path: str | Path, *, timeout: float = DEFAULT_TIMEOUT,
                wal: bool = True) -> sqlite3.Connection:
    """迁移连接：关闭 Python 自动事务，由 `transaction()` 显式控制。

    仍要设 WAL：否则迁移新建的库会停留在 `delete` 日志模式，直到第一次业务
    连接才切换。迁移期间的 DDL 也应在 WAL 下执行，避免与读者互相阻塞。
    """
    conn = sqlite3.connect(str(path), timeout=timeout, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if wal:
        _ensure_wal(conn)
    conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
    return conn


@contextmanager
def session(path: str | Path, **kwargs: Any) -> Iterator[sqlite3.Connection]:
    """开连接、提交、**必然关闭**。业务写操作推荐入口。"""
    conn = connect(path, **kwargs)
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection, mode: str = "IMMEDIATE"
                ) -> Iterator[sqlite3.Connection]:
    """显式事务。仅接受 `raw_connect()` 的连接。

    支持嵌套：已处于事务中时退化为 SAVEPOINT，内层回滚不影响外层。
    `mode` ∈ {"DEFERRED", "IMMEDIATE", "EXCLUSIVE"}；迁移与并发写应使用
    IMMEDIATE，以便在事务开始时就取得写锁，避免升级锁时死锁。
    """
    if conn.isolation_level is not None:
        raise RuntimeError(
            "transaction() 需要 raw_connect() 的连接（isolation_level=None）；"
            "业务连接请直接使用 conn.commit()/rollback()")

    upper = mode.upper()
    if upper not in ("DEFERRED", "IMMEDIATE", "EXCLUSIVE"):
        raise ValueError(f"非法事务模式：{mode}")

    if conn.in_transaction:
        # 嵌套：用 SAVEPOINT，保证内层失败不牵连外层
        name = f"sp_{id(conn):x}_{conn.total_changes}"
        conn.execute(f"SAVEPOINT {name}")
        try:
            yield conn
        except BaseException:
            conn.execute(f"ROLLBACK TO {name}")
            conn.execute(f"RELEASE {name}")
            raise
        else:
            conn.execute(f"RELEASE {name}")
        return

    conn.execute(f"BEGIN {upper}")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def table_names(conn: sqlite3.Connection) -> set[str]:
    """业务表名集合（排除 sqlite_ 内部表）。"""
    return {str(r[0]) for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
        " AND name NOT LIKE 'sqlite_%'")}


def table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    """表的列名集合；表不存在时返回空集（不抛异常，便于探测）。"""
    try:
        return {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def index_names(conn: sqlite3.Connection) -> set[str]:
    return {str(r[0]) for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
        " AND name NOT LIKE 'sqlite_%'")}


def vacuum_into(conn: sqlite3.Connection, dest: str | Path) -> Path:
    """原子备份（SQLite 3.27+）。不阻塞读，不需要停机。

    `VACUUM INTO` 要求目标文件不存在；这里先确保不存在，避免覆盖已有备份。
    """
    target = Path(dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    # 路径里的单引号需要转义成两个单引号（SQLite 字符串字面量规则）
    literal = str(target).replace("'", "''")
    conn.execute(f"VACUUM INTO '{literal}'")
    return target
