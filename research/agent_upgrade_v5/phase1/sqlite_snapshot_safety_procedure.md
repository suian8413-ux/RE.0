# RE.0 V5.0 SQLite 快照安全操作规程（C2 交付物 / v1.2）

| 项 | 内容 |
|---|---|
| 文档性质 | Phase 1.1-A 强制前置规程（设计稿，**本规程编写阶段未执行 Backup API、未接触真实数据库**） |
| 版本 | v1.2 配套（2026-11-06） |
| 目标库 | `output/agent/agent_context.db`（审计登记：483328 B，mtime 2026-11-05 13:35，WAL/SHM 当时不存在） |
| 已知风险 | 8000 端口 Flask 服务可能持有该库（phase1_baseline R-02）；SQLite 瞬时 readonly 根因未定位（TD/B-7） |
| 硬约束 | 全程不停服务、不改库、不清理 WAL/SHM |

---

## 1. 总则

盘点方法固定为：

**SQLite Backup API 一致性快照 → 独立盘点副本 → 只读分析。**

- 原库除 Backup API 读取外**不做任何其他访问**；所有分析在副本上执行。
- 不得将直接复制正在运行中的主数据库文件作为默认一致性备份方案（文件复制不保证 WAL 一致性）。
- 规程的任何一步失败 → 停止并报告，不得自行寻找可能影响生产数据库的替代写法。

## 2. 快照前记录（Phase 1.1-A 执行时逐项填写）

| # | 记录项 | 方法 | 备注 |
|---|---|---|---|
| 1 | 原数据库路径 | `ls -la` | |
| 2 | 文件大小 | `stat` | |
| 3 | 修改时间 | `stat` | |
| 4 | SHA-256 | `sha256sum`（只读计算） | 记为 `HASH_ORIGINAL_BEFORE` |
| 5 | 是否存在 WAL | `ls output/agent/agent_context.db-wal` | 只读存在性检查 |
| 6 | 是否存在 SHM | `ls output/agent/agent_context.db-shm` | 同上 |
| 7 | 服务是否正在运行 | `netstat -ano`（8000/8010）+ `ps -W` | 只读；**不得停止服务** |
| 8 | journal_mode | 对**副本**执行 `PRAGMA journal_mode;`；**不得对原库执行任何 PRAGMA 写操作**；若必须了解原库 mode，仅经快照后读副本推断 | |
| 9 | 数据库持有进程 | `netstat -ano` PID 与 phase1_baseline 登记比对 | 仅登记，不交互 |

## 3. 快照方法（Backup API）

推荐实现（Python 标准库，示例仅供参考，**执行须在 Phase 1.1-A 获得授权后进行**）：

```python
import sqlite3, pathlib

SRC = pathlib.Path("D:/RE.0/output/agent/agent_context.db")
DST = pathlib.Path("D:/RE.0/research/agent_upgrade_v5/phase1_1/snapshots/agent_context_snapshot_<batch_id>.db")

src_conn = sqlite3.connect(f"file:{SRC.as_posix()}?mode=ro", uri=True)  # 只读连接源
dst_conn = sqlite3.connect(DST)                                          # 副本为新建文件
src_conn.backup(dst_conn)                                                # 官方 Backup API：页级一致复制
dst_conn.close()
src_conn.close()
```

安全要求：

1. 源连接使用 `mode=ro` URI；Backup API 在只读源连接上可以正常工作。
2. 副本路径必须位于**快照专用目录**（建议 `phase1_1/snapshots/`，属 `research/agent_upgrade_v5/`，受 Git 未跟踪保护规则约束，不得被清理）。
3. 副本文件名必须携带批次 ID（迁移幂等批次规范的同一体系）。
4. **禁止事项**：停止用户服务；强制关闭数据库连接；删除 WAL/SHM；修改 journal_mode；对原库执行 checkpoint；执行 VACUUM；修改数据库配置。
5. **停止条件**：若 Backup API 因源库被持锁/权限/损坏等原因失败，记录错误并停止，报告用户；不得改用文件复制、`VACUUM INTO` 或任何涉及原库写路径的方法。

## 4. 快照验证（全部在副本上执行）

| # | 验证项 | 方法 | 通过标准 |
|---|---|---|---|
| 1 | 副本文件大小 | `stat` | > 0 且与预期量级相符 |
| 2 | 副本 SHA-256 | `sha256sum` | 记为 `HASH_SNAPSHOT`；**与 `HASH_ORIGINAL_BEFORE` 不必相等**（Backup API 是一致性快照，不是字节级复制） |
| 3 | 完整性 | `PRAGMA quick_check;` | 返回 `ok` |
| 4 | schema 读取 | `sqlite_master` 查询 | 可列出全部表/索引 |
| 5 | 表/索引计数 | `sqlite_master` 统计 | 与 Phase 0 审计已知四表（files/conversations/tasks/task_events）对照，多出的表如实登记 |

## 5. 原库保护（操作后核对）

| # | 核对项 | 要求 |
|---|---|---|
| 1 | 原库 SHA-256 | 操作后重算，记为 `HASH_ORIGINAL_AFTER`，**必须与 BEFORE 相等**（Backup API 读取不应改变文件内容） |
| 2 | 原库大小 / mtime | 与快照前登记一致 |
| 3 | WAL / SHM 状态 | 不因本次操作新增或删除 |
| 4 | 异常处理 | 发现原库发生无法解释的变化（hash 不一致、WAL/SHM 新增等），**立即停止后续工作并报告用户**；已完成快照保留待查 |

> 说明：若原库在两次 hash 计算之间被**既有 8000 服务**正常写入（任务执行），hash 会变化——这属于可解释变化。判断标准：变化时刻是否存在服务活动证据（日志追加、时间窗重叠）。无法判定时一律按"无法解释"处理并停止。

## 6. 交付与留痕

Phase 1.1-A 执行本规程后，必须交付：

1. 快照前/后记录表（§2、§5 全字段）。
2. 副本路径 + `HASH_SNAPSHOT` + `PRAGMA quick_check` 结果。
3. 盘点报告 `phase1_1/sqlite_readonly_inventory.md`（注明所依据的副本批次 ID）。
4. 若发生停止条件：停止原因、现场状态、未执行步骤清单。

## 7. 本规程当前状态

- **本文件仅为规程设计**，编写阶段未执行 Backup API、未连接原库、未创建任何副本。
- 规程生效前提：用户批准 Phase 1.1-A 授权。

## 8. 执行后补记（2026-11-06，Phase 1.1-A 实测）

- Backup API 经 `mode=ro` 只读连接在 **WAL 模式**库上执行时，SQLite 会在源库旁创建 0 字节 `-wal` 与 `-shm`（共享内存索引），属只读连接的已知行为，**不构成数据写入**（实测原库 hash/size/mtime 前后一致）。后续规程修订：若原库快照前无 WAL/SHM，可改用 `file:...?mode=ro&immutable=1` 连接避免创建伴随文件（前提：确认无服务持有且文件不再变化）。
- 副本分析连接推荐 `mode=ro&immutable=1`，已在本批次采用。
- 原库旁遗留的 0 字节 `-wal`/`-shm` 按"不清理 WAL/SHM"规则保留，无害。
