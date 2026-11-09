# Character Event Protocol

**批次**：`V5-BATCH-20261107-006`｜**开发线**：E 线
**权限**：R0 只读 + R1 文档｜**性质**：协议设计
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 最重要的一个架构决策

> **Character Event Protocol 不是第二条传输通道，而是 SSE 事件的语义投影层。**

**为什么必须这样**：

| 若新建独立通道 | 后果 |
|---|---|
| 角色走 WebSocket，任务走 SSE | 两条通道时序不一致，角色显示"执行中"而任务已失败 |
| 角色走轮询，任务走 SSE | 轮询频率与事件频率错配，出现跳态、漏态 |
| 角色事件由前端自行生成 | **直接违反「禁止伪造」** |

**结论**：**角色只能消费与工作台完全相同的那一条 SSE 流。** 差异化只在语义解释层，不在传输层。

这条决策的代价是：**角色能看到的，不会比工作台多**。这是正确的取舍——如果角色能看到工作台看不到的状态，那它一定在编造。

---

## 2. 三层结构

```
┌─────────────────────────────────────────────────────────┐
│ L3  角色语义层（E 线）                                     │
│     CharacterEvent{ logical_type, state, summary, ... }   │
└────────────────────────┬────────────────────────────────┘
                         │ project()  ← 纯函数映射
┌────────────────────────▼────────────────────────────────┐
│ L2  领域事件层（A 线，现有 task_events）                   │
│     { event_id, event_type, task_id, ts, step_id,         │
│       status, detail }                                    │
└────────────────────────┬────────────────────────────────┘
                         │ SSE 帧
┌────────────────────────▼────────────────────────────────┐
│ L1  传输层（A 线，现有 /api/tasks/<id>/events）            │
│     event: <event_type> / data: <json> / [id: <event_id>] │
└─────────────────────────────────────────────────────────┘
```

**E 线只拥有 L3。L1/L2 由 A 线负责，E 线只提需求（§6）。**

---

## 3. L3 事件结构

```json
{
  "logical_type": "agent.task.started",
  "physical_type": "task_started",
  "event_id": 417,
  "task_id": "task_20261105_084826_c88066d",
  "step_id": "",
  "conversation_id": null,
  "timestamp": "2026-11-07T18:00:00+08:00",
  "state": "EXECUTING",
  "summary": "正在执行第 2 步：牙位识别",
  "severity": "info",
  "source": "sse"
}
```

### 3.1 字段说明

| 字段 | 类型 | 必填 | 来源 | 说明 |
|---|---|---|---|---|
| `logical_type` | string | ✅ | E 线映射 | 点分命名，面向角色语义 |
| `physical_type` | string | ✅ | L2 `event_type` | 保留原值，便于追溯 |
| `event_id` | **int** | ✅ | L2 `event_id` | **不是字符串**，见 §3.2 |
| `task_id` | string | ✅ | L2 | |
| `step_id` | string | ⬜ | L2 | 空串表示任务级事件 |
| `conversation_id` | string \| null | ⬜ | **前端补** | L2 无此字段，见 §5 |
| `timestamp` | ISO8601 | ✅ | L2 `ts` 转换 | 见 §3.3 |
| `state` | CharacterState | ✅ | `project()` | 投影结果 |
| `summary` | string | ⬜ | L2 `detail` | 用户可读摘要 |
| `severity` | `info`\|`warn`\|`error` | ✅ | E 线映射 | 决定提示样式 |
| `source` | `sse`\|`snapshot`\|`local` | ✅ | 产生源 | **`local` 仅用于 `LISTENING`** |

### 3.2 为什么 `event_id` 必须是整数

用户给出的示例是 `"event_xxx"` 字符串。**本文档建议保持整数**，理由：

| 理由 | 说明 |
|---|---|
| 天然单调递增 | L2 是 `INTEGER PRIMARY KEY AUTOINCREMENT`，可作为 SSE 的 `Last-Event-ID` 直接比较 |
| 去重成本低 | `if event_id <= last_seen: skip`，一行代码 |
| 断线重连可续 | `Last-Event-ID` 回传整数，服务端 `WHERE event_id > ?` |
| 字符串 ID 的代价 | 需要额外维护单调性、需要解析、无法直接用于 SQL 比较 |

