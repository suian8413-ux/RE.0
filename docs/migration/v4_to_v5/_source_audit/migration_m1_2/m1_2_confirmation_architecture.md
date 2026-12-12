# M1.2 D08 · 统一确认授权内核设计

**文档编号：** V5-M1.2-D08
**所属工作包：** WP-C
**决策依据：** `M1.1-N01`（H08 已批准取消）、`M1.1-N02`
**本文件性质：** 设计。M1.2 不实施。

---

## 0. 起点：现状的唯一事实

整个系统的授权真相是 `executor.py:98` 的一个布尔判断：

```python
if spec.requires_confirmation and not confirm:
    return finish(False, error=ToolError(code="confirmation_required", ...))
```

`confirm` 从哪来？**5 处赋值，4 处可被 HTTP 请求体控制**（D02 §2）。

`confirmation_token`（`protocol.py:160`）在全仓只有 2 处：声明与透传，**零读取**。

**因此本设计的任务不是「改进现有票据」，而是「从零建立一个票据，并让所有路径都经过它」。**

---

## 1. 三条设计原则

### P-1 门禁下沉到唯一汇合点

**不做**：在 9 个入口各加一道检查。
**做**：在 `ToolExecutor.execute` 加一道检查——**因为它是所有路径的唯一汇合点**（D02 §1）。

理由：M1.1 的教训是「补了一个入口，漏了另外四个」。**只要门禁不在汇合点上，就永远会漏。**

### P-2 判定由 `ToolSpec` 决定，不由调用方决定

**不做**：让调用方声明「我这个调用很重要」。
**做**：让工具声明「我需要什么级别的授权」，调用方只能提供或不能提供。

理由：调用方是攻击面，被调用方才是不变量。

### P-3 失败必须闭合

**不做**：`except: pass` / 默认放行。
**做**：任何校验异常 → 拒绝 + 记录。

理由：现有的 `_confirm`（`agent_pipeline.py:56-68`）是唯一 fail-closed 的实现，它是全系统唯一正确的样板。

---

## 2. 核心数据结构

### 2.1 Grant（授权票据）

```
grant = base64url(payload) . base64url(HMAC-SHA256(payload, SECRET))

payload = {
  "v": 1,
  "jti": "<uuid4 hex>",            // 唯一标识，用于单次消费
  "task_id": "...",                 // 绑定任务
  "step_id": "...",                 // 绑定步骤
  "plan_version": 3,                // 绑定计划版本
  "tool_id": "run_segmentation",    // 绑定工具
  "sub": "loopback",                // 主体标识（见 §3.5）
  "iat": 1794000000,
  "exp": 1794000300                 // 5 分钟
}
```

### 2.2 为什么是 HMAC 自包含而非数据库表

| 方案 | 优点 | 缺点 |
|---|---|---|
| 数据库表 `grants(id, ...)` | 可查询、可撤销 | **新增表**，与「不引入新事实源」冲突；每次校验一次 DB 往返 |
| **HMAC 自包含 + `task_events` 做消费账本** | 零新表；校验无需查库（除消费时） | 无法主动撤销未过期票据（只能等过期） |
| 纯内存字典 | 最简单 | 重启丢失（**这恰好是想要的**），但多进程失效 |

**选定 HMAC + `task_events`。**

**关键优势**：重启后 SECRET 重新生成 → **所有旧票据自动失效**。这不是缺陷，是特性——它保证「重启前的授权不延续到重启后」。

### 2.3 SECRET 的存放

| 项 | 决定 |
|---|---|
| 生成时机 | 进程启动时 |
| 生成方式 | `secrets.token_bytes(32)` |
| 存放位置 | **仅进程内存**，不落盘、不入库、不写日志 |
| 多进程 | **每进程独立** → 跨 worker 的票据无效 |

**代价**：若部署为多 worker（gunicorn `-w 4`），用户在 worker A 拿到票据、请求落到 worker B → **403**。

**当前部署形态**：`app.run(...)` 单进程（`run.py:200`、`app.py:1339`），**无此问题**。

**但必须在文档中声明**：**任何多 worker 部署都会破坏票据机制**。这与 D20 的隔离环境设计直接相关（隔离环境必须单 worker）。

---

## 3. 九步流程（对照 M1.2 §6.2）

