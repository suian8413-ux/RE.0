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


# 一条「结构特征」：该版本为真时库里必须同时具备的对象。
# 探测必须**逐级累加**——见 detect_by_features 的说明。
Feature = tuple[int, str, Callable[[sqlite3.Connection], bool]]


def detect_by_features(conn: sqlite3.Connection,
                       features: Sequence[Feature]) -> int:
    """按结构特征判断库到达的版本：**只承认前后连贯的版本**。

    旧实现从高到低找「最高特征」——有 `chat_messages` 就报 v6。这在
    「高版本对象在、低版本对象缺」的半应用库上会报出比实际更高的版本，
    后果是缺的那条迁移被当作已执行跳过，缺的对象**永远补不上**，直到
    运行时才炸。

    这里改成逐级累加：v1..vN 的特征全部齐备才承认 vN；一旦某一级缺特征
    就停在上一级。于是缺的迁移会被重新执行，而所有迁移都写成幂等
    （IF NOT EXISTS / 先探测列再 ALTER），重跑只会补齐、不会破坏。

    ``features`` 必须按版本升序、版本号连续。
    """
    version = 0
    for expected_version, _desc, ok in features:
        if not ok(conn):
            break
        version = int(expected_version)
    return version


def missing_features(conn: sqlite3.Connection,
                     features: Sequence[Feature]) -> list[str]:
    """列出结构上缺失的版本特征（诊断用，不参与判定）。"""
    return [f"v{v}:{desc}" for v, desc, ok in features if not ok(conn)]


_MAX_TRANSIENT_RETRIES = 4


