# B005-R02 只读安全审查：确认（confirmation）机制

**批次：** `V5-BATCH-20261107-006` 第四轮
**性质：** 只读代码审查（零修改、零执行、零数据库访问）
**代码基线：** `D:\RE.0_v5_impl` @ `6732625`（= 第三轮 `cb535b0` + 本轮 R2-D01 提交）
**状态：** `INVESTIGATED` —— **未实施任何修复**

---

## 0. 结论摘要

1. **`confirmation_token` 不存在。** 它是一个只在两处出现的**死字段**：一处声明、一处透传，**零生成、零校验、零消费**。所谓"token 机制"目前是空壳。
2. **真正的确认门禁是一句字符串比较**：`confirm_step != step.step_id`（`executor_v5.py:79`）。`step_id` 形如 `step_1`，且随 `/api/v5/chat` 响应完整返回给客户端 —— 不需要"猜"，直接读。
3. **共有 4 个可执行入口，其中 3 个完全不经过前端。** 因此**前端隐藏按钮（R2-D01）对安全零贡献**；`B006R3-R01` 的"高"等级风险不变。

---

## 1. 调查方法与合规声明

| 项 | 值 |
|---|---|
| 方式 | `grep` / `sed` 静态阅读 + 调用链人工追踪 |
| 启动服务 | **0 次** |
| 连接 SQLite | **0 次**（本轮未打开任何 `.db`） |
| 修改代码 | **0 行**（本节所有发现均未改动） |
| 安装依赖 | **0 个** |
| 动态验证 | **0 次**（未发送任何 HTTP 请求） |

**局限：** 以下结论全部来自静态代码阅读，**未做运行时验证**（如并发双开、跨会话劫持的实际复现）。凡是推断而非实证的地方，均标注 `[推断]`。

---

## 2. 七项逐条结论

### 2.1 `confirmation_token` 的生成与传递路径

| 环节 | 位置 | 结论 |
|---|---|---|
| 声明 | `src/agent/tools/protocol.py:160` | `confirmation_token: str \| None = None` |
| 透传 | `src/agent/tools/unified.py:101-106` | 原样传给 `execute_v5(ToolCallRequest(...))` |
| 生成 | —— | **不存在** |
| 校验 | —— | **不存在** |
| 消费 | —— | **不存在** |

实测命令与结果：

```
$ grep -rn "confirmation_token" --include="*.py" .
src/agent/tools/protocol.py:160:    confirmation_token: str | None = None
src/agent/tools/unified.py:105:            confirmation_token=request.confirmation_token))
```

**全仓 2 处命中，都在"传递管道"上，没有一端接电源。** 这个字段当前等价于注释。

---

### 2.2 `confirm_step` 完整调用链

```
POST /api/v5/chat
  body: {"session_id": "<客户端自报>", "action": "confirm", "confirm_step": "step_2"}

v5_agent_api.py:101   session_id = body.session_id or f"s_{uuid4().hex[:8]}"
                      ↑ 客户端给什么就用什么，无格式/归属校验
v5_agent_api.py:147   context = _get_context(session_id)
                      ↑ 进程级 dict：session_id → WorkspaceContext（含 current_plan / current_task_id）
v5_agent_api.py:149   confirm_step = data["confirm_step"] or data["step_id"]
                      ↑ 直接取，未与 context 中的 plan 做任何比对
v5_agent_api.py:153   _get_agent().confirm_and_continue(context, step_id=confirm_step)

agent_core.py:146-151 confirm_and_continue → replan_and_execute(new_goal=None, confirm_step=step_id)
agent_core.py:131     plan = planner.replan(prev, new_goal=None, drop_steps=None, context)
                      ↑ 注意：确认动作会"重新规划"，不是"继续原计划"
agent_core.py:134-136 executor.execute(plan, context, confirm_step=confirm_step)

executor_v5.py:79     if step.status == "needs_confirmation" and confirm_step != step.step_id:
executor_v5.py:80-84      report.status = "waiting_confirmation"; return report   ← 唯一门禁
executor_v5.py:105-109    self._unified.call(ToolCallRequest(..., confirm=True))  ← 门禁之后无条件放行

tools/executor.py:100 if spec.requires_confirmation and not confirm: 拒绝
                      ↑ 对 V5 路径永不生效（因为上游恒传 True）
```

**三个必须说清的点：**