```
① 用户提出确认意图
      ↓
② 服务端识别需要确认的具体操作
      ↓
③ 服务端生成与操作绑定的**确认请求**（不是票据）
      ↓
④ 用户明确确认
      ↓
⑤ 服务端在**状态转移点**签发 Grant
      ↓
⑥ Grant 通过 ConfirmGate（唯一检查点）
      ↓
⑦ Tool Registry 检查工具权限与 side_effects
      ↓
⑧ Executor 执行
      ↓
⑨ 记录消费事件（task_events，单次）
```

### 3.1 逐步骤的落点

| 步骤 | 落在哪个文件 | 现状 | 需要新增 |
|---|---|---|---|
| ① | 前端按钮 | 已有 | 无 |
| ② | `planner_v5._step(needs_confirm=True)`（`:87`） | **已有** | 无 |
| ③ | `waiting_confirmation` 响应 | **已有**（`agent_core.py:100-105`） | 补「确认请求指纹」 |
| ④ | `POST /api/v5/chat action=confirm` / `POST /api/tasks/<id>/confirm` | 已有 | 无 |
| ⑤ | `TaskService.confirm()` / `V5Agent.confirm_and_continue()` | **无** | **新增签发** |
| ⑥ | `ToolExecutor.execute` | **无** | **新增 ConfirmGate** |
| ⑦ | `ToolSpec.permission` | 已有（但 `side_effects` 空） | **补齐 `side_effects`** |
| ⑧ | `spec.handler` | 已有 | 无 |
| ⑨ | `task_events` | 有表无专用事件 | **新增 `grant_consumed`** |

### 3.2 ③ 与 ⑤ 的分离是本次设计的核心

**M1 的设计把「确认请求」和「票据」混为一谈**，导致 H08（独立签发端点）出现。

**本设计明确区分**：

| | 确认请求（③） | 授权票据（⑤） |
|---|---|---|
| 何时产生 | 计划生成时 | 用户确认后 |
| 是否可执行 | **否** | 是 |
| 内容 | 待确认操作的**描述** + 指纹 | 可执行的**凭据** |
| 暴露给客户端 | **是**（用于展示） | **是**（但只能用于已绑定的那一次） |
| 能否伪造 | 无所谓（只是展示） | 需要 SECRET |

**所以 H08 取消后，票据不再有独立签发端点**：它只在一个地方产生——**用户确认的那个请求的处理过程中**。

### 3.3 指纹（防止确认请求被替换）

`waiting_confirmation` 响应里带的不是票据，而是一个**指纹**：

```
fingerprint = sha256(task_id + step_id + plan_version + tool_id + args_canonical)[:16]
```

客户端确认时把这个指纹回传。服务端比对：

- 一致 → 签发 Grant
- 不一致 → 403（「确认的操作与你看到的不一致」）

**这防止「服务端展示操作 A，实际执行操作 B」的替换攻击。**

**注意**：指纹**不是**授权凭据（它没有 SECRET，可以伪造）。它的作用只是**一致性校验**，不是授权。**必须写清楚，否则会被误认为票据。**

### 3.4 Grant 的绑定五元组

| 字段 | 绑定到什么 | 不匹配的后果 |
|---|---|---|
| `task_id` | 任务 | 403 `GRANT_TASK_MISMATCH` |
| `step_id` | 步骤 | 403 `GRANT_STEP_MISMATCH` |
| `plan_version` | 计划版本 | 403 `GRANT_VERSION_MISMATCH`（重规划后旧票据失效） |
| `tool_id` | 工具 | 403 `GRANT_TOOL_MISMATCH`（不能拿分割的票据去导出） |
| `jti` | 单次消费 | 403 `GRANT_REPLAYED` |

### 3.5 `sub` 的诚实定位

M1.2 §6.4 要求「主体绑定」，但也要求保留「无认证时主体绑定不能提供真正身份保证」。

**本设计的选择**：`sub` 填 `"loopback"`，**不做任何身份判断**。

**理由**：在没有认证的前提下，任何 `sub` 都只能是「服务端能观测到的东西」（源 IP、User-Agent），而这些都可伪造或共享（NAT 后多个用户同 IP）。把它当作身份会制造**虚假的安全感**。

**因此**：`sub` 字段存在，但**不参与授权决策**，仅写入审计用于事后分析。

**这是本设计最需要被理解的一点**：票据的强度不来自 `sub`，来自「绑定五元组 + 单次消费 + 进程重启失效」。

