# 阶段 0.5 架构适配建议

**批次**：`V5-BATCH-20261106-002`　**性质**：建议，**不是已冻结契约，也不是实施授权**
**依据**：`stage0_5_technical_validation_report.md`（124/124 通过）+ `phase0_v2/phase0_task_data_audit.md` + `phase0_v2/api_contract_implementation_matrix.md`

---

## 一、推荐的分层（LangGraph 编排 / LangChain 适配 / RE.0 业务层）

```text
HTTP / UI
   ↓  POST /api/v5/chat（现有，零改动优先）
Flask Blueprint（v5_agent_api.py）
   ↓  V5Agent.handle / confirm_and_continue / replan_and_execute
LangGraph StateGraph（新增，编排层）
   understand ─ make_plan ─ validate(interrupt) ─ execute ─ evaluate
   │              │             │                 │
   │              │             │                 └─ UnifiedToolService（唯一工具入口）
   │              │             └─ 人工确认 / Command(resume)
   │              └─ TaskService.create_task + Plan Snapshot
   └─ LangChain ChatModel 适配（消息结构/结构化输出/超时）
Checkpointer（独立 SQLite）  ≠  TaskService（业务事实源）
```

**职责红线**（三条不可破坏边界，已由 T04/T07 验证）：

| 层 | 负责 | 不负责 |
|---|---|---|
| LangGraph | 节点编排、条件边、Interrupt、Checkpoint、恢复 | 任务状态、医学算法、直接调工具 |
| LangChain | ChatModel 接入、消息结构、结构化输出、超时/异常 | 业务规则、权限、幂等 |
| TaskService | `tasks`/`task_events`/`plan_json` 唯一业务事实源 | 图状态、模型调用 |
| Checkpointer | 图执行现场（thread_id → 节点状态） | Plan 版本历史、任务终态 |
| UnifiedToolService | 工具 Schema/权限/确认/审计/幂等 | 编排决策 |

---

## 二、ID 映射方案（T07 已验证 6 类分离）

| ID | 生成方 | 命名空间 | 与 RE.0 现状的关系 |
|---|---|---|---|
| `conversation_id` | V5 会话（`s_<hex8>`） | 会话 | 对应 `chat_messages.conversation_id`、`tasks.conversation_id` |
| `task_id` | **TaskService**（`task_<ts>_<hex8>`） | 任务 | 必须采用 `create_task()` 返回的真实 ID，**不得由图自己生成**（T07 已用 `dataclasses.replace` 回写映射） |
| `graph_thread_id` | LangGraph（`graph_<hex8>`） | 图 | 新引入；建议与 `task_id` 建立持久化映射表，避免重启后无法反查 |
| `plan_id` | Planner（`plan_<hex8>_v<n>`） | 计划 | 对应 `tasks.plan_json.plan_id` |
| `step_id` | Planner | 步骤 | 对应 `task_events.step_id` |
| `operation_id` | **稳定派生** `graph_thread_id:step_id` | 幂等 | 建议改为 `task_id:step_id`（见 §四风险），**不含 plan_version** |

**建议新增一张隔离映射表**（G2 契约冻结时定稿）：
`graph_thread_map(graph_thread_id PK, conversation_id, task_id, plan_id, created_at)`
理由：Checkpoint 只认 `thread_id`，而前端/运维只认 `task_id`；没有映射表，故障排查时无法从任务反查图执行现场。

---

## 三、节点 → TaskService 写入矩阵（T07 的 `NODE_WRITE_MATRIX`）

| 节点 | 写 TaskService | 动作 | 幂等要求 |
|---|---|---|---|
| `understand` | ❌ | 仅模型理解，不产生任务事实 | — |
| `make_plan` | ✅ | `create_task()` + `plan_created` | 重规划回到本节点时**跳过创建**（T09 已实现 `replan_count>0` 短路） |
| `validate` | ✅（仅等待确认时） | `update_task_plan(WAITING_FOR_CONFIRMATION)` + `step_needs_confirmation` | interrupt 重入会重跑节点 → 需以 `task_id + event_type` 去重 |
| `execute` | ✅ | `step_started`/`step_succeeded|step_failed` + 当前 `plan_json` 快照 | 依赖 `operation_id` 台账前置去重（T08 已验证） |
| `evaluate` | ✅ | `finish_task(COMPLETED|FAILED)` + 终态事件 | 终态重复写应幂等（当前 `finish_task` 会再写一条事件，需约束） |

⚠ **状态一致性风险**：Checkpoint 与 TaskService 是**两个独立持久化系统**，不存在分布式事务。T07 验证了正常路径一致，但未验证「checkpoint 写成功、TaskService 写失败」或反向的异常注入。正式集成前必须补该测试（见 §六）。

