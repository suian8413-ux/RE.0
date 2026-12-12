# 生产基线报告（Batch006 第二轮）

**批次：** `V5-BATCH-20261107-006` 第二轮
**权限：** R0 只读
**采集时间：** 2026-11-07
**用途：** 为 G1/R3 提供可复核的"before"值；本轮结束时复测作为"after"

---

## 1. 受保护文件（四文件 + plans）

### 1.1 完整 SHA256（64 位，可逐字符复核）

| 文件 | SHA256 | 大小 |
|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a58e1c6614067827734512d93746bb99f8a0e92b9d68af864e6860` | 48,167 B |
| `output/agent/agent_context.db` | `46805f36c421cd7a8ae72036680ceb1e614da485d113e130f9dc6a1288e8b4e5` | 503,808 B |
| `src/ui/teeth_viewer_web.html` | `c223d521f6492a2eceb19d590700215f8f97f3321ee875d598f37f2708f68c12` | 170,454 B |
| `src/inference/predictor.py` | `f8d6fd2997c14d09f5b7e67a0cfdc26255ad41d06ab5edfb16c67c2c959588e0` | 97,803 B |

**四点前缀与历史批次一致**：`38ea250927a5` / `46805f36c421` / `c223d521f649` / `f8d6fd2997c1`。

**连续性**：与 Batch005（2026-11-07 早）、Batch005R、Batch006 R1 记录**完全一致**。生产数据自 2026-11-06 17:52 起未变。

### 1.2 plans 目录

| 项 | 值 |
|---|---|
| 文件数 | **198** |
| 最早 | `plan_20261105_003702_6adff3.json` |
| 最晚 | `plan_20261105_133529_a5b4cb.json` |
| 说明 | 全部为 2026-11-05 生成，此后无新增 |

---

## 2. `output/agent/` 目录实况（含辅助文件）

```
total 636
-rw-r--r-- 1 岁安 197121 503808 Nov  6 17:52 agent_context.db
-rw-r--r-- 1 岁安 197121  32768 Nov  7 19:03 agent_context.db-shm
-rw-r--r-- 1 岁安 197121      0 Nov  7 18:35 agent_context.db-wal
drwxr-xr-x 1 岁安 197121      0 Nov  6 10:53 plans
-rw-r--r-- 1 岁安 197121  48167 Nov  6 10:20 tasks.jsonl
```

### 2.1 必须如实登记的一件事

`agent_context.db-shm`（32,768 B）的 mtime 落在**本轮只读查询期间**；`-wal` 为 **0 字节**。

| 判断 | 结论 |
|---|---|
| 主库内容是否变化 | **否**（哈希 `46805f36c421` 未变） |
| `-wal` 是否有未提交事务 | **否**（0 字节） |
| `-shm` 是否被触碰 | **可能是**（只读连接在 WAL 模式下会映射共享内存索引） |
| 是否构成数据变更 | **否** |

**这是 SQLite WAL 模式的正常行为，不是数据污染。** 但它给 G1 的判据提了一条修正：**post_stop 不能要求 `-shm` 不存在**（见 `g1_final_authorization_request.md` §3.3 P4b）。

---

## 3. 数据库内容快照（只读）

### 3.1 表清单（5 张业务表 + 1 张系统表）

| 表 | 用途 | 建造者 |
|---|---|---|
| `files` | 上传文件记录 | `_SCHEMA` |
| `conversations` | 会话-文件映射 | `_SCHEMA` |
| `tasks` | 任务主表 | `_SCHEMA` |
| `task_events` | 事件流 | `_SCHEMA` |
| `chat_messages` | 会话消息 | `_CHAT_SCHEMA`（`ChatStore`） |
| `sqlite_sequence` | AUTOINCREMENT 系统表 | SQLite 自动 |

**这与 G1 判据 A5 一致**：health 只触发 `_SCHEMA`（4 表），**不含 `chat_messages`**。

### 3.2 数据量

| 表 | 行数 |
|---|---|
| `tasks` | **38** |
| `task_events` | **454** |
| `task_events.event_id` 范围 | 1 ~ 454（连续无空洞） |

### 3.3 `tasks.status` 分布

| 状态 | 条数 | 前端有映射 |
|---|---|---|
| `COMPLETED` | 20 | ✅ |
| `WAITING_FOR_CONFIRMATION` | **12** | ❌ **缺失（B006-R01）** |
| `INTERRUPTED` | 3 | ✅ |
| `FAILED` | 3 | ✅ |
| **合计** | **38** | — |

### 3.4 `task_events.event_type` 分布（12 词）

| 事件 | 条数 |
|---|---|
| `step_started` | 135 |
| `step_succeeded` | 93 |
| `task_started` | 60 |
| `task_finished` | 58 |
| `task_created` | 38 |
| `step_needs_confirmation` | 36 |
| `task_confirmed` | 24 |
| `task_interrupted` | 3 |
| `step_skipped` | 3 |
| `step_failed` | 2 |
| `task_failed` | 1 |
| `diagnostic_write` | 1 |

**源码里存在但生产未触发**：`task_cancelled`、`task_rejected`、`cancel_requested` → 全集 15 词。

### 3.5 会话归属（`tasks.conversation_id`，38/38 有值）

| 会话 | 任务数 | 性质 |
|---|---|---|
| `test-conv` | 8 | 测试 |
| `restart-test` | 3 | 测试 |
| `audit-test` | 2 | 测试 |
| `conv-hijack` | 2 | **测试（越权测试）** |
| `conv-order` | 2 | 测试 |
| UUID × 13 | 各 1 | 正常生成的会话 ID |
| `conc-*` × 2、`e2e-*` × 4、`conv-test-*` × 2 | 各 1 | 测试 |

**12 条挂起任务全部属于测试会话**（`test-conv` 8、`conv-order` 2、`audit-test` 1、`conv-hijack` 1）。

**登记为 `B006R2-R13`**：生产库存在测试数据（既成事实，非本轮引入，不在本单修复范围）。

---

## 4. 环境状态

| 项 | 值 |
|---|---|
| `HEAD` | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| 分支 | `main` |
| `git status -- src/` | **空** |
| worktree 数 | **4** |
| 新建隔离目录 | **无**（`D:/RE.0_v5_g1`、`D:/RE.0_v5_impl`、`D:/RE.0_v5_fault_injection` 均不存在） |
| 端口 8000 / 8021 / 8031 / 8032 | **全部未监听** |
| 本轮 `pip install` | **0 次** |
| 本轮服务启动 | **0 次** |
| 本轮测试执行 | **0 条** |
| 本轮代码修改 | **0 行** |

---

## 5. 本轮全部只读操作登记

按时间顺序，全部可复核：

| # | 操作 | 目标 | 写保护 |
|---|---|---|---|
| 1 | `sha256sum` | 四文件 | — |
| 2 | `sqlite3` 查询：`tasks.status` 分布 | 生产库 | `mode=ro` |
| 3 | `sqlite3` 查询：`task_events.event_type` 分布 | 生产库 | `mode=ro` |
| 4 | `sqlite3` 查询：相邻事件间隔（416 对） | 生产库 | `mode=ro` |
| 5 | `sqlite3` 查询：三个关键任务的事件序列 | 生产库 | `mode=ro` |
| 6 | `sqlite3` 查询：`PRAGMA table_info` 三表 | 生产库 | `mode=ro` |
| 7 | `sqlite3` 查询：`tasks.conversation_id` 分组 | 生产库 | `mode=ro` |
| 8 | `node` 动态 import `states.js`（内存） | 前端源码 | 纯读 |
| 9 | `grep` / `cat` / `sed` 各类源码核对 | 源码 | 纯读 |
| 10 | `find_spec` 双模块名实验 | 内存 | 不执行模块体 |
| 11 | `import utils.paths` / `src.utils.paths` | 内存 | 仅 os/sys，无写入 |

**注**：第 11 项执行了真实 import，`paths.py` 只 import `os`/`sys` 并做 `sys.path` 判断（无插入，因 `SRC_DIR` 已在路径中）。**不产生文件、不建目录。**

---

## 6. 复核命令（任何人可重跑）

```bash
cd D:/RE.0

