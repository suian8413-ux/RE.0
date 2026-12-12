# Character System 架构

**批次**：`V5-BATCH-20261107-006`｜**开发线**：**E 线**
**权限**：R0 只读 + R1 文档｜**性质**：**接口设计，零代码实施**
**状态**：`READY_FOR_USER_REVIEW`

---

## 0. 一个必须先说清楚的事实

**当前代码库中不存在任何看板娘或桌宠实现。**

本批次做了以下只读核查，结论是零证据：

| 核查项 | 命令/范围 | 结果 |
|---|---|---|
| 关键词全仓检索 | `live2d`、`moc3`、`model3.json`、`看板娘`、`桌宠`、`character`、`companion`、`pet`、`avatar` | **0 命中**（排除 `research/` 历史文档） |
| 目录扫描 | 根目录、`src/ui/`、`models/`、`assets/`、`static/` | 无角色类目录 |
| 空目录识别 | `frontend/`、`api/` | 存在但**均为 0 文件** |
| `src/ui` 实际内容 | 11 个文件（7 html + 3 js + 1 css） | 无角色资源 |
| D 盘顶层 | 46 个目录 | 无可识别的桌宠/角色程序目录 |

**因此 E 线的性质必须重新定义**：

> ~~把现有看板娘迁移进 V5.0~~
> → **从零建立 Character System，并为「未来可能存在的桌宠」预留适配位。**

这不是坏消息，反而消除了一个隐患：**不存在"迁移时破坏原程序"的风险**，也不存在"为了兼容旧实现而背上历史包袱"的约束。但代价是：**桌宠适配层在设计阶段完全无法验证**，它只能是一个**能力探测接口**，不能是具体实现。

这条事实直接影响 E 线验收标准：**「桌宠接口调查完成」这一项，本批次的交付是「调查已执行且结论为空」**，不是"接入成功"。

---

## 1. 架构定位

Character System 是 V5.0 的**第 5 个正式模块**，与 Agent Core、TaskService、Tool Registry、UI 并列。

它**不是**：
- Agent Core 的子功能
- 某个页面的装饰组件
- 独立小项目

```
                    ┌──────────────────────────────────┐
                    │         Agent Core                │
                    │  （LangGraph / Plan / Tool 调用）  │
                    └───────────────┬──────────────────┘
                                    │ 发布领域事件（权威源）
                                    ▼
                    ┌──────────────────────────────────┐
                    │      Agent Event Bus              │
                    │   （= 现有 task_events + SSE）     │
                    └───────────────┬──────────────────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              │                     │                     │
              ▼                     ▼                     ▼
    ┌─────────────────┐   ┌──────────────────┐  ┌──────────────────┐
    │  Workbench UI   │   │ TaskService 视图  │  │ Character System │
    │ （任务/3D/产物） │   │  （任务中心页）    │  │   （角色表现）    │
    └─────────────────┘   └──────────────────┘  └────────┬─────────┘
                                                          │
                                          ┌───────────────┴───────────┐
                                          ▼                           ▼
                              ┌────────────────────┐     ┌──────────────────────┐
                              │ WorkbenchCharacter │     │ DesktopCompanion     │
                              │ Adapter（进程内）   │     │ Adapter（能力探测）   │
                              └────────────────────┘     └──────────────────────┘
```

### 1.1 数据流向是单向的

```
Agent 事件 ──► Character State ──► 角色表现
                （单向，不可逆）
```

**角色不能反向写入 Agent 状态。** 用户点击角色跳转到任务详情，走的是**普通导航**，不是"通过角色修改任务"。

这条约束的实现方式：`CharacterManager` 只暴露读取接口给 UI；唯一的写入口是 `ingest(event)`，且只接受来自 Event Bus 的事件。

---

## 2. 模块划分

| 模块 | 职责 | 依赖 | 可否独立测试 |
|---|---|---|---|
| `states.py` | 状态枚举 + 投影函数（纯函数） | **零依赖** | ✅ 最容易 |
| `events.py` | 事件结构 + 校验 | 仅标准库 | ✅ |
| `manager.py` | 活跃任务跟踪 + 状态计算 + 订阅分发 | `states`、`events` | ✅ 可脱离 Agent |
| `adapters/base.py` | 适配器抽象接口 | `states` | ✅ |
| `adapters/workbench.py` | 进程内适配（给前端推送） | `manager` | ✅ |
| `adapters/desktop.py` | 桌宠能力探测 + 尽力投递 | `manager` | ✅（探测可 mock） |
| 前端 `character_view.js` | 渲染 + 交互 | HTTP/SSE | 需浏览器 |
| 前端 `character_bridge.js` | SSE 事件 → 角色状态 | `api_client` | 需 jsdom |

