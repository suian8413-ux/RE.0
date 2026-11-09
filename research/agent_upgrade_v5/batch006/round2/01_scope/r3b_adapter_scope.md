# R3-b 三个 Adapter 实施范围

**批次：** `V5-BATCH-20261107-006` 第二轮
**权限：** R1 清单编制，**未创建任何代码**
**目标：** 让 Character System 接上真实数据源，且**不改动任何既有文件**

---

## 1. 一个必须先解决的归属重叠

用户计划书 §5.2 C-06 把 `WorkbenchCharacterAdapter` 列在 **R3-a**；§6.2 Adapter 3 又把它列为 **R3-b 的第三个 Adapter**。

**同一文件出现在两个授权包里，必须先裁定归属，否则会出现"批了 R3-a 却不知道能不能改 R3-b 版本"的边界模糊。**

### 1.1 建议归属

| 组件 | 归属 | 交付标准 |
|---|---|---|
| `interfaces.py`（协议） | **R3-a** | 6 方法 ABC 定义 |
| `adapters/workbench.py` | **R3-a 建骨架，R3-b 补数据** | R3-a：`update_state` 缓存 + `snapshot()` 返回纯 dict；R3-b：`snapshot()` 补 `nav` / 通知队列 |
| `adapters/desktop.py` | **R3-a** | `probe()` 恒 `NONE` |
| `adapters/agent_event.py` | **R3-b** | 新建 |
| `adapters/task_state.py` | **R3-b** | 新建 |

### 1.2 为什么这样分（不是随意切的）

**分界线是"有没有外部数据源依赖"**：

- R3-a 的所有组件：**零外部依赖**，纯内存，可独立 import、独立测试、独立验收
- R3-b 的组件：**必须读数据库**（`task_events` / `tasks`），必须处理"数据源不可用"

这条线让 **R3-a 可以在 R3-b 之前单独批准、单独验收**，即使 R3-b 被推迟，R3-a 仍有完整价值（一个能跑的状态机）。

**所以本文件只定义 2 个全新 Adapter + 1 个增量完善。**

---

## 2. 可复用接口盘查（避免重复实现）

| 检查项 | 结果 | 结论 |
|---|---|---|
| 是否已有事件总线类 | **无**（`Bus`/`Emitter`/`Publisher`/`Subscriber`/`EventRouter` 零命中） | 需自建，但**只建 consumer，不建 bus** |
| Agent 的 `emit()` 是什么 | **函数参数回调**（`executor_v5.py:103`，`agent_core.py:195` 定义 `_emit`） | 不拦截、不替换、不包装 |
| 是否已有任务状态读取接口 | **有**：`TaskService.payload(task_id)`、`TaskStore.get()`、`TaskStore.list()` | **复用，不自建** |
| 是否已有事件读取接口 | **有**：`TaskStore.events(task_id, limit=300)` | **复用**，见 §4.2 |
| 是否已有会话反查 | **有**：`tasks.conversation_id` 列（38/38 有值） | **复用**，见 §4.3 |
| 前端是否已有发布订阅 | **有**：`store.js` 的 `subscribe`/`publish` | 前端侧复用，后端不涉及 |

**结论：R3-b 不新建任何"数据访问层"，全部复用 `TaskService` / `TaskStore` 现有方法。**

**但有一个缺口**：`TaskStore.events()` 是**按 task_id** 查的，**没有全局游标查询**（`events_since(cursor)`）。

§4.2 给出解决方案，**不新增 `store.py` 方法**。

---

## 3. 文件清单

```
src/character/adapters/
├── agent_event.py        ← 新增（R3-b）
├── task_state.py         ← 新增（R3-b）
└── workbench.py          ← 已由 R3-a 创建，R3-b 只补 snapshot() 的 nav 字段
```

**2 个新文件 + 1 处增量修改（在 R3-a 已授权的文件内）。**

**不新增、不修改任何 `src/agent/**`、`src/server/**`、`src/ui/**` 文件。**

---

## 4. 各 Adapter 精确边界

### 4.1 `AgentEventAdapter`

