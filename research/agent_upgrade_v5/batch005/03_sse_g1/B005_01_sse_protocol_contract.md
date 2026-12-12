# B005-01 SSE 任务事件协议契约

**批次**：`V5-BATCH-20260707-005`｜**任务**：B005-01（指令 §五 B005-01）
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**方向**：**用户已定 —— 原则上采用 EventSource：后端保留 SSE，前端改用 EventSource**
**硬约束**：本批次**不修改** `src/server/app.py` 与 `src/ui/v5/js/api_client.js`（R3 未授权）

---

## 1. 现状实测（9 条事实，全部带行号）

| # | 事实 | 位置 |
|---|---|---|
| F1 | 后端返回 `mimetype="text/event-stream"`，逐事件 `yield` | `app.py:566-569` |
| F2 | 帧格式 `event: {event_type}\ndata: {json}\n\n` | `app.py:552-556` |
| F3 | **无 `id:` 帧** | 同（只写 `event:` + `data:`） |
| F4 | **无 `retry:` 帧** | 同 |
| F5 | **不读 `Last-Event-ID` 请求头**，用局部变量 `last = 0` | `app.py:549` |
| F6 | 终态后发 `event: done\ndata: {}\n\n` 并 `return` | `app.py:558-562` |
| F7 | `deadline = time.time() + 600`（**10 分钟硬超时**） | `app.py:550` |
| F8 | 轮询间隔 `time.sleep(0.8)` | `app.py:563` |
| F9 | 前端 `taskEvents()` 用 `resp.json()` 解析 SSE 文本 → **返回 `null`** | `api_client.js:67` + `:22-23` |

**附加事实**：
- 任务不存在 → 返回 **JSON** `{"code":1,"msg":"任务不存在"}` 404（`app.py:543-546`），不是 SSE 帧
- `events(task_id, limit=300)` 是 `ORDER BY event_id ASC LIMIT ?`（`store.py:324-330`）→ **超过 300 条的事件永远不会被推送**
- 全仓**无任何认证机制**（`app.py` Grep `Authorization|auth|token` = 零命中）
- 前端全仓**无 `EventSource`**；`taskEvents()` 是定义但未调用的死方法

## 2. 协议契约（`SSE-1`）

### 2.1 连接

```
GET /api/tasks/{task_id}/events
Accept: text/event-stream            ← 前端 EventSource 自动携带
可选: Last-Event-ID: <event_id>      ← 断线重连时浏览器自动携带
```

**响应头**（必需）：
```
Content-Type: text/event-stream
Cache-Control: no-cache
X-Accel-Buffering: no
Connection: keep-alive
```

**404 行为**：任务不存在时返回 `application/json` `{"code":1,"msg":"任务不存在"}`。
→ 前端 `EventSource.onerror` 无法区分 404 与断线，**必须**在建立 SSE 前先 `GET /api/tasks/{task_id}` 确认存在（契约要求）。

### 2.2 帧格式（契约要求 vs 现状）

| 帧 | 格式 | 现状 | 是否需改后端 |
|---|---|---|---|
| 数据帧 | `id: {event_id}\nevent: {event_type}\ndata: {json}\n\n` | **缺 `id:`** | **是**（R3） |
| 心跳 | `: keep-alive\n\n`（注释帧，每 15s） | **无** | **是**（R3，可选但强烈建议） |
| 终止 | `event: done\ndata: {"task_id":..., "status":...}\n\n` | 有，但 `data` 为 `{}` 空对象 | 建议补 `status` |
| 重连间隔 | `retry: 3000\n\n` | **无**（浏览器默认 3s） | 可选 |

**`data` 负载结构（现状即契约，不新增字段）**：

```json
{
  "event_id": 123,
  "task_id": "task_20261106_101500_ab12cd34",
  "ts": "2026-11-06 10:15:03",
  "event_type": "step_started",
  "step_id": "s2",
  "status": "RUNNING",
  "detail": "执行三维牙齿分割"
}
```

