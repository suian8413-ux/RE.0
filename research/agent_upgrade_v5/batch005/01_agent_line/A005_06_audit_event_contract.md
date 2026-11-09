# A005-06 审计事件契约

**批次**：`V5-BATCH-20260707-005`｜**任务**：A005-02 子项
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**核心事实**：V5 调用链**当前零审计**（`agent_core.py:38` 未传 `audit_logger`）

---

## 1. 现有两套记录（互不关联）

### 1.1 `audit.jsonl`（工具调用审计）

写字位置：`output/_agent/audit.jsonl`（`audit.py:16`，注意是 `_agent` 不是 `agent`）
写入时机：`executor.py:60-66`，**仅当 `self._audit is not None`**

| 字段 | 类型 | 来源 |
|---|---|---|
| `audit_id` | `str` | `new_audit_id()` = `{UTC %Y%m%dT%H%M%SZ}_{hex6}`（`audit.py:39-42`） |
| `timestamp` | ISO8601 UTC | `datetime.now(timezone.utc).isoformat()` |
| `tool` | `str` | 工具名（**底层真名**，非 V5 别名） |
| `permission` | `str` | `spec.permission.value`（`READ`/`SAFE_ACTION`/`DANGEROUS`） |
| `arguments` | `dict` | 原始参数 |
| `ok` | `bool` | — |
| `error` | `dict \| None` | `{code, message}` |
| `duration_ms` | `float \| null` | 3 位小数 |

**8 字段**。**缺失**：`task_id`、`step_id`、`operation_id`、`caller`、`confirmation_token` 使用痕迹、`plan_version`、`graph_thread_id`。

### 1.2 `task_events`（任务事件）

表结构（`store.py:65-74`）：

```sql
event_id   INTEGER PRIMARY KEY AUTOINCREMENT
task_id    TEXT NOT NULL
ts         TEXT NOT NULL                 -- 'YYYY-MM-DD HH:MM:SS'（本地时区，非 ISO8601）
event_type TEXT NOT NULL
step_id    TEXT NOT NULL DEFAULT ''
status     TEXT NOT NULL DEFAULT ''
detail     TEXT NOT NULL DEFAULT ''      -- ⚠ 字符串，不是 JSON 列
```

索引：`idx_events_task(task_id, event_id)`

**7 列**。**缺失**：`operation_id`、`tool_id`、`audit_id`、`caller`、`error_code`（只能塞进 `detail` 字符串）。

### 1.3 两套记录的断裂点

| 断裂 | 后果 |
|---|---|
| `audit.jsonl` 无 `task_id` | 无法从任务反查其工具调用 |
| `task_events` 无 `audit_id` | 无法从事件反查工具审计详情 |
| `task_events.detail` 是 `str` | 无法结构化查询 `error_code`；SSE 前端需二次解析字符串 |
| V5 不传 `audit_logger` | **V5 路径下 `audit.jsonl` 一条都不写** |

## 2. 审计事件契约（`AU-1`）

### 2.1 统一关联键

```
三键贯通：task_id + step_id + operation_id
附加：audit_id（工具层）, plan_version, graph_thread_id
```

**契约要求**：任一条工具审计记录必须能通过 `operation_id` 关联到恰好一条任务事件，反之亦然（E 系列测试的 I2/I5 断言基础）。

### 2.2 `audit.jsonl` 字段扩展（建议，需 R3）

| 字段 | 必需 | 说明 |
|---|---|---|
| 既有 8 字段 | 是 | 保持不变（向后兼容：旧消费者读多余字段无影响） |
| `task_id` | 是 | 真实 task 主键 |
| `step_id` | 是 | Plan step |
| `operation_id` | 是 | 幂等键 |
| `graph_thread_id` | 是 | 恢复对账 |
| `plan_version` | 是 | 重规划追溯 |
| `v5_tool_id` | 否 | 别名（`tool` 保留底层真名） |
| `caller` | 是 | `agent` / `v5_executor` / `adapter` |
| `confirmed` | 是 | `bool` |
| `confirmation_token_used` | 是 | **只记布尔 + token 指纹前 8 位**，绝不记原文 |
| `duplicate_suppressed` | 是 | 幂等命中标记 |
| `error_code` | 是 | 从 `error.code` 提升为独立字段 |
| `retryable` | 否 | Adapter 派生 |

