# 双持久化四类异常注入测试设计（A003-03）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-03　**主责**：A 线　**权限**：**R1（仅设计文档）**　**对应风险**：`S05-R01`、`S05-R02`
**文档任务状态**：ACCEPTED（文档产出）　**被设计对象状态**：**NOT_STARTED / 设计阶段，未实现、未运行、未验证、未验收**
**证据等级**：设计依据 VERIFIED（来自真实代码与阶段 0.5 证据）；**测试结论 UNVERIFIED（本批次未运行任何测试）**
**来源**：`stage0_5/workflow.py:81-86,149-200,202-236`、`stage0_5/task_adapter.py:31-42,60-111`、`src/agent/runtime/service.py:33-44,46-86,434-471`、`src/agent/context/store.py:243-330`、`stage0_5_architecture_adaptation.md` §三/§六、`stage0_5/evidence/T06_checkpoint_restart.json`、`T08_idempotency.json`
**未决事项**：实施需 R2 申请（具体文件/命令/隔离路径/预期影响）；本批次不编写、不修改、不运行任何测试代码

> **边界声明**：本文件是**测试设计**，不是测试代码，也不是测试报告。所有「预期」均为设计目标，**不得据此宣称异常注入已通过**。用户授权「A003-03 只编写四类异常注入测试设计文档」。

## 0. 共通隔离要求（四类均适用）

| 项 | 设计约束 | 依据 |
|---|---|---|
| worktree | 独立 worktree（可复用 `D:\RE.0_v5_stage05_langgraph`，但须新建独立测试子目录/分支，不改动现有验证代码） | 指令 A003-03 隔离要求 |
| 数据库 | **独立 SQLite**：`<isolated>/fi_checkpoints.sqlite`（Checkpointer）与 `<isolated>/fi_task_root/output/agent/agent_context.db`（TaskService），两者物理分离 | `stage0_5_architecture_adaptation.md` §五「必须物理分离」 |
| 禁止连接 | 生产 `D:\RE.0\output\agent\agent_context.db`；写入生产 JSONL / `plans/` | 用户 §11.1 |
| 禁止导入 | `src/server/v5_agent_api.py`（`:35` 有无 provider 时 `TaskService(PROJECT_ROOT)` 兜底）；任何可能构造生产 TaskService 的模块 | `phase0_v2/phase0_task_data_audit.md` §4、`file_ownership_conflict_register_v3.md` CF-006 |
| 路径校验 | 每个用例启动前断言所有可写路径在隔离根内（参照 `stage0_5/common.py:26-34` `assert_isolated()`） | `common.py:26-34` |
| 哈希登记 | 运行前后记录生产数据 SHA-256（只读） | `stage0_5_environment_and_risks.md` §二 |
| 幂等键 | `operation_id = f"{graph_thread_id}:{step_id}"`，**不含 plan_version**；执行前置查台账 | `workflow.py:81-86`、`tool_adapter.py:93-100` |
| 现场保留 | 每轮日志追加写、不覆盖；失败证据不删除 | 用户 F-04 裁定 |

## 1. E1：Checkpoint 成功，TaskService 写入失败

