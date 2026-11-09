# D-16 认证方案决策材料

**批次：** `V5-BATCH-20261107-006` 第二轮
**权限：** R0（只读核查）
**决策状态：** `REQUIRES_USER_DECISION`

---

## 0. 一句话

> **现状是"零认证"。所以"复用现有 Cookie 认证"这条路不存在——不是"不好用"，是"没有"。**
> **而 SSE 用 `EventSource` 还是 `fetch` 流，不该由"现在有没有 token"决定，该由"将来要不要 token"决定。结论：用 fetch 流，一次性选对。**

---

## 1. 认证现状实测（零认证）

### 1.1 静态检索（全空）

| 检索项 | 结果 |
|---|---|
| `before_request` / `after_request` 钩子 | **0 处** |
| `Authorization` 头读取 | **0 处** |
| `login` / `auth` / `session[` 逻辑 | **0 处** |
| Cookie 读写 | **0 处** |
| `API_KEY` / `SECRET` 校验 | **0 处** |

**`src/server/app.py` 与 `src/server/v5_agent_api.py` 全部端点（24 个 `@app.route` + 7 个 `/api/v5/*`）均为公开可访问。**

### 1.2 这意味着什么

| 结论 | 说明 |
|---|---|
| 当前**任何人**访问 `http://<host>:8000/api/tasks` 可列出全部任务 | 无鉴权 |
| 当前**任何人**可 `POST /api/v5/chat` 触发 Agent | 无鉴权 |
| 当前**任何人**可 `POST /api/tasks/<id>/cancel` 取消任务 | 无鉴权 |
| 当前**任何人**可上传文件到 `data/processed/v5_uploads/` | 无鉴权（唯一约束是扩展名白名单 `.obj/.stl/.ply`） |

**这是既有事实（`B005-R07`），不是本轮引入。** 但它是 D-16 决策的**唯一正确起点**。

---

## 2. D-16 的两条路径，逐一评估

### 2.1 路径 A：复用现有 Cookie 认证

**评估：不可行。**

| 前提 | 实际 |
|---|---|
| 存在登录端点 | ❌ 无 |
| 存在 session 中间件 | ❌ 无 |
| 存在 cookie 签发/校验 | ❌ 无 |
| 存在用户表 | ❌ 无（`conversations` 表是会话-文件映射，无用户概念） |

**"复用"的前提是"存在"。不存在，所以无从复用。**

**除非**：新建一套 Cookie 认证（登录页 + session + 用户存储）—— 那是**比 SSE 本身大得多的工程**，且需要用户体系设计（多用户？单用户本地？局域网共享？），**不应塞进 SSE 阶段**。

### 2.2 路径 B：Bearer Token

**评估：技术上正确，但需要先回答"谁来签发"。**

| 子问题 | 现状 | 影响 |
|---|---|---|
| Token 从哪来 | 无签发机制 | 需配置项（如 `RE0_API_TOKEN` 环境变量）或独立登录 |
| 单用户还是多用户 | 当前单机单用户使用 | 单 token 足够 |
| Token 存哪（前端） | 无存储层 | localStorage / sessionStorage / 内存 |
| 是否需过期/刷新 | 无 | 第一版可长期有效 |

**最小可行方案**：单一静态 token，从环境变量读，前端首次输入后存 `sessionStorage`，所有请求带 `Authorization: Bearer <token>`。

**代价**：需新增 `before_request` 钩子（改 `app.py`）+ 前端加登录态（改 `api_client.js`）。**这是 R3 之外的独立工程。**

---

## 3. 关键技术约束：`api_client.js` 的超时机制与流式消费冲突

**这是本轮最有价值的发现，它决定了 SSE 的实现方式。**

### 3.1 现状

`api_client.js:4`：

```js
const DEFAULT_TIMEOUT = 15000;   // 15 秒
```

`request()` 内（`:12-13`）：

```js
const controller = new AbortController();
const timer = setTimeout(() => controller.abort(), timeout);
```

### 3.2 对 SSE 端点的实际后果

前端 `taskEvents()`（`api_client.js:67`）：

```js
taskEvents(taskId, limit = 300) {
  return request('GET', `/api/tasks/${taskId}/events`, { params: { limit } });
}
```

**执行链条**：

