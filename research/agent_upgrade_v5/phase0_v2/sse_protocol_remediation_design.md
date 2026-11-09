# SSE 协议冲突专项修复设计（P0-R2 阻断项）

**批次**：`V5-BATCH-20261106-002`　**依据**：G0 审查决策 §三第 4 条、末段
**状态**：**BLOCKING** —— 关闭前，依赖任务事件流的功能验收状态不得高于 `TESTING`

---

## 一、冲突事实（四方核对）

| 方 | 声明 / 实现 | 位置 |
|---|---|---|
| 冻结契约 A | §6:88「**明确不引入 SSE/WebSocket**（A0 决策延续；SSE 作为 Phase 3+ 优化项单独评估）」 | `a1u3_contracts/A1U3_api_contract_final.md:88` |
| 冻结契约 A | §2:29 把 `GET /api/tasks/<id>/events` 列为「**已有，零改动**」的「时间线（event_id ASC，游标增量）」 | 同文件 `:29` |
| 真实后端 | 该端点是 **SSE 流**：`Response(stream_with_context(_stream()), mimetype="text/event-stream")`，`event: <event_type>` + `data: JSON` 帧，`event: done` 终止；0.8s 轮询 `service.tasks.events(task_id)`；600s 超时；`?limit=` 参数**后端未读取** | `src/server/app.py:539-569` |
| 真实前端 | `api.taskEvents(taskId, limit=300)` → `request('GET', ...)` → `resp.json()` → 期望普通 JSON；超时 15s（`DEFAULT_TIMEOUT`）会被 SSE 长连接**必然触发**；返回非 JSON 时 `data=null`，`resp.ok` 时不抛错，静默返回 `null` | `src/ui/v5/js/api_client.js:5,23,67` |
| 旧前端 | `teeth_viewer_web.html` 用 900ms 轮询 `GET /api/tasks/<id>`，**全文件 0 命中 `EventSource`**，从未消费该 SSE 端点 | `phase0_frontend_interaction_inventory.md` §3 链路 2 |
| 契约 B | §6 轮询协议要求 V5 用差异化周期 2s/30s/900ms，并明确「poller.js 统一管理」——但 `poller.js` **文件不存在**（实际轮询在 `store.js:32-76`） | 契约 `:76-86`；`a1u3_impl/A1U3_implementation_task_board.md:27` |

**核心矛盾**：契约在同一文件内既说「不引入 SSE」，又把一个真实 SSE 端点列为「已有、零改动」；前端按「轮询 + JSON」实现，与后端的流式协议不兼容。**这是一个真实存在但从未被任何测试捕获的断裂链路**（`tests/` 全量 Grep 无 `/api/tasks/<id>/events` HTTP 测试）。

---

## 二、影响面

| 影响 | 说明 |
|---|---|
| 功能 | 新 UI 任务事件时间线、实时进度推送、任务终态感知目前**不可用**（`api.taskEvents()` 恒返回 `null` 或超时） |
| 现有可用路径 | `WB:441-453` 的 2s 轮询 `GET /api/tasks/<id>` 是**当前真实可用**的任务状态来源，不依赖 SSE；旧页 900ms 轮询同理 |
| 风险 | 若某页面调用 `api.taskEvents()`，15s 超时后会抛 `TIMEOUT`（`api_client.js:31`），且 SSE 连接仍在服务端占用 600s（资源泄漏） |
| 契约 | `A1U3_api_contract_final.md:88` 与 `:29` 自相矛盾；冻结版契约不可直接作为后续目标行为权威 |
| 门禁 | G7（动态工作流与异常恢复验收）必须包含事件流正确性 → 列为阻断项 |

---

## 三、方案对比（**不创建空壳接口**）

