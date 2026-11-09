# LangGraph ↔ TaskService 双持久化一致性设计（A003-03 配套）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-03（配套交付）　**权限**：R1（仅文档）　**对应风险**：`S05-R01`、`S05-R02`、`S05-R03`、`S05-R07`
**文档任务状态**：ACCEPTED（文档产出）　**被设计对象状态**：**候选设计，未实施、未验证、未验收**
**证据等级**：现状 VERIFIED（真实代码行号）；设计结论 UNVERIFIED
**来源**：`src/agent/runtime/service.py:20-29,44,46-86,137-156,201-252,434-471`、`src/agent/context/store.py:48-73,243-330,360-379`、`src/agent/v5/agent_core.py:159-221`、`src/agent/planner.py:27-83,395-401`、`stage0_5/workflow.py:81-86,105-117,149-200,202-236`、`stage0_5/task_adapter.py:31-42,60-111`、`phase0_v2/phase0_task_data_audit.md`
**未决事项**：映射表落库、对账裁决顺序、事件去重约束、Plan Snapshot 方案均需 G2 冻结 + R2/R3 授权

> **边界**：只做设计，不修改 `TaskService`、不新增表、不接入生产服务。

## 1. 问题本质（VERIFIED 现状）

两个**独立持久化系统**，无分布式事务：

| 系统 | 存储 | 写入时机 | 关键代码 |
|---|---|---|---|
| LangGraph Checkpoint | `checkpoints.sqlite`（隔离）/ 生产待定 | 每个图节点**完成后** | `stage0_5/resume_driver.py:75-77`、`workflow.py:239-262` |
| TaskService | `output/agent/agent_context.db` 的 `tasks`/`task_events` + `output/agent/plans/*.json` | 节点内**同步写**（`make_plan`/`validate`/`execute`/`evaluate`） | `stage0_5/task_adapter.py:31-42,60-111`、`service.py:434-471` |

**三处已确证的隐患**：
1. `service.py:44` `TaskService.__init__` 无条件调 `_recover_stale()`（`:46-86`），会把遗留 `RUNNING/CREATED/PLANNING` 标 INTERRUPTED —— 与 LangGraph 恢复同一任务时产生状态冲突（`S05-R02`）
2. `service.py:459-471` `finish_task()` 每次调用都 `add_event`，**无终态事件去重**（`S05-R07`）
3. `agent_core.py:201-202,220-221` 事件写入与状态持久化异常**静默吞掉**，失败不冒泡、不落库

**阶段 0.5 只验证了正常路径一致**（T07 20/20）；T06 的崩溃恢复是**单侧**（工具台账 + Checkpoint），未同时注入 TaskService 故障 → 四类异常注入设计见 `four_fault_injection_test_plan.md`。

## 2. 六类 ID 与映射（架构建议 §二落地为设计）

| ID | 生成方 | 稳定性 | 落库建议（候选） |
|---|---|---|---|
| `conversation_id` | V5 会话 `s_<hex8>` | 稳定 | `chat_messages.conversation_id`、`tasks.conversation_id` |
| `task_id` | **TaskService** `task_<ts>_<uuid8>`（`service.py:437-438`） | 稳定但**含时间戳+随机，不可由其它 ID 推导** | `tasks.task_id` 主键 |
| `graph_thread_id` | LangGraph `graph_<hex8>`（`stage0_5/common.py:79`） | 稳定，checkpoint 锚点 | **新增映射表**（见下） |
| `plan_id` | Planner | 稳定 | `tasks.plan_json.plan_id` |
| `step_id` | Planner | 稳定 | `task_events.step_id` |
| `operation_id` | `f"{graph_thread_id}:{step_id}"`（`workflow.py:81-86`） | **必须不含 plan_version** | 隔离台账 `operations.operation_id` 主键 |

**候选映射表**（**设计，未创建**）：
```
graph_thread_map(
  graph_thread_id TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL,
  task_id TEXT NOT NULL,
  plan_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  last_checkpoint_id TEXT          -- 需先解决 checkpoint id 可观测性（B003-U05）
)
```
理由：Checkpoint 只认 `thread_id`，前端/运维只认 `task_id`；无映射表则故障排查无法从任务反查图现场（`stage0_5_architecture_adaptation.md` §二）。

## 3. 节点写入矩阵（现状 + 候选一致性约束）

