# R3-a Character System 首批实施范围

**批次：** `V5-BATCH-20261107-006` 第二轮
**权限：** 本文件为 R1 清单编制，**未创建任何代码**
**目标：** 把 Character System 从设计文档变成**可 import、可测试、可运行**的模块

---

## 1. 前置事实（决定设计约束）

| # | 事实 | 依据 | 对设计的影响 |
|---|---|---|---|
| 1 | `src/character/` **不存在** | `ls -d src/character` → NOT EXIST | 全新目录，零历史包袱 |
| 2 | **无事件总线类** | 检索 `class .*(Bus\|Emitter\|Publisher\|Subscriber\|EventRouter)` → 零命中 | 不能"复用现有总线"；R3-a **不自建总线**（避免与 Agent 竞争） |
| 3 | Agent 的 `emit()` 是**函数参数回调** | `executor_v5.py:103` 等，`agent_core.py:195` 定义 `_emit` | Character 只做**消费者**，不拦截 `emit` |
| 4 | `src/` 顶层 7 个目录全为**小写单数** | `agent`/`inference`/`preprocess`/`server`/`train`/`ui`/`utils` | `character` 命名合规 |
| 5 | `src/agent/__init__.py` **为空**；`src/server/__init__.py` **仅注释** | `cat` 实测 | 新包 `__init__.py` 保持极简 |
| 6 | **pytest 不存在**，36 个测试全是自执行脚本 | `No module named pytest`；`unittest discover` → 0 | 测试必须用 `python tests/xxx.py` 风格 |
| 7 | `task_events` 表**只有 7 列，无 `conversation_id`**；但 **`tasks` 表有 `conversation_id` 且 38 条全有值** | `store.py:65-74`；`PRAGMA table_info(tasks)` 实测 | 见 §5.2——**可通过 `task_id` 反查会话，不必依赖调用方注入** |
| 8 | 现有枚举风格为 `class X(Enum)` | `protocol.py:34-37` | `CharacterState` 用 `Enum`，不用 `StrEnum` |
| 9 | 现有数据结构风格为 `@dataclass` | `protocol.py:40-51` `ToolResult` | `CharacterEvent` 用 `frozen dataclass` |

---

## 2. 目录与文件清单

```
src/character/                      ← 全新
├── __init__.py                     空（仅 docstring，与 src/agent/__init__.py 一致）
├── models.py                       CharacterState / CharacterEvent / CharacterProfile
│                                   / CharacterCapabilities / CharacterStatus
├── event_protocol.py               事件词常量、规范化、去重键
├── state_mapper.py                 真实事件 → CharacterState
├── manager.py                      CharacterManager
├── interfaces.py                   ICharacterAdapter 协议（ABC）
└── adapters/
    ├── __init__.py                 空
    ├── workbench.py                WorkbenchCharacterAdapter
    └── desktop.py                  DesktopCompanionAdapter（probe → NONE）
```

**7 个源文件 + 2 个 `__init__.py`。**

### 2.1 与用户计划书 5.2 结构的差异

| 用户结构 | 本清单 | 说明 |
|---|---|---|
| `models.py` | ✅ 同名 | — |
| `event_protocol.py` | ✅ 同名 | — |
| `state_mapper.py` | ✅ 同名 | — |
| `manager.py` | ✅ 同名 | — |
| `interfaces.py` | ✅ 同名 | — |
| `adapters/workbench.py` | ✅ 同名 | — |
| `adapters/desktop.py` | ✅ 同名 | — |

**完全遵循用户结构，零偏离。** 唯一补充是 `__init__.py`（Python 包必需）。

---

## 3. 各文件职责（精确到类/函数签名）

### 3.1 `models.py`

```python
class CharacterState(Enum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    PLANNING = "PLANNING"
    EXECUTING = "EXECUTING"
    WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
    COMPLETED = "COMPLETED"
    WARNING = "WARNING"
    ERROR = "ERROR"
    OFFLINE = "OFFLINE"
```
**10 态，与用户 3.2 列表逐项一致。**