> `detail` 是**纯文本**（实测 `'执行三维牙齿分割'`），**契约要求前端原样展示，不得按 JSON 解析**。

### 2.3 事件词表（以实测 12 词为准）

`task_created` / `task_started` / `task_finished` / `task_failed` / `task_confirmed` / `task_interrupted`
`step_started` / `step_succeeded` / `step_failed` / `step_skipped` / `step_needs_confirmation`
`diagnostic_write`

**契约新增（待 D-15 裁定）**：`tool_call_started` / `tool_call_finished` / `tool_call_denied` / `tool_call_timeout` / `recovery_conflict`
**前端处理规则**：**未知 `event_type` 必须忽略而非报错**（前向兼容）。

### 2.4 顺序保证

| 规则 | 规定 |
|---|---|
| 排序键 | `event_id ASC`（后端 `ORDER BY event_id ASC`，`store.py:328`） |
| 单调性 | 单连接内 `event_id` 严格递增 |
| 去重 | 前端 **必须**按 `event_id` 去重（因重连会重放） |
| 缺失 | 允许跳号（并发写入），前端**不得**因跳号报错 |
| 乱序 | 契约禁止乱序；若观察到乱序 → 前端按 `event_id` 重排后再渲染 |

### 2.5 终态与连接关闭

**终态集合**（后端现状，`app.py:558-559`）：`COMPLETED` / `FAILED` / `CANCELLED` / `INTERRUPTED`

| 动作 | 规定 |
|---|---|
| 到达终态 | 后端发 `event: done` 后 `return`（关闭连接） |
| 前端收到 `done` | **必须** `es.close()`，**不得**依赖浏览器自动重连 |
| 前端收到终态 `event_type` 但未收 `done` | 前端自行判定终态并 `close()`（双保险） |
| 任务不存在（404） | 前端显示「任务不存在」，**不重连** |

### 2.6 断线重连（关键）

| 场景 | 行为 |
|---|---|
| 网络中断 | 浏览器自动重连（默认 3s）；带 `Last-Event-ID`（需后端支持 `id:` 帧后） |
| **现状（无 `id:`）** | 重连时浏览器**不带** `Last-Event-ID` → 后端 `last=0` → **全量重放** |
| 契约要求 | 前端按 `event_id` 去重（幂等渲染）；渲染层必须支持「同一事件重复到达」 |
| **必须改后端** | 补 `id:` 帧 + 读 `Last-Event-ID` 初始化 `last`，否则长任务重连时**每次都从头发** |

### 2.7 三个已识别的协议缺陷（必须登记）

| ID | 缺陷 | 证据 | 影响 | 建议 |
|---|---|---|---|---|
| **SSE-D1** | **`limit=300` 截断** | `store.py:324-330` `ORDER BY event_id ASC LIMIT 300` | 事件 >300 的任务，第 301 条起**永不推送**；任务看似卡死 | 改为增量查询 `WHERE event_id > ? ORDER BY event_id ASC` 无 LIMIT（或游标分页） |
| **SSE-D2** | **600s 超时 < 分割 900s** | `app.py:550` vs `project_tools.py:185`（`RE0_SEG_TIMEOUT=900`） | 分割跑到 10 分钟时 SSE 主动断开；重连后全量重放（因无 `id:`） | 超时改为「无事件则断开」而非「总时长」（心跳 + 空闲超时） |
| **SSE-D3** | **404 返回 JSON 而非 SSE 帧** | `app.py:543-546` | `EventSource.onerror` 无法区分「任务不存在」与「网络故障」；前者会被无限重连 | 前端先探测任务存在性；或后端统一返回 `event: error` 帧 |

## 3. 认证与权限（指令 §五 特别检查）

### 3.1 现状：**无认证**

- `app.py` 全文件 Grep `Authorization` / `auth` / `token` / `session[` = **零命中**
- 无 Cookie、无 Bearer、无 API Key
- 服务默认监听本机（`run.py`）

### 3.2 EventSource 的能力限制（事实）

