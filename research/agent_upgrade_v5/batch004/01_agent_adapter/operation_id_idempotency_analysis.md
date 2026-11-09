# operation_id 唯一性与幂等策略分析（A004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-01（子件 4/7）｜权限 R0/R1｜状态 **READY_FOR_REVIEW**｜证据等级 VERIFIED（现状）/ 设计结论 UNVERIFIED
**目标**：按指令 §2.2C 完成六维分析并形成明确决策，**不得擅自把 `graph_thread_id:step_id` 改成 `task_id`**
**执行内容**：只读核查主仓 `src/`（Grep `operation_id`）、隔离侧 `common.py`/`tool_adapter.py`/`workflow.py`，结合阶段 0.5 T06/T08 证据
**测试命令**：无｜**证据路径**：本文件、`batch003/02_agent_line/langgraph_taskservice_consistency_design.md` §2、`stage0_5/evidence/T08_idempotency.json`
**风险**：主仓无调用级幂等；失败不写台账｜**未完成**：实施需 R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户冻结字段语义

## 0. 决策（明确）

> **维持 `operation_id = f"{graph_thread_id}:{step_id}"`，不含 plan_version，不改为 task_id 派生。**
> 理由见 §2 第 1 维与 §3；`task_id` 作为**附带列**写入台账与 `task_events`，用于业务关联，不作为幂等主键。
> 本决策是**契约设计决策**，未经用户冻结前不写入代码；实施需 R3。

## 1. 现状事实（VERIFIED）

| 项 | 主仓 | 隔离侧 |
|---|---|---|
| `operation_id` | `src/` 全仓 Grep **No matches**（不存在此概念） | `common.py:68,83,90,100,110,122,129-177`、`tool_adapter.py:47,82,94-114`、`workflow.py:81-86,160,163,174,179,184,195` |
| 每调用唯一标识 | `executor.py:49` `audit_id`（`io/audit.py:39-42` 随机、**不去重**） | `operations.operation_id TEXT PRIMARY KEY`（`common.py:109-117`） |
| 幂等机制 | 仅计划级 `planner.py:271-277,290-291` / `executor_v5.py:75-78` 跳过 `succeeded` 步骤 | `tool_adapter.py:93-100` **handler 前置** `lookup_operation`，命中即返回既有结果并 `duplicate_suppressed=True` |
| 台账 | 无 | `operations` + `invocations`（`common.py:105-125`），`record_operation` `INSERT OR IGNORE`（`:161-178`） |
| 失败处理 | `executor.py:75-124` 返回值语义 | `tool_adapter.py:105-107` 抛异常，**失败不写台账 → 允许重试** |
| 任务标识生成 | `service.py:437-438` `task_<时间戳>_<uuid8>`（含时间戳+随机） | `common.py:74` `task_<uuid8>`，随后被 `task_adapter.py:71-81` 用真实 task_id 覆写 |

## 2. 六维分析（指令 §2.2C 要求）