---

## 4. 入口覆盖矩阵（对照 M1.2 §6.3）

| 入口 | 当前如何到达 `execute` | 改造后如何拿到 Grant | 失败模式 |
|---|---|---|---|
| **V5 Agent API** `/api/v5/chat` | `executor_v5.py:109` 硬编码 `confirm=True` | **移除硬编码**；`confirm_and_continue` 内签发 Grant 并透传 | 无 Grant → 403 |
| **V4 兼容 API** `/agent/v3/chat` | `service.py:152` `start(confirm=True)` | `start()` **不再接受外部 confirm**；`confirm=true` 时先 `find_waiting(conversation_id)`，找到才签发 Grant（Q9.2） | 无 waiting 任务 → 400 |
| **TaskService** | `_run(confirm=True)` | `_run` 增加 `grant` 参数，由 `confirm()` 传入 | 无 Grant → 403 |
| **Executor** | `execute(name, args, confirm)` | 新增 `grant` 关键字参数；`confirm` 降级为兼容位 | — |
| **V5Executor** | `unified.call(ToolCallRequest(confirm=True))` | 同上，移除硬编码 | 无 Grant → 403 |
| **Skill** | `skills/base.py:111` `ctx.registry.call(confirm=ctx.confirm)` | `SkillContext` 增加 `grant`；`confirm` 不再直通 | 无 Grant → 403 |
| **Replan** | `agent_core.py:124-145` | 重规划产生新 `plan_version` → **旧 Grant 全部失效** | 403 `GRANT_VERSION_MISMATCH` |
| **异步任务** | `executor.submit(_run(...))` | Grant 在提交前签发，作为闭包变量传入（**不落库**） | 进程重启 → 任务 `INTERRUPTED` |
| **直接工具调用** | 10 处 `registry.call` | 见 §4.1 | 见 §4.1 |

### 4.1 十处 `registry.call` 的分类处置

这是本设计最难的部分：**`registry.call` 不携带 `task_id`/`step_id`，无法使用 Grant。**

| # | 位置 | 调用性质 | 目标工具是否需要 Grant | 处置 |
|---|---|---|---|---|
| 1 | `planner.py:337` | 计划执行，有 task/step 上下文 | `run_segmentation` 需要 | **由 `execute_plan` 传入 Grant** |
| 2 | `executor_v5.py` → `unified.call` → `execute_v5` | 有上下文 | 需要 | **由 V5Executor 传入** |
| 3 | `skills/base.py:111` | 有 `SkillContext` | 可能 | **`SkillContext` 增加 Grant 字段** |
| 4 | `chat/agent.py:450` | **无 task** | `run_segmentation` 需要 | **拒绝**：提示「请通过任务流程执行分割」 |
| 5 | `router/router.py:142` | 只读工具（`get_metrics` 等） | 不需要 | **无需改动** |
| 6 | `router/router.py:237` | 只读工具 | 不需要 | 无需改动 |
| 7 | `mcp_server/server.py:245` | MCP，无 task | `prepare_report`/`export_report` **需要**（补齐 side_effects 后） | **拒绝**：MCP 只保留只读工具 |
| 8 | `unified.py:120` 复合工具 `check_mesh` | `READ` | 不需要 | 无需改动（但见 D04 A-11） |
| 9 | `project_tools.py:605` CLI | 无 task | 需要 | **拒绝**，或要求在 CLI 显式 `--task-id` + `--grant` |
| 10 | `cli.py:149` | 无 task | 需要 | 同上 |

**结论：10 处里，3 处无需改动（只读）、4 处可传入 Grant、3 处必须拒绝。**

**「必须拒绝」是本设计的诚实代价**：它会让 `/agent/chat` 的「聊天里直接分割」功能失效，必须改为走任务流程。**这是有意的**——因为在无认证前提下，一条聊天消息不应该是执行医学工具的理由。

### 4.2 Skill 确认与高风险授权的职责分离

M1.2 §6.4 明确要求这一点。本设计的划分：

| | Skill 确认（`confirm_callback`） | 高风险授权（Grant） |
|---|---|---|
| 目的 | **交互体验**：告诉用户「这个 Skill 要写文件了，继续吗」 | **访问控制**：证明这次调用被明确许可 |
| 可信度 | 低（可能被 `ctx.confirm` 短路） | 高（HMAC + 绑定五元组） |
| 是否可跳过 | 可以（`confirm=True` 直接跳过） | **不可以** |
| 失败后果 | 返回 `cancelled`，用户重试 | 403，**工具不执行** |