1. `fetch` 到 SSE 端点，服务端返回 `text/event-stream` 并**保持连接**（最长 600s）
2. **`setTimeout` 在 15s 触发 `controller.abort()`**
3. `fetch` 抛 `AbortError`
4. 被 `catch` 捕获 → 抛 `{ code: 'TIMEOUT', retriable: true }`
5. **即使没超时**：`await resp.json()`（`:26`）对 `text/event-stream` **解析失败** → 被内层 `catch` 吞掉 → `data = null`
6. `resp.ok === true` → **返回 `null`**

**所以当前 `taskEvents()` 的行为是：15 秒后必然报 `TIMEOUT`，或者（若在 15s 内流结束）返回 `null`。**

> **结论：前端从未成功消费过 SSE。不是"用错了 API"，是"这个函数在当前实现下不存在成功路径"。**

### 3.3 这个约束对方案选择的影响

| 方案 | 与 `request()` 的兼容性 |
|---|---|
| **`EventSource`** | 不用 `fetch`，**天然绕开 15s 超时**。但：无法加 `Authorization` 头 |
| **`fetch` 流** | 需**新增一个不走 `request()` 的专用函数**（去掉 timeout + 改 `.body.getReader()`） |

**两者都必须改前端代码。** 不存在"零改动"选项。

---

## 4. 建议方案

### 4.1 结论

| 项 | 建议 | 理由 |
|---|---|---|
| **SSE 客户端实现** | **`fetch` 流 + `ReadableStream` 手动解析** | ① 未来加 token 无需重写 ② 可带自定义头 ③ 与 `request()` 的错误归一化风格一致 ④ 可精确控制重连 |
| **是否现在引入认证** | **否**（`DEFERRED`） | 认证是独立工程，不应阻塞 SSE 契约落地 |
| **是否预留注入点** | **是** | `streamRequest()` 签名预留 `headers` 参数 |
| **是否用 `EventSource`** | **否** | 无法加头，将来改造等于重写 |

### 4.2 与用户 §7.2 的对照

用户要求「如果最终采用 Bearer Token：使用 fetch 流式消费、Authorization 放请求头、使用 AbortController、实现 Last-Event-ID、实现断线重连、实现事件去重；不允许把 Token 放在 URL 查询参数中」。

**本建议完全满足，且额外说明**：

| 用户要求 | 本方案 |
|---|---|
| fetch 流式消费 | ✅ |
| Authorization 放头 | ✅（预留，暂不启用） |
| AbortController | ✅（**必须自建，不能用 `request()` 的 15s 超时**） |
| Last-Event-ID | ✅（自定义头，`fetch` 支持） |
| 断线重连 | ✅（指数退避，手动控制） |
| 事件去重 | ✅（前端 `Set<eventId>` + 后端游标双保险） |
| 不把 Token 放 URL | ✅（明确禁止） |

### 4.3 一个必须提前说清的取舍

**`fetch` 流比 `EventSource` 多的代码量**：

| 项 | EventSource | fetch 流 |
|---|---|---|
| 建连 | 1 行 | ~10 行 |
| 解析 SSE 帧（`event:`/`data:`/`id:`） | 浏览器内置 | **需手写 ~40 行** |
| 重连 | 浏览器自动 | **需手写退避 ~20 行** |
| 加认证头 | ❌ 不支持 | ✅ |
| 总代码量 | ~10 行 | **~70 行** |

**多 60 行，换"将来加 token 不用重写"。** 这是**现在付还是以后付**的选择，不是"简单 vs 复杂"。

**建议现在付**，因为：SSE 契约要一次冻结，重写成本远高于 60 行。

---

## 5. 四层地址分离（承 `B005R_02` 要求）

用户要求明确区分四个地址，不能混为一谈。

| 层 | 当前值 | 来源 | 是否可配置 |
|---|---|---|---|
| ① **浏览器入口** | `http://localhost:8000/v5/pages/workbench.html` | `run.py:77-79`，`RE0_ENTRY_URL` 可覆盖 | ✅ 可配置 |
| ② **HTTP 监听** | `0.0.0.0:8000` | `run.py:74` `PORT = 8000` **硬编码** + `:200` `host="0.0.0.0"` | ❌ **不可配置** |
| ③ **API 基址** | `window.location.origin` | `api_client.js:10` `new URL(path, window.location.origin)` | ✅ 自动跟随页面 |
| ④ **SSE 基址** | 同 ③ + `/api/tasks/<id>/events` | `api_client.js:67` | ✅ 自动跟随 |

