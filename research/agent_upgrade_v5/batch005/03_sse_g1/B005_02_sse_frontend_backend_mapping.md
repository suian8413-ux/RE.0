# B005-02 SSE 前后端映射表

**批次**：`V5-BATCH-20260707-005`｜**任务**：B005-01 子项
**权限**：R0 只读｜**状态**：`VERIFIED`（逐行对照真实代码）
**目标**：把「后端发什么」与「前端收什么」逐字段对齐，标出**当前断裂点**

---

## 1. 逐字段映射

| 后端产出（`app.py`） | 实际值/格式 | 前端现状（`api_client.js` / `workbench.html`） | 断裂 |
|---|---|---|---|
| HTTP 方法 | `GET` | `request('GET', ...)` ✅ | — |
| URL | `/api/tasks/{task_id}/events` | 同 ✅ | — |
| Query | 后端**不读**任何 query | 前端传 `?limit=300`（`:67`） | ⚠ 参数被忽略（无效参数） |
| `Content-Type` | `text/event-stream` | `resp.json()`（`:23`）尝试解析 | ❌ **解析失败 → `data=null`** |
| 帧 `event:` 行 | `event: {event_type}` | 无解析（JSON 解析器不认） | ❌ |
| 帧 `data:` 行 | `data: {json}`（单行 JSON） | 无解析 | ❌ |
| 帧 `id:` 行 | **不存在** | — | ⚠ 无法增量重连 |
| 空行分隔 | `\n\n` | — | ❌ |
| 终态帧 | `event: done\ndata: {}\n\n` | 无 | ❌ |
| 404 响应 | `application/json` `{"code":1,"msg":"任务不存在"}` | `resp.json()` 成功 → `!resp.ok` → 抛 `HTTP_404` 归一化错误 ✅（**这一条反而是对的**） | — |
| 返回值 | 流式 | `request()` 返回 `data`（= `null`） | ❌ 调用方拿到 `null` |

## 2. 当前断裂的完整因果链

```
workbench.html（当前未调用 taskEvents）
  └─ 若调用 api_client.taskEvents(taskId)
       └─ request('GET', '/api/tasks/{id}/events', {params:{limit:300}})
            ├─ fetch(...) 收到 text/event-stream 流
            ├─ 等待整个响应体结束 ← ⚠ SSE 是长连接，最长 600s
            ├─ resp.json() → 抛 SyntaxError（"event: ..." 不是 JSON）
            ├─ catch {} → data = null
            ├─ resp.ok = true → return null
            └─ 调用方得到 null，无法区分「无事件」与「协议不匹配」
```

**两个叠加缺陷**：
1. **协议不匹配**（JSON 解析 SSE）
2. **等待语义错误**（`await fetch` + `resp.json()` 会**等待流结束**，即最长 600s 后才返回）——即使换成 `text()` 也不可行

**结论：现有 `taskEvents()` 在任何情况下都不可用，且会挂起最长 600 秒。必须改用 `EventSource`。**

## 3. 目标态映射（契约要求）

| 层 | 责任 | 产物 |
|---|---|---|
| 后端 | 补 `id:` 帧、读 `Last-Event-ID`、增量查询 | `id: 123\nevent: step_started\ndata: {...}\n\n` |
| `api_client.js` | 新增 `openTaskEvents(taskId, cb)`，封装 `EventSource` | `{close(), state}` |
| 页面 | 只消费回调，不碰 `EventSource` | 渲染 Plan/Step/Task 状态 |
| `states.js` | `taskState()` 映射 | 徽标 class + 文案 |

### 3.1 回调契约

```js
// 契约签名（供 B 线后续实现，本批次不写代码）
openTaskEvents(taskId, {
  onEvent(evt),      // evt = 解析后的 data 对象（含 event_id/event_type/step_id/status/detail）
  onDone(payload),   // 收到 event: done
  onError(err),      // {kind: 'NOT_FOUND'|'NETWORK'|'UNSUPPORTED'|'CLOSED'}
}) -> { close(): void }
```

