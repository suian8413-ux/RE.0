# SSE 契约

**批次**：`V5-BATCH-20261107-006`｜**开发线**：A 线
**权限**：R0 只读 + R1 文档｜**性质**：**契约冻结候选**
**状态**：`READY_FOR_USER_REVIEW`
**解决**：`D-17`（游标）、`D-18`（空闲超时）、`SSE-D1/D2/D3`

---

## 1. 现状（实测，零推测）

| # | 事实 | 位置 |
|---|---|---|
| 1 | 端点 `GET /api/tasks/<task_id>/events` | `app.py:539` |
| 2 | 返回 `mimetype="text/event-stream"` | `app.py:569` |
| 3 | **每帧只有 `event:` + `data:`，无 `id:` 行** | `app.py:554-556` |
| 4 | 循环内 `last = 0` 初始化，**每次重连从头重放** | `app.py:549` |
| 5 | `deadline = time.time() + 600`，**600s 硬超时** | `app.py:550` |
| 6 | `service.tasks.events(task_id)` 用**默认 limit=300** | `app.py:552`、`store.py:324` |
| 7 | 轮询间隔 `time.sleep(0.8)`，**无 heartbeat** | `app.py:563` |
| 8 | 结束帧 `event: done` + `return` | `app.py:560` |
| 9 | **404 返回 JSON**，不是 SSE 帧 | `app.py:545` |

### 1.1 前端现状

| 事实 | 位置 |
|---|---|
| `taskEvents()` 用 `request()` → **按 JSON 解析** | `api_client.js:67` |
| 该端点永不返回完整 JSON（流式 + 无限） | 必然 `JSON.parse` 失败或 600s 后报错 |

**结论**：前端当前的 `taskEvents` **从来不可能成功**。它不是一个"待优化"的实现，是一个**从未工作过**的实现。

---

## 2. 三个缺陷与修复方式

### 2.1 `SSE-D1`：`LIMIT 300` 截断 → 游标查询（`D-17` 采纳）

**缺陷**：`service.tasks.events(task_id)` 默认 `limit=300`（`store.py:324`）。当任务产生超过 300 条事件时：

```
事件总数 500 → 每次轮询只取最新? 不，是取 LIMIT 300（按 event_id 升序的前 300 条）
            → 第 301~500 条永远取不到
            → 但循环内 `last` 已推到第 300 条的 id
            → 后续轮询仍是 `LIMIT 300` → 依然只返回前 300 条 → 全部被 `<= last` 跳过
            → 连接空转到 600s 超时
```

**实测支持**：生产库单任务最多事件数需查（见 §7）。当前 `step_started` 135 + `step_succeeded` 93 = 228 条已接近 300。

**修复**：改为游标查询 `WHERE task_id=? AND event_id > ? ORDER BY event_id LIMIT ?`。

| 方案 | 评价 |
|---|---|
| 去 LIMIT（`LIMIT -1`） | ❌ 万级事件时一次性载入内存，且每次轮询重复载入 |
| **游标 `after_id`** | ✅ 每次只取增量；`LIMIT` 保留作为单批上限（防突发） |

### 2.2 `SSE-D2`：600s 硬超时 → 空闲超时 + heartbeat（`D-18` 采纳）

**缺陷**：`deadline = now + 600`（`app.py:550`）。实测分割任务 **900s 上限**（G1 验收清单已记录），因此：

```
任务跑到 600s → 连接被服务端主动关闭
              → 浏览器 EventSource 自动重连
              → 但 `last=0`（事实 4）→ 重放全部事件
              → 前端状态回退
```

**修复**：改为**空闲超时**。

| 参数 | 值 | 理由 |
|---|---|---|
| `IDLE_TIMEOUT` | **90s** | 任务真正卡死时 90s 无事件即判定空闲；正常任务 0.8s 轮询必有新事件或 heartbeat |
| `HEARTBEAT_INTERVAL` | **15s** | 远小于常见中间层 60s 空闲断连阈值 |
| 总时长 | **不限**（`while True`） | 长任务不该被时长限制；由空闲超时与 `done` 帧控制退出 |

**为什么不用"提高到 3600s"**：那只是把问题推后。若任务真跑 4000s，问题重现。且长连接无限累积，`threaded=True` 下每个连接占一个线程。

### 2.3 `SSE-D3`：404 返回 JSON → 统一 SSE 错误帧

**缺陷**：`app.py:545` 在任务不存在时 `return jsonify({...}), 404`。前端若用 `EventSource`，收到非 `text/event-stream` 响应会触发 `onerror`，**无法区分「任务不存在」与「网络断开」**。