# ① 四文件哈希
sha256sum output/agent/tasks.jsonl output/agent/agent_context.db \
          src/ui/teeth_viewer_web.html src/inference/predictor.py

# ② plans 数量
find output/agent/plans -type f | wc -l

# ③ 数据库内容快照（只读）
"D:/RE.0/.venv/Scripts/python.exe" -c "
import sqlite3
con = sqlite3.connect('file:output/agent/agent_context.db?mode=ro', uri=True)
cur = con.cursor()
print('tasks:', list(cur.execute('SELECT COUNT(*) FROM tasks'))[0][0])
print('events:', list(cur.execute('SELECT COUNT(*) FROM task_events'))[0][0])
print('tables:', [r[0] for r in cur.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")])
for r in cur.execute('SELECT status, COUNT(*) FROM tasks GROUP BY status ORDER BY 2 DESC'):
    print(' ', r[0], r[1])
con.close()
"

# ④ 环境
git rev-parse HEAD
git status --short -- src/
git worktree list
netstat -ano | grep -E ":(8000|8021|8031|8032)\s"
```

**期望输出与 §1、§3、§4 逐项一致。**

---

## 7. 与历史批次的一致性

| 批次 | tasks.jsonl | agent_context.db | teeth_viewer | predictor | plans |
|---|---|---|---|---|---|
| Batch005（11-07 早） | `38ea250927a5` | `46805f36c421` | `c223d521f649` | `f8d6fd2997c1` | 198 |
| Batch005R | 同上 | 同上 | 同上 | 同上 | 198 |
| Batch006 R1 | 同上 | 同上 | 同上 | 同上 | 198 |
| **Batch006 R2（本报告）** | **同上** | **同上** | **同上** | **同上** | **198** |

**四批次零漂移。**

---

## 8. 本报告不构成的事

| 不是 | 说明 |
|---|---|
| 不构成"生产数据安全"的证明 | 只证明"到目前为止未变"，不证明"将来不会变" |
| 不构成"数据库内容正确"的判断 | 只记录分布，不评价 12 条挂起任务是否该存在 |
| 不构成"`-shm` 未受影响"的证明 | mtime 显示被触碰，见 §2.1 |

---

**报告状态：`READY_FOR_REVIEW`**
**本轮结束时将复测并附 after 值（见 `round2_review_report.md` §6）。**