---

## 四、幂等设计（T08 结论）

1. **执行前置查台账**：`lookup_operation(operation_id)` 命中即返回既有结果，**不调用 handler**（本批次从"事后 INSERT OR IGNORE"改为"事前门禁"，这是真正的幂等）
2. `operation_id` **不得包含 `plan_version`**：否则重规划后版本号递增会让已成功步骤生成新 ID 而重复执行（T09 显式验证了 `s1_inspect` 仅 1 次调用）
3. 建议 `operation_id = f"{task_id}:{step_id}"` 而非 `graph_thread_id`：`task_id` 是业务主键，跨图重建仍稳定；`graph_thread_id` 属于框架内部标识
4. 台账需与 `task_events` 关联（`task_id`/`step_id` 列已在隔离台账中落地）

---

## 五、Checkpoint 方案

| 项 | 建议 |
|---|---|
| 实现 | `langgraph-checkpoint-sqlite==2.0.1` 的 `SqliteSaver.from_conn_string()`（T06 已验证跨进程恢复） |
| 文件位置 | **独立** `output/agent/langgraph_checkpoints.sqlite`，与 `agent_context.db` 物理分离（避免 P0-R1 同类"启动即写生产库"问题重演） |
| 线程键 | `graph_thread_id`，并在 `graph_thread_map` 建立反查 |
| 中断 | 优先用节点内 `interrupt()` + `Command(resume=...)`（T05 验证可追溯、可刷新重现、错误 token 不可恢复）；`interrupt_before` 作为兼容备选 |
| 恢复触发 | 服务重启后由运维/接口显式触发 `invoke(None, config)`，**不自动全量重放**（避免意外重跑工具） |
| 清理 | 终态 checkpoint 保留审计期后归档，不自动删除 |

⚠ `SqliteSaver` 与 RE.0 现有 `_BaseStore`（`store.py:90-95`，WAL + 每次新连接）是两套连接策略，混用同一文件会产生锁竞争 → **必须物理分离**。

---

## 六、正式集成前必须补的验证（本批次遗留）

| # | 场景 | 为什么必须 |
|---|---|---|
| 1 | Checkpoint 写成功 / TaskService 写失败（注入 DB 异常） | 两个持久化系统无事务，需证明不产生「图已完成但任务仍是 RUNNING」 |
| 2 | TaskService 写成功 / Checkpoint 写失败 | 反向不一致；需确定以谁为准做对账 |
| 3 | `TaskService.__init__` 的 `_recover_stale()` 与 LangGraph 恢复并发 | 真实发现：`service.py:44` 每次实例化都会把遗留 `RUNNING/CREATED/PLANNING` 任务标 `INTERRUPTED`；若此时图正要恢复同一任务，会产生状态冲突 |
| 4 | `finish_task` 重复调用的事件去重 | 当前 `:459-471` 会重复写 `task_finished` |
| 5 | `ChatStore.__init__` 的 `executescript` 副作用 | P0-R1 根因；正式集成必须用隔离 root 或改为显式 `ensure_schema()` |
| 6 | SSE 协议冲突关闭（`sse_protocol_remediation_design.md`） | G7 阻断项 |
| 7 | 真实工具接入后的超时/取消/权限回归 | 本批次全为模拟工具，禁止据此宣称医学业务闭环 |

---

## 七、依赖与版本建议

- 锁定 `langgraph==0.2.76` / `langchain-core==0.3.29`（本批次实测通过）；**不要直接升级到 1.x**，API（`interrupt`、`Command`、`StateGraph` 节点命名约束）有变化，升级需重跑本 10 套验证
- 生产引入前需评估 `pydantic==2.14.3` 与 RE.0 现有 `pydantic` 版本的兼容性（生产 `.venv` 版本未在本批次核对 → UNKNOWN）
- 建议把 `requirements-stage05.lock` 作为 G2 契约附件，正式集成时以隔离 worktree 先做依赖并存的冒烟测试，**不直接升级主环境**

---

## 八、明确不建议的做法

1. ❌ 用 Checkpoint 存 Plan 版本历史（应由业务层 `plan_snapshots` 或 `tasks.plan_json` + `plans/*.json` 承担）
2. ❌ 让 LangGraph 自己生成 `task_id` 或维护第二份任务状态
3. ❌ 让模型直接调用底层工具函数（必须经 Tool Registry）
4. ❌ 为通过验证而放宽断言或删除测试（本批次 3 轮失败均通过修复实现解决）
5. ❌ 把本隔离验证代码直接复制进 `src/` 或接入 Flask（指令 §五明令禁止）
6. ❌ 在 `operation_id` 中加入 `plan_version`