**修复**：保持 HTTP 404，但**响应体为 SSE 帧**：

```
event: error
data: {"ok":false,"error_code":"TASK_NOT_FOUND","message":"任务不存在"}

```

**注意**：HTTP 状态码仍是 404（语义正确），只是 body 格式统一。这样前端 `onerror` 后可以读 `es.readyState` 并配合一次 `GET /api/tasks/<id>` 判断，或者更简单——统一用 `fetch` 流（见 §4）。

---

## 3. 契约定义

### 3.1 端点

```
GET /api/tasks/<task_id>/events
```

### 3.2 请求参数

| 名称 | 位置 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| `task_id` | path | string | ✅ | |
| `last_event_id` | query | int | ⬜ | 起始游标，默认 `0`。**为绕开 `EventSource` 不能设自定义头的限制而设** |
| `Last-Event-ID` | header | int | ⬜ | 浏览器自动重连时携带。**优先级高于 query** |

**游标解析顺序**：`Last-Event-ID` 头 → `last_event_id` 查询参数 → `0`。非整数或负数一律按 `0` 处理（**不报错**，避免因脏值断流）。

### 3.3 响应头

```
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache
Connection: keep-alive
X-Accel-Buffering: no
```

### 3.4 帧格式（**必须**含 `id:`）

```
id: 417
event: task_started
data: {"event_id":417,"task_id":"task_...","ts":"2026-11-05 08:48:26","event_type":"task_started","step_id":"","status":"RUNNING","detail":""}

```

**规则**：

| 规则 | 说明 |
|---|---|
| `id:` 必须等于 `data.event_id` | 两者不一致视为违约 |
| `event:` 必须等于 `data.event_type` | 违约即为契约破坏 |
| `data:` 必须是**单行 JSON** | 含换行会破坏 SSE 帧结构（`ensure_ascii=False` 时中文安全，但 `detail` 若含 `\n` 需 JSON 转义——`json.dumps` 默认已转义） |
| 帧间以空行分隔 | `\n\n` |

### 3.5 事件类型

`event:` 字段取值为现有 12 个物理事件词之一（见 `06_character/character_state_model.md` §3.2）：

```
task_created  task_confirmed  task_started  step_started  step_succeeded
step_skipped  step_needs_confirmation  step_failed  task_finished
task_failed   task_interrupted  diagnostic_write
```

**新增事件词必须同时更新**：本契约 §3.5、`character_state_model.md` §5.2 投影表、前端 `EVENT_TYPES` 常量数组。

### 3.6 特殊帧

| 帧 | 格式 | 语义 |
|---|---|---|
| **心跳** | `: ping\n\n` | 注释帧，`EventSource` 不触发事件，仅保活 |
| **正常结束** | `event: done\ndata: {"final_status":"COMPLETED"}\n\n` | 任务到达终态，服务端 `return` |
| **空闲超时** | `: timeout\n\n` | 90s 无新事件，服务端主动关闭（注释帧，避免前端误判为错误） |
| **错误** | `event: error\ndata: {"ok":false,"error_code":"...","message":"..."}\n\n` | 见 §3.7 |

### 3.7 错误码

| `error_code` | HTTP | 触发 |
|---|---|---|
| `TASK_NOT_FOUND` | 404 | `service.payload()` 抛 `KeyError` |
| `SERVICE_UNAVAILABLE` | 503 | `_get_task_service()` 失败 |
| `INTERNAL_ERROR` | 500 | 流内未捕获异常 |

**所有错误均以 SSE 帧返回**（`SSE-D3` 修复）。

---

## 4. 前端消费契约

### 4.1 选择：原生 `EventSource` + 查询参数游标

| 方案 | 可行 | 说明 |
|---|---|---|
| **原生 `EventSource` + `?last_event_id=`** | ✅ **推荐** | 少量代码；浏览器自动重连带 `Last-Event-ID` 头，服务端两路都支持 |
| 原生 `EventSource` 仅靠 header | ⚠️ | 首次连接无法指定游标（只能从头） |
| `fetch` + `ReadableStream` 手写解析 | ✅ | 可带自定义头（未来认证需要），但需自己实现重连/去重/解析 |

**`D-16`（认证）会改变这个选择**：若最终选"握手换票 + Cookie"，`EventSource` 可工作；若选"Bearer 头"，则必须用 `fetch` 流。

**因此本契约两条路都要能走通**，具体选择待 `D-16` 裁定。

