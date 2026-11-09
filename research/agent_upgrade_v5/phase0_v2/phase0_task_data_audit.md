# 操作 0-7｜TaskService 与数据检查

**批次**：`V5-BATCH-20261106-001`　**性质**：只读；生产数据仅 `immutable=1` 只读连接核验，未写入

## 一、TaskService 真实方法（`src/agent/runtime/service.py`，471 行）

| # | 方法 | 行 | 行为 |
|---|---|---|---|
| 0 | `_PLAN_TO_TASK` | `20-29` | 8 态映射：pending→READY、needs_input→WAITING_FOR_INPUT、running→RUNNING、needs_confirmation→WAITING_FOR_CONFIRMATION、completed→COMPLETED、failed→FAILED、cancelled→CANCELLED、interrupted→INTERRUPTED |
| 1 | `__init__(root_dir, registry, files=None, tasks=None, executor=None)` | `33-44` | `files or FileStore(root)`、`tasks or TaskStore(root)`、`executor or TaskExecutor(max_workers=1)`、`worker_id=worker_<uuid12>`；**`:44` 实例化即调 `_recover_stale()`（可能写库）** |
| 2 | `_recover_stale(minutes=30)` | `46-86` | 扫 `tasks.list(limit=500)`，对 RUNNING/CREATED/PLANNING 且 worker≠当前 → 步骤 running→interrupted、plan.status=interrupted → `tasks.update(INTERRUPTED)` + `task_interrupted` 事件；**不重跑工具** |
| 3 | `_artifact_state(task)` | `88-133` | 查 `output_dir`，glob `tooth_*.stl/.glb`、读 manifest `fdi_ids`；`manifest_ok = manifest && stl>0 && stl==glb==fdi`(`:125-127`) |
| 4 | `start(plan, *, conversation_id="", file_id="", confirm=False)` | `137-156` | 生成 `task_<ts>_<uuid8>`；`tasks.create(CREATED, plan=..., plan_version, worker_id)`；`confirm=True`→RUNNING+`task_confirmed`+`executor.submit(_run)`；否则同步 `_run(confirm=False)` |
| 5 | `confirm(task_id)` | `158-169` | 非 `WAITING_FOR_CONFIRMATION` 抛 `ValueError`（→ `APP:525-526` 409）；清 cancel → RUNNING → `task_confirmed` → 提交执行 |
| 6 | `cancel(task_id)` | `171-184` | 终态幂等返回；运行中 `executor.cancel`+`cancel_requested`；未运行 → CANCELLED+`task_cancelled` |
| 7 | `_run` | `186-199` | 兜底：异常 → FAILED + `task_failed` |
| 8 | `_run_inner` | `201-252` | `TaskPlan.from_dict` → RUNNING+`task_started`；`_on_event`(`:210-218`) 每步 `add_event` **并同步 tasks.plan_json 快照**；`execute_plan(..., resume=True)`；终态前 `_verify()`；`save_plan()`(`:240`)；`task_finished` |
| 9 | `payload(task_id)` | `256-284` | task_id/status/goal/kind/plan/plan_version/file_id/conversation_id/created_at/updated_at/error/events/progress/result/verification/artifact_state |
| 10 | `list(limit=20, status=None)` | `286-290` | `{available,total,tasks,note}` |
| 11 | `summary_text(payload)` | `292-340` | 8 类状态中文摘要 |
| 12 | `_require` | `344-348` | `tasks.get`，不存在抛 `KeyError` |
| 13 | `_result(plan)` | `350-381` | 汇总 succeeded 步骤的 sample_id/output_dir/tooth_count/fdi_ids/manifest/qc/jaw/mode |
| 14 | `_verify(plan)` | `383-428` | 6 项：output_dir、manifest、tooth_count、stl_glb_pair、`no_wisdom`(18/28/38/48)、sample_id |
| 15 | **`create_task(plan, *, conversation_id="", file_id="")`** | **`434-445`** | **V5 包装**：仅 `tasks.create(CREATED)` + `task_created`，**不启动执行** |
| 16 | **`record_event(task_id, event_type, *, step_id="", status="", detail="")`** | **`447-451`** | 转发 `tasks.add_event` |
| 17 | **`update_task_plan(task_id, plan_dict, *, status=None, error=None)`** | **`453-457`** | 转发 `tasks.update` |
| 18 | **`finish_task(task_id, status, error="", plan_dict=None)`** | **`459-471`** | 终态 update + 映射事件 `{COMPLETED:task_finished, FAILED:task_failed, CANCELLED:task_cancelled, INTERRUPTED:task_interrupted}` |