**这两者不是替代关系，是串联关系**：

```
用户点击 → Skill 层可选的交互确认（体验）
        → ConfirmGate 强制校验（安全）
        → 工具执行
```

**当前代码只有前者，且前者会被后者本该拦下的东西短路。** 本设计补上后者。

---

## 5. 十个设计问题的逐项回答（对照 M1.2 §6.4）

### Q1 H08 取消后，票据生成位置在哪

**答**：**只在两个函数内**：

1. `TaskService.confirm(task_id)` — 签发前校验状态、指纹、计划版本
2. `V5Agent.confirm_and_continue(context, step_id)` — 同上

**不允许任何 HTTP 路由直接构造 Grant。** 这两个函数是 Grant 的唯一产地。

**验收断言**：`grep -rn "issue_grant\|Grant(" src/` → 只能出现在 `confirm_gate.py`（定义）、`service.py`（调用）、`agent_core.py`（调用）三处。

### Q2 `waiting_confirmation` 响应的职责

**答**：返回四样东西，**不含票据**：

```json
{
  "status": "waiting_confirmation",
  "task_id": "task_...",
  "needs_confirm_step": "segment",
  "confirm_fingerprint": "a1b2c3d4e5f60718",
  "describe": "执行牙齿分割（预计 25 秒）"
}
```

**关键**：`confirm_fingerprint` 是**一致性校验值**，不是凭据。它可以让客户端确认「我要执行的就是我看到的这个」，但**不能**用来执行任何东西。

### Q3 确认请求与确认结果如何区分

| | 确认请求 | 确认结果 |
|---|---|---|
| 方向 | 服务端 → 客户端 | 客户端 → 服务端 |
| 形态 | `waiting_confirmation` 响应 | `POST` 请求体 |
| 内容 | 描述 + 指纹 | `task_id` + `step_id` + `fingerprint` |
| 服务端动作 | 无 | 校验指纹 → 签发 Grant → 立即使用 |

**「立即使用」是关键约束**：Grant 签发后**不返回给客户端**，而是**在同一次请求内**传给执行器。

**这与 M1 的设计不同**：M1 假设「客户端拿到票据，下次请求带上」。本设计改为「票据不出服务端」。

**好处**：
- 票据无法被中间人截获（即使有中间人）
- 客户端无法重放（它从来没拿到过）
- **H08 取消后这是唯一天然的形态**

**代价**：无法支持「异步任务在几小时后重试时复用票据」。**这正是要的**——异步任务在提交前签发并作为闭包变量持有，进程重启则任务 `INTERRUPTED`。

### Q4 票据与任务/步骤/计划版本的绑定

见 §3.4 五元组。补充一条：

**`plan_version` 的绑定是最容易被忽略的**。`agent_core.py:124-145` 的 `_replan` 会 `prev = TaskPlan.from_dict(current)` 并递增版本。**重规划后旧 Grant 必须失效**，否则「用户确认的是旧计划，执行的是新计划」。

### Q5 单次消费的原子性

**物理基础**（已核验）：

```sql
CREATE TABLE task_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    event_type TEXT NOT NULL,
    step_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_events_task ON task_events(task_id, event_id);
```

**现有 `add_event`（`store.py:311-322`）只做 INSERT，不做查重。**

#### 为什么不能用 `BEGIN IMMEDIATE`（初稿方案，已否决）

核验 `store.py:90-105`：

```python
def _connect(self):
    connection = sqlite3.connect(str(self.db_path), timeout=30)   # isolation_level 未设置 → 默认 ""
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=30000")
    return connection

@contextmanager
def _session(self):
    connection = self._connect()
    try:
        yield connection
        connection.commit()        # ← yield 后自动 commit
    finally:
        connection.close()
```

**问题**：`_connect` 未设置 `isolation_level`，处于 Python sqlite3 的**隐式事务模式**。在这个模式下显式 `BEGIN IMMEDIATE` 的行为依赖「连接上当前是否有活动事务」——今天 `PRAGMA` 不开事务所以能跑，但这是一条**隐式假设**。任何后续给 `_connect` 加 `isolation_level=None`（为性能）的改动都会让它立刻抛 `cannot start a transaction within a transaction`。