**若坚持用字符串**，则必须额外提供一个单调递增的序号字段，否则断线续传无法实现。

### 3.3 `timestamp` 的转换（含已知缺陷）

| 层 | 格式 | 示例 |
|---|---|---|
| L2 实际存储 | `"%Y-%m-%d %H:%M:%S"`（`now_text()`） | `2026-11-05 08:48:26` |
| L3 协议要求 | ISO8601 带时区 | `2026-11-05T08:48:26+08:00` |

**已知缺陷（登记，不修）**：L2 **不存时区**。前端只能按本地时区补 `+08:00`。若服务端与浏览器不在同一时区，时间会错。当前部署同机，**风险为低**，但必须记录。

| ID | 内容 | 等级 |
|---|---|---|
| `B006-R02` | `task_events.ts` 无时区信息，跨时区部署会错 | P3（记录） |

---

## 4. 九类逻辑事件与物理事件映射

| # | `logical_type` | 物理 `event_type` | `state` | `severity` |
|---|---|---|---|---|
| 1 | `agent.thinking.started` | `task_created` | `THINKING` | info |
| 2 | `agent.planning.started` | `task_confirmed` | `PLANNING` | info |
| 3 | `agent.task.started` | `task_started` | `EXECUTING` | info |
| 4 | `agent.step.started` | `step_started` | `EXECUTING` | info |
| 5 | `agent.step.completed` | `step_succeeded` | `EXECUTING` | info |
| 5b | `agent.step.completed` | `step_skipped` | `EXECUTING` | info |
| 6 | `agent.task.waiting_confirmation` | `step_needs_confirmation` | `WAITING_CONFIRMATION` | **warn** |
| 7 | `agent.task.completed` | `task_finished` | `COMPLETED` | info |
| 8 | `agent.task.failed` | `task_failed` | `ERROR` | **error** |
| 9 | `agent.warning` | `step_failed` | `WARNING` | **warn** |
| 9b | `agent.warning` | `task_interrupted` | `WARNING` | **warn** |
| — | **不映射** | `diagnostic_write` | 不变 | — |
| — | **兜底** | *未知* | `WARNING` | warn |

### 4.1 为什么 9 类逻辑事件对应 12 个物理事件

- **一对多**：`agent.step.completed` 覆盖 `step_succeeded` 与 `step_skipped`——对角色而言"这步结束了"是同一种表现。
- **一对多**：`agent.warning` 覆盖 `step_failed` 与 `task_interrupted`——对角色而言"出问题了但没死"是同一种表现。
- **不映射**：`diagnostic_write` 是运维诊断事件，与任务语义无关，**不得**驱动角色。若让角色对诊断事件反应，等于让角色展示用户不该看到的内容。

### 4.2 反向映射不存在

**不能**从 `logical_type` 反推 `physical_type`（多对一）。因此 `physical_type` 必须**原样保留**在 L3 结构中，作为追溯依据。

---

## 5. `conversation_id` 的处置

实测：`task_events` 表 **7 列，无 `conversation_id`**（`store.py:65-74`）。

**处置：`conversation_id` 标记为 optional，由前端在发起任务时补。**

```javascript
// character_bridge.js
let bridgeContext = { conversationId: null, taskId: null };

export function bindConversation(cid) { bridgeContext.conversationId = cid; }

function toCharacterEvent(raw) {
  return {
    ...,
    conversation_id: bridgeContext.conversationId,   // 可能为 null
  };
}
```

**限制（必须记录）**：页面刷新后 `conversationId` 丢失 → 角色事件的该字段为 `null`。**不影响角色功能**，因为角色只用 `task_id` 定位任务。

**替代方案**（若未来需要）：A 线在 SSE 推送时 join `tasks` 表补该字段。这是 R3 改动，本批次不申请。

---

## 6. E 线对 A 线的 5 项需求