```python
class AgentEventAdapter:
    def __init__(self, task_store, task_id: str, conversation_id: str = "") -> None
    def poll(self) -> list[CharacterEvent]:
        """增量读取该 task 的新事件，已读过的跳过。"""
    def reset(self, task_id: str) -> None
    @property
    def cursor(self) -> int
```

**负责**：

| 职责 | 实现 |
|---|---|
| 接收 Agent 事件 | 调 `task_store.events(task_id)` 拉取 |
| 规范化 | 转 `CharacterEvent`（复用 R3-a `event_protocol.normalize`） |
| 去重 | 维护 `_cursor = max(event_id)`；`event_id <= _cursor` 全部丢弃 |
| 交给 manager | **不直接调 manager**——返回列表，由调用方 `manager.consume_many()` |

**明确不负责**：

| 不做 | 原因 |
|---|---|
| 执行工具 | 违反 B1 边界（Tool Registry 是唯一入口） |
| 修改 Task 状态 | TaskService 是唯一事实源（B3） |
| 直接连数据库 | 只经 `task_store` 抽象 |
| 生产事件 | **只消费**，不写回 → 天然无循环 |

### 4.2 关键设计：为什么只轮询单个 task，不做全局事件流

`TaskStore.events(task_id, limit=300)` 的签名决定了它**只能按任务查**。若要做全局流，必须新增 `events_since(cursor)` —— 那要改 `store.py`（既有文件，风险高）。

**三个方案对比**：

| 方案 | 做法 | 改动面 | 评价 |
|---|---|---|---|
| **A（采用）** | 只轮询**当前活跃 task_id**，用现有 `events(task_id)` | **零** | ✅ 满足需求 |
| B | 新增 `store.py::events_since()` | 改既有文件 | 需额外授权，且 `LIMIT` 语义要重设计 |
| C | adapter 自己 `sqlite3.connect` 只读查 | 绕过抽象层 | ❌ 破坏"Store 是唯一访问点" |

**采用 A 的理由**：

> Character 只需要回答"当前任务在做什么"。它**不需要知道全库发生过什么**。全局流是"任务中心页面"的需求，不是"看板娘"的需求。

**代价（必须承认）**：

- 切换任务时 `cursor` 会重置 → 若新任务有旧事件，会从最早 300 条开始读
- 缓解：`reset(task_id)` 时把 `cursor` 设为该任务**最新** event_id（从 `tasks.updated_at` 或先拉一次取 max），**只消费切换之后的事件**

**这个"只消费切换后事件"的行为必须在文档中写明**，否则用户会问"为什么我看不到历史事件的动画"。

### 4.3 `TaskStateAdapter`

```python
class TaskStateAdapter:
    def __init__(self, task_service) -> None
    def summary(self, task_id: str) -> dict:
        """只读任务摘要：status / goal / plan_version / conversation_id / 步骤计数。"""
    def resolve_conversation(self, task_id: str) -> str:
        """从 tasks.conversation_id 反查（§5.2 of r3a）。"""
    def nav_target(self, task_id: str) -> str:
        """返回前端跳转路径，如 /v5/pages/workbench.html?task=<id>"""
    def is_available(self) -> bool:
        """TaskService 是否可用（用于降级判断）"""
```

**负责**：

| 职责 | 实现 |
|---|---|
| 获取任务状态 | `task_service.payload(task_id)` 或 `task_service.tasks.get(task_id)` |
| 获取任务摘要 | 同上，裁剪为必要字段 |
| 反查会话 | `tasks.conversation_id` |
| 提供跳转信息 | 拼接 URL（**纯字符串，不含 HTML**） |

**明确不负责**：

| 不做 | 原因 |
|---|---|
| 改变 Task 状态 | 只读 |
| 重新规划 | 那是 `agent_core.replan_and_execute` 的职责 |
| 执行确认操作 | 那是 `/api/v5/chat` 的职责 |
| 写任何表 | 零写入 |

**降级设计**：

```python
def summary(self, task_id):
    try:
        return {...}
    except Exception as exc:
        return {"available": False, "reason": str(exc)[:120], "task_id": task_id}
```