| 维度 | 分析 | 结论 |
|---|---|---|
| **唯一性** | `graph_thread_id` 源自 `uuid4().hex[:8]`（`common.py:70-81`），`step_id` 在计划内唯一（`planner.py:27-51`）。不含 plan_version 保证跨版本稳定；台账主键约束兜底（`common.py:110`）。**风险**：不同 `graph_thread_id` 下相同 step_id 天然隔离；同一 thread 内重复 step_id 属计划构造错误，应由 Planner 校验（当前未校验 → UNKNOWN） | ✅ 唯一性成立（含 1 项待校验） |
| **重试** | 命中台账直接返回既有 `result` 且不执行 handler（`tool_adapter.py:93-100`）；失败不写台账 → 失败重试会重新执行（**正确**：失败操作无副作用保证，需重试） | ✅ 符合预期；但「失败工具是否可能产生部分副作用」需 E1~E4 验证（UNKNOWN） |
| **幂等性** | 执行前置去重 + `invocations` 计数证据（`common.py:141-158`）。阶段 0.5 T08 验证重复 3 次请求仅 1 次 handler 调用；T06 验证崩溃恢复后 3 个 operation 各 1 次 | ✅ VERIFIED（隔离侧）；主仓**缺失**，Adapter 必须自带 |
| **工作流分支** | 重规划生成 `retry_{n}_{failed}` 新 step_id（`workflow.py:203-226`）→ 新 operation_id；已成功步骤因 `status=="succeeded"` 被跳过（`workflow.py:158-159,215-216`）且 operation_id 不含版本号 → 即使重跑也被台账去重。T09 验证 `plan_version 1→2` 后 `s1_inspect` 仅 1 次调用 | ✅ 分支安全 |
| **进程重启** | `workflow.py:181-185` `os._exit(7)` 模拟「工具成功但 checkpoint 未写完」；台账是独立 SQLite 文件，跨进程可见（`common.py:129-138`）；T06 的 `start→crash→recover` 链（3 PID）验证恢复后不重复执行 | ✅ 但台账必须与主仓业务库**物理分离**（`S05-R01`） |
| **恢复执行** | `lookup_operation` 以 operation_id 判定「工具是否真的执行过」，是三方对账的最高优先级输入（`batch003/02_agent_line/recovery_responsibility_matrix.md`）；主仓 `_recover_stale()`（`service.py:46-86`）不重跑工具但**无 operation 视角** | ✅ 恢复以台账为准；主仓需补映射 |
| **同一任务多个工具调用** | 单计划 3 步 → 3 个不同 operation_id（`workflow.py:52-63`）；台账同时存 `task_id`/`step_id`（`common.py:109-117,161-178`）；主仓 `store.py:311-320` 的 `add_event` 有 `step_id` 字段但**无 operation_id 列** | ✅ 隔离侧成立；主仓关联需 G2 增加字段（不修改代码） |

## 3. 为什么不改用 `task_id` 派生（用户要求分析）

| 理由 | 证据 |
|---|---|
| `task_id` 含时间戳+随机、由 `TaskService.create_task()` 生成后**回填**，创建时不可推导 | `service.py:437-438`、`task_adapter.py:71-81` |
| Checkpoint 的锚点是 `graph_thread_id`（`workflow.py:265-267`），恢复时先有 thread 再有 task 映射 | `resume_driver.py:73` |
| 重规划/多分支下 `task_id` 不变，若作为主键会把不同步骤/不同 attempts 混在一起 | `workflow.py:203-226` |
| 台账已把 `task_id`/`step_id` 作为**附带列**存储，业务关联不依赖主键派生 | `common.py:109-117` |
| 阶段 0.5 T08/T09 已用现有键验证幂等，改键会使既有证据失效 | `stage0_5/evidence/T08_idempotency.json`、`T09_replanning.json` |

**结论**：`operation_id` 维持 `graph_thread_id:step_id`；`task_id` 用于关联而非派生。**只有完成本分析并形成用户冻结后才可写入契约字段语义**（本文件即为该分析，状态 READY_FOR_REVIEW）。

## 4. 契约落地要求

1. Adapter 请求 `operation_id` 必需、`idempotency_key` 派生自它（不新增第二键）
2. Adapter 台账必须与 `agent_context.db` 物理分离，独立于 LangGraph Checkpoint SQLite
3. 失败不写台账；成功后**先写台账再写 Checkpoint** 的顺序需 E1/E2 验证
4. 台账记录 `task_id/step_id/tool_id/args_hash/result/created_at`，支持三方对账
5. 主仓 `task_events` 是否增加 `operation_id` 列 → G2 契约冻结决定（**本批次不改代码**）

## 5. 风险与未完成

- `S05-R01`：Checkpoint 与 TaskService 无事务，台账是第三方存储 → 一致性需 E1~E4
- 主仓无调用级幂等，Adapter 是唯一保障；若 Adapter 被绕过则重复执行真实分割（严重后果）
- 失败工具的部分副作用未验证 → UNKNOWN
- Planner 是否校验 step_id 唯一 → UNKNOWN
- 全部实施需 R3；本批次仅设计
