# 四类异常注入测试设计（A004-02 · 正式申请版）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-02（子件 1/5）｜权限 **R1（仅设计文档）**｜状态 **NEEDS_REVIEW（R2 申请待批）**｜证据等级：设计依据 VERIFIED / 测试结论 UNVERIFIED
**目标**：针对 `S05-R01` 形成四类异常的正式 R2 测试设计；**不修改、不运行测试代码**
**执行内容**：在 `batch003/02_agent_line/four_fault_injection_test_plan.md` 基础上补齐指令 §6.2 的 10 项要素
**测试命令**：**无**（申请获批后才允许执行，见 `r2_authorization_request.md`）
**证据路径**：`batch003/02_agent_line/four_fault_injection_test_plan.md`、`stage0_5/evidence/T06_checkpoint_restart.json`、`T08_idempotency.json`
**风险**：`finish_task` 无幂等（`service.py:459-471`）；超时线程不可强杀（`protocol.py:71-72`）｜**未完成**：R2 实施｜**权限使用**：R1｜**生产数据前后核对**：零变化｜**下一步**：用户批准 R2

> **状态声明**：本文件是**测试设计**，不是测试代码，也不是测试报告。所有「预期」是设计目标，不得据此宣称异常注入已通过。

## 0. 共通前置（四类相同）

| 项 | 设计 |
|---|---|
| 环境 | **全新隔离目录**（不得复用阶段 0.5 历史数据库，不得复用生产 `root_dir`）—— 见 `isolated_environment_design.md` |
| 数据 | 隔离任务 T、3 步 Plan（s1 inspect / s2 WRITE 工具 / s3 qc）、空 operation 台账、固定 `graph_thread_id` |
| 禁止 | 连接生产 `agent_context.db`；导入 `src/server/v5_agent_api.py`（`:35` 生产兜底）；写入生产 JSONL / `plans/`；调用真实分割工具 |
| 幂等 | `operation_id = graph_thread_id:step_id`，执行前置查台账（`tool_adapter.py:93-100`） |
| 证据 | 测试代码、命令、控制台日志、DB 前后哈希、注入记录、测试结果、恢复结果、清理报告（**全部保留**） |

## 1. E1：Checkpoint 成功，TaskService 写入失败

| # | 要素 | 设计 |
|---|---|---|
| 1 | 故障位置 | `execute` 节点内「工具成功 → 写 Checkpoint」之后、`adapter.on_execute_done()` / `update_task_plan()` 之前 |
| 2 | 注入方法 | 隔离 `TaskServiceAdapter` 替身使 `record_event`/`update_task_plan` 抛 `sqlite3.OperationalError`；**不改真实 `service.py`** |
| 3 | 预期 TaskService 状态 | 不得永久 RUNNING；恢复后收敛到确定态（COMPLETED 或 INTERRUPTED 待人工） |
| 4 | 预期 Checkpoint 状态 | 已含「s2 工具成功」节点快照；恢复时不得把该节点误认为未执行 |
| 5 | 恢复后状态 | 两侧一致、终态唯一；`invocations[op]==1` |
| 6 | 允许重新执行工具？ | **否**（有副作用工具恰好 1 次） |
| 7 | 允许重复生成产物？ | **否** |
| 8 | 可能重复终态事件？ | 设计目标**否**；需验证 `service.py:459-471` `finish_task` 无幂等的实际影响 |
| 9 | 如何检测不一致 | 三方对账：Checkpoint(thread_id→next) + TaskStore(status/plan_json/events) + operation 台账 |
| 10 | 通过判定 | 工具 1 次、无重复终态事件、task 非 RUNNING、已成功节点未被重判为未执行 |

## 2. E2：TaskService 写入成功，Checkpoint 失败