```python
@dataclass(frozen=True)
class CharacterEvent:
    event_id: str            # 幂等键（见 §5.1）
    event_type: str          # 真实事件词（§4）
    timestamp: str           # ISO8601 或 "YYYY-MM-DD HH:MM:SS"
    conversation_id: str     # 来源见 §5.2
    task_id: str
    step_id: str
    payload: dict
    source: str              # 追踪来源："task_events" / "agent_emit" / "manual"
```

```python
@dataclass(frozen=True)
class CharacterProfile:
    character_id: str
    display_name: str
    renderer: str            # "workbench" / "desktop" / "none"
    asset_ref: str           # 视觉资源引用；第一版可为空

@dataclass(frozen=True)
class CharacterCapabilities:
    can_render: bool
    can_animate: bool
    can_notify: bool
    can_receive_input: bool
    probe_result: str        # "AVAILABLE" / "NONE" / "ERROR"

@dataclass(frozen=True)
class CharacterStatus:
    state: CharacterState
    task_id: str
    task_status: str         # 原始 TaskStatus，**不替代**
    updated_at: str
    last_event_id: str
    is_degraded: bool
```

**关键约束**：`CharacterStatus.task_status` 保存**原始后端状态词**，与 `state` 并存。这是「角色状态不替代任务状态」的**数据层保证**，不是文档承诺。

### 3.2 `event_protocol.py`

```python
# 真实事件词全集（15 个，见 §4）
TASK_EVENTS = frozenset({...})
STEP_EVENTS = frozenset({...})
ALL_EVENTS  = TASK_EVENTS | STEP_EVENTS

def normalize(raw: dict) -> CharacterEvent | None:
    """把 task_events 行 / emit dict 统一为 CharacterEvent。
    未知 event_type 返回 None（不抛异常，不猜）。"""

def dedup_key(event: CharacterEvent) -> str:
    """event_id 优先；缺失时退化为 (task_id, step_id, event_type, timestamp) 哈希。"""
```

### 3.3 `state_mapper.py`

```python
def map_event(event: CharacterEvent, current: CharacterState) -> CharacterState:
    """单事件 → 下一状态。纯函数，无副作用，不读数据库。"""
```

**核心逻辑表见 §4.2。** 必须处理 `task_finished` 的**多义性**（同时看 `event_type` 和 `payload["status"]`）。

### 3.4 `manager.py`

```python
class CharacterManager:
    def __init__(self, profile: CharacterProfile | None = None,
                 max_events: int = 200) -> None
    def current(self) -> CharacterStatus
    def consume(self, event: CharacterEvent) -> CharacterStatus
    def consume_many(self, events: list[CharacterEvent]) -> CharacterStatus
    def bind_task(self, task_id: str, task_status: str) -> None
    def unbind(self) -> None
    def snapshot(self) -> dict
```

**四个强制行为**：

| 行为 | 实现要求 |
|---|---|
| 幂等 | `consume()` 必须维护 `_seen: OrderedDict[event_id, None]`（FIFO 上限 `max_events`），重复 event_id 直接返回当前状态 |
| 未知事件 | `state_mapper` 返回 `current` 不变，**不抛异常** |
| 缺 task_id | 允许（`task_id=""`），状态仍可更新，`CharacterStatus.task_id` 保持空 |
| 降级 | 任何内部异常 → `is_degraded=True` + 状态置 `WARNING`，**异常不向外抛** |

**第一版进程内状态，零持久化**（用户 5.2 C-04 明确允许）。

### 3.5 `interfaces.py`

```python
class ICharacterAdapter(ABC):
    @abstractmethod
    def initialize(self, profile: CharacterProfile) -> CharacterCapabilities: ...
    @abstractmethod
    def update_state(self, status: CharacterStatus) -> None: ...
    @abstractmethod
    def notify(self, message: str, level: str = "info") -> None: ...
    @abstractmethod
    def interact(self) -> dict | None: ...
    @abstractmethod
    def probe(self) -> CharacterCapabilities: ...
    @abstractmethod
    def shutdown(self) -> None: ...
```

**6 个方法，与用户 5.2 C-05 逐项一致。**

### 3.6 `adapters/workbench.py`

