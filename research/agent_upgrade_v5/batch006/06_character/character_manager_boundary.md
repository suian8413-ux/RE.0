# Character Manager 与 Adapter 边界

**批次**：`V5-BATCH-20261107-006`｜**开发线**：E 线
**权限**：R0 只读 + R1 文档｜**性质**：接口设计
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 一个必须先讲的架构判断

### 1.1 角色状态的两个实现位置

角色状态需要在两个地方存在：

| 位置 | 用途 | 为什么必须有 |
|---|---|---|
| **前端** | 渲染、交互、跳转 | 用户直接看到 |
| **后端** | 投递给桌宠 | 桌宠在本机，后端投递比浏览器跨域 POST 更可控 |

**两者如何保持一致？**

### 1.2 答案：不靠同步，靠确定性

```
        ┌───────────────────────────────┐
        │  同一条 SSE 流（唯一输入）      │
        └───────┬───────────────┬───────┘
                │               │
                ▼               ▼
    ┌───────────────────┐  ┌───────────────────┐
    │ 前端 character_   │  │ 后端 character/   │
    │ store.js          │  │ manager.py        │
    │ project_event()   │  │ project_event()   │
    └────────┬──────────┘  └────────┬──────────┘
             │                      │
             ▼                      ▼
        渲染 CharacterState   投递 CharacterSnapshot
```

**两个实现，同一输入，同一张映射表 → 输出必然一致。**

这是把「状态同步问题」转化为「契约一致性问题」的做法。同步问题很难测，契约问题可以用表驱动测试穷尽。

### 1.3 代价：双实现的漂移风险

| 风险 | 缓解 |
|---|---|
| Python 侧改了映射，JS 侧没改 | **同一份 22 条用例，两个实现各跑一遍**（契约测试） |
| 两侧对"粘性"理解不同 | 用例里明确 3 条粘性用例（T07/T08/T09） |
| 两侧对未知状态兜底不同 | 用例 T14/T18 强制 `WARNING` |

**这是本设计唯一的实质风险，且可以被测试覆盖。** 若不接受该风险，替代方案是"只在前端实现，后端不投递桌宠"——但那意味着放弃桌宠桥接。

---

## 2. CharacterManager（后端）

### 2.1 职责

| 做 | 不做 |
|---|---|
| 接收 L2 事件，计算 L3 状态 | ❌ 不读数据库 |
| 维护 `active_task_id` | ❌ 不调用工具 |
| 维护 `connection` 维度 | ❌ 不写文件（除 adapter 的投递） |
| 向 adapter 投递快照 | ❌ 不推送 SSE（它**消费** SSE，不是生产） |
| 统计错误数 | ❌ 不修改任务状态 |

**关键**：`CharacterManager` **不是 SSE 的生产者**。SSE 由 A 线的 `task_events` 驱动。Manager 是**消费者**——它订阅同一份事件，或由事件写入方调用 `ingest()`。

### 2.2 接口

```python
class CharacterManager:
    def __init__(self, config: CharacterConfig,
                 adapter: CharacterAdapter | None = None) -> None: ...

    def ingest(self, event: Mapping[str, Any]) -> CharacterSnapshot:
        """单条 L2 事件入口。幂等（event_id <= last_seen 直接返回当前快照）。
        该方法不抛异常——内部全部捕获并计数。"""

    def sync_snapshot(self, task_status: str | None) -> CharacterSnapshot:
        """页面刷新/启动时用任务快照重置状态。"""

    def set_connection(self, online: bool) -> CharacterSnapshot:
        """连接维度。与任务状态正交。"""

    def snapshot(self) -> CharacterSnapshot:
        """只读当前快照。供 UI/端点读取。"""

    def close(self) -> None:
        """释放 adapter。"""
```

### 2.3 快照结构

```python
@dataclass(frozen=True)
class CharacterSnapshot:
    state: CharacterState          # 渲染态（已含 OFFLINE 覆盖）
    task_state: CharacterState     # 任务投影态（不含 OFFLINE）
    connection: str                # "ONLINE" | "OFFLINE"
    task_id: str | None
    step_id: str | None
    logical_type: str | None
    summary: str
    updated_at: str                # ISO8601
    last_event_id: int
    errors: int                    # 累计异常数，用于观测降级
```

**为什么 `state` 与 `task_state` 都给**：见 `character_state_model.md` §5.5。重连后只需改 `connection`，`task_state` 保留，无需重放。

### 2.4 不阻塞的实现要求

所有对外方法的**签名上不出现 `raise`**。实现上：

```python
def ingest(self, event):
    try:
        ...
    except Exception as exc:
        self._errors += 1
        logger.warning("character ingest 失败: %s", exc)
        return self.snapshot()     # 返回当前态，不抛
```

