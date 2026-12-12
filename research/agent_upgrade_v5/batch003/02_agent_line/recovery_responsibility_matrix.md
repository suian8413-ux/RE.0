# 恢复责任矩阵（A003-04）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-04　**主责**：A 线　**权限**：R1（仅文档）　**对应风险**：`S05-R02`
**文档任务状态**：ACCEPTED（文档产出）　**被设计对象状态**：**候选设计，未实施、未验证、未验收**
**证据等级**：现状 VERIFIED（真实代码行号）；方案对比为设计分析（UNVERIFIED）
**来源**：`src/agent/runtime/service.py:33-44,46-86,137-156,186-252,434-471`、`src/agent/context/store.py:243-330`、`stage0_5/workflow.py:105-117,119-147,149-200,202-236`、`stage0_5/task_adapter.py:31-42,45-57,60-111`、`src/agent/v5/agent_core.py:159-221`、`src/agent/v5/executor_v5.py:75-84,137-138`、`phase0_v2/phase0_task_data_audit.md` §三/§四
**未决事项**：方案选择需用户/集成负责人裁定；`_recover_stale()` 与恢复协调层的职责冲突未解决

> **边界**：本文件只编写责任矩阵与方案对比，**不实施架构变更**（用户授权）。所有内容为候选设计，不是已实施事实。

## 1. 真实现状（VERIFIED，非设计）

| 能力 | 当前责任方 | 证据 |
|---|---|---|
| 工作流节点执行位置 | LangGraph（隔离验证） | `stage0_5/workflow.py:239-262` |
| 工作流 Checkpoint | `SqliteSaver`（隔离 `checkpoints.sqlite`） | `stage0_5/resume_driver.py:75-77` |
| 业务任务事实 | **TaskService / `TaskStore`** | `src/agent/runtime/service.py:434-471`、`src/agent/context/store.py:243-330` |
| Plan 历史版本 | **不存在** `plan_snapshots` 表；仅 `tasks.plan_json`（当前版）+ `output/agent/plans/*.json`（完成态存档） | `phase0_v2/phase0_task_data_audit.md` §三 |
| 发现中断任务 | **`TaskService.__init__` → `_recover_stale()`**（服务启动时扫描） | `service.py:44` → `:46-86` |
| 判断能否恢复 | 当前仅「不盲目重跑，标 INTERRUPTED 待人工」 | `service.py:47-51,78-86` |
| 业务状态修复 | 当前无协调层；`finish_task` 直接写终态 | `service.py:459-471` |
| Plan 版本更新 | `planner_v5.replan`（`plan_version+1`），隔离侧在 `evaluate` 节点 | `src/agent/v5/planner_v5.py:122-163`、`stage0_5/workflow.py:202-226` |
| 防重复调用工具 | 隔离侧：**operation 台账执行前置去重**；主仓：**计划状态 `succeeded` 跳过**，无 operation_id | `stage0_5/tool_adapter.py:93-100`、`src/agent/v5/executor_v5.py:75-78`、`src/agent/planner.py:271-277` |
| 工具权限/调用 | `UnifiedToolService` → `ToolExecutor` → `ToolRegistry` | `src/agent/tools/unified.py:88-107`、`executor.py:46-125` |
| 业务 QC | 独立 `src/agent/qc.py` + `TaskService._verify()`（不经 ToolRegistry） | `src/agent/qc.py:234-246`、`service.py:229-236,383-428` |

## 2. 指令要求的 7 项职责（候选分配）

| # | 职责 | 候选责任方 | 现状对照 | 风险 |
|---|---|---|---|---|
| 1 | 工作流节点执行位置 | **LangGraph** | 隔离已实现；主仓未接入 | 不得让图状态取代任务状态 |
| 2 | 工作流 Checkpoint | **LangGraph Checkpointer**（独立 SQLite） | 隔离已实现 | 与 `agent_context.db` 必须物理分离 |
| 3 | 业务任务事实 | **TaskService**（唯一事实源） | 主仓已实现 | LangGraph 不得创建第二 TaskStore |
| 4 | Plan 历史版本 | **Plan Snapshot**（业务层，待实现） | **代码中不存在** | Checkpoint 不能替代；`S05-R03` |
| 5 | 恢复协调 | **RE.0 自有恢复协调层**（候选，未实现） | 当前无；`_recover_stale()` 抢先执行 | 两方争用同一任务 → `S05-R02` |
| 6 | 工具权限和调用 | **Tool Registry / Executor** | 主仓已实现 | 三态权限 vs 隔离侧二态；见 A003-05 |
| 7 | 业务 QC | **RE.0 QC 系统 + `_verify()`** | 主仓已实现 | 不得当普通工具丢失 FAIL 门禁语义 |

**关键结论**：当前**没有**组件负责「判断是否可以恢复」与「业务状态修复」；`_recover_stale()` 只做「发现 + 保守标 INTERRUPTED」，且它是 `TaskService.__init__` 的**启动副作用**（`service.py:44`），与 LangGraph 恢复流程存在时序冲突。

## 3. 两种恢复方案对比（指令要求至少两种）

### 方案一：TaskService 主导恢复