### 4.2 最小实现

```javascript
export function subscribeTaskEvents(taskId, onEvent, onDone, onError) {
  let lastId = 0;
  const es = new EventSource(
    `/api/tasks/${encodeURIComponent(taskId)}/events?last_event_id=${lastId}`
  );

  const EVENTS = ["task_created","task_confirmed","task_started","step_started",
                  "step_succeeded","step_skipped","step_needs_confirmation",
                  "step_failed","task_finished","task_failed","task_interrupted",
                  "diagnostic_write"];

  EVENTS.forEach(name => {
    es.addEventListener(name, (e) => {
      const ev = JSON.parse(e.data);
      if (ev.event_id <= lastId) return;   // 去重（重连重放时生效）
      lastId = ev.event_id;
      onEvent(ev);
    });
  });

  es.addEventListener("done", (e) => { es.close(); onDone(JSON.parse(e.data)); });
  es.addEventListener("error", (e) => { /* 见 §4.3 */ });
  es.onerror = () => { /* 浏览器会自动重连，只在 readyState===CLOSED 时上报 */ };

  return () => es.close();
}
```

### 4.3 `error` 的两义性

`event: error` 帧 与 `es.onerror` 是**两个不同的东西**：

| | 触发 | 含义 |
|---|---|---|
| `addEventListener("error", ...)` | 服务端发 `event: error` | **业务错误**（任务不存在等） |
| `es.onerror` | 网络故障 / 连接关闭 | **传输错误** |

**两者都会触发 `es.onerror` 吗？** 不会。服务端发 `event: error` 帧时，若 `event:` 名为 `error`，浏览器**会**触发 `onerror` 回调（因为 `error` 是保留事件名）。

**这是 SSE 的一个陷阱**：用 `error` 作为自定义 `event:` 名会与传输错误混淆。

**修正**：错误帧的 `event:` 名改为 **`stream_error`**：

```
event: stream_error
data: {"ok":false,"error_code":"TASK_NOT_FOUND","message":"任务不存在"}

```

然后在 `es.onerror` 里区分：

```javascript
es.onerror = () => {
  if (es.readyState === EventSource.CLOSED) onError({ kind: "closed" });
  else onError({ kind: "reconnecting" });   // 浏览器自动重连中
};
```

> **`SSE-D3` 的修复方式因此细化为：错误帧用 `stream_error`，不用 `error`。** 这是一个只有实际写过 SSE 客户端才会发现的细节，必须写进契约。

---

## 5. 服务端实现骨架（R3 时使用，本批次不写）

```python
IDLE_TIMEOUT = 90
HEARTBEAT_INTERVAL = 15
POLL_INTERVAL = 0.8
BATCH_LIMIT = 200          # 单批上限，防突发
TERMINAL = ("COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED")

@app.route("/api/tasks/<task_id>/events")
def api_task_events(task_id: str):
    service = _get_task_service()
    try:
        service.payload(task_id)
    except KeyError:
        return _sse_frame("stream_error",
                          {"ok": False, "error_code": "TASK_NOT_FOUND",
                           "message": "任务不存在"}, status=404)

    cursor = _parse_cursor(request)      # header 优先，query 次之

    def _gen():
        last = cursor
        last_activity = time.time()
        last_ping = 0.0
        while True:
            now = time.time()
            if now - last_activity > IDLE_TIMEOUT:
                yield ": timeout\n\n"
                return

            batch = service.tasks.events(task_id, after_id=last, limit=BATCH_LIMIT)
            for ev in batch:
                last = ev["event_id"]
                last_activity = now
                yield (f"id: {last}\n"
                       f"event: {ev['event_type']}\n"
                       f"data: {json.dumps(ev, ensure_ascii=False)}\n\n")

            task = service.tasks.get(task_id)
            if task and task["status"] in TERMINAL:
                yield ("event: done\n"
                       f"data: {json.dumps({'final_status': task['status']})}\n\n")
                return

            if now - last_ping >= HEARTBEAT_INTERVAL:
                yield ": ping\n\n"
                last_ping = now

            time.sleep(POLL_INTERVAL)

    return Response(stream_with_context(_gen()),
                    mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache",
                             "Connection": "keep-alive",
                             "X-Accel-Buffering": "no"})
```

### 5.1 依赖的 `store.py` 改动

