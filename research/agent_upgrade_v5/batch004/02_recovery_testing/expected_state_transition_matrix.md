# 预期状态转换矩阵（A004-02）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-02（子件 4/5）｜权限 R1｜状态 **NEEDS_REVIEW**｜证据等级：设计目标 UNVERIFIED
**目标**：定义 E1~E4 各阶段 Checkpoint / TaskService / 台账 / 事件的预期状态
**执行内容**：依据 `batch003/02_agent_line/recovery_responsibility_matrix.md` 三方对账设计与真实状态词表编排
**测试命令**：无｜**证据路径**：`failure_injection_test_design.md`、`r2_authorization_request.md`
**风险**：状态词两套（`service.py:20-29` 8 态 vs `agent_core.py:159-167` 7 态）｜**未完成**：R2 验证｜**权限使用**：R1｜**生产数据前后核对**：零变化｜**下一步**：用户批准 R2

## 1. 状态词基准（真实代码）

| 来源 | 词表 |
|---|---|
| `service.py:20-29` `_PLAN_TO_TASK` | 8 态映射（pending→READY、needs_input→WAITING_FOR_INPUT、running→RUNNING、needs_confirmation→WAITING_FOR_CONFIRMATION、completed→COMPLETED、failed→FAILED、cancelled→CANCELLED、interrupted→INTERRUPTED） |
| `store.py:224` | 终态 4 词：`COMPLETED/FAILED/CANCELLED/INTERRUPTED` |
| `planner.py:34` PlanStep.status | pending/running/succeeded/failed/skipped/needs_confirmation/interrupted |
| `qc.py:19-21` | QC 四态（与任务状态无关，不得混用） |
| `GraphState.status`（`stage0_5/workflow.py`） | created/planned/approved/rejected/executed/replan/done/failed |

⚠ 两套任务映射表并存（`S05-R07`/CF-004）；本矩阵统一以 **TaskService `tasks.status`** 为业务权威，图状态单独列。

## 2. 基线正常路径（对照用）

| 阶段 | TaskService status | Checkpoint next | 台账 operations | 事件 |
|---|---|---|---|---|
| 创建 | `CREATED` | `understand` | 0 | `task_created` |
| Plan | `WAITING_FOR_CONFIRMATION` | `validate`(interrupt) | 0 | `plan_created`、`step_needs_confirmation` |
| 确认后 | `RUNNING` | `execute` | 0 | `task_confirmed`、`task_started` |
| s1 成功 | `RUNNING` | `evaluate` | 1 | `step_started/succeeded` |
| s2 成功 | `RUNNING` | `evaluate` | 2 | `step_started/succeeded` |
| s3 成功 | `COMPLETED` | `END` | 3 | `step_*`、`task_finished`(**1 次**) |

## 3. E1：Checkpoint 成功，TaskService 写入失败

| 阶段 | TaskService status | Checkpoint | 台账 | 事件 | 预期 |
|---|---|---|---|---|---|
| 注入点 | `RUNNING`（s1 已写） | 已含 s2 工具成功快照 | 2 | `step_started(s2)` 有、`step_succeeded(s2)` **缺** | 不一致被检出 |
| 进程终止后 | `RUNNING`（陈旧） | 保留 s2 快照 | 2 | 同上 | 不得自动伪装成功 |
| 对账后 | 补写 s2 事件 → 推进 s3 → `COMPLETED` | 与业务终态一致 | 3 | `step_succeeded(s2)` **恰好 1 次**、`task_finished` **1 次** | 工具 s2 **不重跑** |

## 4. E2：TaskService 成功，Checkpoint 失败

| 阶段 | TaskService status | Checkpoint | 台账 | 事件 | 预期 |
|---|---|---|---|---|---|
| 注入点 | `RUNNING`（s2 事件+plan_json 已写） | **落后**（停在 s2 之前） | 2 | `step_succeeded(s2)` 存在 | 不一致被检出 |
| 恢复 | 从最近可用快照恢复 | 补齐到与业务一致 | 2→3 | 不重复 `step_succeeded(s2)` | 跳过已完成步骤 |
| 终态 | `COMPLETED` | `END` | 3 | `task_finished` 1 次 | 工具 s2 不重跑 |

## 5. E3：两写之间进程崩溃

| 阶段 | TaskService status | Checkpoint | 台账 | 事件 | 预期 |
|---|---|---|---|---|---|
| 崩溃瞬间 | 可能为 `RUNNING` 或 `CREATED` | 可能落后/超前 | 2 | 可能缺 `step_succeeded` | **位置未知** |
| 重启读取 | 如实记录，不猜测 | 如实记录 | 2 | 如实记录 | 生成三方对账矩阵 |
| 对账决策 | `RESUME` / `REPAIR` / `NEEDS_REVIEW` 之一 | — | — | — | **冲突时标 NEEDS_REVIEW，不自动选乐观值** |
| 收敛后 | 唯一确定终态 | 与业务一致 | 3 | 无空洞、无重复 | 每 operation 恰好 1 次 |

## 6. E4：恢复中再次崩溃

| 阶段 | TaskService status | Checkpoint | 台账 | 事件 | 预期 |
|---|---|---|---|---|---|
| 首次恢复（注入崩溃） | 可能已达 `COMPLETED` 或半途 | 半途 | 3 | 可能已有 `task_finished` 1 次 | — |
| 二次恢复 | 仍为唯一终态 | 与业务一致 | 3（**不新增**） | `task_finished` **总数 ≤1** | 恢复可重复 |
| 违规信号 | 终态被改写多次 | — | invocations 增加 | `task_finished` ≥2 或 `step_*` 重复 | **判 FAIL 并记录 `S05-R07` 实证** |

## 7. 跨四类的一致不变量

| # | 不变量 | 检测方式 |
|---|---|---|
| I1 | 每个 `operation_id` 的 `invocations == 1` | `invocation_counts()`（隔离侧 `common.py:150-158`） |
| I2 | 终态事件 `task_finished`/`task_failed` 各 ≤1 | `task_events` 按 `event_type` 计数 |
| I3 | 已成功的副作用工具不重跑 | 台账命中 `duplicate_suppressed=True` |
| I4 | 不重复生成产物 | 隔离产物目录文件数与 hash |
| I5 | 未知态不得伪装成功 | 对账决策含 `NEEDS_REVIEW` 分支 |
| I6 | 生产数据哈希前后一致 | 4 文件 + plans 数量 |
| I7 | 两套状态词映射不产生冲突 | 断言 TaskService 为唯一业务权威 |

## 8. 风险与未完成

- `service.py:459-471` `finish_task` 无幂等 → E4 极可能检出重复终态事件；**这是真实缺陷证据，不得修改测试预期掩盖**
- `agent_core.py:201-202,220-221` 异常静默 → 对账可能看不到失败写入，需在报告中登记
- 全部状态为**设计预期**，未经 R2 运行验证，证据等级 UNVERIFIED
- 实施需 R2 批准；`finish_task` 整改需 R3