E 线不实施传输层，但下列 5 项**必须**由 A 线在 SSE 契约中满足，否则角色无法工作。

| # | 需求 | 现状 | 若不满足的后果 | 优先级 |
|---|---|---|---|---|
| **E-SSE-1** | 每帧带 `id: <event_id>` | **无 `id:` 行** | 无法断线续传；重连后从头重放（`last=0`） | **P0** |
| **E-SSE-2** | 支持 `Last-Event-ID` 请求头，服务端从该 ID 之后回放 | **不支持** | 重连必重复收到全部历史事件 | **P0** |
| **E-SSE-3** | 空闲时发送 heartbeat（注释帧 `: ping`） | **无**（仅 0.8s 轮询新事件，无新事件则静默） | 中间层可能判定连接死亡；角色无法区分"空闲"与"断线" | **P1** |
| **E-SSE-4** | 结束帧明确（`event: done`）后关闭连接 | **有**（`event: done` + return） | 已满足 | — |
| **E-SSE-5** | 错误以 SSE 帧返回，保持流格式 | **无**（404 返回 JSON） | 前端解析器收到非 SSE 内容会抛异常 | **P1** |

> **`E-SSE-1` 与 `E-SSE-2` 是角色正确性的前提。** 没有它们，角色在断线重连后会**重放全部历史事件**，导致状态回退（例如已 `COMPLETED` 的任务被重放成 `EXECUTING`）——这是**角色显示错误状态的直接原因**，且看起来像"角色在乱动"。

### 6.1 为什么状态回退是致命的

`project_event()` 是**有状态的**（依赖 `current`）。若重放：
```
真实序列：[task_started, task_finished]           → COMPLETED ✓
重连后重放：[task_started]                          → EXECUTING ✗ （状态回退）
```

当前代码 `_stream()` 内 `last = 0` 每次重连从头开始（`app.py:549`），**这个 bug 现在就存在**。

---

## 7. 单活跃任务模型

**决策**：一个角色实例同时只订阅**一个**任务流。

| 场景 | 行为 |
|---|---|
| 用户发起新任务 | 断开旧流，订阅新任务流，状态重置为 `THINKING` |
| 旧任务仍在跑 | **不再展示**（但任务中心页可见） |
| 页面刷新 | `GET /api/tasks?status=RUNNING` 取最新一条 → 快照投影 → 再订阅 |
| 无活跃任务 | 状态 `IDLE`，不订阅 |

### 7.1 为什么不做多任务并发展示

| 理由 | 说明 |
|---|---|
| 角色是**单一形象** | 同时执行两个任务时，角色该显示哪个状态？无解 |
| 多流合并需要优先级规则 | 而任何优先级规则都是主观的，容易让用户困惑 |
| 第一阶段目标是**正确**，不是**全面** | 单任务正确 > 多任务混乱 |

**限制记录**：并发任务时，角色只反映最新一个。这是**已知的设计取舍**，不是缺陷。

---

## 8. 去重与顺序

### 8.1 去重

```javascript
function isDuplicate(ev, lastEventId) {
  return typeof ev.event_id === "number" && ev.event_id <= lastEventId;
}
```

**依赖 `E-SSE-1`**。若服务端不发 `id`，前端只能靠 `(task_id, event_id)` 组合去重，成本更高但可行。

### 8.2 顺序

- L2 的 `event_id` 单调递增 → **保证全局顺序**
- 前端**必须**按 `event_id` 丢弃乱序/回退事件
- **不得**按到达时间排序（网络抖动会乱序）

### 8.3 乱序的实测可能性

当前 SSE 是单连接串行 `yield`，理论不会乱序。但 `threaded=True` 下若有多个 `_stream()` 并发（多标签页），每个连接独立 `last`，**跨标签页不保证顺序**。

**处置**：`event_id` 比较是幂等的（`<=` 就丢），跨标签页最坏结果是某个标签页少收事件，不会错序。

---

## 9. 生命周期