**关键设计**：`states.py` 是**纯函数模块**，不含 IO、不含时间、不含随机。这让"角色状态与任务状态一致"成为一条**可以用表驱动测试穷尽验证**的性质，而不是需要跑端到端才能看的现象。

---

## 3. 规划目录结构（R3 实施时创建）

```
src/character/                     ← 新增，不改动现有目录
├── __init__.py
├── states.py                      ← CharacterState + project()
├── events.py                      ← CharacterEvent + validate()
├── manager.py                     ← CharacterManager
├── config.py                      ← 角色配置（ID/名称/资源路径）
└── adapters/
    ├── __init__.py
    ├── base.py
    ├── workbench.py
    └── desktop.py

src/ui/v5/js/character/            ← 新增
├── character_store.js
├── character_view.js
└── character_bridge.js

src/ui/v5/css/character.css        ← 新增
```

**文件所有权**：以上全部为 **E 线独占**。A/B/C/D 四线**不得修改**这些文件。

**反向约束**：E 线**不得修改** `src/server/app.py`、`src/server/v5_agent_api.py`、`src/agent/**`、`src/ui/v5/js/api_client.js`、`src/ui/v5/js/states.js`。

> **这意味着**：如果角色需要后端新增端点（如 `GET /api/v5/character/state`），必须由 **A 线**实施，E 线只提接口需求。这是 A/E 两线唯一的耦合点，需在任务板登记。

---

## 4. 四条硬约束

这四条是 E 线能否合格的分水岭，每一条都对应一个可执行的测试。

### 4.1 不阻塞（Non-blocking）

**要求**：Character System 的任何异常**不得**影响 Agent 任务执行。

**实现**：

```python
def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as exc:          # noqa: BLE001 — 故意吞掉
        _errors += 1                   # 计数用于观测
        logger.warning("character 降级: %s", exc)
        return None
```

所有从 Agent/TaskService 侧调过来的钩子**必须**经过 `_safe`。

**测试**：注入一个必抛异常的 CharacterManager，跑完整任务，断言 `task.status == COMPLETED` 且 `character_errors >= 1`。

### 4.2 不伪造（No fabrication）

**要求**：角色状态**只能**由真实事件驱动。**禁止**用 `setTimeout` / 定时器 / 轮询猜状态。

**禁止模式**（明确列举，便于审查）：

```javascript
// ❌ 全部禁止
setTimeout(() => setState('EXECUTING'), 3000);       // 定时器推进
if (elapsed > 5000) setState('COMPLETED');            // 时间推断
setState('THINKING'); // 用户点发送后立即设，不等后端事件  ← 见下方说明
```

**关于最后一条的边界**：用户点击"发送"后立即显示 THINKING 是**允许的**，但必须满足：① 该状态标记为 `optimistic: true`；② 若 3 秒内未收到任何真实事件，**必须回退到 IDLE 并显示"未收到响应"**；③ 不得从 optimistic 状态直接跳到 COMPLETED。

**测试**：断网后触发任务，断言角色状态停在最后一条真实事件对应的状态，**不自行推进**。

### 4.3 不越权（No privilege escalation）

**要求**：角色不能直接调用工具、不能写 TaskService、不能读写生产数据。

**实现**：`src/character/` 下**不得出现**以下 import：

```
src.agent.tools.*        ❌
src.agent.runtime.service ❌
sqlite3                   ❌
open(..., "w")            ❌
```

**静态检查**：CI 中加一条 grep 规则，命中即失败。这是一条**可机器执行**的约束。

### 4.4 不替代（No substitution）

**要求**：`CharacterState` **不得**替代 `TaskStatus` 或 `StepStatus`。

**实现**：`CharacterState` 是独立枚举，**不继承、不复用** `states.js` 的 `TASK_STATES`。二者通过 `project()` 单向映射。

**测试**：断言 `CharacterState` 的成员数量与 `TASK_STATES` 不同（10 vs 12），且 `project()` 是满射但非单射（多对一）。