| # | 要素 | 设计 |
|---|---|---|
| 1 | 故障位置 | `on_execute_done()` 写 TaskService 成功之后、Checkpointer 写节点快照之前 |
| 2 | 注入方法 | 隔离 Checkpointer 替身在 `put` 时抛异常；**不改 langgraph 源码** |
| 3 | 预期 TaskService 状态 | 已持久化业务操作（`step_succeeded` + `plan_json`），不得被无条件回滚 |
| 4 | 预期 Checkpoint 状态 | 落后于 TaskService；恢复协调层须**发现不一致** |
| 5 | 恢复后状态 | 以 operation 台账 + `task_events` 判定 s2 已完成，从最近快照恢复并跳过该步骤 |
| 6 | 允许重新执行工具？ | **否**，不得无条件重复调用 |
| 7 | 允许重复生成产物？ | **否** |
| 8 | 可能重复终态事件？ | 设计目标否；对账补写事件须幂等 |
| 9 | 如何检测不一致 | 比较两侧版本号/事件序列；以 operation 台账为「工具是否真执行」的权威 |
| 10 | 通过判定 | 不一致被发现、无重复调用、未知态未被伪装成成功、事件无重复 |

## 3. E3：两侧写入过程中进程崩溃

| # | 要素 | 设计 |
|---|---|---|
| 1 | 故障位置 | 工具成功后、Checkpoint 与 TaskService 两次写入之间 |
| 2 | 注入方法 | 独立测试进程硬退出（参照 `workflow.py:185 os._exit(7)` 模型，不写 checkpoint、不触发 finally） |
| 3 | 预期 TaskService 状态 | 可能中间态；恢复后收敛到确定态，**不得把未知态伪装成成功** |
| 4 | 预期 Checkpoint 状态 | 落后或超前之一，须能识别中断位置 |
| 5 | 恢复后状态 | 三方对账判定中断点 → 状态协调 → 继续未完成步骤 |
| 6 | 允许重新执行工具？ | **否**（每个 operation_id 恰好 1 次） |
| 7 | 允许重复生成产物？ | **否** |
| 8 | 可能重复终态事件？ | 设计目标否 |
| 9 | 如何检测不一致 | 重启后读 Checkpoint + TaskStore + operation 台账，生成对账矩阵 |
| 10 | 通过判定 | 中断位置可识别、收敛到确定态、无重复调用、事件序列无空洞 |

## 4. E4：恢复过程中再次崩溃

| # | 要素 | 设计 |
|---|---|---|
| 1 | 故障位置 | 恢复协调层「补写事件 → 推进终态」中间 |
| 2 | 注入方法 | 独立恢复进程在补写事件后、终态写入前硬退出；再次启动恢复 |
| 3 | 预期 TaskService 状态 | 恢复**可重复执行**（幂等），最终唯一确定终态 |
| 4 | 预期 Checkpoint 状态 | 与 Task 终态一致（经对账） |
| 5 | 恢复后状态 | 事件去重、工具台账不变、终态唯一 |
| 6 | 允许重新执行工具？ | **否**，已成功副作用 0 次重跑 |
| 7 | 允许重复生成产物？ | **否** |
| 8 | 可能重复终态事件？ | **当前实现会**（`service.py:459-471` 每次 `finish_task` 都 `add_event`，`S05-R07`）→ 测试必须检出并在报告中如实记录 |
| 9 | 如何检测不一致 | 两次恢复的事件序列 diff + `invocations` + 终态计数 |
| 10 | 通过判定 | 终态事件最多 1 次、工具 0 重跑、恢复可重复、两侧一致 |

## 5. 可行性依据（VERIFIED，非本批次运行）

- 阶段 0.5 T06：`start→crash(rc=7)→recover` 跨 **3 个 PID**（36056/49748/8168）恢复成功，3 个 operation 各 1 次调用（`T06_checkpoint_restart.json:22-31`）
- T08：执行前置幂等去重，重复 3 次请求仅 1 次 handler 调用
- 上述证据等级 **PARTIALLY_VERIFIED**（`run_all.py:259` 恒真断言、T10 门槛 `>=90`、23 PID 为累积日志数），**不得作为「124 项全部有效通过」的表述依据**

## 6. 风险与未完成

- 全部实施需 **R2 明确批准**；本批次未编写/修改/运行任何测试代码
- `finish_task` 幂等整改属 R3，不在本申请范围
- 恢复协调层方案（TaskService 主导 vs 独立协调层）仍待用户裁定（`batch003/02_agent_line/recovery_responsibility_matrix.md`）
- 超时线程不可强杀可能让后台重复产生副作用（`protocol.py:71-72`），E1/E3 需专门观测
