# A005-03 operation_id 与幂等设计

**批次**：`V5-BATCH-20261107-005`｜**任务**：A005-01 子项（指令 §三-4/5）
**权限**：R0 只读｜**状态**：`READY_FOR_REVIEW`
**用户已定方向**：**保留 `operation_id = graph_thread_id:step_id`，不得擅自改为 `task_id`**（Batch 005 指令 §三-4）
**本文件任务**：把「方向」落成「可验证的幂等设计」，并**明确它尚未被真实测试证明**

---

## 1. 现有实现事实（隔离侧）

```python
# D:/RE.0_v5_stage05_langgraph/stage0_5/workflow.py:81-86
def stable_operation_id(state: GraphState, step_id: str) -> str:
    """稳定 operation_id：只依赖 graph_thread_id + step_id，不含 plan_version。
    这样即使重规划使版本递增，已成功步骤仍被幂等台账去重。"""
    return f"{state['ids']['graph_thread_id']}:{step_id}"
```

台账表（`common.py`，隔离侧）：

```sql
CREATE TABLE IF NOT EXISTS operations (
  operation_id TEXT PRIMARY KEY,
  tool_name    TEXT NOT NULL,
  args_json    TEXT NOT NULL,
  result_json  TEXT NOT NULL,
  task_id      TEXT NOT NULL,
  step_id      TEXT NOT NULL,
  created_at   TEXT NOT NULL)
```

执行顺序（`tool_adapter.py`，已修正为**执行前查账**）：

```
1. 校验参数 / 权限 / 确认
2. SELECT result_json FROM operations WHERE operation_id=?   ← 前置查账
3. 命中 → 直接返回既有结果，duplicate_suppressed=True，不执行 handler
4. 未命中 → 执行 handler
5. INSERT OR IGNORE 落账（PRIMARY KEY 兜底并发）
```

**主仓事实**：`src/` 全仓 Grep `operation_id` = **零命中**。主仓**没有**任何幂等机制。

## 2. 为什么选 `graph_thread_id:step_id` 而不是 `task_id`

| 维度 | `graph_thread_id:step_id` | `task_id`（或 `task_id:step_id`） |
|---|---|---|
| **唯一性** | 同一 thread 内 `step_id` 唯一（Plan 保证）→ 组合唯一 | 同一 task 内同理，但 `task_id` 由 `create_task` 生成，**含时间戳+随机**（`service.py:437-438`：`task_{YYYYmmdd_HHMMSS}_{uuid8}`）→ 重规划/重建任务会变 |
| **重试** | 同 thread 同 step 重试 → 同 `operation_id` → 幂等命中（**正确**） | task 重建后 `task_id` 变 → 幂等失效（**错误**） |
| **重规划** | 不含 `plan_version` → 版本递增不改变键 → 已成功步骤仍被去重（**正确**，`workflow.py:82` docstring 明确） | 同 thread 内若沿用原 task → 可工作；若重规划新建 task → 失效 |
| **工作流分支** | `step_id` 由 Plan 定义，分支步骤有独立 id → 无碰撞 | 同 |
| **进程重启** | ⚠ **依赖 `graph_thread_id` 可恢复性**（见 §3 关键风险） | `task_id` 存于 SQLite，天然持久 → 重启可恢复 |
| **恢复执行** | 需保证恢复时 `graph_thread_id` 与首次一致 | 天然一致 |
| **同任务多工具调用** | 同一步骤内多次调用需区分 → 见 §4 `call_index` | 同 |

**结论**：用户方向正确。`task_id` 的致命弱点是**由 `create_task` 现场生成、非确定性**，任何「重建任务」都会击穿幂等。`graph_thread_id:step_id` 的弱点是**可恢复性**，这是必须用测试证明的关键点。

## 3. 关键风险：`graph_thread_id` 的持久化（新增 `B005-R03`）

### 事实