---

## 5. 与其它四线的接口关系

| 生产者 | 消费者 | 接口 | 归属 | 状态 |
|---|---|---|---|---|
| Agent Core | 前端 + Character | **SSE**（`/api/tasks/<id>/events`） | A 线 | 契约待冻结 |
| 前端 `character_bridge` | `character_store` | 进程内回调 | E 线 | 本批次设计 |
| `character_store` | `character_view` | 订阅模式 | E 线 | 本批次设计 |
| TaskService | Character | 任务快照（可选） | A 线 | **待裁定**，见 §6 |
| Character | UI 导航 | `navigate(taskId)` | B 线 | 本批次设计 |
| Character | Desktop Companion | 能力探测 + 尽力投递 | E 线 | **无法验证** |

---

## 6. 三个需要裁定的设计问题

### 6.1 `conversation_id` 的来源

用户给出的事件结构含 `conversation_id`，但实测：

| 事实 | 位置 |
|---|---|
| `task_events` 表**只有 7 列** | `store.py:65-74` |
| 7 列 = `event_id` / `task_id` / `ts` / `event_type` / `step_id` / `status` / `detail` | 同上 |
| **`conversation_id` 不在其中** | 同上 |
| 但 `tasks` 表**有** `conversation_id` | `store.py:48-62` |

**三个选项**：

| 选项 | 做法 | 代价 | 归属 |
|---|---|---|---|
| **A** | 前端从自身会话上下文补（点发送时已知 sessionId） | 零改动；但刷新后丢上下文 | E 线自查表 |
| **B** | SSE 推送时 join `tasks` 表补 `conversation_id` | 改 A 线代码 | **A 线 R3** |
| **C** | 角色事件不要求 `conversation_id` | 零改动；少一个关联维度 | 修改协议 |

**建议：选 A，并在协议中把 `conversation_id` 标记为 `optional`。** 理由：角色展示不需要跨会话关联；`task_id` 已足够定位。

### 6.2 是否需要后端 `GET /api/v5/character/state`

**场景**：页面刷新后，角色应显示当前活跃任务的真实状态，而不是 IDLE。

**选项**：

| 选项 | 做法 | 代价 |
|---|---|---|
| **A** | 刷新后从 `GET /api/tasks?status=RUNNING` 拉一次，前端选最新一条做投影 | 零后端改动，复用现有端点 |
| **B** | 新增 `GET /api/v5/character/state` | 需 A 线实施 + R3 |

**建议：选 A。** 第一阶段不上角色专属后端端点，避免 A/E 耦合。

### 6.3 桌宠适配器的验证边界

**无法验证**的现状决定了：`DesktopCompanionAdapter` 在 Batch006 **只能是接口 + 假实现（stub）**，**不能**声称"已接入"。

**这必须在验收表中明确标注为 `NOT_IMPLEMENTED`**，而不是"部分完成"。

---

## 7. E 线本批次交付边界

| # | 交付项 | 本批次状态 |
|---|---|---|
| 1 | Character System 目录与模块边界 | **`DESIGNED`**（本文件） |
| 2 | 角色状态枚举 | **`DESIGNED`**（`character_state_model.md`） |
| 3 | 事件协议 | **`DESIGNED`**（`character_event_protocol.md`） |
| 4 | Character Manager 接口 | **`DESIGNED`**（`character_manager_boundary.md`） |
| 5 | WorkbenchCharacterAdapter 接口 | **`DESIGNED`**（同上） |
| 6 | Character UI 组件 | **`NOT_STARTED`**（需 B 线工作台就位） |
| 7 | Agent 事件 → 角色状态映射 | **`DESIGNED`**（投影表） |
| 8 | 点击角色查看任务 | **`NOT_STARTED`** |
| 9 | 角色状态变化测试 | **`DESIGNED`**（表驱动用例，未执行） |
| 10 | 桌宠能力调查 | **`INVESTIGATED`（结论：零证据）** |

> **零代码。** 全部为接口与契约。第 6、8 项必须等 B 线主工作台和 R3 授权。

---

## 8. 状态

| 项 | 值 |
|---|---|
| 文档状态 | `READY_FOR_USER_REVIEW` |
| 已创建代码文件 | **0** |
| 已修改现有文件 | **0** |
| 待裁定 | §6.1（`conversation_id`）、§6.2（是否要后端端点） |
