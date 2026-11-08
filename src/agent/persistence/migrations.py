# -*- coding: utf-8 -*-
"""版本化迁移框架（ADR-006 / ADR-008）。

为什么需要它：既有 `_ensure_schema()` 用 `CREATE TABLE IF NOT EXISTS` + 硬编码
`ALTER`，对已存在的表完全不生效，新加列永远不会出现在旧库里；两个库存量
`user_version` 都是 0，无法判断所处版本。

六项硬性能力（ADR-008）：
  1. Schema 版本记录   PRAGMA user_version，与迁移在同一事务内提交
  2. 顺序迁移          有序列表，只跑 version > current
  3. 重复执行安全      每条迁移必须幂等；启动可反复调用
  4. 迁移失败处理      事务回滚；不写 user_version；异常带版本号
  5. 备份与回滚策略    事实库迁移前 VACUUM INTO 备份；派生库不备份
  6. 旧数据完整性验证  迁移前后行数对比，写在报告里

版本超前的处置：`user_version >` 代码已知最大版本 → 抛 MigrationError，
拒绝启动（防止新版库被旧代码打开后写坏）。
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Sequence

from .sqlite import raw_connect, table_names, transaction, vacuum_into


@dataclass(frozen=True)
class Migration:
    """一次不可变的结构变更。

    `apply` 必须幂等：用 IF NOT EXISTS / 先探测列再 ALTER 的写法。
    已发布的迁移禁止修改——改了会与线上库的 user_version 语义脱节。
    """
    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]
    describes: str = ""


class MigrationError(RuntimeError):
    """迁移失败 / 版本不一致 / 库由更新版本写入。"""

    def __init__(self, message: str, *, version: int | None = None,
                 name: str = "") -> None:
        self.version = version
        self.migration_name = name
        prefix = f"[v{version} {name}] " if version is not None else ""
        super().__init__(prefix + message)


@dataclass
class MigrationReport:
    db_path: str
    label: str
    initial_version: int = 0
    final_version: int = 0
    detected_version: int = 0
    applied: list[str] = field(default_factory=list)
    skipped: int = 0
    backup_path: str | None = None
    row_counts_before: dict[str, int] = field(default_factory=dict)
    row_counts_after: dict[str, int] = field(default_factory=dict)
    data_preserved: bool = True
    ok: bool = True
    error: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "db_path": self.db_path, "label": self.label,
            "initial_version": self.initial_version,
            "final_version": self.final_version,
            "detected_version": self.detected_version,
            "applied": list(self.applied), "skipped": self.skipped,
            "backup_path": self.backup_path,
            "row_counts_before": dict(self.row_counts_before),
            "row_counts_after": dict(self.row_counts_after),
            "data_preserved": self.data_preserved,
            "ok": self.ok, "error": self.error,
        }

    def summary(self) -> str:
        if not self.ok:
            return f"[{self.label}] 迁移失败：{self.error}"
        if not self.applied:
            return (f"[{self.label}] v{self.initial_version} 已是最新"
                    f"（跳过 {self.skipped} 条）")
        return (f"[{self.label}] v{self.initial_version} → v{self.final_version}，"
                f"执行 {len(self.applied)} 条：{', '.join(self.applied)}")


def _validate_chain(migrations: Sequence[Migration]) -> None:
    """版本必须从 1 开始、连续、唯一。"""
    versions = [m.version for m in migrations]
    if not versions:
        raise MigrationError("迁移列表为空")
    expected = list(range(1, max(versions) + 1))
    if sorted(versions) != expected:
        raise MigrationError(
            f"迁移版本必须从 1 开始连续递增，实际为 {sorted(versions)}")
    names = [m.name for m in migrations]
    if len(set(names)) != len(names):
        raise MigrationError(f"迁移名重复：{names}")


def _row_counts(conn: sqlite3.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in sorted(table_names(conn)):
        try:
            row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
            counts[table] = int(row[0]) if row else 0
        except sqlite3.Error:
            continue
    return counts


def run_migrations(db_path: str | Path,
                   migrations: Sequence[Migration],
                   *,
                   detector: Callable[[sqlite3.Connection], int],
                   label: str = "db",
                   backup_dir: str | Path | None = None,
                   ) -> MigrationReport:
    """把库升到 `migrations` 的最高版本。可反复调用。

    `detector` 按**表结构**判断库实际到达的版本（ADR-006）。`user_version`
    为 0 时以探测结果为准，而不是简单地把旧库标记成最新或最旧。
    """
    _validate_chain(migrations)
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    max_version = max(m.version for m in migrations)
    report = MigrationReport(db_path=str(path), label=label)

    conn = raw_connect(path)
    try:
        existing = table_names(conn)
        stored = int(conn.execute("PRAGMA user_version").fetchone()[0])
        detected = int(detector(conn)) if existing else 0
        report.detected_version = detected

        if not existing:
            current = 0                                   # 空库，从头建
        elif stored == 0:
            current = detected                            # 老库：按结构探测
        else:
            # 先判「超前」，再交叉校验：前者是版本不兼容，后者是数据可疑，
            # 两者的错误信息与处置方式不同，不能混为一谈。
            if stored > max_version:
                raise MigrationError(
                    f"库版本 v{stored} 高于代码已知最高版本 v{max_version}；"
                    "该库由更新版本的程序写入，拒绝用旧代码打开")
            if detected and detected != stored:
                raise MigrationError(
                    f"user_version={stored} 与表结构探测结果 v{detected} 不一致；"
                    "库可能被人为改动或迁移中断，拒绝继续以免写坏数据")
            current = stored

        if current > max_version:
            raise MigrationError(
                f"库版本 v{current} 高于代码已知最高版本 v{max_version}；"
                "该库由更新版本的程序写入，拒绝用旧代码打开")

        report.initial_version = current
        report.row_counts_before = _row_counts(conn)

        pending = [m for m in migrations if m.version > current]
        report.skipped = len(migrations) - len(pending)

        if pending and current > 0 and backup_dir is not None:
            # 只在「有数据的库要变更」时备份；空库没有可丢的东西
            stamp = time.strftime("%Y%m%d-%H%M%S")
            report.backup_path = str(
                vacuum_into(conn, Path(backup_dir) / f"{label}.v{current}.{stamp}.bak"))

        # 整条迁移链在**一个事务**里执行：任何一条失败，全部回滚，
        # user_version 停留在迁移前的值，库保持可用。
        # 取舍：当前迁移链全是毫秒级 DDL，整体原子的代价可忽略；若将来出现
        # 大数据量回填，需改为分批 + 断点续传，届时须新增 ADR 说明。
        applied: list[str] = []
        if pending:
            current_migration = pending[0]
            try:
                with transaction(conn, "IMMEDIATE"):
                    for migration in pending:
                        current_migration = migration
                        migration.apply(conn)
                        # 与迁移同事务提交：不会出现「列加了但版本没升」的半状态
                        conn.execute(
                            f"PRAGMA user_version = {int(migration.version)}")
                        applied.append(f"v{migration.version}:{migration.name}")
            except MigrationError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise MigrationError(
                    f"迁移执行失败，整条链已回滚：{exc}",
                    version=current_migration.version,
                    name=current_migration.name) from exc
        report.applied = applied

        report.final_version = int(
            conn.execute("PRAGMA user_version").fetchone()[0])
        report.row_counts_after = _row_counts(conn)

        # 数据完整性：迁移不得减少任何既有表的行数
        lost = {t: (n, report.row_counts_after.get(t, 0))
                for t, n in report.row_counts_before.items()
                if report.row_counts_after.get(t, 0) < n}
        if lost:
            report.data_preserved = False
            report.ok = False
            report.error = f"迁移后行数减少：{lost}"
    except MigrationError as exc:
        report.ok = False
        report.error = str(exc)
        report.final_version = report.initial_version
        raise
    finally:
        conn.close()

    return report


def prune_backups(backup_dir: str | Path, keep_days: int = 7) -> list[str]:
    """清理过期备份（R-M4A-01）。返回被删除的文件名。"""
    directory = Path(backup_dir)
    if not directory.is_dir():
        return []
    cutoff = time.time() - keep_days * 86400
    removed: list[str] = []
    for item in sorted(directory.glob("*.bak")):
        try:
            if item.stat().st_mtime < cutoff:
                item.unlink()
                removed.append(item.name)
        except OSError:
            continue
    return removed


def inspect_versions(db_path: str | Path,
                     detector: Callable[[sqlite3.Connection], int]
                     ) -> dict[str, object]:
    """只读检查：不迁移，只报告当前状态。供启动自检与测试使用。"""
    path = Path(db_path)
    if not path.is_file():
        return {"exists": False, "user_version": 0, "detected": 0,
                "tables": []}
    conn = raw_connect(path)
    try:
        return {
            "exists": True,
            "user_version": int(conn.execute("PRAGMA user_version").fetchone()[0]),
            "detected": int(detector(conn)) if table_names(conn) else 0,
            "journal_mode": str(
                conn.execute("PRAGMA journal_mode").fetchone()[0]),
            "tables": sorted(table_names(conn)),
        }
    finally:
        conn.close()