| 节点 | 现状写入（`task_adapter.py:31-42`） | 候选一致性约束 | 幂等要求 |
|---|---|---|---|
| `understand` | 无 | 无 | — |
| `make_plan` | `create_task()` + `plan_created` | 重规划回本节点时跳过创建（`workflow.py:106-108` 已实现 `replan_count>0` 短路） | `task_id + event_type` 去重 |
| `validate` | `update_task_plan(WAITING_FOR_CONFIRMATION)` + `step_needs_confirmation` | interrupt 重入会**重跑节点**，需事件去重 | 同上 |
| `execute` | `step_started` / `step_succeeded|step_failed` + `plan_json` 快照 | 工具结果经 `operation_id` 台账去重后再写事件 | 执行前置台账门禁（已验证） |
| `evaluate` | `finish_task()` + 终态事件 | 终态唯一；重规划时 `plan_version+1` 但**不覆盖历史** | **需整改 `S05-R07`** |

**Checkpoint 与 Plan Snapshot 的边界**：Checkpoint 存图执行现场；Plan 版本历史由业务层承担（当前 `tasks.plan_json` 仅当前版 + `plans/*.json` 完成态存档，`plan_snapshots` 表**不存在**，`S05-R03`）。**Checkpoint 不取代 Plan Snapshot**（三条边界之一）。

## 4. 状态对账设计（候选，供 A003-04 方案二使用）

| 输入 | 来源 | 可判定事实 |
|---|---|---|
| Checkpoint 快照 | `graph.get_state(config)` / `SqliteSaver` | 图停在哪个节点、`next`、interrupt 值 |
| TaskStore | `tasks.status` / `plan_json` / `task_events` 序列 | 业务状态、已写事件 |
| operation 台账 | `operations` + `invocations` | **工具是否真的执行过、执行几次** |

**裁决顺序（候选，需用户裁定）**：
1. 先看 operation 台账 —— 判定「有副作用工具是否已执行」（最可靠的物理事实）
2. 再看 TaskStore —— 判定业务状态与事件是否完整
3. 最后看 Checkpoint —— 判定图执行位置
4. 三者冲突 → 标 `NEEDS_REVIEW` **等待人工**，**不得自动选乐观状态**（BATCH 003 §1.2 原则 1、7）

**对账输出（候选结构，需 G2 冻结）**：`{task_id, graph_thread_id, checkpoint_next, task_status, completed_operations[], missing_events[], inconsistencies[], decision: RESUME|REPAIR|NEEDS_REVIEW, evidence_paths[]}`。

## 5. 四类异常的一致性目标（与 A003-03 对齐）

| 异常 | 不一致形态 | 候选收敛 |
|---|---|---|
| E1 Checkpoint 成功/TaskService 失败 | 图领先、业务落后 | 以台账补写缺失事件，图节点不重跑 |
| E2 TaskService 成功/Checkpoint 失败 | 业务领先、图落后 | 从最近快照恢复，跳过已完成步骤 |
| E3 两写之间崩溃 | 位置未知 | 三方对账识别中断点；未知态不伪装成功 |
| E4 恢复中再崩溃 | 恢复本身不幂等 | 终态事件唯一约束 + 台账去重 |

## 6. 与现有能力的缺口（全部保持 OPEN）

| # | 缺口 | 证据 | 所需权限 |
|---|---|---|---|
| 1 | 生产无 `graph_thread_map` 映射表 | `store.py:22-75,360-379` 共 5 表 | R3 |
| 2 | `plan_snapshots` 不存在 | `phase0_task_data_audit.md` §三 | R3 / G7 |
| 3 | `finish_task` 终态事件去重 | `service.py:459-471` | R3 |
| 4 | `agent_core` 异常静默 | `agent_core.py:201-202,220-221` | R3 |
| 5 | `_recover_stale()` 启动副作用显式化 | `service.py:44` | R3 |
| 6 | Checkpoint ID 可观测 | `B003-U05` | R2 设计补齐 |
| 7 | 运行时生产数据保护 | 目前仅制度 + 两点哈希快照 | D003-02 / R3 |

## 7. 未决事项 / 任务状态

- 未决：映射表结构、对账裁决顺序、对账输出结构均需 G2 契约冻结；全部实施需 R2/R3；方案二（独立协调层）需用户裁定
- **文档任务：ACCEPTED（文档产出）**；**一致性机制：NOT_STARTED（设计 ≠ 实现 ≠ 验证）**