| 环节 | 事实 | 证据 |
|---|---|---|
| 隔离侧 `graph_thread_id` 在哪 | 在 `Ids` 内，`Ids` 是 `GraphState` 字段 → **被 Checkpoint 持久化** | `common.py:62-68`、`workflow.py` state 定义 |
| 隔离侧生成 | `Ids.create()` → `graph_{uuid8}`（与 `task_id` 同 token） | `common.py:72-81` |
| 主仓有无 `graph_thread_id` | **无**。`TaskService` / `TaskStore` / `task_events` 均无该列 | `store.py:65-73`、`service.py` |
| 主仓 `task_id` 与 thread 的关系 | **无映射表** | 全仓 Grep 无命中 |

### 风险表述

> 若生产编排层在**进程重启后无法重建同一个 `graph_thread_id`**，则 `operation_id` 改变 → 幂等台账全部失效 → **已成功的副作用操作会被重复执行**。

隔离验证之所以通过，是因为 `Ids` 恰好在 Checkpoint 里；这**不能**自动推广到生产（生产中 `graph_thread_id` 由谁生成、存哪里，尚未设计）。

### 三个候选方案

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| **P1（推荐）** | 编排层维护 `conversation_id + task_id → graph_thread_id` 映射，落 `tasks` 表新增列或新表 | 重启可恢复；对账清晰 | 需 DDL 变更（R3/R4） |
| P2 | 用**确定性派生**：`graph_thread_id = "graph_" + sha256(conversation_id + ":" + task_id)[:16]` | 无需持久化，天然可重建 | `task_id` 非确定性 → 重建任务则变（与 `task_id` 的缺陷同源） |
| P3 | 用 `conversation_id:goal_hash` 派生 | 跨任务稳定 | 同会话同目标多任务会碰撞 → 误幂等（**危险**） |

**A 线建议 P1**，但**这是需要用户裁定的决策**（见 A005-07 D-07），本批次**不实现**。

## 4. 同一 `step_id` 内多次工具调用

现状：`operation_id = thread:step` 假设「一步骤一工具」。若一个步骤调用两次工具（例如 `model.inspect` 内部复合调用 `get_sample_info` + `check_mesh`，见 `unified.py:113-120` 的 `composite_mesh` 模式），会**撞键**。

### 建议规则（需裁定 D-08）

```
operation_id = {graph_thread_id}:{step_id}:{call_index}
call_index = 该步骤内工具调用序号（从 1 起，由节点计数，写入 state）
```

**兼容性**：首次实现可令 `call_index=1` 恒省略后缀，保持 `thread:step` 形态；一旦出现多调用步骤即启用后缀。**禁止**用「时间戳」或「随机数」做后缀（会破坏幂等）。

### 复合调用专项

`_adapt_arguments("model.inspect", "composite_mesh", ...)` 会触发 `check_mesh` 的**第二次底层调用**（`unified.py:118+`）。若该路径被纳入幂等范围，则一次 `AdapterRequest` 产生**两次** handler 调用 → 台账计数需按「顶层 `operation_id` 一条记录」计，不按 handler 次数计。**测试口径必须在 E 系列中明确**（见 A005-08）。

## 5. 幂等验证要求（指令 §三-5「明确幂等性验证要求」）

| # | 验证项 | 判定标准 | 归属 |
|---|---|---|---|
| I1 | 首次调用执行 handler | handler 调用计数 = 1 | E1 |
| I2 | 重复同 `operation_id` 不执行 handler | 计数仍 = 1，返回既有结果，`duplicate_suppressed=True` | E1/E2 |
| I3 | 工具成功后、落账前崩溃 → 恢复 | **不得重复执行**；若已执行未落账，需靠「执行前查账 + 执行后落账」的窗口兜底（**当前存在窗口**） | E3 |
| I4 | 落账后、Checkpoint 前崩溃 → 恢复 | 命中台账，不重复执行 | E3 |
| I5 | 恢复过程再次崩溃 | 可重复恢复；不产生重复终态事件 | E4 |
| I6 | 重规划后同 step 重试 | `operation_id` 不变（不含 `plan_version`） | E2/E4 |
| I7 | 不同 step 不互相命中 | 键不同 | E1 |
| I8 | 并发同 `operation_id` | `PRIMARY KEY` 保证只有一条；**谁赢不确定**（`INSERT OR IGNORE`） | 需并发测试（**不在 E1-E4 范围**） |