| 字段 | 设计内容 |
|---|---|
| 前置数据 | 隔离任务 T（status=CREATED）、3 步 Plan（s1 inspect / s2 WRITE 工具 / s3 qc）、隔离 operation 台账空、thread_id 固定 |
| 故障注入点 | `execute` 节点内「工具执行成功 → 写 Checkpoint」之后、「`adapter.on_execute_done()` / `update_task_plan()`」之前 |
| 故障方式 | 设计上通过注入一个隔离 `TaskServiceAdapter` 替身，使 `record_event` / `update_task_plan` 抛 `sqlite3.OperationalError`（模拟磁盘只读/锁）；**不修改真实 `service.py`** |
| 预期 Task 状态 | 不得永久停留 RUNNING；恢复后应收敛到确定态（COMPLETED 或 INTERRUPTED 待人工），由恢复协调层按 §恢复责任矩阵判定 |
| 预期 Checkpoint 状态 | 已含「s2 工具成功」的节点完成快照；恢复时**不得**把该节点误认为未执行 |
| 预期事件 | `step_started` 存在；`step_succeeded` 允许缺失但恢复后须补写且**仅一次**；终态事件唯一 |
| 预期工具调用次数 | 有副作用工具 s2 **恰好 1 次**（由 operation 台账保证，不因恢复重跑） |
| 恢复步骤 | ① 终止进程 → ② 新进程读 Checkpoint 与 TaskStore → ③ 状态对账（以 operation 台账为「已完成」证据）→ ④ 补写缺失事件 → ⑤ 推进终态 → ⑥ 校验 `invocations[op]==1` |
| 失败判定 | 任一：工具调用 ≥2；task 永久 RUNNING；终态事件重复；把已成功节点当成未执行 |
| 证据保存 | 隔离 `logs/e1_*.jsonl`（注入点/异常/两侧状态快照/恢复前后）、`evidence/e1_result.json`、`_before/_after` 生产哈希 |

## 2. E2：TaskService 成功，Checkpoint 写入失败

| 字段 | 设计内容 |
|---|---|
| 前置数据 | 同 E1 |
| 故障注入点 | `on_execute_done()` 写 TaskService 成功之后、LangGraph Checkpointer 写节点快照之前 |
| 故障方式 | 设计上用隔离 Checkpointer 替身在 `put` 时抛异常（模拟 checkpoint 写失败）；**不改 langgraph 源码** |
| 预期 Task 状态 | 已持久化业务操作（step_succeeded 事件 + plan_json 快照）；不得被无条件回滚或重复写 |
| 预期 Checkpoint 状态 | 落后于 TaskService；恢复协调层须**能发现不一致**并识别已持久化的业务操作 |
| 预期事件 | `step_succeeded` 恰好 1 次；不因恢复再生成一份 |
| 预期工具调用次数 | s2 恰好 1 次；**不得无条件重复调用工具** |
| 恢复步骤 | ① 终止 → ② 读两侧 → ③ 以 `operation_id` 台账 + `task_events` 判定 s2 已完成 → ④ 从最近可用 checkpoint 恢复并跳过已完成步骤 → ⑤ 对账补齐 → ⑥ 终态 |
| 失败判定 | 不一致未被发现；重复调用工具；把未知状态伪装成成功；重复事件 |
| 证据保存 | `logs/e2_*.jsonl`（两侧版本号/事件序列/对账决策）、`evidence/e2_result.json` |

## 3. E3：两个持久化操作之间进程崩溃

| 字段 | 设计内容 |
|---|---|
| 前置数据 | 同 E1；参照阶段 0.5 已实现的 `workflow.py:185 os._exit(7)` 崩溃模型 |
| 故障注入点 | 工具成功后、Checkpoint 与 TaskService **两次写入之间** |
| 故障方式 | 独立测试进程强制终止（设计上用 `os._exit` 类硬退出，不写 checkpoint、不触发 finally）；**本批次不实现** |
| 预期 Task 状态 | 可能处于中间态，恢复后必须收敛到确定态；不得把未知态伪装成成功 |
| 预期 Checkpoint 状态 | 落后或超前于 TaskService，二者之一；须能识别「中断位置」 |
| 预期事件 | 事件序列无重复、无空洞（对账可补写但须幂等） |
| 预期工具调用次数 | 每个 operation_id 恰好 1 次 |
| 恢复步骤 | ① 重启独立进程 → ② 读 Checkpoint（thread_id）→ ③ 读 TaskStore → ④ 读 operation 台账 → ⑤ 三方对账判定中断位置 → ⑥ 状态协调到确定态 → ⑦ 继续未完成步骤 |
| 失败判定 | 无法识别中断位置；未知态被标成功；重复调用；无法确定收敛 |
| 证据保存 | `logs/e3_*.jsonl`（三方快照 + 对账矩阵）、`evidence/e3_result.json`、进程 PID 与退出码 |

