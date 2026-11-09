# Character State Model

**批次**：`V5-BATCH-20261107-006`｜**开发线**：E 线
**权限**：R0 只读 + R1 文档｜**性质**：接口设计
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 设计原则

| 原则 | 含义 |
|---|---|
| **投影而非复制** | `CharacterState` 由 `TaskStatus` **单向投影**得到，不复用、不继承、不替代 |
| **纯函数** | `project()` 不含 IO、不含时间、不含随机；给定输入，输出唯一 |
| **可穷尽** | 输入域是有限枚举（12 事件词 + 9 状态词），**可以表驱动穷尽测试** |
| **失败降级不崩** | 遇到未知状态词返回 `WARNING`，不抛异常、不显示空白 |
| **正交维度分离** | `OFFLINE` 是**连接维度**，不是任务状态，不参与投影 |

---

## 2. 十个角色状态

| # | 状态 | 含义 | 表现用途 | 触发来源 |
|---|---|---|---|---|
| 1 | `IDLE` | 待机 | 默认 | 无活跃任务 / 任务结束后超时 |
| 2 | `LISTENING` | 正在接收用户输入 | 输入框聚焦、用户正在打字 | **前端本地**（非事件驱动） |
| 3 | `THINKING` | 正在理解与思考 | 分析中 | `task_created` |
| 4 | `PLANNING` | 正在制定计划 | 规划中 | `task_confirmed`（进入执行前） |
| 5 | `EXECUTING` | 正在执行 | 工具执行中 | `task_started` / `step_started` |
| 6 | `WAITING_CONFIRMATION` | 等待用户确认 | 强提示（粘性） | `step_needs_confirmation` |
| 7 | `COMPLETED` | 任务完成 | 完成反馈 | `task_finished` |
| 8 | `WARNING` | 存在警告 | 提醒注意 | `step_failed` / `task_interrupted` / **未知状态兜底** |
| 9 | `ERROR` | 执行失败 | 显示异常 | `task_failed` |
| 10 | `OFFLINE` | 服务不可用 | 明确离线 | SSE 断连且重连失败 |

### 2.1 为什么 `LISTENING` 是唯一不来自事件的状态

`LISTENING` 描述的是**用户侧行为**（正在输入），后端无从知晓。它的合法性来自：**它是纯前端本地状态，且不会被误认为任务状态**。

**约束**：`LISTENING` **不得**与任何任务状态同时表达。若当前有活跃任务正在执行，输入框聚焦**不得**把 `EXECUTING` 覆盖成 `LISTENING`。实现上：`LISTENING` 只在 `current_state == IDLE` 时生效。

### 2.2 为什么把 `PLANNING` 保留为独立状态

实测发现 `tasks.status` **从不写入 `PLANNING`**（`service.py:57` 只在 `_recover_stale` 的判定条件里读取它）。但 `task_confirmed` 事件之后、`task_started` 之前，确实存在一个**真实的规划窗口**。

因此：`PLANNING` **不由 `TaskStatus` 投影**，只由**事件序列**产生（`task_confirmed` 之后、`task_started` 之前）。这是一个"只有实时事件流才能表达"的状态——**恰好说明角色状态不是任务状态的镜像**。

---

## 3. 实测：状态词到底有几套

这是本模型最关键的输入。只读查询生产库（`output/agent/agent_context.db`，`mode=ro`，零写入）得到：

### 3.1 `tasks.status` 实际分布（38 条任务）

| 值 | 条数 |
|---|---|
| `COMPLETED` | 20 |
| **`WAITING_FOR_CONFIRMATION`** | **12** |
| `INTERRUPTED` | 3 |
| `FAILED` | 3 |

**只有 4 个值**，且**关键是 `WAITING_FOR_CONFIRMATION`（带 `FOR`）**。

### 3.2 `task_events.event_type` 实际分布（454 条）

| 事件词 | 条数 |
|---|---|
| `step_started` | 135 |
| `step_succeeded` | 93 |
| `task_started` | 60 |
| `task_finished` | 58 |
| `task_created` | 38 |
| `step_needs_confirmation` | 36 |
| `task_confirmed` | 24 |
| `task_interrupted` | 3 |
| `step_skipped` | 3 |
| `step_failed` | 2 |
| `task_failed` | 1 |
| `diagnostic_write` | 1 |

**12 个词。没有 `task_cancelled`** —— 尽管代码里存在 `CANCELLED` 状态。

### 3.3 `task_events.status` 列：同一列混存两套词汇