```python
class WorkbenchCharacterAdapter(ICharacterAdapter):
    """不渲染 HTML（渲染在前端），只生产前端可直接消费的 JSON。"""
    def update_state(self, status) -> None:   # 缓存 current_status
    def snapshot(self) -> dict:
        # {"state": "EXECUTING", "label": "执行中", "task_id": "...",
        #  "task_status": "RUNNING", "nav": "/v5/pages/workbench.html?task=<id>"}
```

**关键**：`nav` 字段提供任务跳转所需信息（用户 C-06 要求），**不含任何 HTML/JS**。

### 3.7 `adapters/desktop.py`

```python
class DesktopCompanionAdapter(ICharacterAdapter):
    def probe(self) -> CharacterCapabilities:
        return CharacterCapabilities(..., probe_result="NONE")
    # 所有方法不抛异常，全部 no-op
```

**硬性要求**：`probe_result` 恒为 `"NONE"`（无桌宠，见 `batch006/06_character/desktop_companion_investigation.md`）。**不得返回 `"AVAILABLE"`，不得伪造连接。**

---

## 4. 事件 → 状态映射（必须用真实事件词）

### 4.1 真实事件词全集（15 个，实测）

**task 级（8）**：

| 词 | 生产条数 | 源码位置 |
|---|---|---|
| `task_created` | 38 | `service.py` create_task |
| `task_started` | 60 | `service.py` / `agent_core.py` |
| `task_finished` | 58 | `service.py` 终态统一出口 |
| `task_confirmed` | 24 | `service.py` confirm |
| `task_failed` | 1 | `service.py` |
| `task_interrupted` | 3 | `service.py:82` `_recover_stale` |
| `task_cancelled` | 0（源码有） | `service.py` cancel |
| `task_rejected` | 0（源码有） | `v5_agent_api.py:159` |

**step 级（5）**：

| 词 | 生产条数 |
|---|---|
| `step_started` | 135 |
| `step_succeeded` | 93 |
| `step_needs_confirmation` | 36 |
| `step_skipped` | 3 |
| `step_failed` | 2 |

**其它（2）**：

| 词 | 生产条数 | 说明 |
|---|---|---|
| `cancel_requested` | 0（源码有） | 取消请求已登记 |
| `diagnostic_write` | **1** | **源码零命中 → 手工/历史写入**，`state_mapper` 必须能容忍 |

**合计 15 词。** 生产实际出现 **12 词**（缺 `task_cancelled`、`task_rejected`、`cancel_requested`）。

> **`diagnostic_write` 是重要样本**：它证明"存在非源码产生的事件行"。`state_mapper` **不能假设事件词封闭**，必须对未知词静默保持。

### 4.2 映射表

| 事件 | 附加条件 | 下一状态 |
|---|---|---|
| （无事件） | — | `IDLE` |
| `task_created` | — | `THINKING` |
| `task_started` | — | `EXECUTING` |
| `step_started` | — | `EXECUTING` |
| `step_succeeded` | 还有后续 step | `EXECUTING` |
| `step_succeeded` | 全部完成（由 manager 判定） | `COMPLETED` |
| `step_failed` | — | `ERROR` |
| `step_skipped` | — | 保持当前 |
| `step_needs_confirmation` | — | **`WAITING_CONFIRMATION`** |
| `task_confirmed` | — | `EXECUTING` |
| **`task_finished`** | `status == "COMPLETED"` | `COMPLETED` |
| **`task_finished`** | `status == "WAITING_FOR_CONFIRMATION"` | **`WAITING_CONFIRMATION`** |
| **`task_finished`** | `status == "FAILED"` | `ERROR` |
| **`task_finished`** | `status == "CANCELLED"` | `WARNING` |
| `task_failed` | — | `ERROR` |
| `task_interrupted` | — | `WARNING` |
| `task_cancelled` | — | `WARNING` |
| `task_rejected` | — | `IDLE` |
| `cancel_requested` | — | `WARNING` |
| 未知词 | — | **保持当前**（不降级为 ERROR） |

### 4.3 `task_finished` 的多义性是本设计最大的陷阱

生产数据实证：

| `event_type` | `status` | 条数（示意） |
|---|---|---|
| `task_finished` | `WAITING_FOR_CONFIRMATION` | 多数 |
| `task_finished` | `FAILED` | 少数 |

