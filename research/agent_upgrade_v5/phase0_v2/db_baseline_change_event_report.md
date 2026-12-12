# 数据库基线与变更事件补充报告（P0-R1）

**批次**：`V5-BATCH-20261106-002`　**依据**：G0 审查决策 §二
**取证方式**：`sqlite3.connect('file:D:/RE.0/output/agent/agent_context.db?mode=ro&immutable=1', uri=True)` 只读查询（不产生 WAL/SHM、不加写锁）+ 源码逐行核对
**声明**：本次变化**不是纯只读操作**。旧基线 `247fc0a7…` 完整保留，异常记录未删除，历史哈希未覆盖。

---

## 一、双基线并列登记（不覆盖）

| 项 | 旧基线（R0 登记） | 新基线（本批次观察值） |
|---|---|---|
| SHA-256 前缀 | `247fc0a7…` | **`46805f36c421`** |
| 文件大小 | 483328 B | **503808 B**（+20480 B） |
| mtime | 2026-11-05 13:35:29 | **2026-11-06 17:52:17** |
| 登记来源 | `r0/R0_data_integrity_report.md:12-17` | `phase0_v2/phase0_git_baseline.md`（批次 001） |
| 状态 | **保留为历史基线，不删除、不覆盖** | 追认为「当前审计观察基线」 |
| 授权状态 | — | **仅追认观察基线，变更本身未追认为已授权操作**（指令 §二） |

关联受保护文件（本批次复核，均**未变**）：

| 文件 | SHA-256 前缀 | 大小 |
|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | 48167 B / 66 行 |
| `output/agent/plans/` | 198 个 `.json` | — |
| `src/ui/teeth_viewer_web.html` | `c223d521f649` | 170454 B |
| `src/inference/predictor.py` | `f8d6fd2997c1` | 97803 B |

---

## 二、变更事件记录

| 字段 | 内容 |
|---|---|
| 事件 ID | `DB-CHG-20261106-175217` |
| 发生时间 | **2026-11-06 17:52:17**（与 `docs/notes/v5_main_server.log` 中 17:52:17 的首批 HTTP 请求时间一致） |
| 触发条件 | 前序会话将 `feature/v5-phase3-implementation` 合并入 `main` 后，用 `D:\RE.0\.venv\Scripts\python.exe run.py` **重启 RE.0 Flask 服务** |
| 变更对象 | `D:\RE.0\output\agent\agent_context.db` |
| 变更性质 | **SQLite schema 写入**（`CREATE TABLE IF NOT EXISTS` + 3 个 `CREATE INDEX IF NOT EXISTS`），非数据删除/篡改 |
| 是否授权 | ❌ **否**。属代码启动副作用，未经生产 DB 写入授权；已登记为 P0-R1，保持 OPEN |
| 是否纯只读 | ❌ **否**。明确不得描述为纯只读操作 |
| 发现者/时间 | 批次 `V5-BATCH-20261106-001`，2026-11-06 20:35 审计 |

### 代码路径（触发链，逐行可复核）

```
run.py:155  from server.app import create_app, get_model
  → src/server/app.py:49    app = Flask(__name__, static_folder=None)   # import 期
  → src/server/app.py:115   register_v5_blueprint(app, _get_task_service)
  → src/server/v5_agent_api.py:83-91   register_v5_blueprint() 定义 bp（注册期不实例化 store）
  → 首次 V5 请求/首次状态初始化：
       src/server/v5_agent_api.py:26-35  _get_task_service()
         → src/server/app.py:101-111   _get_task_service() → TaskService(PROJECT_ROOT, ...)
             → src/agent/runtime/service.py:33-44  TaskService.__init__
                 → service.py:39  FileStore(root) → store.py:90-117 _ensure_schema()
                 → service.py:40  TaskStore(root) → store.py:90-117 _ensure_schema()
                 → service.py:44  self._recover_stale()          ← 见 §四
         → src/server/v5_agent_api.py:40-42  from ... import ChatStore; _v5_state["chats"] = ChatStore(root)
             → src/agent/context/store.py:402-406  ChatStore.__init__ → connection.executescript(_CHAT_SCHEMA)
                 → store.py:360-379  DDL（1 表 + 3 索引）        ← 主要写入点
```

**旁证**：`store.py:107-117` 的 `_ensure_schema()` 也含 `executescript(_SCHEMA)` 与兼容 `ALTER TABLE tasks ADD COLUMN worker_id`；因 4 张旧表早已存在，本次仅执行 `IF NOT EXISTS` 判定，不产生结构变更。

---

## 三、`chat_messages` 表创建过程与当前用途

### 3.1 创建过程（真实 DDL）

`src/agent/context/store.py:360-379`：