> 可行性依据（VERIFIED）：阶段 0.5 T06 已验证 `start→crash(rc=7)→recover` 跨 3 个 PID 恢复、3 个 operation 各 1 次调用（`T06_checkpoint_restart.json:22-31`）；T08 验证执行前置幂等去重（`T08_idempotency.json`）。

## 4. E4：恢复过程中再次崩溃

| 字段 | 设计内容 |
|---|---|
| 前置数据 | 构造一个已存在不一致的任务（可由 E1/E2/E3 任一产出的隔离数据复用） |
| 故障注入点 | 恢复协调层执行「补写事件 / 推进终态」**中间** |
| 故障方式 | 独立恢复进程在补写事件后、终态写入前硬退出；再次启动恢复 |
| 预期 Task 状态 | 恢复**可重复执行**（幂等）；最终收敛到唯一确定终态 |
| 预期 Checkpoint 状态 | 与 Task 终态一致（经对账） |
| 预期事件 | **不重复生成终态事件**（`task_finished`/`task_failed` 各最多 1 次）；`step_*` 事件不重复 |
| 预期工具调用次数 | 已成功副作用操作 **0 次重跑** |
| 恢复步骤 | ① 首次恢复（注入崩溃）→ ② 二次恢复 → ③ 检查事件去重 → ④ 检查工具台账 → ⑤ 校验终态唯一 |
| 失败判定 | 终态事件重复；工具重跑；恢复不可重复；两侧状态仍不一致 |
| 证据保存 | `logs/e4_*.jsonl`（两次恢复的事件序列 diff）、`evidence/e4_result.json` |

> 已知实现隐患（设计必须覆盖）：`service.py:459-471` `finish_task()` 每次调用都会 `add_event`，**无幂等约束**（`S05-R07`）；`agent_core.py:201-202,220-221` 事件/状态写入异常被静默吞掉；`service.py:44` 每次实例化执行 `_recover_stale()`（`S05-R02`），可能与 LangGraph 恢复争用同一任务。

## 5. 四类异常的横切设计

| 项 | 设计 |
|---|---|
| 状态对账输入 | Checkpoint（thread_id→节点状态）、TaskStore（status/plan_json/event 序列）、operation 台账（operation_id→result/invocations） |
| 权威判定顺序（候选） | ① operation 台账判定「工具是否真的执行过」→ ② TaskStore 判定业务状态 → ③ Checkpoint 判定图执行位置；三者冲突时标 `NEEDS_REVIEW` 而非自动选乐观值 |
| 恢复协调层 | 独立于 LangGraph 与 TaskService（见 `recovery_responsibility_matrix.md` 方案二） |
| 幂等约束 | `operation_id` 执行前置去重 + 终态事件唯一约束（`task_id + event_type` 去重） |
| 未实现项 | `plan_snapshots` 版本历史（`S05-R03`）、Checkpoint ID 可观测性（`B003-U05`）、生产运行时防护（D003-02） |

## 6. 权限边界与未决事项

- **本批次仅设计**，未编写/修改/运行任何测试代码，未改动 `src/agent/runtime/service.py` 或工具层
- 实施 E1~E4 需按指令 §1.3 提交 **R2 申请**：具体文件清单、执行命令、隔离路径、预期影响；获批后方可在独立 worktree 编写
- 未决：对账权威顺序需用户/集成负责人裁定；`finish_task` 幂等整改需 R3；生产运行时保护机制仍只是制度

## 7. 任务状态

**A003-03 文档任务：ACCEPTED（文档产出）**；**四类异常注入测试：NOT_STARTED（设计完成 ≠ 实现 ≠ 验证 ≠ 验收）**。
