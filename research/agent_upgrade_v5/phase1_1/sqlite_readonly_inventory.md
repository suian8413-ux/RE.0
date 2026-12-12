# Phase 1.1-A：SQLite 只读盘点报告

| 项 | 内容 |
|---|---|
| 执行时间 | 2026-11-06 09:52~09:54（UTC+8） |
| 授权依据 | 《RE.0 V5.0 自主工程推进总授权书 v1.0》§5 1.1-A |
| 规程依据 | `research/agent_upgrade_v5/phase1/sqlite_snapshot_safety_procedure.md` |
| 快照批次 | `p11a_20261106_0952` |

## 1. 快照前记录（规程 §2 全字段）

| # | 记录项 | 值 |
|---|---|---|
| 1 | 原数据库路径 | `D:/RE.0/output/agent/agent_context.db` |
| 2 | 文件大小 | 483328 B |
| 3 | 修改时间 | 2026-11-05 13:35:29.347869500 +0800 |
| 4 | HASH_ORIGINAL_BEFORE | `247fc0a77473e50ebe955e5654d8d001b4d0c55ccdeb711f7de6694309bfe792` |
| 5 | WAL | 不存在（快照前） |
| 6 | SHM | 不存在（快照前） |
| 7 | 服务运行状态 | 8000/8010 端口无监听（netstat 实测），无服务持有 |
| 8 | journal_mode | `wal`（库头持久属性，经副本读取确认） |
| 9 | 持有进程 | 无 |

## 2. 快照执行与验证（规程 §3/§4）

- Backup API（Python 3.13 sqlite3，源连接 `mode=ro`）执行 **OK**。
- 副本路径：`research/agent_upgrade_v5/phase1_1/snapshots/agent_context_snapshot_p11a_20261106_0952.db`
- 副本大小：483328 B；HASH_SNAPSHOT：`ad6c7d9947a51e5529345dd921aae6474c7ae6db4eb969cf5737663155f6eded`（与原库 hash 不必相等，符合规程预期）
- `PRAGMA quick_check`：**ok**
- 后续所有分析均使用 `mode=ro&immutable=1` 连接副本，零写操作。

## 3. 原库保护核对（规程 §5）

| 项 | 结果 |
|---|---|
| HASH_ORIGINAL_AFTER | `247fc0a7...` 与 BEFORE **完全一致** ✅ |
| 大小 / mtime | 483328 B / 2026-11-05 13:35:29 不变 ✅ |
| WAL/SHM | ⚠️ 快照连接在 WAL 模式库上创建了 0 字节 `-wal` 与 32KB `-shm`（SQLite 只读连接的已知行为，非数据写入；原库本体未变）。按"不清理 WAL/SHM"规则保留，已在规程文档补记（见 §6）。 |

## 4. Schema 与数据盘点（全部来自副本）

**表（4）**：`conversations` / `files` / `tasks` / `task_events`；**索引（3）**：`idx_events_task`、`idx_files_conversation`、`idx_tasks_conversation`。与 Phase 0 审计一致，无多余表。

| 表 | 行数 | 关键列 |
|---|---|---|
| conversations | 35 | conversation_id PK, last_file_id, updated_at |
| files | 98 | file_id PK, original_filename, stored_filename, conversation_id |
| tasks | 38 | task_id PK, conversation_id, file_id, goal, kind, status, plan_version, plan_json, error, created_at, updated_at, worker_id |
| task_events | 454 | event_id AUTOINCREMENT PK, task_id, ts, event_type |

**tasks 状态分布（V4 八态实测）**：`COMPLETED 20 / WAITING_FOR_CONFIRMATION 12 / FAILED 3 / INTERRUPTED 3`（READY、WAITING_FOR_INPUT、RUNNING、CANCELLED 0 条）。

**task_id 命名空间**：38 条全部为 `task_%Y%m%d_%H%M%S_xxxxxxxx` 前缀（生成点 `runtime/service.py:139`）。

**task_events 类型分布**：step_started 135 / step_succeeded 93 / task_started 60 / task_finished 58 / task_created 38 / step_needs_confirmation 36 / task_confirmed 24 / task_interrupted 3 / step_skipped 3 / step_failed 2 / task_failed 1 / diagnostic_write 1。
注：`task_created 38` 与 tasks 行数一致；`task_started 60 > 38` 反映确认后重启/多段执行语义，38 个任务全部有事件覆盖。

## 5. 结论

SQLite 结构与 Phase 0 审计完全一致；实际数据量首次核实（此前为 UNVERIFIED）：**38 任务 / 454 事件 / 98 文件 / 35 会话**。库处于一致状态，可作为未来 Phase 3 迁移的权威来源基线。