### 5.1 四层的关系

```
② 监听 0.0.0.0:8000
    ↓ 决定
① 入口 http://localhost:8000/v5/...   （RE0_ENTRY_URL 只改这一层）
    ↓ 页面加载后
③ API  window.location.origin          （自动 = ① 的 origin）
④ SSE  window.location.origin + 路径   （自动 = ③）
```

**关键**：**③④ 是派生量，不是独立配置。** 所以：

- 改 ① 的端口而 ② 不变 → 浏览器打开一个没人监听的端口（**这正是 `RE0_ENTRY_URL=http://localhost:8031` 会造成的后果**）
- 只要 ② 改对，①③④ 全部自动正确（若 ① 用相对路径或默认值）

### 5.2 对 G1 和 R3 的直接影响

| 场景 | 需要改什么 |
|---|---|
| G1 在 8031 跑 | **不改 ①**（`RE0_ENTRY_URL` 保持默认），直接在命令里 `app.run(port=8031)`；浏览器手动访问 `http://localhost:8031/v5/` |
| R3-S 在 8032 跑 | 同上 |
| 生产 8000 | 现状不变 |

**所以 `RE0_ENTRY_URL` 在 G1/R3 场景下应当保持默认或不设**——因为它的默认值写死了 `:8000`，设了反而打开错误地址。

**建议**：G1/R3 启动时**显式 unset `RE0_ENTRY_URL`**，且不启动浏览器（用 `create_app().run()` 而非 `run.py`）。

---

## 6. D-16 的三种可选决策

### 选项 1：`DEFERRED`（建议）

- SSE 用 fetch 流实现，`streamRequest()` 预留 `headers` 参数
- 认证整体推迟到独立阶段
- **优点**：不阻塞
- **代价**：在认证引入前，SSE 端点仍公开

### 选项 2：最小静态 Token

- 新增 `RE0_API_TOKEN` 环境变量
- `app.py` 加 `before_request` 校验（白名单 `/v5/static`、`/api/v5/health`）
- 前端加 token 输入与存储
- **优点**：一次性解决
- **代价**：改 `app.py`（**本批次明确不允许**）+ 前端改造 + 4 处调用点适配

### 选项 3：仅监听回环

- 不改任何认证代码，只把 `host="0.0.0.0"` 改为 `127.0.0.1`
- **优点**：一行改动，把攻击面从"局域网"缩到"本机"
- **代价**：同机其他用户仍可访问；且 `run.py:200` 是硬编码，改它属 R3
- **但**：G1/R3 启动命令里已经用 `host='127.0.0.1'`（见 `g1_final_authorization_request.md` §4），**所以隔离环境天然满足选项 3**

**建议：选项 1 + 在 SSE 契约中写明"认证引入点"，同时 G1/R3 一律用 127.0.0.1。**

---

## 7. 需要用户裁定

| ID | 事项 | 选项 |
|---|---|---|
| `R2-D12` | D-16 是否按 `DEFERRED` 处理（SSE 用 fetch 流，认证另开阶段） | A：DEFERRED（推荐）／B：本轮就做最小静态 Token（需扩 R3 到 `app.py`）／C：只监听回环，不做认证 |
| `R2-D13` | SSE 客户端是否确定用 fetch 流（放弃 EventSource） | A：fetch 流（推荐，多 60 行换将来免重写）／B：EventSource（少代码，将来要重写） |
| `R2-D14` | 是否同意"G1/R3 启动时 unset `RE0_ENTRY_URL` 且不开浏览器" | A：同意（推荐）／B：保留自动开浏览器 |

---

## 8. 本单新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R2-R24` | 全站零认证，SSE 端点公开（既有 `B005-R07`，本轮确认无变化） | **高**（既有，非新增） |
| `B006R2-R25` | `api_client.js` 的 15s 全局超时与流式消费不兼容，`taskEvents()` 当前无成功路径 | **高**（新发现） |
| `B006R2-R26` | `RE0_ENTRY_URL` 默认值写死 `:8000`，在非 8000 端口场景会产生"打开错误地址" | 中 |

---

**文件状态：`READY_FOR_REVIEW`**