| 对象 | 行 | 作用 |
|---|---|---|
| `CREATE TABLE IF NOT EXISTS chat_messages` | `:361-372` | 10 列：`message_id` PK、`client_msg_id`、`conversation_id`、`seq`、`role`、`content`、`message_type`、`task_id`、`metadata_json`、`created_at` |
| `CREATE UNIQUE INDEX idx_chat_messages_seq` | `:373-374` | `(conversation_id, seq)` 唯一 → 会话内序号严格递增 |
| `CREATE UNIQUE INDEX idx_chat_messages_client` | `:375-376` | `ON chat_messages(client_msg_id) WHERE client_msg_id != ''` → **部分唯一索引**，消息级幂等 |
| `CREATE INDEX idx_chat_messages_conv` | `:377-378` | `(conversation_id, message_id)` 查询加速 |

**只读核验（本批次实测）**：`sqlite_master` 中 4 个对象**全部存在**；`chat_messages` **0 行**；表与 3 个索引的页分配与 +20480 B 增量吻合。

### 3.2 当前用途

| 方向 | 调用点 | 行为 |
|---|---|---|
| **写入** | `src/server/v5_agent_api.py:135-138`（用户消息）、`:194-198`（Agent 回复）→ `store.py:408-437 add_message()` | 写入前以 `client_msg_id` 查幂等（`:413-416` → `find_by_client_msg_id:439-446`），命中即返回既有消息；`seq = MAX(seq)+1`（`:422-423`）；content 截断 8000 |
| **读取** | `v5_agent_api.py:277` `GET /api/v5/sessions` → `store.py:465-473 conversations()`；`:283-289` `GET /api/v5/sessions/<sid>/messages` → `store.py:455-463 list_messages()` | 会话列表（最近 50）、按 `after_seq` 增量拉取消息 |
| **前端消费** | `src/ui/v5/js/api_client.js:50,59`；`workbench.html` 的 `restoreSession()` | 刷新后恢复会话消息 |
| 设计纪律 | `store.py:355-358` 注释 | 「同一 `agent_context.db` 内新增表；不建独立对话数据库；Message 与 Task/Event 职责分离（工具事件不伪装消息）」 |

**当前 0 行的含义**：表结构已建但**尚无 V5 对话消息写入**。前序会话 17:52 的验证只访问了 `/api/v5/health` 与 `/v5/js/*.js`（见 `docs/notes/v5_main_server.log`），未调用 `POST /api/v5/chat`。这进一步佐证写入来自 `__init__` 的 DDL，而非业务消息。

⚠ **架构风险**：`ChatStore.__init__` 在**实例化时即 `executescript`**，意味着任何「仅为了检查/读会话」而构造 `ChatStore` 的代码路径都会对目标数据库执行 DDL。这是后续隔离纪律必须处理的根因（见 §六）。

---

## 四、`TaskService._recover_stale()` 对生产数据库的具体影响

### 4.1 代码行为（`src/agent/runtime/service.py:46-86`）

1. `cutoff = now - 30min`（`:53-55`）
2. `tasks.list(limit=500)` 扫描（`:56`）
3. 仅当 `status ∈ {RUNNING, CREATED, PLANNING}`（`:57-58`）且 `worker_id != 当前 worker`（`:59-61`），且旧库无 worker_id 时须 `updated_at < cutoff`（`:62-64`）才处理
4. `_artifact_state(task)` 检查产物（`:65`），生成三档 detail（`:66-74`）
5. 将 plan 内 `running` 步骤改 `interrupted`、plan.status 改 `interrupted`（`:75-80`）
6. **`tasks.update(... status="INTERRUPTED", plan=..., error=...)`（`:81-83`）** + **`tasks.add_event(..., "task_interrupted", ...)`（`:84-86`）**
7. 明确「不重新执行任何工具」（docstring `:51`）

→ **该方法具备写能力**（1 次 UPDATE + 1 次 INSERT/任务）。

### 4.2 本次（17:52 重启）的实际影响：**零记录写入**

只读查询实证：

| 检查 | 结果 | 推论 |
|---|---|---|
| `tasks` 状态分布 | `COMPLETED 20` / `WAITING_FOR_CONFIRMATION 12` / `INTERRUPTED 3` / `FAILED 3` = **38** | 与 `r0/R0_data_integrity_report.md:15` 登记**完全一致**；**无 RUNNING/CREATED/PLANNING 任务** → `_recover_stale()` 的 `:57-58` 过滤全部跳过 |
| `task_events` 总数 / 时间范围 | **454** 条，`min(ts)=2026-11-05 08:44:52`，**`max(ts)=2026-11-05 13:35:29`** | **没有任何 2026-11-06 的新事件** → 本次启动未写 `task_interrupted` |
| `task_interrupted` 事件 | **3 条**，时间戳 `2026-11-05 13:05:40 / 13:05:53 / 13:29:05` | 均为历史事件，detail 含 `output_dir/exists/manifest_ok/stl/glb`，与 `service.py:86` 的 `json.dumps(artifact)` 格式一致 |
| `tasks.created_at` 范围 | `2026-11-05 08:44:52` ~ `2026-11-05 13:35:29` | 无新任务创建 |
| 事件类型分布 | `step_started 135` / `step_succeeded 93` / `task_started 60` / `task_finished 58` / `task_created 38` / `step_needs_confirmation 36` / `task_confirmed 24` / `task_interrupted 3` / `step_skipped 3` / `step_failed 2` / `task_failed 1` / **`diagnostic_write 1`** | 合计 454；此前登记为 UNKNOWN 的 `diagnostic_write` 现确证为**生产库中已存在的 1 条历史事件**（来源仍 UNKNOWN） |