| 方案 | 做法 | 优点 | 缺点 | 结论 |
|---|---|---|---|---|
| **A. 废弃 SSE，后端改 JSON** | 把 `/api/tasks/<id>/events` 改为返回 `{code:0,events:[...]}` 一次性 JSON，支持 `?after_event_id=` 游标；前端保持 `resp.json()` | 与契约 §6「不引入 SSE」一致；前端零改动；符合现有轮询纪律 | **改动既有 24 条路由之一的行为**，违反 A0 §一:10「不修改既有 24 条路由行为」红线；旧版若有 SSE 消费者会破坏（已确认旧页 0 消费，但仍是契约变更） | ❌ 不推荐 |
| **B. 对齐实现：SSE 为权威，前端改 EventSource** | 保留后端 SSE 零改动；前端 `api.taskEvents()` 改用 `EventSource`，按 `event:` 帧解析；契约 §6:88 与 §2:29 修订为「既有 SSE 端点，V5 以事件流消费」 | 既有路由零改动（符合 A0 红线）；消除 600s 长连接与 JSON 解析冲突；为 G7 动态工作流提供真实事件流 | 契约需修订；`poller.js` 统一管理与 SSE 并存需设计生命周期；EventSource 不支持自定义 header/POST，需处理重连与 `Last-Event-ID` | ✅ **推荐** |
| **C. 双协议并存（内容协商）** | 后端按 `Accept: text/event-stream` vs `application/json` 分流 | 兼容最灵活 | 同样改动既有路由；增加两条分支的测试面；易再次产生契约歧义 | ❌ 不推荐 |
| **D. 保持现状，仅禁用前端调用** | 删除/停用 `api.taskEvents()`，继续用 `GET /api/tasks/<id>` 轮询 | 零改动、零风险 | 未修复冲突，契约矛盾仍在；G7 事件流需求无法满足；属掩盖问题 | ❌ 违反指令「不得把未知项伪装成已完成」 |

**推荐方案 B**，但**最终选择属用户决策**（D-05）。以下按 B 展开设计，A/C 的关键差异在 §六给出。

---

## 四、方案 B 修复设计

### 4.1 后端（**零改动**，仅文档化既有行为）

`src/server/app.py:539-569` 的现状即为契约事实，需在修订契约中如实写明：

| 项 | 真实行为 | 契约应写 |
|---|---|---|
| Content-Type | `text/event-stream`；`Cache-Control: no-cache`；`X-Accel-Buffering: no` | 明确 |
| 帧格式 | `event: <event_type>\ndata: <json>\n\n`；`event: done\ndata: {}\n\n` 终止 | 明确 |
| 首次行为 | `last=0`，推送该任务**全部**历史事件（不按 `?limit=` 截断，参数被忽略） | 明确「不支持 limit，使用 `after_event_id` 需前端自行去重」 |
| 终止条件 | 任务进入 `COMPLETED/FAILED/CANCELLED/INTERRUPTED` 或 600s 超时 | 明确 |
| 心跳/断线 | 无心跳帧；0.8s 内部轮询；无 `retry:` 帧、无 `id:` 帧 | 明确「前端需自行实现指数退避重连」 |
| 404 | 任务不存在时返回 `{"code":1,"msg":"任务不存在"}, 404`（**非 V5 envelope**） | 明确错误结构差异 |
| 性能 | 每个连接占用一个 Flask 线程 600s；`service.tasks.events()` 每 0.8s 查库 | 明确并发上限建议 |

### 4.2 前端（`src/ui/v5/js/api_client.js`，B 线文件所有权）

新增独立的 `taskEventStream(taskId, handlers)`，**不复用 `request()`**（`request()` 的 `resp.json()` 与 15s 超时是冲突根源）：

```text
taskEventStream(taskId, { onEvent, onDone, onError })
  → new EventSource('/api/tasks/<id>/events')
  → addEventListener('<event_type>', e => onEvent(JSON.parse(e.data)))
     // 事件类型词表见 phase0_task_data_audit.md §3：
     // task_created / task_confirmed / task_started / task_finished / task_failed /
     // task_cancelled / cancel_requested / task_interrupted / step_* / plan_created / plan_revised
  → addEventListener('done', () => { close(); onDone(); })
  → onerror: close() → 指数退避重连（1s→2s→4s→…→30s 上限）
             → 重连时用 GET /api/tasks/<id> 拉取全量状态做一次对账
             → UI 提示「连接中断，自动重试中」（契约 §6:83）
  → 返回 { close() }，由页面生命周期/poller 统一销毁
```

**生命周期约束**（契约 §6:85-86）：
- 页面离开/切换任务时必须 `close()`，防止多流并存
- `document.hidden` 时暂停；恢复后强制全量拉取一次（`api.task(taskId)`）
- 与现有 `store.js` 的 2s 轮询 `GET /api/tasks/<id>` 的关系：**SSE 负责事件时间线，轮询负责状态与三元组变更检测**，职责不重叠；若启用 SSE，轮询周期可降至契约 §6 的差异化周期，但**状态查询不可完全移除**（SSE 断线期间需兜底）
- `api.clientMsgId`/`AbortController` 继续用于 `POST /api/v5/chat`，与 SSE 无关

### 4.3 契约修订（`A1U3_api_contract_final.md` → v2.1，待用户冻结）