**不抛异常，返回 `available: False`** → manager 据此把状态置 `OFFLINE`。

### 4.4 `WorkbenchCharacterAdapter` 的 R3-b 增量

只补一个方法：

```python
def snapshot(self) -> dict:
    return {
        "state": self._status.state.value,
        "label": _STATE_LABELS[self._status.state],
        "task_id": self._status.task_id,
        "task_status": self._status.task_status,
        "is_degraded": self._status.is_degraded,
        "nav": f"/v5/pages/workbench.html?task={self._status.task_id}"
               if self._status.task_id else "",
        "notifications": list(self._notifications[-5:]),
    }
```

**`nav` 与 `notifications` 是 R3-b 新增字段**，R3-a 版本只有前 5 个键。

**零前端改动**：这个 dict 由未来的 API 端点返回，R3-b **不新建端点**（端点属 SSE/工作台阶段）。

> **这意味着 R3-b 完成后，`snapshot()` 仍然只有测试能调**——没有 HTTP 入口。这是**诚实的状态**：`INTEGRATED` 不成立，只有 `UNIT_TESTED`。

---

## 5. 防循环事件（用户 §6.3 明确要求）

| 风险 | 机制 | 验证 |
|---|---|---|
| Character 写事件 → 再被自己消费 → 无限循环 | **Character 全程零写入**（无 `add_event`、无 `INSERT`、无 `UPDATE`） | 代码层断言：`grep -c "add_event\|INSERT\|UPDATE\|DELETE" src/character/` 必须为 0 |
| Adapter 之间互相触发 | 数据流向单向：`task_events` → AgentEventAdapter → manager → WorkbenchAdapter.snapshot（终点） | 无反向调用 |
| 重复事件无限触发 | `cursor` 单调递增 + manager `_seen` 双保险 | 测试 T-DUP |

**"零写入"是本设计的核心不变式**，应作为**自动化断言**而不是文档承诺：

```python
# tests/test_character_system.py
import re, pathlib
FORBIDDEN = re.compile(r"\b(add_event|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b", re.I)
for p in pathlib.Path("src/character").rglob("*.py"):
    hits = FORBIDDEN.findall(p.read_text(encoding="utf-8"))
    assert not hits, f"{p} 含写入语句: {hits}"
```

**这是可自动化的强断言**，且它的存在本身防止未来有人偷偷加写入。

---

## 6. 验收（用户 §6.3 七项）

| # | 要求 | 本设计如何满足 | 可验证性 |
|---|---|---|---|
| 1 | 输入输出协议一致 | 只用 R3-a 定义的 `CharacterEvent` / `CharacterStatus`，不引入新结构 | 类型注解检查 |
| 2 | 不产生循环事件 | §5 零写入不变式 + 自动化断言 | **可自动验证** |
| 3 | 重复事件不无限触发 | `cursor` + `_seen` | 测试 T-DUP |
| 4 | Agent 事件缺失时降级 | `poll()` 返回空列表，manager 保持当前状态 | 测试 T-NOEVENT |
| 5 | TaskService 不可用时离线 | `TaskStateAdapter.summary()` 返回 `available: False` → `OFFLINE` | 测试 T-OFFLINE |
| 6 | Character 异常不影响 Agent | Character 是**纯消费者**，Agent 不 import 它（§2 盘查确认零反向依赖） | 依赖图静态检查 |
| 7 | Adapter 可独立替换 | 全部实现 `interfaces.py` 的 ABC | `issubclass` 断言 |

**第 6 项的强证据**：`grep -rn "character" src/agent/ src/server/` 必须为 **0 命中**。这是"Agent 不知道 Character 存在"的机器可验证证据。

---

## 7. 测试清单

测试文件：`tests/test_character_adapters.py`（自执行脚本风格，需真实 SQLite 临时库）