| # | 事实 | 影响 |
|---|---|---|
| 1 | 门禁是 `==` 比较，不是凭据校验 | 知道 `step_id` 即可通过；`step_id` 由 planner 生成（`step_1`/`step_2`），并随响应返回 |
| 2 | `confirm_and_continue` 实际调用 `replan_and_execute` | "确认"会重建 plan 对象；若 replan 后 `step_id` 变化，本次确认落空（永久等待）；若不变，直接放行 |
| 3 | `confirm_step` 未与 `plan_id` / `plan_version` 绑定 | 旧版本的 `step_id` 可对新版本计划生效（`[推断]`：需 replan 保持 step_id 稳定时才成立，实际很可能稳定） |

---

### 2.3 `executor_v5.py` 中的 `confirm=True`

`src/agent/v5/executor_v5.py:105-109`：

```python
result = self._unified.call(ToolCallRequest(
    tool_id=step.action, arguments=dict(step.args),
    task_id=plan.plan_id, caller="v5_executor",
    confirm=True))  # 确认门禁已在计划层满足（confirm_step 指名）
```

**判断：这是设计选择，不是缺陷本身，但它把"工具级安全"的全部重量压在计划层那一句 `!=` 上。**

- `ToolRegistry.call` 的 `requires_confirmation` 检查（`tools/executor.py:100`）是**唯一真正的写操作闸门**；
- V5 路径恒传 `True` → 该闸门在 V5 下等于被短路；
- 若计划层门禁被绕过（见 §2.5 的 E2），工具层不会兜底。

**风险：中。** 单独看可接受（V4 遗留语义），但配合 §2.5 就变成"单点失效即全线失守"。

---

### 2.4 工具执行前的实际权限检查点

按调用顺序，全部检查点如下（**没有一处检查"谁在调用"**）：

| 序 | 检查点 | 检查什么 | 是否涉及身份 |
|---|---|---|---|
| 1 | `v5_agent_api.py:99-103` | message 长度、file_ids 类型 | 否 |
| 2 | `v5_agent_api.py:112-118` | file_id 是否属于本 session | 否（session 自报） |
| 3 | `executor_v5.py:79` | `confirm_step == step.step_id` | 否 |
| 4 | `tools/executor.py:100` | `confirm` 布尔 | 否 |
| 5 | 工具 handler 内部（如 `run_segmentation`） | 输入文件存在、超时 | 否 |

**唯一像"权限"的是第 2 项（文件归属），但它比的是"客户端自报的 session_id"与"库里记录的 conversation_id"—— 两者都由客户端决定，不构成权限。**

---

### 2.5 是否存在绕过确认的执行入口

**存在 4 个，其中 3 个不经过前端 UI。**

| ID | 入口 | 门禁 | 是否可被匿名调用 | 危险度 |
|---|---|---|---|---|
| **E1** | `POST /api/v5/chat` `action=confirm` | `confirm_step == step_id` | 是 | 高 |
| **E2** | `POST /api/tasks/<task_id>/confirm` | 任务状态必须为 `WAITING_FOR_CONFIRMATION` | 是（`task_id` 可从 `GET /api/tasks` 枚举） | **最高** |
| **E3** | `POST /agent/v3/chat` `confirm: true` | 无（布尔直接透传） | 是 | 高 |
| **E4** | 聊天里回"是 / 确认 / ok" | `_YES` 关键词集合 | 是 | 中 |

**E2 详细链路（本轮最严重的发现）：**

```
GET  /api/tasks                      app.py:636-649   无认证，返回最近 50 条，含 task_id 与 status
  ↓ 挑出 status == "WAITING_FOR_CONFIRMATION" 的 task_id
POST /api/tasks/<task_id>/confirm    app.py:519-528
  ↓ TaskService.confirm(task_id)     service.py:158-169
      唯一守卫：task["status"] != "WAITING_FOR_CONFIRMATION" → raise
      ↓ tasks.update(status="RUNNING")
      ↓ executor.submit(_run(task_id, confirm=True))
  ↓ _run_inner                        service.py:201-225
      plan = TaskPlan.from_dict(task["plan"])
      execute_plan(plan, registry, confirm=True, resume=True)
  ↓ planner.py:273-277               resume=True → 把 needs_confirmation 步骤重置为 pending
  ↓ planner.py:333-338               step_confirm = confirm  (=True)
  ↓ tools/executor.py:100            requires_confirmation 检查通过
  ↓ run_segmentation 真实执行
```

**关键：`resume=True` 会把 `needs_confirmation` 重置为 `pending`，然后 `confirm=True` 让工具闸门放行。这两个参数都由 `TaskService.confirm()` 单方面决定，而它只检查任务状态。**

**E2 还带来一个额外副作用 —— 双状态机漂移：**

V5 的 `context.current_plan`（内存）与 `tasks.plan`（DB）是两份状态：