| 值 | 条数 | 属于 |
|---|---|---|
| `running` | 135 | **step** 状态（小写） |
| `succeeded` | 93 | **step** 状态 |
| `RUNNING` | 60 | **task** 状态（大写） |
| `CREATED` | 38 | **task** 状态 |
| `needs_confirmation` | 36 | **step** 状态 |
| `WAITING_FOR_CONFIRMATION` | 36 | **task** 状态 |
| `COMPLETED` | 20 | **task** 状态 |
| `skipped` | 3 | **step** 状态 |
| `INTERRUPTED` | 3 | **task** 状态 |
| `FAILED` | 3 | **task** 状态 |
| `failed` | 2 | **step** 状态 |

**`status` 一列同时承载 task 状态与 step 状态，靠大小写区分。** 这对投影函数是硬约束：**不能只看 `status`，必须同时看 `event_type` 前缀**。

---

## 4. 发现一处真实缺陷（跨线，影响角色）

### 4.1 `WAITING_FOR_CONFIRMATION` vs `WAITING_CONFIRMATION`

| 位置 | 使用的词 | 行号 |
|---|---|---|
| `service.py` 内部映射 | `WAITING_FOR_CONFIRMATION` | 24 |
| `service.py` 状态判定 | `WAITING_FOR_CONFIRMATION` | 160, 296 |
| `agent_core.py` 映射 | `WAITING_FOR_CONFIRMATION` | 162 |
| `app.py` 旧前端映射 | `WAITING_FOR_CONFIRMATION` | 661 |
| **生产库 `tasks.status` 实际值** | **`WAITING_FOR_CONFIRMATION`** | — |
| **`v5_agent_api.py` 响应映射** | **`WAITING_CONFIRMATION`** | 204 |
| **`states.js` 前端键** | **`WAITING_CONFIRMATION`** | 9 |

**即：后端存 `..._FOR_...`，前端 v5 只认不带 `FOR` 的。**

### 4.2 后果链

```
GET /api/tasks 返回 status = "WAITING_FOR_CONFIRMATION"
        ↓
states.js 的 TASK_STATES["WAITING_FOR_CONFIRMATION"] === undefined
        ↓
渲染层拿不到 label / cls / actions
        ↓
该任务：无状态标签、无样式类、无「确认/拒绝」按钮
        ↓
12 个真实挂起任务在 v5 工作台里无法被操作
```

`v5_agent_api.py:204` 那条映射只作用于 **`POST /api/v5/chat` 的响应**，不作用于 `GET /api/tasks`。因此走列表接口拿到的任务**全部命中这个缺陷**。

### 4.3 登记

| ID | 内容 | 等级 | 归属 | 关闭条件 |
|---|---|---|---|---|
| `B006-R01` | `WAITING_FOR_CONFIRMATION` 与 `WAITING_CONFIRMATION` 不一致，导致 12 个挂起任务在 v5 前端不可操作 | **P1** | **A 线 + B 线** | 统一状态词（推荐在 `service.py` 层统一为前端认的词，或前端加别名） |

**本批次不修。** 需 R3。

### 4.4 对角色模型的直接约束

角色投影**必须**同时接受两种写法：

```python
_WAITING_ALIASES = {"WAITING_CONFIRMATION", "WAITING_FOR_CONFIRMATION"}
```

这是「角色不得因上游不一致而失效」的具体体现。

---

## 5. 投影函数

### 5.1 签名

```python
def project_event(event_type: str, event_status: str, current: CharacterState) -> CharacterState:
    """由单条事件计算下一个角色状态。纯函数。"""

def project_snapshot(task_status: str | None) -> CharacterState:
    """由任务快照（页面刷新时）计算角色状态。未知值 → WARNING。"""
```

### 5.2 事件投影表（12 个真实事件词）

| `event_type` | `event_status` | → 角色状态 | 备注 |
|---|---|---|---|
| `task_created` | `CREATED` | `THINKING` | 任务刚建立，Agent 正在理解 |
| `task_confirmed` | — | `PLANNING` | 进入执行前的规划窗口 |
| `task_started` | `RUNNING` | `EXECUTING` | |
| `step_started` | `running` | `EXECUTING` | step 级，保持 EXECUTING |
| `step_succeeded` | `succeeded` | `EXECUTING` | **不改变**状态（中间成功不是任务完成） |
| `step_skipped` | `skipped` | `EXECUTING` | 同上 |
| `step_needs_confirmation` | `needs_confirmation` | `WAITING_CONFIRMATION` | **粘性**，见 §5.4 |
| `step_failed` | `failed` | `WARNING` | step 失败但任务可能继续 |
| `task_finished` | `COMPLETED` | `COMPLETED` | |
| `task_failed` | `FAILED` | `ERROR` | |
| `task_interrupted` | `INTERRUPTED` | `WARNING` | 中断不是失败，需要用户注意 |
| `diagnostic_write` | — | **不变** | 诊断事件，不驱动角色 |
| *未知* | *任意* | `WARNING` | 兜底，不崩 |