| 条款 | 修订 |
|---|---|
| §2:29 | 改为「`/api/tasks/<id>/events`：已有 **SSE 事件流**，零改动；帧格式/终止/错误结构见附录；`?limit=` 不支持」 |
| §6:88 | 删除「明确不引入 SSE/WebSocket」，改为「既有 SSE 端点为 V4.3.1 遗留能力，V5 以 EventSource 消费；**不新增** WebSocket；其余状态查询仍走差异化轮询」 |
| §6:85 | `poller.js` 改为「`store.js` 统一管理轮询与 SSE 生命周期（poller.js 不存在，属文档笔误）」 |
| §5 错误码 | 补充该端点 404 使用 `{code:1,msg}` 旧 envelope 的例外说明 |
| §7 冻结 | 记录本次修订原因（实现事实与契约冲突）、影响面、兼容方案、版本递增 |

### 4.4 测试（D 线，关闭阻断项的验收证据）

| # | 用例 | 预期 | 方法 |
|---|---|---|---|
| T1 | 正常请求 `Accept: text/event-stream` | 收到 `event: task_created` 等帧 + 终态 `event: done` | Flask `test_client()` 流式读取 |
| T2 | 事件顺序 | `event_id` 严格递增，无重复 | 断言 |
| T3 | 任务不存在 | 404 `{code:1,msg:"任务不存在"}` | HTTP |
| T4 | 终态推送 | 任务进入 4 个终态之一后 `done` 且连接关闭 | 隔离 DB 造任务 |
| T5 | `?limit=300` | 明确被忽略；契约如实说明，不谎称支持 | HTTP |
| T6 | 前端 `EventSource` 解析 | 每帧正确 JSON.parse、类型分派到 `onEvent` | 浏览器/MockEventSource |
| T7 | 断线重连 | 指数退避 + 全量对账 + UI 提示 | 浏览器注入 onerror |
| T8 | 页面离开/任务切换 | `close()` 被调用，无残留连接 | 浏览器连接计数 |
| T9 | 并发 | N 个流并存时无状态串扰 | 集成测试 |
| T10 | 旧前端回归 | `teeth_viewer_web.html` 900ms 轮询不受影响（该页不消费 SSE） | 浏览器回归 |
| T11 | 契约一致性 | 修订版契约 §2:29 与 §6:88 无矛盾 | 文档交叉核对 |

**关闭条件**：T1~T11 全部通过 + 修订契约经用户冻结 + 风险登记 P0-R2 SSE 子项标 CLOSED。

---

## 五、阻断规则（指令 §三末段落地）

| 规则 | 内容 |
|---|---|
| BR-1 | SSE 冲突关闭前，任何使用 `api.taskEvents()`、任务事件时间线、实时进度推送的功能，验收状态**不得高于 `TESTING`**，不得标 `IMPLEMENTED`/`ACCEPTED` |
| BR-2 | G7 门禁通过条件明确包含「SSE 协议冲突阻断项已关闭」（`gate_g0_g8_definition.md`） |
| BR-3 | 不得以「禁用前端调用」或「删除该方法」方式关闭本项（方案 D 被否决） |
| BR-4 | 修复不得改动 `src/server/app.py` 既有 24 条路由行为（A0 §一红线）；若最终选方案 A/C，须单独申请契约红线豁免 |
| BR-5 | 修复后必须补 HTTP 层测试（当前 0 覆盖），并写入 `progress/test_evidence_index.md` |

---

## 六、若用户选方案 A/C 的差异要点

| 项 | 方案 A（后端改 JSON） | 方案 C（内容协商） |
|---|---|---|
| 改动文件 | `src/server/app.py:539-569`（既有路由） | 同左 |
| 红线 | 违反 A0 §一:10，需**用户单独授权** | 同左 |
| 旧消费者影响 | 已确证旧页 0 消费，但契约上仍是行为变更 | 保留 SSE 分支，旧行为不变 |
| 前端 | 零改动（`resp.json()` 可用） | 需按 Accept 分流 |
| 测试面 | T1~T11 中 T1/T4/T6/T7/T8 改写 | 两套协议全测，工作量最大 |
| 门禁 | 仍需 T1~T11 等价证据 | 同左 |

---

## 七、遗留 UNKNOWN

1. 生产环境中是否曾有外部消费者使用该 SSE 端点 → UNKNOWN（旧页 0 消费，但无访问日志佐证）
2. 600s 超时对 Flask 线程池的实际并发影响 → UNKNOWN（未做压力测试）
3. `service.tasks.events()` 在 `event_id` 并发写入时的游标语义 → UNKNOWN
4. `store.js:64` 的 `schedule(p._key || p)` 传对象作 key 是否影响页面隐藏恢复重调度 → UNKNOWN（静态推断）