段注释 `:430-432` 明示「V5 包装方法（A1 实施项）…不创建第二 TaskStore」。

## 二、`src/agent/context/store.py`（483 行）DDL / 索引 / 方法

**`_SCHEMA` `:22-75`（4 表）**

| 表 | 行 | 关键列 |
|---|---|---|
| `files` | `23-38` | file_id PK、original_filename、stored_filename、**actual_storage_path**、file_type、file_size、sha256、upload_status、validation_status、validation_detail、conversation_id、upload_timestamp、available_actions(JSON)、mesh_json(JSON) |
| `conversations` | `42-46` | conversation_id PK、last_file_id、updated_at |
| `tasks` | `48-61` | task_id PK、conversation_id、file_id、goal、kind、status、plan_version、**plan_json**、error、worker_id、created_at、updated_at |
| `task_events` | `65-73` | event_id AUTOINCREMENT PK、task_id、ts、event_type、step_id、status、detail |

索引：`idx_files_conversation`(`39-40`)、`idx_tasks_conversation`(`62-63`)、`idx_events_task`(`74`)。

**`_CHAT_SCHEMA` `:360-379`（V5 Phase 3，第 5 表）**：`chat_messages`(`:361-372`，message_id PK、client_msg_id、conversation_id、seq、role、content、message_type、task_id、metadata_json、created_at)；`idx_chat_messages_seq` 唯一 `(conversation_id, seq)`(`:373-374`)；`idx_chat_messages_client` **部分唯一索引** `WHERE client_msg_id != ''`(`:375-376`)；`idx_chat_messages_conv`(`:377-378`)。

**`_BaseStore` `:82-117`**：`:85` `db_path = root/"output"/"agent"/"agent_context.db"`；`:90-95` `sqlite3.connect(timeout=30)` + `PRAGMA journal_mode=WAL` + `busy_timeout=30000`；`:97-105` 每次操作新连接并 `finally: close()`；`:107-117` `_ensure_schema()` `executescript` + 兼容 `ALTER TABLE tasks ADD COLUMN worker_id`。
**`FileStore` `:120-218`**：`add:123-169`、`update_actions:171-176`、`get:178-184`、`get_last_for_conversation:186-195`、`sha256_of:212-218`。
**`TaskStore` `:221-351`**：`TERMINAL={COMPLETED,FAILED,CANCELLED,INTERRUPTED}`(`:224`)；`_retry_write:226-241`（捕获 `OperationalError` 且含 readonly/locked/busy → 退避 `0.15*(i+1)` ×4 重开连接）；`create:243-263`（写 `task_created`）；`update:265-293`（**不校验状态跳转合法性**，`TD-08`）；`get:295-309`；`add_event:311-322`（detail 截断 2000）；`events:324-330`；`list:332-351`。
**`ChatStore` `:382-483`**：`_retry_write:385-400`（与 TaskStore 重复实现）；`__init__:402-406` `executescript(_CHAT_SCHEMA)`（**实例化即写 schema**）；`add_message:408-437`（`client_msg_id` 命中幂等返回、`seq=MAX(seq)+1`、content 截断 8000）；`find_by_client_msg_id:439-446`、`get_message:448-453`、`list_messages:455-463`、`conversations:465-473`、`_to_dict:475-483`。