**并且** `_session` 会在 `yield` 后无条件 `commit()`，把「是否提交」的控制权从业务代码手里拿走了。

#### 采用：单语句原子写入

```python
def consume_event_once(self, task_id: str, event_type: str,
                       detail: str) -> bool:
    """原子「查重 + 写入」。返回 True 表示本次是首次消费。

    单条 INSERT ... SELECT ... WHERE NOT EXISTS 在 SQLite 内是原子的，
    不依赖显式事务，也不会与 _session 的自动 commit 冲突。
    """
    def _do() -> bool:
        with self._session() as connection:
            cursor = connection.execute(
                "INSERT INTO task_events"
                " (task_id, ts, event_type, step_id, status, detail)"
                " SELECT ?, ?, ?, '', 'consumed', ?"
                " WHERE NOT EXISTS ("
                "   SELECT 1 FROM task_events"
                "   WHERE task_id=? AND event_type=? AND detail=?)",
                (task_id, now_text(), event_type, detail,
                 task_id, event_type, detail))
            return cursor.rowcount == 1
    return self._retry_write(_do)
```

**为什么这是原子的**：

- SQLite 的每条语句在**单个隐式事务**内执行，写操作持有数据库写锁
- 两个并发调用，第一个执行时 `NOT EXISTS` 为真 → 插入 → `rowcount=1`
- 第二个等第一个提交后执行，`NOT EXISTS` 为假 → 不插入 → `rowcount=0`
- **不存在「都读到不存在然后都插入」的窗口**

**三个优势**：

1. **不依赖 `isolation_level`**，对未来改动免疫
2. **不破坏 `_session` 的契约**
3. **`_retry_write` 天然兼容**：`locked`/`busy` 时重新开连接重试，语义不变

**索引**：`idx_events_task(task_id, event_id)` 可用于 `WHERE task_id=?` 的过滤。`event_type` 与 `detail` 的等值比较扫描该任务的少量事件（通常 < 50 行）。**不需要建新索引。**

**`detail` 存 `jti`**（32 hex），远小于 2000 字符截断限制。

### Q6 进程重启后票据失效

**答**：由 SECRET 重新生成自动实现（§2.3）。

**副作用**：重启时正在 `RUNNING` 的任务会 `INTERRUPTED`（`_recover_stale`），**用户需要重新发起**。

**这是正确的**：重启前的授权不应延续。

**但必须验证 `_recover_stale` 的边界**（`service.py:46-83` 已核验）：
- `worker_id` 不同 → 立即处理 ✅
- 旧库（无 `worker_id`）+ 30 分钟内更新 → 跳过（保守）⚠️
- 这两种情况下任务都会标 `INTERRUPTED`，**不会自动重跑** ✅

### Q7 并发消费

**场景**：同一 `jti` 的两个请求同时到达。

**保证**：`BEGIN IMMEDIATE` + SELECT 查重 + INSERT，SQLite 的写锁串行化保证只有一个事务能进入临界区。第二个事务会阻塞到第一个提交，然后读到已存在 → 返回 `False` → 403。

**代价**：`BEGIN IMMEDIATE` 会阻塞所有写操作。**在单 worker 场景下可接受**（`TaskExecutor(max_workers=1)`）。

### Q8 失败重试

**问题**：工具执行失败后，用户重试，是否能用同一个 Grant？

**答**：**不能**。Grant 已在第一次调用时被消费（`jti` 已写入 `task_events`）。

**用户重试的路径**：
1. 任务状态变为 `FAILED`
2. 用户重新发消息 → 新计划 → 新 `plan_version` → 新 Grant

**这是有意的**：一次授权只对应一次尝试。

**但有一个需要处理的细节**：如果工具在**执行前**就因为临时错误（如文件被占用）失败，用户会觉得「我确认了但什么都没发生，还得再确认一次」。

**处置**：在 `execute` 中区分「Grant 消费」与「工具执行」的先后：

```
1. verify grant（签名/过期/绑定）   ← 失败则 403，不消费
2. 消费 grant（写 task_events）      ← 到这里就不可逆
3. 检查 spec.status / arguments      ← 失败则已消费，需重新确认
4. 执行 handler
```

**第 2 步之后失败，Grant 已消费。** 这是保守选择：**宁可让用户多点一次，不可让一次授权执行两次。**