**可测**：传入一个畸形事件（缺 `event_type`、`event_id` 为字符串、`None`），断言返回快照且 `errors` 递增，**不抛异常**。

### 2.5 谁调用 `ingest()`

| 候选 | 评价 |
|---|---|
| TaskService 写事件后调用 | **会产生硬依赖**，违背 4.1 不阻塞 |
| 一个独立的 SSE 旁路订阅者 | ⚠️ 需要新增线程/连接，成本高 |
| **A 线的 SSE 生成器内部调用** | ⚠️ 会让 SSE 推送与角色耦合 |
| **A 线提供事件总线回调注册** | ✅ 最干净，但需 A 线改动 |
| **不调用**（第一阶段后端 Manager 不接生产） | ✅ 零风险，但后端角色态不更新 |

**建议：第一阶段选最后一项。**

理由：第一阶段的角色展示**完全在前端**。后端 Manager 的唯一用途是投递桌宠，而**桌宠不存在**（见 `desktop_companion_investigation.md`）。为一个不存在的消费者引入 Agent → Character 的调用链，是**纯粹的风险，没有收益**。

**因此第一阶段 `CharacterManager` 的状态是：`DESIGNED` + `UNIT_TESTED`（脱离 Agent 单独测），但不是 `INTEGRATED`。**

这是诚实的边界，必须写进验收表。

---

## 3. CharacterAdapter（抽象）

### 3.1 接口

```python
class CharacterAdapter(ABC):
    @abstractmethod
    def deliver(self, snapshot: CharacterSnapshot) -> None:
        """投递快照。实现方必须保证不抛异常、不阻塞超过 100ms。"""

    def close(self) -> None:
        """默认空实现。"""
```

**契约**：`deliver()` **必须**在 100ms 内返回。超时的实现应自行降级为异步队列。这是为了让 `CharacterManager.ingest()` 保持快速。

### 3.2 三个实现

| 实现 | 消费者 | 第一阶段状态 |
|---|---|---|
| `WorkbenchCharacterAdapter` | 同进程的端点/队列 | **`NOT_APPLICABLE`**（见 §3.3） |
| `DesktopCompanionAdapter` | 桌宠 | **`NOT_IMPLEMENTED`**（无对象） |
| `NullAdapter` | 无 | ✅ **`READY`**——默认实现，什么都不做 |

### 3.3 为什么 `WorkbenchCharacterAdapter` 第一阶段是 `NOT_APPLICABLE`

它的作用是：把后端角色状态暴露给工作台。

但工作台的角色状态**来自前端自己的 `character_store.js`**，不来自后端。原因：

1. 前端已在消费 SSE，自己算一遍成本极低（纯函数）
2. 若走后端端点，需要新增 `GET /api/v5/character/state`，**需要 A 线 R3 改动**
3. 而前端算出的结果与后端**必然相同**（§1.2 确定性）——多绕一圈没有信息增益

**结论**：`WorkbenchCharacterAdapter` 保留在设计中，但**第一阶段不实现**。它是一个为"未来需要服务端统一角色态"预留的插槽。

**这不是偷懒，是拒绝写没人用的代码。**

---

## 4. 前端 CharacterStore（真正的工作台实现）

### 4.1 接口

```javascript
// src/ui/v5/js/character/character_store.js
export class CharacterStore {
  constructor() { this._state = 'IDLE'; this._subs = new Set(); this._lastId = 0; }

  ingest(rawEvent) { /* L2 → project → 通知订阅者 */ }
  syncSnapshot(taskStatus) { /* 快照投影 */ }
  setConnection(online) { }
  getSnapshot() { /* 返回 {state, taskState, connection, taskId, summary} */ }
  subscribe(fn) { /* 返回 unsubscribe */ }
}
```

### 4.2 与 `api_client.js` 的关系

**不修改 `api_client.js`**（属 B 线/A 线共有）。

`character_bridge.js` 自行建立 SSE 连接：

```javascript
// 不依赖 api_client 的 taskEvents（它是 JSON 实现，见 B005_02）
const es = new EventSource(`/api/tasks/${taskId}/events`);
es.addEventListener('task_started', e => store.ingest(JSON.parse(e.data)));
// ... 或用一个通配监听
```

**问题**：`EventSource` 只能按 `event:` 名监听，无法通配。而服务端每条事件的 `event:` 名都不同（`app.py:558`）。

**两个解法**：

| 解法 | 做法 | 代价 |
|---|---|---|
| **A** 为 12 个事件名各注册一次 `addEventListener` | 12 行，**但新增事件词时会漏** | 低，需维护清单 |
| **B** 要求 A 线统一用 `event: message` + 在 data 里带 type | 需 A 线改，破坏现有 12 个命名事件 | 中 |