## 三、状态 / 事件 / Plan / Snapshot / 边界

**Task 状态**：映射表 8 词（`service.py:20-29`）；实际落库 `CREATED/RUNNING/WAITING_FOR_CONFIRMATION/COMPLETED/FAILED/CANCELLED/INTERRUPTED`；`READY`/`WAITING_FOR_INPUT` **仅映射表条目，无写入点**；终态 4 词（`store.py:224`）。V5 另有 `_PLAN_STATUS_TO_TASK`（`agent_core.py:159-167`，**7 词**，缺 READY/WAITING_FOR_INPUT）。
**Plan/Step 状态**：`TaskPlan.status`(`planner.py:60-61`) pending/needs_input/running/needs_confirmation/completed/failed/cancelled；`PlanStep.status`(`:34`) pending/running/succeeded/failed/skipped/needs_confirmation（另写 interrupted）。
**Task Event 词表（真实写入点）**：`task_created`(`store.py:262`)、`task_confirmed`(`service.py:149,165`)、`task_started`(`:207`)、`task_finished`(`:244,465`)、`task_failed`(`:196,251,466`)、`task_cancelled`(`:182,467`,`planner.py:288`)、`cancel_requested`(`:177`)、`task_interrupted`(`:84,468`)、`step_*`(`planner.py:295-387` / `v5/executor_v5.py:72-133`)、`plan_created`/`plan_revised`(`agent_core.py:88,133,176-179`)。`diagnostic_write` 仅见于生产库盘点文档，代码无写入点 → UNKNOWN。

**Plan JSON**：`TaskPlan` dataclass(`planner.py:54-83`) 字段 `plan_id/goal/kind/steps/status/missing_inputs/created_at/file_id/plan_version`；`PlanStep`(`:27-51`) `step_id/action/args/description/depends_on/status/result/error/optional`；`to_dict()`=`dataclasses.asdict`(`:67-68`)，序列化进 `tasks.plan_json`。

**Plan Snapshot**：
- ❌ **`plan_snapshots` 表在代码中不存在**（`store.py` 两个 schema 共 5 表均无；全仓 `*.py` Grep 无命中，仅文档提及）。`a1u3_contracts/A1U3_plan_version_contract.md:17-36` 整节 DDL、`A1U3_api_contract_final.md:13,27`、`A1U3_gate2_acceptance_report.md:51` 的 `list_plan_versions` / `DROP TABLE` 回滚均为**设计态**。
- ✅ 实际快照机制两处（非表）：① `tasks.plan_json` 执行中同步（`service.py:214-218`，**过程快照**）；② `save_plan()` 写 `output/agent/plans/<plan_id>.json`（`planner.py:395-401`，**完成态存档**，调用点 `service.py:240`、`router.py:422,441`）。

**会话 / Artifact / 连接 / 备份**：
- 会话：`files.conversation_id`、`conversations`、`tasks.conversation_id`、`chat_messages`；V5 `WorkspaceContext`(`v5/context.py:15-60`) 为**内存 dataclass**（current_plan/plan_history/artifacts/results/current_task_id），进程内缓存 `v5_agent_api.py:57-63`，**无持久化表，重启丢失**。
- Artifact 核验：`_artifact_state`(`service.py:88-133`) 与 `_verify`(`:383-428`)。
- 连接：SQLite 单文件、WAL、无 ORM、无连接池、**无跨表事务**（契约明确「两次独立事务 + 顺序纪律」）。
- 备份/回滚：❌ **代码级无** backup/rollback/快照 API。✅ 操作级：`r0/R0_data_integrity_report.md:37-41` 记录 3 个污染 plan 移入 `r0/quarantine/`（本批次实测 3 个文件仍在）。
- 读写权限：`.gitignore:6` 忽略 `output/`；文件权限 `-rw-r--r--`（**可写，无只读保护**）；无代码级访问控制；`:90-95` 每次都是可写连接。
- ⚠ **隐式写入风险**：`TaskService.__init__`→`_recover_stale()`、`ChatStore.__init__`→`executescript`、`_ensure_schema()`→CREATE/ALTER，**实例化对象即可能写生产库**。