| # | 用例 | 前置 | 断言 |
|---|---|---|---|
| A1 | 增量拉取 | 临时库插 3 条事件 | `poll()` 返回 3 条，`cursor == 3` |
| A2 | 二次拉取为空 | 同上再 `poll()` | 返回 `[]` |
| A3 | 新增后只返回新增 | 再插 2 条 | 返回 2 条 |
| A4 | 事件词未知 | 插 `diagnostic_write` | 返回 1 条 `CharacterEvent`，`normalize` 不丢弃 |
| A5 | 切换任务重置 | `reset(other_task)` | `cursor` 变为新任务 max，不返回旧事件 |
| B1 | 任务摘要 | 临时库插 1 条 task | `summary()` 含 `status`/`goal` |
| B2 | 会话反查 | task.conversation_id = "c1" | `resolve_conversation()` == "c1" |
| B3 | 任务不存在 | 查 `nope` | 返回 `available: False`，**不抛异常** |
| B4 | 跳转路径 | 有 task_id | `nav` 含 `?task=` |
| C1 | 零写入断言 | 扫 `src/character/**/*.py` | 无 `INSERT`/`UPDATE`/`add_event` |
| C2 | 零反向依赖 | 扫 `src/agent/**` `src/server/**` | 无 `import.*character` |
| D1 | 端到端（无 HTTP） | 临时库 + 3 事件 | `manager.consume_many(adapter.poll())` → 状态 `EXECUTING` |

**测试数据全部用 `tempfile.TemporaryDirectory()` + 真实 `TaskStore(root)`**，与现有 `test_v431_recovery.py:92` 的做法一致（Batch005 已确认这是仓库既有模式）。

**绝不连生产库**。

---

## 8. 与 SSE 阶段的关系（避免重复建设）

R3-b 的 `AgentEventAdapter.poll()` 和 SSE 的"事件推送"**看起来相似但不是一回事**：

| 维度 | R3-b Adapter | SSE（后续阶段） |
|---|---|---|
| 数据方向 | 服务端内部：DB → manager | 服务端 → 浏览器 |
| 传输 | 内存函数调用 | HTTP `text/event-stream` |
| 消费者 | CharacterManager | 前端 EventSource/fetch |
| 去重键 | `event_id` | `Last-Event-ID` |
| 共同点 | **都用 `event_id` 做游标** | **都用 `event_id` 做游标** |

**唯一可复用的是"用 event_id 做游标"这个模式，不是代码。** 不要在 R3-b 里提前实现 SSE 逻辑——那是两个不同的传输层。

**但要保持一致**：两者的游标语义必须相同（`event_id > cursor` 才算新），否则将来对接会出问题。**这条写进 `sse_contract.md` 的兼容性要求。**

---

## 9. 本单新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R2-R14` | `WorkbenchCharacterAdapter` 跨 R3-a/R3-b 两包，授权边界需明确 | 中 |
| `B006R2-R15` | 切换任务时 `cursor` 重置会丢失切换前事件（已设计为"只消费切换后"） | 低 |
| `B006R2-R16` | `snapshot()` 无 HTTP 入口，R3-b 完成后仍是 `UNIT_TESTED` 而非 `INTEGRATED` | 中（诚实标注，非缺陷） |
| `B006R2-R17` | 轮询间隔未定（`poll()` 由谁按什么频率调），R3-b 不包含调度器 | 中 |

> **R17 必须说明**：本设计是**被动拉取**，没有定时器。谁来调 `poll()`？答案是"未来的 SSE 循环或工作台轮询回调"。**R3-b 交付的是能力，不是调度。** 这一点若不写清，会被误认为"角色会自动更新"。

---

## 10. 待裁定

| ID | 事项 | 选项 |
|---|---|---|
| `R2-D05` | `WorkbenchCharacterAdapter` 是否按 §1.1 归属（R3-a 骨架 + R3-b 补数据） | A：按建议分／B：全部划入 R3-b／C：全部划入 R3-a |
| `R2-D06` | 是否接受"R3-b 完成后仍无 HTTP 入口" | A：接受（推荐，最小授权）／B：一并授权新建 `/api/v5/character` 端点 |

---

**文件状态：`READY_FOR_REVIEW`**
**本文件未创建任何代码文件。**