**建议 A**，并把 12 个事件名做成常量数组，与投影表同源。这样"新增事件词"时两处一起改（同一文件内）。

### 4.3 与视图的关系

`character_view.js` 只做两件事：

```javascript
store.subscribe(snap => render(snap));        // 渲染
el.addEventListener('click', () => navigate(snap.taskId));  // 跳转
```

**视图不含任何状态推导逻辑。** 这条约束保证"角色显示错误"时，问题必然在 `project()` 或 `ingest()`，而不是散布在 DOM 操作里。

---

## 5. 模块依赖图（含禁止边）

```
允许：
  character_view.js  →  character_store.js
  character_bridge.js →  character_store.js
  character_store.js →  states.js（同层，纯函数）
  manager.py         →  states.py, events.py, adapters/base.py
  adapters/desktop.py →  adapters/base.py

禁止（grep 即失败）：
  src/character/**        →  src.agent.tools.*            ❌
  src/character/**        →  src.agent.runtime.service    ❌
  src/character/**        →  sqlite3                      ❌
  src/character/**        →  src.server.app               ❌
  character/*.js          →  api_client.js（直接 import）  ⚠️ 建议禁止，由 bridge 负责
  character/*.js          →  states.js 的 TASK_STATES     ❌（不得复用任务状态表）
```

### 5.1 最后一条为什么重要

若角色复用了 `TASK_STATES`，那么：
- 角色状态就**等于**任务状态 → 违反"不得替代"
- 前端一旦给 `TASK_STATES` 加键，角色自动跟着变 → 失去独立性
- 而 `TASK_STATES` 有 4 个死键（`PAUSED`/`QUEUED`/`WAITING_USER`/`NEEDS_REVIEW`），角色会继承这 4 个无意义状态

**测试**：断言 `Object.keys(CHARACTER_STATES).length === 10` 且与 `TASK_STATES` 无交集（除语义相近但命名不同的）。

---

## 6. 错误隔离的三个层次

| 层 | 隔离方式 | 验证 |
|---|---|---|
| **进程级** | 前端角色与后端 Agent 天然分离（浏览器 vs 服务端） | 不必测 |
| **模块级** | `src/character/` 不被 Agent import（§5 禁止边） | grep 静态检查 |
| **调用级** | `ingest()` / `deliver()` 不抛异常 | 单测：注入畸形输入 |

**最强的隔离是"没有调用"**——第一阶段后端 Manager 完全不接入 Agent（§2.5），因此"角色故障影响 Agent"在物理上不可能发生。这是比"用 try/except 包住"更可靠的保证。

---

## 7. 第一阶段实施清单（R3 授权后）

| # | 文件 | 内容 | 可独立测试 |
|---|---|---|---|
| 1 | `src/character/states.py` | 10 态枚举 + `project_event` + `project_snapshot` | ✅ 22 条用例 |
| 2 | `src/character/events.py` | `CharacterEvent` dataclass + `to_character_event()` | ✅ |
| 3 | `src/character/manager.py` | `CharacterManager` + `NullAdapter` | ✅ |
| 4 | `src/character/adapters/base.py` | `CharacterAdapter` ABC | — |
| 5 | `src/ui/v5/js/character/states.js` | JS 版投影（与 #1 同表） | ✅ 同一份 22 条 |
| 6 | `src/ui/v5/js/character/character_store.js` | `CharacterStore` | ✅ |
| 7 | `src/ui/v5/js/character/character_bridge.js` | SSE 订阅 | ✅（mock EventSource） |
| 8 | `src/ui/v5/js/character/character_view.js` | 渲染 + 交互 | 需 DOM |
| 9 | `src/ui/v5/css/character.css` | 样式 | — |

**9 个文件，全部新增，零修改现有文件。**

### 7.1 与 B 线的接口点

`character_view.js` 需要一个**挂载点**。B 线主工作台需提供：

```html
<div id="character-mount" data-collapsed="false"></div>
```

**这是 E 线对 B 线的唯一需求**（一个 div + 一个属性）。若 B 线主工作台未就位，E 线可用独立测试页验证。

---

## 8. 状态

| 项 | 值 |
|---|---|
| 文档状态 | `READY_FOR_USER_REVIEW` |
| 已创建代码 | **0** |
| 第一阶段可独立测试的文件 | 7 / 9（除 view 与 css） |
| 对 A 线依赖 | 5 项 SSE 需求（见 `character_event_protocol.md` §6） |
| 对 B 线依赖 | 1 个挂载 `div` |
| 待裁定 | 前端 12 个 `addEventListener` vs 统一 `message` 事件（§4.2） |