**如果只按 `event_type` 映射，会把"等待确认"和"失败"混成一类。**

**所以 `state_mapper` 的签名必须能拿到 `payload["status"]`，而 `payload` 来自 `task_events.status` 列。** 这是 §5.2 之外第二个必须说明的字段来源。

---

## 5. 两个必须说明的字段来源（用户 C-02 特别要求）

### 5.1 `event_id` 从哪来

`task_events` 表有 `event_id INTEGER PRIMARY KEY AUTOINCREMENT`（`store.py:60-74`）。但 `add_event()` **不返回** event_id（`store.py:315-323` 无 return）。

**所以 R3-a 的 `event_id` 来源只能是**：

| 来源 | 可用性 | 用法 |
|---|---|---|
| 从 DB 读出的事件行 | ✅ 有 `event_id` | 若 Adapter 查询 `task_events`，直接用 |
| `emit()` 回调的 dict | ❌ **无 event_id** | 必须由 adapter 合成：`f"{task_id}:{step_id}:{type}:{ts}"` |

**结论**：`CharacterEvent.event_id` 定义为**字符串**，两种来源都可填充。`dedup_key()` 处理缺失时的退化（见 §3.2）。

**不得假设 emit 回调带 event_id**——它只有 `{"type", "step", "tool"}`（`executor_v5.py:103`）。

### 5.2 `conversation_id` 从哪来

**事实一（对）**：`task_events` 表 7 列 = `event_id, task_id, ts, event_type, step_id, status, detail`。**无 `conversation_id`。**

**事实二（本轮修正）**：`tasks` 表**有** `conversation_id` 列，且生产 38 条任务**全部有值**。

```
tasks 表列：task_id, conversation_id, file_id, goal, kind, status,
            plan_version, plan_json, error, created_at, updated_at, worker_id
填充情况：有值 38 / 空 0
```

写入路径已确认：`service.py:434-444` `create_task(plan, conversation_id=...)`，调用方 `agent_core.py:184` 传 `str(context.conversation_id or "")`。

**所以有两条可行来源**：

| 方案 | 做法 | 成本 | 可靠性 |
|---|---|---|---|
| **A（推荐）** | `SELECT conversation_id FROM tasks WHERE task_id=?` | 一次查询（可缓存） | **高**——DB 是权威源 |
| B | 调用方注入 `session_id` | 零查询 | 中——依赖调用方记得传 |
| C | 从 `chat_messages` 反查（该表也有 `task_id` 列） | 一次查询 | 高，但多一层 |

**R3-a 采用方案 A 为主、B 为备**：

```python
# TaskStateAdapter 提供（属 R3-b，但 R3-a 的 CharacterEvent 已预留字段）
def resolve_conversation_id(task_id: str) -> str:
    """从 tasks 表反查；查不到返回 ""（不抛异常）。"""
```

**容错要求不变**：`conversation_id` 允许为 `""`。`manager` **不得**因为空会话 ID 拒绝事件。

**这个修正的实际意义**：

> 原判断「无法从数据库反查会话」**是错的**。实际上可以反查，这意味着 **Character System 能独立工作，不强制要求 API 层配合改造**——这显著降低了 R3-a 的耦合成本，也让"页面刷新后恢复角色状态"成为**可行**（而非必须等 R4 数据变更）。

**但仍有一个限制**：`task_events` 本身无会话字段，所以**事件级**事件必须先知道 `task_id`。如果一条事件连 `task_id` 都没有（如全局心跳），则无法归属会话。这类事件应使用 `conversation_id=""`。

---

## 6. 与现有系统的最小耦合

| 接触点 | 方向 | 强度 |
|---|---|---|
| `src/agent/runtime/service.py` | Character **不 import 它** | **零** |
| `src/agent/v5/executor_v5.py` | Character **不修改它** | **零** |
| `src/server/app.py` | R3-a **不改**（接入在 R3-b/后续） | **零** |
| `src/ui/v5/**` | R3-a **不改** | **零** |
| 数据库 | Character **不连数据库** | **零** |

**R3-a 是纯新增、零侵入。** 这是它能与 R3-b 分开授权的前提。

---