### Q9 旧 API 兼容

#### Q9.1 一个必须先说的发现（本轮核验，推翻了初稿方案）

**V4 前端的「确认执行」按钮不调用 `/api/tasks/<id>/confirm`。**

```javascript
// teeth_viewer_web.html:2537-2542
if (data.plan.status === 'needs_confirmation') {
  html += `<button class="mode-btn" onclick="sendChatText(lastRouterQuery,
    '确认执行', {mode:'router', confirm:true})">✅ 确认执行</button>`;
}
```

它做的是：**重新发送原始查询 + `confirm:true`，再次打到 `/agent/v3/chat`。**

**因此，「把 `confirm=true` 改为一律返回 waiting」会造成死循环**：用户点确认 → 服务端又返回 waiting → 前端又显示确认按钮。

**D08 初稿的这个方案是错的，此处修正。**

#### Q9.2 修正后的方案

`/agent/v3/chat` 收到 `confirm=true` 时，**不创建新任务**，而是：

```
1. 用 conversation_id 查最近的 WAITING_FOR_CONFIRMATION 任务
2. 若找到：
     2a. 校验 plan_version 未变
     2b. 从任务的 plan 中取出 needs_confirmation 的 step_id
     2c. 签发 Grant（绑定 task_id + step_id + plan_version + tool_id）
     2d. service.confirm(task_id, grant=grant)  → 执行 → 返回 running/completed
3. 若未找到：
     返回 400 {"code":1, "msg":"没有待确认的操作，请重新描述需求"}
```

**需要的存储能力**（已核验）：

```python
# 现状：TaskStore.list(limit=20, status=None) —— 只支持 status，不支持 conversation_id
# 但它返回完整行（含 conversation_id），可在内存过滤

# 建议新增（实施时）
def find_waiting(self, conversation_id: str) -> dict | None:
    """按会话查最近一个待确认任务。"""
    # SELECT * FROM tasks WHERE conversation_id=? AND status='WAITING_FOR_CONFIRMATION'
    #   ORDER BY created_at DESC LIMIT 1