| 事件 | 前端动作 |
|---|---|
| `task_created` / `task_started` | 更新任务徽标为「运行中」 |
| `step_started` | 该 step 标 `cur` |
| `step_succeeded` | 该 step 标 `done`；进度条 +1 |
| `step_failed` | 该 step 标红；显示 `detail` |
| `step_skipped` | 该 step 标灰 + 原因 |
| `step_needs_confirmation` | 弹出确认区（`workbench.html:411` 已有 `waitStep` 逻辑） |
| `task_finished` | 终态 → `close()` |
| `task_failed` / `task_interrupted` | 终态 → `close()` + 错误提示 |
| `task_confirmed` | 更新「已确认」标记 |
| `diagnostic_write` | 忽略（或降级为调试日志） |
| `done` | `close()` |
| **未知 `event_type`** | **忽略，不报错** |

## 4. 状态词映射断裂（`B004-I04` 的具体表现）

| 后端产出 | 前端 `states.js` 是否有键 | 实际渲染结果 |
|---|---|---|
| `READY`（`service.py:21`） | ❌ **无** | `taskState('READY')` → 兜底 `{label:'READY', cls:'b-muted'}`（`states.js:35`）→ **显示英文原文** |
| `WAITING_FOR_INPUT`（`:22`） | ❌ 无（有 `WAITING_USER`） | 显示 `WAITING_FOR_INPUT` 原文 |
| `WAITING_FOR_CONFIRMATION`（`:24`） | ✅ 有 | 正常 |
| `RUNNING` / `COMPLETED` / `FAILED` / `CANCELLED` / `INTERRUPTED` | ✅ | 正常 |
| `PAUSED`（`states.js:12`） | ✅ 前端有 | 后端**从不产出**（`PAUSED=NOT_IMPLEMENTED`）→ **死键** |
| `NEEDS_REVIEW`（`states.js:17`） | ✅ 前端有 | 后端任务态**不产出**；JSONL 侧 `needs_review` 是**另一套词**（`taskstore.py:8`） |
| `CREATED` / `PLANNING` / `QUEUED` | ✅ 前端有 | 后端 `create_task` 产出 `CREATED` ✅；`PLANNING`/`QUEUED` 未在后端映射表出现 → **死键** |

**契约要求（供后续 R3）**：`states.js` 必须补 `READY`、`WAITING_FOR_INPUT` 两键，或后端改为输出 12 态词。**二选一，不得双轨**。
**本批次不改**（R3 未授权）。

## 5. 三套状态词对照（供 D-15/后续 G2 统一）

| 语义 | `service.py:20-29`（8 态） | `states.js:5-18`（12 态） | `taskstore.py:8`（JSONL，4 态） |
|---|---|---|---|
| 已创建 | `READY` | `CREATED` | `pending` |
| 等待输入 | `WAITING_FOR_INPUT` | `WAITING_USER` | `needs_review`（语义不同） |
| 等待确认 | `WAITING_FOR_CONFIRMATION` | `WAITING_CONFIRMATION` | `needs_review` |
| 运行中 | `RUNNING` | `RUNNING` | — |
| 完成 | `COMPLETED` | `COMPLETED` | `succeeded` |
| 失败 | `FAILED` | `FAILED` | `failed` |
| 取消 | `CANCELLED` | `CANCELLED` | — |
| 中断 | `INTERRUPTED` | `INTERRUPTED` | — |
| 暂停 | — | `PAUSED`（死键） | — |
| 待复核 | — | `NEEDS_REVIEW` | `needs_review` |
| 规划中 | — | `PLANNING`（死键） | — |
| 排队 | — | `QUEUED`（死键） | — |

**登记 `B005-R04`：三套词表 + 4 个死键 + 2 个缺失键。契约要求 G2 冻结前统一为单一映射层。**

## 6. 结论

| 项 | 结果 |
|---|---|
| 前后端协议是否一致 | **否**（JSON 解析 SSE，且会挂起 600s） |
| 是否需要改前端 | **是**（`api_client.js` 新增 `EventSource` 封装） |
| 是否需要改后端 | **是**（补 `id:`、`Last-Event-ID`、去 LIMIT、修超时） |
| 本批次是否修改 | **否，零改动** |
| 阻断状态 | `CF-001` / `P0-R2-SSE` 仍 **BLOCKING** |