```
[订阅]  bindConversation(cid)
           ↓
[连接]  EventSource('/api/tasks/<tid>/events', {Last-Event-ID: last})
           ↓
[帧处理]  每帧 → L2 → L3 → project() → 更新 store → 通知 view
           ↓  onerror
[重连]  指数退避 1s/2s/4s/8s（上限 30s），最多 5 次
           ↓  5 次仍失败
[OFFLINE] connection = "OFFLINE"，渲染 OFFLINE 外观
           ↓  用户手动点「重试」
[恢复]  用 Last-Event-ID 续传 → 不回退状态
```

### 9.1 退避参数

| 次 | 延迟 |
|---|---|
| 1 | 1s |
| 2 | 2s |
| 3 | 4s |
| 4 | 8s |
| 5 | 16s |
| 之后 | 30s（持续重试，但标记 OFFLINE） |

**注意**：`EventSource` 浏览器原生会**自动重连**。若使用原生 `EventSource`，不应用自定义退避覆盖其行为；若使用 `fetch` + `ReadableStream`，则必须自己实现。

**这是 A/B 两线需要统一的一个选择**——本批次登记为待裁定（§11）。

---

## 10. 与 SSE 的字段级差异表

| L3 字段 | L1/L2 是否有 | 转换动作 | 归属 |
|---|---|---|---|
| `logical_type` | ❌ | E 线映射表 | E |
| `physical_type` | ✅ `event_type` | 直接取 | — |
| `event_id` | ✅ `event_id`（int） | 直接取 | — |
| `task_id` | ✅ | 直接取 | — |
| `step_id` | ✅ | 直接取 | — |
| `conversation_id` | ❌ | 前端补 | E |
| `timestamp` | ✅ `ts`（无时区） | 补时区 | E（有损） |
| `state` | ❌ | `project()` | E |
| `summary` | ✅ `detail` | 直接取 | — |
| `severity` | ❌ | E 线映射表 | E |
| `source` | ❌ | 固定 `sse` | E |

**7 个字段需要 E 线加工，4 个直接透传。**

---

## 11. 待裁定

| # | 问题 | 选项 | 建议 |
|---|---|---|---|
| **J-E1** | `event_id` 用整数还是字符串 | 整数 / `event_xxx` | **整数**（§3.2） |
| **J-E2** | 前端用原生 `EventSource` 还是 `fetch` 流 | 原生（自动重连，但**不能带自定义头**）/ `fetch`（可带 `Last-Event-ID` 头，但需自己重连） | **取决于 A 线如何传 `Last-Event-ID`**，见下 |
| **J-E3** | 并发任务时角色行为 | 只显示最新 / 显示聚合 | **只显示最新**（§7） |
| **J-E4** | `diagnostic_write` 是否对角色可见 | 否 / 是 | **否**（§4.1） |

### 11.1 `J-E2` 的深层约束

**原生 `EventSource` 无法设置自定义请求头**（包括 `Last-Event-ID`）。它只会在浏览器内部重连时**自动**带上 `Last-Event-ID`。

因此有三条路：

| 路径 | 可行性 | 代价 |
|---|---|---|
| **A** 用原生 `EventSource`，靠浏览器自动带 `Last-Event-ID` | ✅ 可行 | 无法控制退避；无法带认证头（未来加认证时是问题） |
| **B** 服务端支持 `?last_event_id=` 查询参数 | ✅ 可行 | 需 A 线改代码（小） |
| **C** 用 `fetch` + `ReadableStream` 手写 SSE 解析 | ✅ 可行 | 需自己实现重连/去重/解析，代码量增加 |

**这个问题与 `B005-R07`（无认证 + SSE 无自定义头）是同一个根**。建议合并由 A 线在 SSE 契约中一次性裁定。

---

## 12. 状态

| 项 | 值 |
|---|---|
| 文档状态 | `READY_FOR_USER_REVIEW` |
| 已实现代码 | **0** |
| 对 A 线提出需求 | **5 项**（`E-SSE-1~5`），其中 2 项 P0 |
| 新增缺陷登记 | `B006-R02`（时间戳无时区，P3） |
| 待裁定 | `J-E1`~`J-E4` |