### 5.3 快照投影表（页面刷新后使用）

| `tasks.status` | → 角色状态 |
|---|---|
| `CREATED` | `THINKING` |
| `RUNNING` | `EXECUTING` |
| `WAITING_CONFIRMATION` / `WAITING_FOR_CONFIRMATION` | `WAITING_CONFIRMATION` |
| `COMPLETED` | `COMPLETED` |
| `FAILED` | `ERROR` |
| `INTERRUPTED` | `WARNING` |
| `CANCELLED` | `IDLE`（附一次性提示「任务已取消」） |
| `PLANNING` | `PLANNING` |
| `PAUSED` / `QUEUED` / `WAITING_USER` / `NEEDS_REVIEW` | **不会出现**（实测零写入），但映射为 `IDLE` 以防万一 |
| `None`（无活跃任务） | `IDLE` |
| *其他任意值* | `WARNING` |

### 5.4 粘性规则

**问题**：`step_needs_confirmation` 之后，紧接着可能来一条无关事件（如另一 step 的 `step_started`），会把「等待确认」冲成 `EXECUTING`——用户就看不到"该确认了"。

**规则**：`WAITING_CONFIRMATION` 是**粘性状态**，只有以下事件能离开它：

| 离开事件 | 目标状态 |
|---|---|
| `task_started` | `EXECUTING`（用户已确认，开始执行） |
| `step_started` | `EXECUTING` |
| `task_finished` | `COMPLETED` |
| `task_failed` | `ERROR` |
| `task_interrupted` | `WARNING` |

**其他事件一律不改变它**，包括 `step_succeeded`、`diagnostic_write`、未知事件。

**可测性**：给定事件序列 `[step_needs_confirmation, diagnostic_write, step_succeeded]`，期望状态仍是 `WAITING_CONFIRMATION`。

### 5.5 `OFFLINE` 是一个正交维度

**不要**把 `OFFLINE` 放进投影表。它不是任务状态，是**连接状态**。

设计：

```python
class CharacterView:
    task_state: CharacterState       # 由事件/快照投影
    connection: Literal["ONLINE", "OFFLINE"]
    # 渲染时：connection == "OFFLINE" → 显示 OFFLINE 外观
    #         恢复后 → 用 task_state 恢复，不需要重放全部事件
```

**为什么这样设计**：如果 `OFFLINE` 覆盖了 `task_state`，那么重连后必须重放完整事件流才能恢复——成本高且易错。正交设计让重连只改一个布尔值。

**用户可见状态**则是 `render_state()` 的输出：

```python
def render_state(v: CharacterView) -> CharacterState:
    return CharacterState.OFFLINE if v.connection == "OFFLINE" else v.task_state
```

---

## 6. 状态与任务状态的一致性验证

用户要求「角色状态与 Task 真实状态一致」。这条要求的**可验证形式**是：

### 6.1 不变量（Invariant）

对任意任务 `t` 与任意时刻，若满足：
- `t.status == "COMPLETED"` 且角色正在展示 `t`
- 且角色已收到 `t` 的 `task_finished` 事件

则 `render_state() in {COMPLETED, OFFLINE}`。

**即：任务完成时，角色不得显示 EXECUTING 或 THINKING。**

### 6.2 反向不变量

角色显示 `COMPLETED` **必须**意味着至少收到过一条 `task_finished`。**不得**由前端推断。

### 6.3 三条明确禁止

| 禁止 | 检测方式 |
|---|---|
| 用 `setTimeout` 推进状态 | 代码审查 + `grep -n "setTimeout\|setInterval" src/ui/v5/js/character/` 只允许用于动画，不允许 `setState` |
| 发送后立即设 `COMPLETED` | 单元测试：只调用 `sendMessage()` 不注入事件，断言状态 ≠ COMPLETED |
| 断线后仍推进 | 单元测试：注入 3 条事件后断开，等待 > 10s，断言状态不变 |

---

## 7. 表驱动测试用例（设计，未执行）

`project_event()` 是纯函数，**可以穷尽**：