def _is_transient(exc: BaseException) -> bool:
    """是否属于「稍后再试就好」的瞬时错误。

    SQLite 在并发建库、写锁交接、WAL 初始化竞争的窗口里会返回
    SQLITE_READONLY / SQLITE_BUSY / SQLITE_LOCKED。它们都不表示库坏了。
    真正的只读介质也会报 readonly，所以这里只决定「要不要重试」，
    重试次数有上限，用尽后照常把原始错误抛给调用方。
    """
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    message = str(exc).lower()
    return any(key in message for key in ("locked", "busy", "readonly"))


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
                   explain: Callable[[sqlite3.Connection], list[str]] | None = None,
                   ) -> MigrationReport:
    """把库升到 `migrations` 的最高版本。可反复调用。

    `detector` 按**表结构**判断库实际到达的版本（ADR-006）。`user_version`
    为 0 时以探测结果为准，而不是简单地把旧库标记成最新或最旧。

    `explain` 可选：报「结构无法识别 / 与 user_version 不一致」时用它列出
    缺了哪些结构特征，让报错能直接指向问题，而不是只说「不一致」。
    """
    _validate_chain(migrations)
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    max_version = max(m.version for m in migrations)
    report = MigrationReport(db_path=str(path), label=label)

    conn = raw_connect(path)

    def _gaps() -> str:
        if explain is None:
            return ""
        try:
            items = list(explain(conn))
        except Exception:  # noqa: BLE001  诊断信息不值得让启动失败
            return ""
        return ("；结构缺失：" + "、".join(items)) if items else ""

    try:
        existing = table_names(conn)
        stored = int(conn.execute("PRAGMA user_version").fetchone()[0])
        detected = int(detector(conn)) if existing else 0
        report.detected_version = detected

        if not existing:
            current = 0                                   # 空库，从头建
        elif detected == 0:
            # 库里有表却认不出结构：user_version 成了唯一线索，而它可能
            # 是手工填的、或上一次半途失败后留下的。旧实现在这里静默
            # 信任 user_version（`if detected and ...`），等于在没有核实
            # 的情况下继续写库——这正是「不能只看 user_version」要防的。
            # 另一种情况是指错了文件（别人的 SQLite），更不能往里加表。
            raise MigrationError(
                f"库里有表但结构无法识别（user_version={stored}）；"
                "拒绝继续以免写坏数据" + _gaps())
        elif stored == 0:
            current = detected                            # 老库：按结构探测
        else:
            # 先判「超前」，再交叉校验：前者是版本不兼容，后者是数据可疑，
            # 两者的错误信息与处置方式不同，不能混为一谈。
            if stored > max_version:
                raise MigrationError(
                    f"库版本 v{stored} 高于代码已知最高版本 v{max_version}；"
                    "该库由更新版本的程序写入，拒绝用旧代码打开")
            if detected != stored:
                raise MigrationError(
                    f"user_version={stored} 与表结构探测结果 v{detected} 不一致；"
                    "库可能被人为改动或迁移中断，拒绝继续以免写坏数据"
                    + _gaps(),
                    version=stored)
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
            # 有版本号（current > 0）的库一律先备份再改：这只说明它已被本
            # 框架管过，不代表里面没数据——空表也可能是业务的正常空态。
            # 备份一个空库的代价是几 KB，漏备份的代价是数据全丢。
            stamp = time.strftime("%Y%m%d-%H%M%S")
            try:
                report.backup_path = str(vacuum_into(
                    conn, Path(backup_dir) / f"{label}.v{current}.{stamp}.bak"))
            except (OSError, sqlite3.Error) as exc:
                # 备份失败就不动库：没有退路的迁移不如不做。旧实现让异常
                # 一路冒成 OSError，启动时报的是「磁盘/权限」而不是
                # 「迁移中止」，排查方向完全错。
                raise MigrationError(
                    f"迁移前备份失败，已中止（库未改动）：{exc}") from exc

        # 整条迁移链在**一个事务**里执行：任何一条失败，全部回滚，
        # user_version 停留在迁移前的值，库保持可用。
        # 取舍：当前迁移链全是毫秒级 DDL，整体原子的代价可忽略；若将来出现
        # 大数据量回填，需改为分批 + 断点续传，届时须新增 ADR 说明。
        #
        # 重试：并发首次建库时（两个 worker 同时启动），一个连接可能在
        # journal 模式切换或写锁交接的窗口里拿到 SQLITE_READONLY/BUSY。
        # 这不是「库坏了」，而是「稍后再来」。迁移链整体原子且每条都幂等，
        # 重试安全：重试前按最新 user_version 重算 pending——若另一个进程
        # 已经把这批迁移做完，这里直接变成空转，不会重复执行。
        applied: list[str] = []
        attempt = 0
        while pending:
            attempt += 1
            report.skipped = len(migrations) - len(pending)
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

                    # 数据完整性：迁移不得减少任何既有表的行数。
                    # **必须在事务内判定**——放在 COMMIT 之后，一旦行数真的
                    # 变少，损坏已经落盘，报告里写 ok=False 也挽救不了数据，
                    # 而且没有调用方会去看那份报告。这里直接抛错让整条链
                    # 回滚，才是「迁移前后行数对比」真正的价值。
                    after = _row_counts(conn)
                    lost = {t: (n, after.get(t, 0))
                            for t, n in report.row_counts_before.items()
                            if after.get(t, 0) < n}
                    if lost:
                        report.data_preserved = False
                        # 不把责任钉在某一条上：整条链是一个事务，究竟是
                        # 哪条删了行无法从这里判定，硬指最后一条会误导排查。
                        # 列出本次执行的全部迁移，让排查有据可依。
                        raise MigrationError(
                            f"迁移后行数减少，已回滚：{lost}；"
                            f"本次执行 {', '.join(applied)}")
                    report.row_counts_after = after
                break
            except MigrationError:
                raise
            except Exception as exc:  # noqa: BLE001
                if attempt < _MAX_TRANSIENT_RETRIES and _is_transient(exc):
                    time.sleep(0.2 * attempt)
                    applied.clear()
                    current = int(conn.execute(
                        "PRAGMA user_version").fetchone()[0])
                    pending = [m for m in migrations if m.version > current]
                    continue
                raise MigrationError(
                    f"迁移执行失败，整条链已回滚：{exc}",
                    version=current_migration.version,
                    name=current_migration.name) from exc
        report.applied = applied

        report.final_version = int(
            conn.execute("PRAGMA user_version").fetchone()[0])
        if not applied:
            # 本次没有执行任何迁移：前后行数必然相同（也让报告字段不为空）
            report.row_counts_after = dict(report.row_counts_before)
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
