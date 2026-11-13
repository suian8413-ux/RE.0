# -*- coding: utf-8 -*-
"""M4-A 持久化基座。

职责边界（ADR-001 / ADR-007）：
  - 事实库 `output/agent/agent_context.db`：不可重建，须版本化迁移 + 备份
  - 派生库 `artifacts/artifact_registry.sqlite3`：可由磁盘重建，不备份

两条事务通道，不得混用：
  - `connect()`     业务读写，保留 Python 默认隐式事务（既有 `with conn:` 语义不变）
  - `raw_connect()` 迁移专用，`isolation_level=None`，显式 BEGIN/COMMIT

禁止任何模块直接调用 `sqlite3.connect()` —— 见 M4-A 测试中的静态断言。
"""
from __future__ import annotations

from .artifact_schema import (
    ARTIFACT_MIGRATIONS,
    detect_artifact_version,
    migrate_artifacts,
)
from .context_schema import (
    CONTEXT_MIGRATIONS,
    detect_context_version,
    migrate_context,
)
from .migrations import (
    Migration,
    MigrationError,
    MigrationReport,
    inspect_versions,
    prune_backups,
    run_migrations,
)
from .sqlite import (
    connect,
    index_names,
    raw_connect,
    session,
    table_columns,
    table_names,
    transaction,
    vacuum_into,
)

__all__ = [
    "ARTIFACT_MIGRATIONS",
    "CONTEXT_MIGRATIONS",
    "Migration",
    "MigrationError",
    "MigrationReport",
    "connect",
    "detect_artifact_version",
    "detect_context_version",
    "index_names",
    "inspect_versions",
    "migrate_artifacts",
    "migrate_context",
    "prune_backups",
    "raw_connect",
    "run_migrations",
    "session",
    "table_columns",
    "table_names",
    "transaction",
    "vacuum_into",
]