EventSource **不能**设置自定义请求头（无 `headers` 选项）。因此：

| 未来认证方式 | EventSource 兼容性 |
|---|---|
| `Authorization: Bearer` | ❌ **不兼容**（需改用 fetch + ReadableStream 或 SSE over POST） |
| Cookie（`HttpOnly; SameSite`） | ✅ **兼容**（浏览器自动携带） |
| Query 参数 token | ⚠ 兼容但**不安全**（token 进 URL/日志/Referer） |
| 握手端点换 cookie | ✅ 兼容（先 POST 换 httpOnly cookie，再连 SSE） |

### 3.3 契约结论

| 项 | 规定 |
|---|---|
| **当前** | 无认证 → **不构成阻塞**，但必须登记为安全缺口（`B005-R07`） |
| **未来引入认证时** | **必须**采用 **Cookie 方案** 或 **握手换票方案**；**禁止** query token；**禁止**为了 SSE 降低认证强度（用户指令明确要求） |
| **不得假设** | 不得假设「现在没认证所以以后也不会有」——若上线前加了 Bearer 而无 cookie 通路，SSE 会**立即失效** |

**登记风险 `B005-R07`：无认证 + SSE 无自定义头能力 → 未来加认证时 SSE 需重新设计，属架构级约束，必须在 G5/G6 前确定。**

## 4. 降级行为（SSE 不可用时）

| 场景 | 降级策略 | 状态 |
|---|---|---|
| `EventSource` 不被支持（极旧浏览器） | 回退轮询 `GET /api/tasks/{id}` 每 2s | 契约要求 |
| 连接连续失败 3 次 | 停止重连，显示「实时更新不可用，点击刷新」+ 手动刷新按钮 | 契约要求 |
| 代理不支持流式（`X-Accel-Buffering` 无效） | 前端检测 30s 无任何帧 → 降级轮询 | 契约要求 |
| 任务已完成 | 不发 SSE，直接展示终态 | 契约要求 |

**降级必须显式标注**：界面上不得把「轮询结果」伪装成「实时推送」。

## 5. 前端实施契约（供 B 线后续 R3）

| 要求 | 规定 |
|---|---|
| 唯一入口 | 在 `api_client.js` 新增 `openTaskEvents(taskId, handlers)`，返回 `{close()}` |
| 禁止散落 | 页面不得直接 `new EventSource(...)` |
| 去重 | 内部维护 `seen = new Set(event_id)`，重复事件丢弃 |
| 顺序 | 维护 `lastEventId`，收到更小 id 的事件直接丢弃 |
| 关闭 | 收到 `done` 或终态 → `close()` 且**禁止**自动重连 |
| 错误 | `onerror` 中区分 `readyState`；`CLOSED` 且非正常关闭 → 计数并降级 |
| 状态映射 | 复用 `states.js:35` `taskState()`，**但必须先修** `READY`/`WAITING_FOR_INPUT` 缺失（见 B005-02 §4） |

## 6. 契约状态与待裁定

| 项 | 状态 |
|---|---|
| 帧格式、顺序、终态、去重、重连、降级 | ✅ 可冻结 |
| `id:` 帧 + `Last-Event-ID` | ⚠ **需 R3 改后端** |
| `SSE-D1/D2/D3` 三缺陷修复 | ⚠ 需 R3 |
| 认证方案 | ⚠ 需用户裁定（D-16） |
| 5 个新增事件词 | ⚠ 需 D-15 |

| ID | 决策 |
|---|---|
| **D-16** | 认证方案：维持无认证（内网）vs Cookie vs 握手换票 |
| **D-17** | `SSE-D1` 修复方式：去 LIMIT（内存风险）vs 游标 `WHERE event_id > ?`（推荐） |
| **D-18** | `SSE-D2` 修复方式：空闲超时（推荐）vs 提高总超时到 3600s |

**`P0-R2-SSE` 保持 `OPEN / BLOCKING`；本契约只定义目标态，未改一行代码。**