```

**为何需要新增而非复用 `list`**：`list(limit=20)` 在 waiting 任务超过 20 个时会漏；且内存过滤是 O(n)。新增一个带 `conversation_id` 条件的查询更准确。**`tasks` 表已有 `conversation_id` 列（`store.py` 的 `_SCHEMA`），无需改表。**

#### Q9.3 三种旧行为的新旧对照

| 旧行为 | 新行为 | 破坏性 | 前端是否需改 |
|---|---|---|---|
| `/agent/v3/chat` + `confirm=true`，**有** waiting 任务 | 找到 → 签发 Grant → 执行 | **无** | **否** |
| `/agent/v3/chat` + `confirm=true`，**无** waiting 任务 | 400「没有待确认的操作」 | **是**：原先会创建新任务并立即执行 | 否（前端只在 waiting 后才显示按钮） |
| `/agent/chat` 文本 `好` → 执行分割 | 改为返回「请通过任务流程执行分割」 | **是**：聊天内分割功能消失 | 否（只是回复文案变化） |
| `/api/tasks/<id>/confirm` | 不变，内部多一步签发 | 否 | 否 |
| `/api/v5/chat` `action=confirm` | 不变，内部多一步签发 | 否 | 否 |

**第二行是关键改善**：`confirm=true` 从「创建即执行任意计划」变为「执行本会话已存在的那个待确认计划」。**攻击面从「任意计划」收缩为「他自己的那个计划」。**

#### Q9.4 前端兼容性已核验

| 项 | 结论 | 证据 |
|---|---|---|
| V4 前端调用 `/agent/v3/chat` | 是 | `teeth_viewer_web.html:3052` |
| V4 前端调用 `/agent/chat` | 是 | `:3103` |
| 前端识别 `needs_confirmation` 状态 | **是** | `:2419`（label「⏸ 等待确认」）、`:2448`、`:2537`、`:2697` |
| 前端有确认按钮 | **是** | `:2538-2541` |
| 前端有取消按钮 | 是 | `:2542` |

**结论：V4 前端已经完整支持「等待确认」交互，Q9.2 的改造不需要改前端。**

#### Q9.5 仍需接受的破坏

**`/agent/chat` 的聊天文本授权必须移除。** 理由：一条聊天消息不构成可验证的授权，且 `_YES` 的 9 个高频词让「好」「可以」变成执行指令。

**代价**：用户在聊天里说「分割这个文件」，会收到「请通过任务流程执行分割」，而不是直接执行。

**这是必须付的代价。** 如果保留它，D08 的全部设计都可以被一句「好」绕过。

### Q10 Skill 确认与高风险授权的职责分离

见 §4.2。

---

## 6. 必须原样保留的负面结论

> **在没有身份认证的前提下，Grant 机制只能防「跨任务重放」「跨步骤替换」「跨计划版本复用」，不能防「本机或局域网内的未授权用户」。**
>
> **Grant 把攻击面从「一次调用可执行任意工具」收缩为「一次调用只能执行一个已绑定的操作」，但没有消除「谁能发起这个调用」这个问题。**
>
> **真正的消除需要身份认证，那是独立立项，不在 M2 范围内。**
>
> **不得把 Grant 机制验收通过写成「完整身份认证已完成」。**
>
> **不得把 `sub` 字段描述为「主体身份验证」。它只是审计字段。**

**这段话必须逐字进入 `m1_2_final_report.md`。**

---

## 7. 残余风险

| # | 风险 | 级别 | 理由 |
|---|---|---|---|
| R-1 | 无认证 | **ACCEPTED_RISK** | Grant 不解决 |
| R-2 | 局域网可发起确认请求 | **ACCEPTED_RISK** | 攻击者仍可对**自己创建的任务**发起确认 |
| R-3 | 多 worker 部署破坏票据 | 部署约束 | 当前单进程，需在文档声明 |
| R-4 | 重启后票据失效导致任务中断 | 设计选择 | `INTERRUPTED` 是正确状态 |
| R-5 | `sub` 无实际约束 | 已知局限 | 见 §3.5 |
| R-6 | MCP 执行工具被移除后能力下降 | 功能取舍 | 只保留只读 |

**R-2 是最需要被理解的**：攻击者仍然可以
1. 自己创建任务
2. 自己确认
3. 执行一次分割

**Grant 阻止的是「一次确认执行 N 次不同的工具」和「用别人的任务确认自己的执行」，不是「攻击者自己走完整流程」。**

**这才是诚实的表述。**

---

## 8. 未验证项（本轮已消解 3 项）

| # | 项 | 状态 |
|---|---|---|
| ~~1~~ | ~~V4 前端是否调用 `/agent/v3/chat`，是否处理 `waiting_for_confirmation`~~ | **已核验**：调用（`:3052`/`:3103`），且完整支持 `needs_confirmation`（`:2419/2448/2537/2697`），有确认与取消按钮。**改造不需改前端** |
| ~~2~~ | ~~`_retry_write` 对 `BEGIN IMMEDIATE` 的兼容性~~ | **已核验**：`_retry_write`（`store.py:227-241`）在 `locked`/`busy` 时重开连接重试。但**已放弃 `BEGIN IMMEDIATE`**，改用单语句原子写（Q5），此项转为不适用 |
| ~~3~~ | ~~`_session()` 是否支持显式事务控制~~ | **已核验**：不支持（`yield` 后无条件 `commit()`，`isolation_level` 未设置）。**因此 Q5 改为单语句方案** |
| 4 | `execute_plan` 的 `resume=True` 与 Grant 的交互 | **未验证**。重规划场景需专门测试 |
| 5 | `TaskStore` 是否有 `conversation_id` 列（用于 Q9.2 的新查询） | **已核验：有**。`store.py:50` `conversation_id TEXT NOT NULL DEFAULT ''`，且 `:62-63` 已有 `idx_tasks_conversation ON tasks(conversation_id, created_at)` —— **查询有现成索引，无需改表** |
| 6 | `WAITING_FOR_CONFIRMATION` 任务的实际并发数量 | **未验证**。影响 Q9.2 用 `list` 还是新增查询 |

**第 3 项的核验结果直接改变了一个核心实现方案**（从 `BEGIN IMMEDIATE` 改为单语句原子写）。这是「不查就设计」会踩的坑——如果按初稿实施，会在并发测试时才暴露。**记录在此以说明核查的价值，而非流程的繁琐。**

---

## 9. 一句话结论

**Grant 的价值不在于「让人进不来」，而在于「让一次进来只做一件事」——在没有认证之前，这是能做到的最大收缩，也是必须诚实标注上限的地方。**