> **安全约束**：`arguments` 可能含路径/病例 ID，**不得**含患者隐私影像内容（`audit.py:13` 已有此声明）。`confirmation_token` **禁止**入日志原文。

### 2.3 `task_events` 事件词表（**实测真实值，非文档推断**）

只读核验生产库 454 条真实事件（`mode=ro&immutable=1`），`event_type` **实际分布**：

| `event_type` | 条数 | 备注 |
|---|---|---|
| `step_started` | 135 | |
| `step_succeeded` | 93 | |
| `task_started` | 60 | |
| **`task_finished`** | 58 | ⚠ **不是** `task_completed`（历史文档写法有误） |
| `task_created` | 38 | |
| **`step_needs_confirmation`** | 36 | ⚠ **不是** `needs_confirmation` |
| **`task_confirmed`** | 24 | ⚠ 历史文档未登记此词 |
| `task_interrupted` | 3 | |
| `step_skipped` | 3 | |
| `step_failed` | 2 | |
| `task_failed` | 1 | |
| **`diagnostic_write`** | 1 | ⚠ 历史文档未登记此词 |
| **合计** | **454** | 与 R0 基线一致 |

**结论：真实词表 12 个，与 `batch005` 之前文档记载的「13 词」不完全一致（文档多了 `task_completed`/`plan_created`/`plan_updated`，实测 0 条；实测多了 `task_confirmed`/`diagnostic_write`）。**
→ **契约必须以本表为基线**；`plan_created`/`plan_updated` 是否为设计词但从未写入，标记 `UNKNOWN-U2`。

**契约新增（建议，`B005-R06`）**：

| 事件 | 触发时机 | `detail` 结构 |
|---|---|---|
| `tool_call_started` | Adapter 通过权限/确认校验后、调 handler 前 | `operation_id=...; tool_id=...; plan_version=...` |
| `tool_call_finished` | handler 返回后 | `operation_id=...; ok=...; error_code=...; duration_ms=...; duplicate_suppressed=...; audit_id=...` |
| `tool_call_denied` | 权限/确认/令牌校验失败 | `operation_id=...; reason=...; required_level=...; provided_confirm=...` |
| `tool_call_timeout` | 超时 | `operation_id=...; timeout_s=...` |
| `recovery_conflict` | 恢复期发现不一致 | `operation_id=...; checkpoint_state=...; task_state=...` |

> ⚠ **`detail` 是纯文本，不是 JSON**（实测值：`'等待用户确认'`、`'执行三维牙齿分割'`、`'判定上下颌'`、`'confirm=False'`）。因此新增事件的 `detail` 建议用 **`k=v; k=v`** 的稳定文本格式（与现有写法兼容，且可用正则解析），**不得**直接写 JSON（会与既有纯文本混排，且前端/旧消费者可能直接展示）。结构化需求走 `operation_id` 独立列（D-14）。

**理由**：现有事件只有 `step_*` 粒度，**一个 step 多工具调用时无法区分**；且「被拒绝」与「执行失败」目前都压进 `step_failed`，不可对账。

### 2.4 记录时机（必须精确）

| 时机 | 必须记录 | 禁止 |
|---|---|---|
| Adapter 收到请求 | 可记 `tool_call_started`（含 `operation_id`） | **不得**在此前执行 handler |
| 权限校验失败 | `tool_call_denied` + `audit.jsonl`（`ok=False`） | 不得静默返回 |
| 令牌校验失败 | `tool_call_denied`（`reason=TOKEN_*`） | 不得记录 token 原文 |
| handler 抛出 | `audit.jsonl`（`ok=False`, `error_code`） | 不得吞异常 |
| 超时 | `tool_call_timeout` + `audit.jsonl`（`ok=False`） | 不得重试（Adapter 层） |
| 幂等命中 | `tool_call_finished`（`duplicate_suppressed=true`） | **不得**再写一条 handler 审计（会污染计数） |
| 成功 | `tool_call_finished` + `audit.jsonl`（`ok=True`） | 不得省略 `duration_ms` |