- `agent_core.py:262-263`：`report.status == "waiting_confirmation"` → `plan.status = "needs_confirmation"`
- `agent_core.py:206-215`：`_PLAN_STATUS_TO_TASK`（`agent_core.py` 常量）→ 写入 `WAITING_FOR_CONFIRMATION`

于是同一个计划同时存在于内存与 DB。**通过 E2 确认并执行后，DB 里任务变成 RUNNING/COMPLETED，而内存里 `context.current_plan` 仍是 `needs_confirmation`。** 下一次用户点前端确认（若门禁恢复）会拿旧计划再 replan 一遍。

**E4 详细说明：** `src/agent/chat/agent.py:24` 定义 `_YES = {"y","yes","是","好","可以","执行","确认","ok","嗯"}`；`:100-105` 命中后直接 `self._execute_action(action, confirm=True)`。**即"自然语言关键词 = 确认凭据"，无 token、无步骤绑定、无时效。**

---

### 2.6 是否具备用户或会话身份验证

| 项 | 结论 | 证据 |
|---|---|---|
| 认证中间件 | **无** | `grep -rn "before_request\|Authorization\|api_key\|login_required\|session\[" src/server/` → 0 命中 |
| 会话归属 | **无** | `v5_agent_api.py:101` session_id 由客户端提供 |
| 会话枚举 | **可行** | `GET /api/v5/sessions` → `_get_chats().conversations()`（`v5_agent_api.py:276-277` + `store.py:465-473`，返回最近 50 个 conversation_id，无认证） |
| 跨会话操作 | **可行** | `_get_context(session_id)`（`v5_agent_api.py:57-63`）不校验归属，直接返回该 session 的上下文 |

**推论：`/api/v5/chat` 的 `action=confirm` 不仅能"确认自己的"，还能"替别人的会话确认"。** 攻击路径：`GET /api/v5/sessions` 拿 session_id → `POST /api/v5/chat {session_id, action:"confirm", confirm_step:"step_2"}` → 该会话上下文中待确认的计划被执行。

`[推断]` 该路径要求目标会话的 `context` 仍驻留内存（进程未重启），且其计划确实是 `needs_confirmation` 状态。生产 12 条挂起任务中，V5 会话上下文在进程重启后即丢失 —— 这**降低了触发概率，但没有消除攻击面**。

---

### 2.7 并发、重复提交、过期处理能力

| 能力 | 结论 | 证据 |
|---|---|---|
| 并发保护 | **无锁** | `service.py` 全文无 `Lock`/`threading`（`grep` 实测 0 命中）；`confirm()` 是 read → check → update 的典型 TOCTOU |
| 重复提交去重 | **无** | `TaskExecutor.submit`（`executor.py:25-45`）只做 `_running.add(task_id)` 标记，**仍会 `pool.submit`**；`max_workers=1` 只是让两次执行串行，不阻止第二次执行 |
| 一次性消费 | **无** | 无 nonce、无"已确认"标记位；同一 `confirm_step` 可反复提交 |
| 过期 | **无** | 无 TTL；`contexts` 是进程级 dict 且**永不清理**（`v5_agent_api.py:57-63`），计划与 confirm_step 永久有效 |
| 撤销 | **无** | 无"取消确认"接口；只能靠 `cancel` 任务 |

**并发双开的后果 `[推断]`：** 两个并发 `POST /api/tasks/<id>/confirm` 都能通过状态检查 → 两次 `_run`。第二次在 `execute_plan(resume=True)` 下跳过 `succeeded` 步骤，但若第一次仍在跑，DB 中的 plan 快照（`service.py:214-218` 每步回写）可能处于半完成状态 → **分割任务被跑两次**（第二次输出到新的 `unique_output_dir`，不覆盖，但浪费 GPU 且产生两份产物）。

**内存无界 `[推断]`：** 每个新 session_id 都创建一个 `WorkspaceContext` 并常驻，无 LRU/无上限。长期运行会累积。

---

## 3. 风险定级

| ID | 风险 | 等级 | 依据 |
|---|---|---|---|
| `B006R4-R01` | E2 无认证确认任意任务（task_id 可枚举） | **高** | §2.5；门禁仅"状态等于等待确认"，无凭据 |
| `B006R4-R02` | 全站无认证，确认动作不可归因 | **高** | §2.6；0 命中 |
| `B006R4-R03` | 会话可枚举 + context 不校验归属 → 跨会话确认 | **高** | §2.6 |
| `B006R4-R04` | `confirmation_token` 死字段，给人以"已有机制"的错觉 | 中 | §2.1 |
| `B006R4-R05` | 并发/重复确认可导致任务双跑 | 中 | §2.7 |
| `B006R4-R06` | 无过期、无一次性 → 长期可重放 | 中 | §2.7 |
| `B006R4-R07` | 双状态机漂移（内存 plan vs DB plan） | 中 | §2.5 |
| `B006R4-R08` | V5 路径恒 `confirm=True`，工具级闸门失效 | 中 | §2.3 |
| `B006R4-R09` | `contexts` 无界增长 | 低 | §2.7 |