## 7. 测试清单（14 条，对应用户 5.3）

测试文件：`tests/test_character_system.py`（自执行脚本风格）

| # | 用例 | 断言 |
|---|---|---|
| T1 | 默认待机 | 新建 manager → `current().state == IDLE` |
| T2 | thinking 事件 | `task_created` → `THINKING` |
| T3 | planning 事件 | （无独立 planning 事件，用 `task_created` 后 `step_started` 前状态）→ 记录设计决策 |
| T4 | `task_started` | → `EXECUTING` |
| T5 | `step_succeeded` | → 保持 `EXECUTING` |
| T6 | 任务完成 | `task_finished(status=COMPLETED)` → `COMPLETED` |
| T7 | 任务失败 | `task_failed` → `ERROR` |
| T8 | 等待确认 | `task_finished(status=WAITING_FOR_CONFIRMATION)` → `WAITING_CONFIRMATION` |
| T9 | 重复事件 | 同 `event_id` 提交 3 次 → 状态不变，`_seen` 长度不增 |
| T10 | 未知事件 | `event_type="diagnostic_write"` → 状态保持，**不抛异常** |
| T11 | 缺失 task_id | `task_id=""` → 正常更新，不抛异常 |
| T12 | Desktop Adapter 不可用 | `probe().probe_result == "NONE"` |
| T13 | Manager 内部异常 | 注入抛异常的 mapper → `is_degraded == True`，不向外抛 |
| T14 | 状态回到 IDLE | `task_rejected` → `IDLE` |

**T3 的诚实处理**：**没有独立的 "planning 事件"**。`PLANNING` 状态在真实事件流中**无对应事件**，只能由 `task_created` 后的一段时间或高层上下文推断。**第一版建议：`PLANNING` 保留在枚举中但不产生**（登记为 `B006R2-R09`）。这比伪造一个事件更诚实。

---

## 8. 验收标准（对应用户 5.4）

| 用户要求 | 本设计如何满足 |
|---|---|
| 模块可独立导入 | `import src.character` 不连带 import torch/flask（**纯标准库**） |
| 状态模型可运行 | T1~T8 |
| Manager 可运行 | T9~T11, T13 |
| 真实事件可映射 | §4 覆盖 15 词，T2/T4/T5/T6/T7/T8 |
| 重复事件可处理 | T9 |
| 桌宠不可用可降级 | T12 |
| 单元测试通过 | 14 条自执行脚本，输出 `N passed, M failed`，`exit(1)` on fail |
| **无生产数据写入** | 零数据库连接 |
| **不修改受保护文件** | 零改动既有文件 |

**「模块可独立导入」怎么验**：

```python
# 测试内断言
import sys
before = set(sys.modules)
import src.character.manager
after = set(sys.modules)
new = after - before
assert not any(m.startswith(('torch', 'flask', 'numpy')) for m in new), \
    f"引入了重量级依赖: {[m for m in new if m.startswith(('torch','flask','numpy'))]}"
```

**这是可自动化的强断言**，比"我看过了"强。

---

## 9. 本单新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R2-R09` | `PLANNING` 状态无对应真实事件，第一版只保留枚举不产生 | 低 |
| `B006R2-R10` | `task_events` 无 `conversation_id`，事件级归属需先有 `task_id`；无 task_id 的事件只能置空会话 | 低（原判"中"已修正——`tasks` 表可反查，见 §5.2） |
| `B006R2-R11` | `event_id` 在 emit 路径下需合成，可能与 DB 自增 ID 不一致 | 中 |
| `B006R2-R12` | Character 状态为进程内单例，多 worker 部署下不一致 | 低（当前单进程） |

---

## 10. 待裁定

| ID | 事项 | 选项 |
|---|---|---|
| `R2-D03` | R3-a 是否允许创建 `src/character/` 全新目录（9 个文件） | A：批准（推荐，零侵入）／B：先只建 3 个核心文件 |
| `R2-D04` | `PLANNING` 状态保留但永不产生，还是从枚举中移除 | A：保留（预留未来）／B：移除（严格对齐现实） |

---

**文件状态：`READY_FOR_REVIEW`**
**本文件未创建任何代码文件。**