**结论**：本次服务重启中，`_recover_stale()` 只做了**只读扫描**（`:56`），未触发任何 UPDATE/INSERT。生产库的 38 条任务、454 条事件、状态分布与时间范围**全部保持 2026-11-05 原状**。文件变化可归因于 `ChatStore` 的 DDL 与 SQLite 页分配/WAL 状态，而非恢复逻辑。

⚠ **潜在影响仍需登记**：若未来生产库存在遗留 RUNNING 任务，同一启动路径**会**执行 `:81-86` 的 UPDATE + INSERT。这是「启动即可能写生产库」的第二个根因，必须在隔离纪律中覆盖。

---

## 五、变化归因汇总

| 候选原因 | 证据 | 判定 |
|---|---|---|
| `ChatStore.__init__ → executescript(_CHAT_SCHEMA)` 建 1 表 + 3 索引 | `sqlite_master` 中 4 对象存在、`chat_messages` 0 行、+20480 B 与页分配吻合、`v5_agent_api.py:42` 为唯一实例化点 | ✅ **主因** |
| `_ensure_schema()` 旧表 `IF NOT EXISTS` / `ALTER TABLE` | `store.py:107-117`；旧 4 表早已存在 | ⚠ 执行了但无结构变化（次要/无影响） |
| `_recover_stale()` UPDATE/INSERT | `task_events.max(ts)` 仍 11-05、状态分布不变 | ❌ **本次零记录写入** |
| 业务消息写入 `chat_messages` | 表 0 行 | ❌ 未发生 |
| 删除/篡改历史数据 | 38 tasks / 454 events / 198 plans / tasks.jsonl 哈希全部不变 | ❌ 未发生 |
| 完整页级 diff | 需 R0 快照副本逐字节比对，本批次未获授权做深度取证 | **UNKNOWN** |

---

## 六、后续纪律（指令 §二第 6、7 条）

| # | 纪律 | 落地位置 |
|---|---|---|
| 1 | **后续测试必须使用隔离数据库** | `file_ownership_conflict_register.md`、`stage0_5/` 环境说明；阶段 0.5 全部使用 worktree 内 `tmp_stage05/` 的独立 SQLite |
| 2 | 任何生产数据库写入必须**重新获得明确授权** | `progress/risk_register.md` P0-R1 保持 OPEN；`g0_condition_closure_plan.md` 关闭条件 |
| 3 | 实例化 `ChatStore`/`TaskService` 前必须确认 `root_dir` 指向隔离目录 | 阶段 0.5 适配建议（禁止在主仓 `PROJECT_ROOT` 构造这两个对象） |
| 4 | 每次测试/服务启动前后强制登记生产数据 SHA-256 | `progress/test_evidence_index.md` TE-006 模板 |
| 5 | 隔离环境的 `ChatStore` DDL 与 `TaskService` 均作用于隔离 root，禁止 `PROJECT_ROOT` 兜底 | 阶段 0.5 报告「隔离边界」章节 |

**控制点**：`src/server/v5_agent_api.py:35` 存在 `TaskService(PROJECT_ROOT, ...)` 的兜底构造分支（无 provider 时），任何导入该模块的隔离测试都可能命中主仓 root。阶段 0.5 验证代码**不导入**该模块，改用自研隔离适配器，见 `stage0_5/` 报告。

---

## 七、遗留 UNKNOWN（不伪装成已解决）

1. +20480 B 的精确页级构成（需 SQLite `dbstat` 或 R0 快照逐字节比对）→ UNKNOWN
2. `diagnostic_write` 事件的写入者（代码中无写入点）→ UNKNOWN
3. 是否存在 WAL checkpoint 造成的额外字节变化 → UNKNOWN（只读 immutable 模式未读 WAL）
4. 变更发生前是否有其他进程短暂访问该库 → UNKNOWN

## 八、P0-R1 状态

**保持 OPEN**。本批次满足了指令 §二第 1~6 条的证据要求（保留旧基线、保留事件记录、明确时间/路径/触发条件、核对 `chat_messages`、记录 `_recover_stale()` 影响、隔离纪律），但第 7 条「任何生产数据库写入必须重新获得明确授权」属**控制生效确认**，需用户确认后由用户执行关闭动作。