**不新增风险但需记录：** `B005-R02`（原编号）状态由 `OPEN` → `INVESTIGATED`，**未关闭**。

---

## 4. 最小安全实施方案（**未实施，待单独授权**）

### 4.1 设计原则

1. **票据在执行路径校验，不在 API 入口校验。** 只在入口查 token 等于只锁前门 —— E2/E3/E4 都从侧门进。
2. **票据必须绑定四元组**：`task_id + plan_id + plan_version + step_id`。否则旧票据对新计划有效。
3. **一次性 + 时效**：消费即失效，TTL 建议 15 分钟（与前端 15s 超时无关）。
4. **不引入第三方依赖**：用标准库 `hmac` + `secrets`。

### 4.2 三层方案

| 层 | 内容 | 改动点 | 规模 |
|---|---|---|---|
| **L1 执行层（必须）** | 签名票据 | ① 生成：`executor_v5.py` 返回 `waiting_confirmation` 时签发 `ticket = HMAC(secret, task_id\|plan_id\|plan_version\|step_id\|exp\|nonce)`；② 校验：`executor_v5.py:79` 门禁处改为 `verify(ticket, ...)`；③ 一次性：消费 nonce 落 `events` 表（复用现有表，不新建 schema，避免 P3 迁移）；④ `TaskService.confirm` 增加同一校验 | `executor_v5.py` + `service.py` + `v5_agent_api.py` | ~120–160 行 |
| **L2 入口层（必须）** | 四个入口收口 | E2 要求请求体带 ticket；E3 布尔 `confirm` 在 V5 环境下拒绝（返回 410 或要求 ticket）；E4 `_YES` 分支改为"生成票据"而非"直接执行" | `app.py` + `agent/chat/agent.py` + `planner.py` | ~50–70 行 |
| **L3 身份层（建议）** | 最小会话标识 | 服务端签发 HttpOnly cookie（`secrets.token_urlsafe`），`/api/v5/sessions` 只返回本 cookie 的会话；`_get_context` 校验归属 | `app.py` + `v5_agent_api.py` | ~80 行 |

### 4.3 验收判据（实施后必须全部通过）

| # | 判据 | 验证方式 |
|---|---|---|
| 1 | 无票据调 E1/E2/E3/E4 全部返回 4xx | 4 条 curl（负向） |
| 2 | 票据换 task_id / step_id / plan_version 后失效 | 3 条篡改用例 |
| 3 | 同一票据第二次使用失败 | 1 条重放用例 |
| 4 | 过期票据失败（测试可注入短 TTL） | 1 条 |
| 5 | 并发两次确认，任务只执行一次 | 2 线程 + 产物计数 |
| 6 | 前端隐藏与恢复（`confirm_actions`）与安全层解耦 | 现有 78 项 node 测试 |

### 4.4 建议优先级

**先做 L1 + L2（约 200 行），再做 L3。**
理由：L1/L2 直接消灭 4 个入口的"无凭据执行"，是根因；L3 解决"谁点的"，但若无 L1，L3 只是给侧门加了门牌。

---

## 5. 明确声明

> **前端隐藏按钮（R2-D01）不是安全修复。**
>
> 本轮 R2-D01 只是让"误点"不发生。当前 4 个执行入口中，E2/E3/E4 **根本不经过 `workbench.html`**；E1 即使隐藏按钮，也能用 curl 直接发出。
>
> 因此 `B006R3-R01` 的等级**保持"高"**，`B005-R02` 状态为 `INVESTIGATED`（非 `FIXED`、非 `ACCEPTED`）。

---

## 6. 未做与未验证

| 项 | 状态 | 原因 |
|---|---|---|
| 运行时复现 E2 绕过 | 未做 | 需启服务 + 生产库，本轮禁止 |
| 并发双开实测 | 未做 | 同上 |
| 跨会话劫持实测 | 未做 | 同上 |
| 生产库中 12 条挂起任务是否可被 E2 确认 | 未做 | 需读生产库，本轮禁止（`[推断]` 可以） |
| 票据方案的具体代码 | 未写 | 需单独实施授权 |

---

**文件状态：`INVESTIGATED`**
**未获单独代码实施授权前，不修改任何与确认机制相关的代码。**