## 四、V5Agent 与 TaskService 的接入 / 双份状态判定

装配链：`app.py:101-111 _get_task_service()` 进程单例 → `:115 register_v5_blueprint(app, _get_task_service)` → `v5_agent_api.py:26-35 _get_task_service()`（优先 provider；**兜底 `:35` 每次新建实例，会重复触发 `_recover_stale`**）→ `:46-53 _get_agent()` 注入 `V5Agent(..., task_service=service)`。
`agent_core.py`：`__init__:31-45`（`:45 self._service`）；`handle:56-115`（`:88-89 _ensure_task`、`:96 _task_event_emitter`、`:99 _persist_task_state`）；`replan_and_execute:121-144`；`confirm_and_continue:146-151`；`_ensure_task:169-188`（`:182 create_task`）；`_task_event_emitter:190-204`；`_persist_task_state:206-221`。

| 判定 | 结论 |
|---|---|
| 是否「双份 TaskStore」 | **否**：V5 经同一 TaskService → 同一 TaskStore → 同一 DB，符合 `A1U3_task_service_contract.md:49` 红线 |
| 状态双源①（内存 vs DB） | **是**：`WorkspaceContext` 内存 current_plan/plan_history/artifacts 不持久化，与 `tasks.plan_json`/`task_events` 内容重叠 |
| 状态双源②（V4 双事实源） | **是**：`taskstore.py`（tasks.jsonl，写入点 `router.py:423-424,443-444`）与 SQLite `tasks` 并行；`/api/tasks`(`app.py:636-690`) 为「SQLite 优先 + JSONL 回退」 |
| 状态双写③（V5 终态两次 UPDATE） | **是**：`_persist_task_state` 先 `update_task_plan(status=终态)`(`:214`) 再 `finish_task(同 status)`(`:218`)，事件只写一次；与契约「先状态后事件」顺序不同 |
| 创建入口双份④ | **是**：V4 `start()`（创建即执行）vs V5 `create_task()`（仅 CREATED 不启动），ID 格式相同；契约 `:41` 称 `start` 是「唯一任务创建入口」**与真实不符** |
| 映射表双份⑤ | **是**：`service.py:20-29`(8 态) vs `agent_core.py:159-167`(7 态)，独立维护 |
| TaskService 实例双份风险⑥ | **潜在**：`v5_agent_api.py:35` 兜底分支无缓存 |

## 五、生产 / 测试 / 隔离边界（明确区分）

| 类别 | 路径 | 说明 |
|---|---|---|
| **生产（禁写）** | `D:\RE.0\output\agent\agent_context.db`、`tasks.jsonl`、`plans/`(198)、`_agent\audit.jsonl`、`data\processed\agent_uploads\`、`output\<sample>\`、`docs\notes\*_results.json` | 写入代码见 `phase0_api_inventory.md` §4 |
| **测试（隔离）** | `tempfile.TemporaryDirectory()` 派生 `<tmp>/output/agent/...` | 证据：`test_task_store.py:46,76`、`test_v431_recovery.py:92`、`test_v431_execution.py:185-192`、`test_tool_executor_v5.py:236,371`、`test_v5_agent_core.py` 全部 10 用例 |
| **隔离环境** | `D:\RE.0_v5_phase1_2\`（worktree，实测独立 `output/agent/agent_context.db` 131072 B）、`D:\RE.0_vlm_spike\`、`D:\RE.0_agent\` | `a0/A0_integration_test_plan.md:9-12`：ROOT 依赖型测试禁在主工作区运行；端口 8021 专用 |

## 六、生产数据只读核验结果与偏差登记

| 文件 | 本次实测 | R0 基线 | 判定 |
|---|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` / 48167 B / 66 行 | `38ea2509…` | ✅ 一致（GAP-D1 保留） |
| `output/agent/agent_context.db` | **`46805f36c421` / 503808 B / 2026-11-06 17:52:17** | `247fc0a7…` / 483328 B / 11-05 13:35:29 | ❌ **已变更** |
| `output/agent/plans/` | 198 个 | 198（恢复后） | ✅ 一致 |