### 2.5 失败/拒绝/超时的审计规则（指令明确要求）

| 场景 | `audit.jsonl` | `task_events` | 证据要求 |
|---|---|---|---|
| 工具不存在 | `ok=False, error_code=TOOL_NOT_FOUND` | `tool_call_denied` | 记录请求的 `tool_id` 原文 |
| 参数非法 | `ok=False, INVALID_ARGUMENT` | `tool_call_denied`（`reason=INVALID_ARGUMENT`） | **不记录参数原文**（可能含隐私），只记字段名 |
| 权限拒绝 | `ok=False, PERMISSION_DENIED` | `tool_call_denied` | 记录 `required_level` vs `provided` |
| 确认缺失 | `ok=False, CONFIRMATION_REQUIRED` | `needs_confirmation`（已有） | — |
| 令牌无效/过期/重放 | `ok=False, PERMISSION_DENIED` + `reason` | `tool_call_denied` | **token 指纹前 8 位** |
| 超时 | `ok=False, TOOL_TIMEOUT` | `tool_call_timeout` | `timeout_s` |
| 执行异常 | `ok=False, TOOL_EXECUTION_FAILED` | `step_failed`（或 `tool_call_finished`） | `error.message` 截断 500 字符 |

## 3. 「V5 零审计」的修复路径（需 R3）

| 步骤 | 内容 | 影响文件 |
|---|---|---|
| 1 | `V5Agent` 构造 `AuditLogger(output_root)` 并传入 `UnifiedToolService` | `src/agent/v5/agent_core.py:38` |
| 2 | Adapter 在调用前生成 `operation_id`/`step_id` 并透传 | 新建 Adapter |
| 3 | `execute_v5` 增加 `confirmation_token` 与 `plan_version` 透传 | `executor_v5.py:106-109` |
| 4 | `audit.jsonl` 写入扩展字段 | `executor.py:60-66` |
| 5 | `task_events` 增加 `operation_id` 列（或复用 `detail` JSON） | `store.py:65-74`（**DDL 变更 = R4**） |

**本批次全部未执行。**

## 4. 契约可冻结部分

| 项 | 状态 |
|---|---|
| 三键贯通规则（`task_id`+`step_id`+`operation_id`） | ✅ 可冻结 |
| 5 个新增事件词与 `detail` JSON 结构 | ✅ 可冻结 |
| 记录时机表 | ✅ 可冻结 |
| 失败/拒绝/超时审计规则 | ✅ 可冻结 |
| 安全约束（token 不落盘、参数脱敏） | ✅ 可冻结 |
| 字段扩展清单 | ⚠ 需 R3 实施 |
| `task_events` 加列 | ⚠ 需 R4 |

## 5. 需用户裁定

| ID | 决策 |
|---|---|
| **D-14** | `task_events` 是**加 `operation_id` 列**（DDL/R4）还是**把 `detail` 改为 JSON**（也是 DDL）还是**仅靠 JSON 字符串约定**（零 DDL） |
| **D-15** | 是否接受 5 个新增事件词（可能影响现有前端消费方） |

## 6. UNKNOWN

| # | UNKNOWN |
|---|---|
| ~~1~~ | ~~`output/_agent/audit.jsonl` 是否存在~~ → **已核实：存在，803 行 / 217696 B，mtime 2026-11-06 10:18** |
| ~~2~~ | ~~旧 UI 是否消费 `audit.jsonl`~~ → **已核实：`teeth_viewer_web.html` Grep `audit` = 0 命中 → 不消费，字段扩展无兼容风险** |
| ~~3~~ | ~~`detail` 是否 JSON~~ → **已核实：纯文本中文，非 JSON** |
| `U1` | `plan_created` / `plan_updated` 是设计词但实测 0 条 → 从未写入？还是被测环境无该路径？ |
| `U2` | `diagnostic_write` 由谁写入（1 条，来源未追） |
| `U3` | `task_finished` 与 `task_failed` 是否互斥（58 vs 1，可能存在 `task_finished` 带失败状态的情况） |