| # | 输入序列 | 期望输出 | 验证点 |
|---|---|---|---|
| T01 | `[task_created]` | `THINKING` | 基础投影 |
| T02 | `[task_created, task_confirmed]` | `PLANNING` | PLANNING 只来自事件 |
| T03 | `[task_confirmed, task_started]` | `EXECUTING` | |
| T04 | `[task_started, step_started]` | `EXECUTING` | step 不改变 |
| T05 | `[step_started, step_succeeded]` | `EXECUTING` | 中间成功不判完成 |
| T06 | `[step_started, step_needs_confirmation]` | `WAITING_CONFIRMATION` | |
| T07 | `[step_needs_confirmation, diagnostic_write]` | `WAITING_CONFIRMATION` | **粘性** |
| T08 | `[step_needs_confirmation, step_succeeded]` | `WAITING_CONFIRMATION` | **粘性** |
| T09 | `[step_needs_confirmation, task_started]` | `EXECUTING` | 粘性解除 |
| T10 | `[step_started, step_failed]` | `WARNING` | step 失败 |
| T11 | `[task_started, task_finished]` | `COMPLETED` | |
| T12 | `[task_started, task_failed]` | `ERROR` | |
| T13 | `[task_started, task_interrupted]` | `WARNING` | |
| T14 | `[("unknown_event", "")]` | `WARNING` | **兜底不崩** |
| T15 | `[("task_started", "RUNNING"), ("", "")]` | `EXECUTING` | 空事件不改变 |
| T16 | 快照 `"WAITING_FOR_CONFIRMATION"` | `WAITING_CONFIRMATION` | **别名兼容** |
| T17 | 快照 `"WAITING_CONFIRMATION"` | `WAITING_CONFIRMATION` | |
| T18 | 快照 `"NOT_A_REAL_STATUS"` | `WARNING` | 兜底 |
| T19 | 快照 `"PAUSED"`（死键） | `IDLE` | 死键不崩 |
| T20 | 快照 `None` | `IDLE` | 无活跃任务 |
| T21 | 连接断 → 渲染 | `OFFLINE` | 正交维度 |
| T22 | 连接恢复（task_state=EXECUTING） | `EXECUTING` | **不重放事件即可恢复** |

**22 条，全部 `NOT_RUN`**。全部为纯函数测试，不需要服务、不需要浏览器、不需要数据库。

---

## 8. 状态词对照总表（供 A/B/E 三线共查）

| 概念 | 后端 `service.py` | 后端响应 `v5_agent_api` | 前端 `states.js` | 生产库实际 | 角色 |
|---|---|---|---|---|---|
| 已创建 | `CREATED` | `CREATED` | `CREATED` | — | `THINKING` |
| 规划中 | **不写** | `PLANNING` | `PLANNING` | — | `PLANNING`（仅事件） |
| 执行中 | `RUNNING` | `RUNNING` | `RUNNING` | — | `EXECUTING` |
| 等待确认 | `WAITING_FOR_CONFIRMATION` | **`WAITING_CONFIRMATION`** | **`WAITING_CONFIRMATION`** | **`WAITING_FOR_CONFIRMATION`** | `WAITING_CONFIRMATION` |
| 已完成 | `COMPLETED` | `COMPLETED` | `COMPLETED` | `COMPLETED` | `COMPLETED` |
| 失败 | `FAILED` | `FAILED` | `FAILED` | `FAILED` | `ERROR` |
| 已取消 | `CANCELLED` | `CANCELLED` | `CANCELLED` | **零条** | `IDLE` |
| 已中断 | `INTERRUPTED` | `INTERRUPTED` | `INTERRUPTED` | `INTERRUPTED` | `WARNING` |
| 等待补充 | **零写入** | `WAITING_USER` | `WAITING_USER` | — | `IDLE` |
| 排队中 | **零写入** | `QUEUED` | `QUEUED` | — | `IDLE` |
| 已暂停 | **零写入** | `PAUSED` | `PAUSED` | — | `IDLE` |
| 待复核 | **零写入** | `NEEDS_REVIEW` | `NEEDS_REVIEW` | — | `IDLE` |

**标红的那一行是 `B006-R01`。** 五个地方五种写法，只有两处一致。

---

## 9. 状态

| 项 | 值 |
|---|---|
| 文档状态 | `READY_FOR_USER_REVIEW` |
| 已实现代码 | **0** |
| 测试已执行 | **0**（22 条全 `NOT_RUN`） |
| 新增缺陷登记 | `B006-R01`（P1） |
| 待裁定 | 投影表是否认可；`CANCELLED` 无事件词是否需要补 `task_cancelled` |