`immutable=1` 只读查询结果：`chat_messages` **0 行**（新建空表）、`conversations` 35、`files` 98、`task_events` 454、`tasks` **38**。`tasks=38` 与 `R0_data_integrity_report.md:15`「38 tasks（COMPLETED 20 / WAITING_FOR_CONFIRMATION 12 / INTERRUPTED 3 / FAILED 3）」**完全一致 → 业务数据无丢失、无新增任务**。+20480 B 与新建 `chat_messages` 表及 3 个索引的页分配吻合；mtime 与前序会话 17:52 重启服务精确对应，最可能成因为 `ChatStore.__init__` 的 `executescript` + `TaskService.__init__` 的 `_recover_stale()`。

**结论**：属**代码启动副作用导致的 schema 写入**，非数据删除/篡改；但「生产 DB 零改动」既有声明已不成立，**登记为 P0-R1**，不掩盖、不回写。完整页级 diff 需备份对比，标 UNKNOWN。

## 七、文档差异（重点）

| # | 文档声明 | 真实 | 判定 |
|---|---|---|---|
| 1 | `A1U3_task_service_contract.md:51`「V5Agent 目前不调用 TaskService（D5 缺口）」 | `agent_core.py:45,88-99,169-221` 已接入 | **已过时/错误** |
| 2 | 同文档 `:28-29`「update_task/append_event 无公开方法」 | `service.py:434-471` 已有 4 个包装方法 | **已过时**（`list_plan_versions` 仍不存在，此条正确） |
| 3 | 同文档 `:25`「create_task → start 语义相同」 | `create_task` 仅 CREATED 不启动，`start` 创建即执行 | **错误** |
| 4 | 同文档 `:41`「start 是唯一任务创建入口」、`:97` S1 测试链 | V5 走 `create_task`，V4 走 `start` | **错误（双入口）** |
| 5 | `A1U3_plan_version_contract.md:17-36` 等「plan_snapshots 表」 | 代码中不存在 | **设计态被当作既有对象** |
| 6 | `A1U3_conversation_persistence_contract.md:13`「全库仅四表」 | 已有第 5 表 `chat_messages`，生产 DB 已变 | **已过时** |
| 7 | `a1u3/A1U3_baseline_inventory.md:35`「V5Agent 尚未接 HTTP、尚未落库」 | 蓝图已注册并落库 | **已过时** |
| 8 | `r0/R0_data_integrity_report.md:12-17`「生产 SQLite 未被触碰」 | 哈希已变 | **与当前事实不符** |
| 9 | `phase0/v5_migration_map.md:116` TaskService 方法清单 | 行号仍准确，但**未包含** 4 个 V5 包装方法 | 冻结清单需更新 |

## 八、未知项

1. `agent_context.db` 变更的完整写入内容/写入者（需备份对比）→ UNKNOWN
2. `plan_snapshots` 是否已在其他分支/worktree 实现 → UNKNOWN
3. V5 终态两次 UPDATE 是否造成 `updated_at`/事件序列语义问题 → 需运行时验证
4. `v5_agent_api.py:35` 兜底新建实例的触发条件 → UNKNOWN
5. `task_events` 当前 454 条与 `A1U3_baseline_inventory.md:25`「357 条」的差额来源（只读未逐条比对时间线）→ UNKNOWN
6. `diagnostic_write` 事件来源 → UNKNOWN