```python
def events(self, task_id: str, limit: int = 300, after_id: int | None = None):
    sql = "SELECT * FROM task_events WHERE task_id=?"
    args = [task_id]
    if after_id is not None:
        sql += " AND event_id > ?"
        args.append(after_id)
    sql += " ORDER BY event_id ASC LIMIT ?"
    args.append(limit)
    ...
```

**向后兼容**：不传 `after_id` 时行为与现有一致。

### 5.2 改动清单

| 文件 | 改动 | 行数估计 |
|---|---|---|
| `src/server/app.py` | 重写 `api_task_events`（§5） | ~40 行替换 |
| `src/agent/context/store.py` | `events()` 加 `after_id` 参数 | ~6 行 |
| `src/ui/v5/js/api_client.js` | 删除或重写 `taskEvents()` | ~5 行 |
| 新增前端 SSE 客户端 | 见 §4.2 | ~50 行 |

**4 处改动，其中 2 处是新增函数级替换，不动其它逻辑。**

---

## 6. `D-16` 认证方案（不代决，只列事实）

| 方案 | `EventSource` 可用 | 改动量 | 风险 |
|---|---|---|---|
| **A. 维持无认证**（内网） | ✅ | 0 | 任何人可读任务事件 |
| **B. Cookie** | ✅（同源自动携带） | 需登录端点 + 中间件 | CSRF（需 SameSite） |
| **C. 握手换票**（先 POST 换短期 token，再 `?ticket=`） | ✅ | 中等 | ticket 泄漏在 URL/日志 |
| **D. Bearer 头** | ❌ **`EventSource` 不支持** | 必须改 `fetch` 流 | 前端复杂度上升 |

**A 线意见**：本批次不裁定。但明确一点——**若选 D，则 §4.2 的实现必须整体改写为 `fetch` + `ReadableStream`**，工作量从 50 行增到约 150 行（需手写 SSE 解析、重连、去重）。这个代价应在裁定时知情。

---

## 7. 需要实测确认的两项

| # | 待确认 | 方法 |
|---|---|---|
| 1 | 单任务最大事件数是否已超 300 | `SELECT task_id, COUNT(*) FROM task_events GROUP BY task_id ORDER BY 2 DESC LIMIT 5` |
| 2 | 是否有任务运行超过 600s | `SELECT task_id, MIN(ts), MAX(ts) FROM task_events GROUP BY task_id` 求时长 |

**这两项决定 `SSE-D1`/`SSE-D2` 是"理论缺陷"还是"已发生的实际故障"。** 本批次只读查询，见 §7.1。

### 7.1 实测结果

见本批次 `01_preflight/preflight_report.md` §4「SSE 缺陷的实际影响面」。**若最大事件数 > 300 或存在 > 600s 的任务，则两个缺陷已真实发生，等级应上调为 P1。**

---

## 8. 验收用例（设计，`NOT_RUN`）

| # | 用例 | 期望 |
|---|---|---|
| S01 | 正常任务，订阅到结束 | 收到 `task_created`...`task_finished` + `done` |
| S02 | 每帧含 `id:` 且等于 `data.event_id` | 全部通过 |
| S03 | `?last_event_id=100` | 首帧 `event_id > 100` |
| S04 | `Last-Event-ID: 100` 头 | 优先级高于 query |
| S05 | `last_event_id=abc` | 按 0 处理，**不报错** |
| S06 | 任务不存在 | HTTP 404 + `event: stream_error` |
| S07 | 任务事件 > 300 条 | **全部收到**，无截断 |
| S08 | 客户端断开 90s 内重连 | 从 `Last-Event-ID` 续传，**无重复** |
| S09 | 90s 无新事件 | 收到 `: timeout` 后关闭 |
| S10 | 空闲 30s | 收到至少 2 次 `: ping` |
| S11 | 前端重复帧 | `event_id <= lastId` 被丢弃 |
| S12 | 断开后重连 | 状态**不回退**（依赖 S08） |

**S07 与 S12 是 `SSE-D1`/`SSE-D2` 的回归用例，必须与修复同批上线。**

---

## 9. 状态

| 项 | 值 |
|---|---|
| 契约状态 | `READY_FOR_USER_REVIEW` |
| 已修改代码 | **0** |
| 已执行用例 | **0**（12 条全 `NOT_RUN`） |
| 解决 | `D-17`（游标）、`D-18`（空闲超时）、`SSE-D3`（`stream_error`） |
| 未解决 | `D-16`（认证）——需裁定 |
| 需 R3 | 是（4 处改动） |
| 新增发现 | **`error` 作为 SSE 事件名会与传输错误混淆** → 改用 `stream_error` |