| 项 | 内容 |
|---|---|
| 流程 | 服务启动 → `_recover_stale()` 扫遗留任务 → 标 INTERRUPTED → 由 TaskService 决定是否/如何从 Checkpoint 恢复 → 调用 LangGraph `invoke(None, config)` |
| 优点 | ① 复用现有 `service.py:46-86`，改动面小；② 业务状态天然唯一权威；③ 与现有 `/api/tasks*` 消费者兼容；④ 权限/事件/终态集中在同一层 |
| 缺点 | ① **职责过重**：TaskService 需理解 `thread_id`/checkpoint/图节点，违反「LangGraph 编排 / RE.0 业务层」分层；② `_recover_stale()` 在 `__init__` 无条件执行，无法按需关闭；③ 无 Checkpoint 视角，无法判断「图已完成但任务仍 RUNNING」；④ 未来引入 LangGraph 会让 `service.py` 成为共享热点文件（A 线主责，C/D 线也要改） |
| 故障场景 | E1（Checkpoint 成功/TaskService 失败）：TaskService 自身故障，主导者不可用 → 需外部兜底；E2：TaskService 数据完整但 Checkpoint 落后，TaskService 可能跳过图恢复，导致图状态永远不一致 |
| 重复执行风险 | 中：依赖 `succeeded` 步骤跳过（`executor_v5.py:75-78`），**无 operation_id 台账**，跨进程恢复时若 plan_json 未同步会重跑 |
| 回滚复杂度 | 低（改动集中在 `service.py`），但**回滚后仍无 Checkpoint 对账能力** |

### 方案二：独立恢复协调层主导（**建议候选**）

| 项 | 内容 |
|---|---|
| 流程 | 服务启动 → 协调层读 Checkpoint(thread_id) + TaskStore + operation 台账 → 三方对账 → 判定可恢复/需人工 → 协调层调用 TaskService 补事件/推进终态，调用 LangGraph 恢复未完成节点 → 记录对账决策 |
| 优点 | ① 职责单一，LangGraph/TaskService 都不被污染；② 能同时看到两侧状态，覆盖 E1/E2/E3/E4；③ 以 operation 台账为「工具是否真执行」的权威证据，防重复；④ `_recover_stale()` 可降级为协调层的一个输入而非抢占者；⑤ 与 `stage0_5_architecture_adaptation.md` §一 分层一致 |
| 缺点 | ① **新增组件**，G2 契约需增加「对账结果」数据结构；② 需定义三方状态冲突时的裁决顺序（未决）；③ 需新增 `graph_thread_id ↔ task_id` 映射表（架构建议 §二）；④ 实现/测试成本高，需 R2/R3 |
| 故障场景 | E1：协调层发现 TaskService 缺事件 → 补写；E2：发现 Checkpoint 落后 → 从最近快照恢复并跳过已成功步骤；E3：三方对账识别中断位置；E4：恢复过程本身幂等（终态事件唯一约束） |
| 重复执行风险 | 低：operation 台账 + 终态事件去重约束；但需新增 `finish_task` 幂等整改（`S05-R07`，当前 `service.py:459-471` 每次都 `add_event`） |
| 回滚复杂度 | 中：可先只启用「只读对账 + 报警」模式，不自动修复；关闭协调层即回到现状 |

### 对比汇总

| 维度 | 方案一 TaskService 主导 | 方案二 独立协调层（建议） |
|---|---|---|
| 改动面 | 小 | 中~大 |
| 分层清晰度 | 差（业务层耦合编排） | 好 |
| 覆盖 4 类异常 | 部分（E1/E2 弱） | 全 |
| 防重复工具调用 | 依赖 plan_json 快照 | operation 台账 + 事件去重 |
| `_recover_stale()` 冲突 | 仍是抢占者 | 可降级为输入 |
| 契约影响 | 小 | 需 G2 增加对账结构 |
| 回滚 | 简单 | 可分阶段（先只读） |

**建议**：采用方案二，但**分阶段**：① 先实现只读对账 + 报警（不改业务状态）；② 用户确认对账规则后再启用自动修复；③ 全程需 R2/R3 授权。**本批次不实施**。

## 4. 与 A003-03 四类异常的对应关系

| 异常 | 方案一表现 | 方案二表现 |
|---|---|---|
| E1 Checkpoint 成功/TaskService 失败 | 主导者自身故障，无兜底 | 协调层发现缺事件 → 补写（需幂等） |
| E2 TaskService 成功/Checkpoint 失败 | 可能跳过图恢复 | 协调层发现落后 → 从最近快照恢复 |
| E3 两写之间崩溃 | 仅标 INTERRUPTED，无法识别中断位置 | 三方对账识别 |
| E4 恢复中再崩溃 | 恢复不可重复 | 需终态事件唯一约束（依赖 `S05-R07` 整改） |

## 5. 未决事项 / 任务状态

- 未决：方案选择（需用户/集成负责人）；三方状态冲突时的裁决顺序；`graph_thread_id↔task_id` 映射表设计；`_recover_stale()` 是否改为显式调用；`finish_task` 幂等整改（R3）
- **文档任务：ACCEPTED（文档产出）**；**恢复协调层：NOT_STARTED（候选设计 ≠ 实施 ≠ 验证 ≠ 验收）**