### I3 的诚实缺口（必须写进报告）

当前台账是「**执行后** `INSERT OR IGNORE`」。窗口：

```
查账（未命中） → 执行 handler（成功，已产生副作用） → 崩溃 → 落账未完成 → 恢复 → 查账（仍未命中） → 重复执行
```

隔离验证**未覆盖**该窗口（其崩溃点设置在节点边界，不在 handler 与落账之间）。→ 这是 `S05-R01` 的**具体表现**，E3 必须专门注入**该窗口**的崩溃。**本批次只设计，不执行。**

### 建议（设计层，非实现）

| 方案 | 说明 |
|---|---|
| **W1（推荐）** | 「预写意图」：执行前先 `INSERT` 一条 `status='in_flight'` 记录（`operation_id` 主键占位），执行成功后 `UPDATE` 为 `status='done'` 并写结果。恢复时遇到 `in_flight` → 视为**不确定**，报 `RECOVERY_CONFLICT`，交人工/协调层，**不自动重试** |
| W2 | 副作用操作做「可检测共轭」（如产物文件存在性 + 内容哈希），恢复时先探测副作用是否已发生 |
| W3 | 接受窗口，仅对**幂等安全**工具（`READ`/纯查询）自动重试，`SAFE_ACTION` 一律走 W1 |

**W1 与主仓 `operation_id` 缺列（A004-U05）耦合**：若要生产可用，`task_events` 或新表需承载 `in_flight` 状态 → R3/R4。

## 6. 与 TaskService / Checkpoint 的职责边界（指令 §三-6）

| 关注点 | 归属 | 禁止 |
|---|---|---|
| 图节点执行位置、条件边 | **LangGraph** | 不得写业务状态 |
| 图状态（含 `Ids`、`step` 进度） | **LangGraph Checkpointer** | **不得**当作 Plan 版本历史 |
| 任务生命周期事实（`CREATED/RUNNING/COMPLETED/...`） | **TaskService**（唯一源） | Adapter / 图节点不得直接改任务终态 |
| Plan 版本历史（v1/v2/…） | **Plan Snapshot**（当前**表不存在**，`S05-R03`） | 不得用 Checkpoint 冒充 |
| 幂等台账 | **Adapter 侧**（当前无生产实现） | 不得写入 `tasks.jsonl` |
| 恢复协调（谁发现中断、谁判定可恢复） | **RE.0 独立恢复协调层**（`batch003/02_agent_line/recovery_responsibility_matrix.md` 建议方案） | 不得由 `_recover_stale()` 单方面决定 |

**核心禁令**：`_recover_stale()`（`service.py:44`）在服务启动时把遗留 `RUNNING/CREATED/PLANNING` 标 `INTERRUPTED`——这与 LangGraph 恢复**可能冲突**（`S05-R02`）。Adapter **不参与**该判定。

## 7. 状态：设计完成 ≠ 幂等成立

| 项 | 状态 |
|---|---|
| 键语义已定（用户裁定方向） | ✅ |
| 键派生规则文档化 | ✅ |
| 前置查账 + `PRIMARY KEY` 兜底 | ✅（隔离侧已实现） |
| **I3 窗口（执行成功/落账未完成）** | ❌ **未覆盖，未修复** |
| **`graph_thread_id` 生产持久化** | ❌ **未设计定稿**（P1 待裁定 D-07） |
| **并发幂等** | ❌ 未测 |
| **真实主仓幂等** | ❌ **主仓无 `operation_id`，完全未实现** |

**结论：operation_id 设计方向冻结，幂等性本身仍为 `UNVERIFIED`，`S05-R08` 保持 OPEN。**
