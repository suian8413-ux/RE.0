# Character System 第一批：实施报告

**批次：** `V5-BATCH-20261107-006` 第三轮
**模块：** `R3-a` Character System 第一批基础模块
**状态：** `IMPLEMENTED` + `UNIT_TESTED`（**不是** `INTEGRATED`，不是 `ACCEPTED`）
**worktree：** `D:\RE.0_v5_impl` @ `feature/v5-r3-impl`
**提交：** `0cc8567d2db0b027b7ea3a2cb6b0c9915abb2b86` + `cb535b0e066708b85dc5d8d29f1c56cd830c3280`

---

## 1. 交付清单（9 个文件，全部新建）

```
src/character/
├── __init__.py               6 行   docstring only（与 src/agent/__init__.py 风格一致）
├── models.py               113 行   CharacterState(10) + 4 个 frozen dataclass
├── event_protocol.py       163 行   15 事件词 + normalize + dedup_key
├── state_mapper.py          92 行   map_event 纯函数 + 2 张映射表
├── manager.py              232 行   CharacterManager 状态机
├── interfaces.py            50 行   ICharacterAdapter（6 方法 ABC）
└── adapters/
    ├── __init__.py          11 行   包说明
    ├── workbench.py        115 行   纯 JSON 快照（含 nav）
    └── desktop.py          108 行   能力探测（默认 NONE）
```

**合计 890 行源码。**

### 1.1 各文件职责

| 文件 | 提供 | 不提供（边界） |
|---|---|---|
| `models.py` | `CharacterState`(10 态) / `CharacterEvent` / `CharacterProfile` / `CharacterCapabilities` / `CharacterStatus` | 无逻辑、无 IO |
| `event_protocol.py` | `TASK_EVENTS`(8) `STEP_EVENTS`(5) `OTHER_EVENTS`(2) `ALL_EVENTS`(15) / `normalize()` / `dedup_key()` / `is_known()` | 不做状态判断 |
| `state_mapper.py` | `map_event(event, current) → CharacterState` | 纯函数：不读库、不读时钟、不抛异常（除类型错误） |
| `manager.py` | `CharacterManager`：`consume` / `consume_many` / `current` / `bind_task` / `unbind` / `offline` / `reset` / `snapshot` | 不持久化、不写库 |
| `interfaces.py` | `ICharacterAdapter` ABC（initialize/update_state/notify/interact/probe/shutdown） | 无实现 |
| `adapters/workbench.py` | `snapshot()` 纯 dict；`STATE_LABELS` 10 态中文 | **零 HTML / 零 JS / 零 DOM** |
| `adapters/desktop.py` | `probe()` 能力探测 | **永不 AVAILABLE**；不做 IPC |

---

## 2. 与规划文档的 7 处偏离（全部为实做时发现的必要裁定，逐条说明）

### 2.1 `CharacterEvent` 字段顺序调整

**规划：** `event_id, event_type, timestamp, conversation_id, task_id, step_id, payload, source`（全部无默认值）
**实做：** `event_type, timestamp="", event_id="", conversation_id="", task_id="", step_id="", payload={}, source="task_events"`

**原因**：Python 要求有默认值的字段必须在无默认值之后。而 `task_id=""` 必须可省略（用户第四章第 5 条"缺少 task_id 时允许降级"）。

**影响**：字段**名称与语义完全一致**；只是构造时推荐用关键字。测试全部用关键字构造。

**是否违反契约**：否。契约约束的是字段存在性与语义，不是参数顺序。

### 2.2 `normalize()` 对未知事件词**不丢弃**

**两份规划文档存在直接冲突**：

| 来源 | 原文 |
|---|---|
| `r3a_character_scope.md` §3.2 | "未知 event_type 返回 None（不抛异常，不猜）" |
| `r3b_adapter_scope.md` §7 A4 | "事件词未知 \| 插 `diagnostic_write` \| 返回 1 条 `CharacterEvent`，`normalize` 不丢弃" |

**本轮裁定：采用后者。**

三条理由：
1. 生产库真实存在 1 条 `diagnostic_write`，它是"存在非源码产生事件"的**唯一实证样本**；
2. 丢弃会让未知词从统计里消失，掩盖数据质量信号；
3. "未知词不改变状态"的职责属于 `state_mapper`，不属于 `normalize`。

**实现**：`normalize()` 返回 `None` 的**唯一**情形是结构不可解析（非 dict / 取不到 `event_type`）。

**已加测试**：`normalize：未知事件词不丢弃` 断言 `diagnostic_write` 返回非 None 且 `event_type` 原样保留。

### 2.3 `step_succeeded` **不判定"全部完成"**

**规划：** `step_succeeded` + "全部完成（由 manager 判定）" → `COMPLETED`
**实做：** `step_succeeded` **恒 → `EXECUTING`**；`COMPLETED` 只由 `task_finished(status=COMPLETED)` 触发。

**原因**：manager **没有计划上下文**。它不知道总步数、不知道还有几步未执行。强行推断只能靠猜（例如"连续 N 秒无新事件就认为完成"），那是伪造。

**代价**：如果后端某条路径只写 `step_succeeded` 而不写 `task_finished`，角色会停在 `EXECUTING`。

**核实**：`service.py` 的终态出口统一写 `task_finished`（生产 58 条），因此该代价在实际数据流中不会出现。

**如实登记**：这是**行为与规划表不同**的一处，不是缺陷，是"不猜测"的取舍。

### 2.4 `map_event` 严格 `isinstance` 检查

**规划未提。**
**实做**：`map_event` 首行 `if not isinstance(event, CharacterEvent): raise TypeError(...)`。

**原因**：见 `00_preflight/round3_isolation_record.md` §5——双模块名会生成**两份 `CharacterEvent` 类**。若不检查，跨名对象会被当作合法输入，然后以"属性缺失"的形式在深处爆炸；检查后是干净的类型错误。

**副作用**：`manager.consume()` 捕获该 TypeError → 降级 WARNING。这是"优雅降级但丢失状态"，已在 `B006R3-R02` 登记。

### 2.5 `CharacterManager` 增加 `offline()` 与 `reset()`

**规划列了 6 个方法**（`__init__` / `current` / `consume` / `consume_many` / `bind_task` / `unbind` / `snapshot`，实为 7 个含构造）。
**实做增加 2 个**：`offline(reason)` / `reset()`。

**原因**：
- 不加 `offline()`，`CharacterState.OFFLINE` **永远不可达**——10 态里有 1 态是死的，无法测试也无法使用；
- 不加 `reset()`，测试之间无法干净重置，且"切换会话"无出口。

**登记**：这是超出规划的方法，不是超范围的功能。二者都无副作用、无 IO。

### 2.6 `WorkbenchCharacterAdapter` 的 `nav` / `notifications` **前移**

**规划**：`r3b_adapter_scope.md` §1.1 把 `nav` / `notifications` 划入 R3-b。
**实做**：第一批直接实现。

**原因**：`nav` = `f"{path}?task={task_id}"`，`notifications` = 一个 `deque(maxlen=5)`。
**零外部依赖、零数据库、零 TaskService**——它不满足 R3-b 的划分标准（"必须读数据库"）。

**结果**：Workbench Adapter 第一批即完整可用。**未越界到 DB。**

### 2.7 `CharacterEvent.payload` 使用 `field(default_factory=dict)`

**原因**：`frozen=True` 的 dataclass 不允许可变默认值（`payload: dict = {}` 会报 `ValueError`）。
**影响**：每次构造生成独立 dict，不会共享同一对象。✅

---

## 3. 用户第四章 10 条要求逐条对照

| # | 要求 | 实现 | 证据 |
|---|---|---|---|
| 1 | 角色状态与 TaskStatus、StepStatus 分离 | 两套独立词表；`CharacterStatus` **同时**持有 `state` 与 `task_status` | 测试 `T8 角色状态与任务状态分离`：`task_status == "WAITING_FOR_CONFIRMATION"` 而 `state == WAITING_CONFIRMATION`，且两者 `!=` |
| 2 | 以真实 TaskService 状态和真实事件词构建映射 | 15 个事件词全部来自源码写入点 + 生产库实测；`task_finished` 按 `payload["status"]`（= `task_events.status` 列）消歧 | 测试 `映射表：15 个真实事件词`（每条都有用例） |
| 3 | 重复事件必须可处理 | `_seen: OrderedDict` 有界 FIFO + `dedup_key` | `T9`：同 event_id 提交 3 次 → 状态不变、`seen` 不增、`duplicates==2` |
| 4 | 未知事件不得导致 Agent 任务失败 | `map_event` 返回 `current`；`manager` 全程 try/except | `T10a`（集合内无规则词）/ `T10b`（集合外词）均不抛 |
| 5 | 缺少 task_id 时允许降级 | `task_id=""` 合法；`_apply` 只在非空时覆盖 | `T11`：空 task_id 状态仍更新、`task_id` 保持空 |
| 6 | CharacterManager 异常不得反向影响 Agent | `consume` 三层 try/except；`_degrade` 只改内部状态 | `T13`：注入抛异常的 mapper → 不向外抛、`WARNING`、`is_degraded=True`、`degrade_reason` 含原因 |
| 7 | Desktop Adapter 无桌宠时返回 `NONE` 或 `NOT_IMPLEMENTED` | 默认 `NONE`；目标存在也只 `NOT_IMPLEMENTED`；**永不 AVAILABLE** | `D1`/`D2`/`D3`（D3 用临时文件证明"目标存在也不升级"） |
| 8 | 不修改生产事件表结构 | 零 SQL、零 `sqlite3` import、零 `add_event` | 静态守卫 `C1`（9 文件扫描，0 命中）、`C2`（无 sqlite3 import） |
| 9 | 不将 Character System 直接耦合到 LangGraph | 零 import | `src/character/**` 只 import 标准库 + 包内相对导入 |
| 10 | 第一版允许进程内状态，不新增生产持久化表 | 纯内存；无 DB、无文件 | 同上；`_impl` 内 `.db` 残留 0 个 |

---

## 4. 零侵入证据（可机器验证）

| 断言 | 方法 | 结果 |
|---|---|---|
| `src/character` 无写库语句 | 正则扫 `add_event\|INSERT INTO\|UPDATE \w+ SET\|DELETE FROM\|DROP TABLE` | **0 命中**（9 文件） |
| `src/character` 无重量级依赖 | 正则扫 `from/import (torch\|numpy\|cv2\|scipy\|flask\|requests\|sqlite3\|pandas)` | **0 命中** |
| `src/agent` 与 `src/server` 不知道 Character 存在 | 正则扫 `from/import .*character` | **0 命中** |
| `requirements.txt` 未新增依赖 | 扫 `pytest`/`pytest-cov`/`character`/`pet` | **0 命中** |
| 包内只用相对导入（双模块名防护） | 扫 `from/import (src\.)?character` | **0 命中**；相对导入 **10 处** |
| 导入 `src.character.*` 不连带 torch/flask | 运行时 `sys.modules` 差分 | **0 个重量级模块** |

**"Character 异常不影响 Agent"的机器证据**：`src/agent/**` 与 `src/server/**` 中 `character` 零引用 → **Agent 根本不知道 Character 存在**，不存在"影响"的路径。

---

## 5. 测试（用户第六章 8 项模板）

### 5.1 测试命令

```bash
cd D:/RE.0_v5_impl && "D:/RE.0/.venv/Scripts/python.exe" tests/test_character_system.py
cd D:/RE.0_v5_impl && "D:/RE.0/.venv/Scripts/python.exe" tests/test_character_adapters.py
```

### 5.2 原始输出

- `round3/test_output/01_test_character_system.log`（128 行）
- `round3/test_output/02_test_character_adapters.log`（56 行）

首尾摘录：

```
==================================================================
Character System 第一批单元测试
worktree: D:\RE.0_v5_impl
python  : 3.11.3
==================================================================
== T0 独立导入（纯标准库） ==
  [ok]   导入 src.character.* 未引入重量级依赖
  [ok]   ALL_EVENTS 恰好 15 词
...
== Manager：consume_many 遇 None 不崩 ==
  [ok]   空列表 / None 不抛异常
==================================================================
passed: 128   failed: 0   total: 128
```

### 5.3 通过 / 失败数量

| 测试文件 | 覆盖 | 用例数 | passed | failed | exit |
|---|---|---|---|---|---|
| `test_character_system.py` | models / event_protocol / state_mapper / manager | **128** | **128** | **0** | 0 |
| `test_character_adapters.py` | workbench / desktop / 4 类静态守卫 | **56** | **56** | **0** | 0 |
| **合计** | | **184** | **184** | **0** | 0 |

### 5.4 用户第五章要求的 8 类测试逐项对应

| 用户要求 | 对应用例 | 状态 |
|---|---|---|
| 状态模型测试 | `T0b`（10 态完整性、frozen、默认值、拒改）；`T0`（15 词、无重量级依赖） | ✅ |
| Manager 状态转换测试 | `T1/T2/T4/T5/T6/T7/T8/T14`（8 条主干路径） | ✅ |
| 真实事件映射测试 | `映射表：15 个真实事件词`（15 条）+ `task_finished 多义性`（8 条） | ✅ |
| 重复事件测试 | `T9`（3 次提交 + 计数断言）+ `dedup_key` 3 场景 + emit 路径端到端 | ✅ |
| 未知事件测试 | `T10a`（`diagnostic_write`）+ `T10b`（集合外词） | ✅ |
| Desktop Adapter 降级测试 | `D1/D2/D3/D4/D5`（5 条） | ✅ |
| Workbench Adapter 测试 | `W1~W9`（9 条，含 6 方法契约、nav、notify、异常输入） | ✅ |
| B006-R01 Node 行为测试 | 见 `b006_r01_report.md` §3 | ✅ |

### 5.5 未覆盖项

| 项 | 为什么没覆盖 | 后续计划 |
|---|---|---|
| **AgentEventAdapter**（从 `task_events` 增量拉取） | 用户第四章第一批清单**未列入**；它必须读 DB，属 R3-b | 待用户批准 R3-b |
| **TaskStateAdapter**（任务摘要 / 会话反查） | 同上 | 同上 |
| **Character 状态在真实 SSE 流下的更新** | SSE 未实现 | 后续阶段 |
| **`poll()` 的调度（谁来按什么频率调）** | 第一批是"被动接收事件"，无定时器 | 后续阶段（`B006R2-R17`） |
| **多 worker 部署下的一致性** | 当前单进程 | `B006R2-R12` |
| **`PLANNING` 态的产生** | 真实事件流无对应事件词 | 保留枚举不产生（`B006R2-R09`） |
| **行覆盖率百分比** | 无 pytest-cov，零安装原则 | `B006R2-R21`（人工按方法清单核对） |

### 5.6 方法覆盖人工核对（无覆盖率工具时的替代）

| 模块 | 公开方法/函数 | 有用例 |
|---|---|---|
| `models.py` | 5 个类构造 | ✅ 全部 |
| `event_protocol.py` | `normalize` / `dedup_key` / `is_known` | ✅ 全部（`is_known` 由 T10a/T10b 间接覆盖） |
| `state_mapper.py` | `map_event` | ✅ |
| `manager.py` | `current` / `consume` / `consume_many` / `bind_task` / `unbind` / `offline` / `reset` / `snapshot` / `counters` / `degrade_reason` / `profile` | ✅ 全部 |
| `interfaces.py` | 6 个抽象方法 | ✅ `issubclass` + `__abstractmethods__` 断言 |
| `adapters/workbench.py` | 6 接口方法 + `snapshot` + `initialized` | ✅ 全部 |
| `adapters/desktop.py` | 6 接口方法 + `probe` + `available` | ✅ 全部 |

**无遗漏的公开方法。**

### 5.7 测试数据位置

| 项 | 值 |
|---|---|
| 数据库 | **无**（第一批零 DB） |
| 临时文件 | 1 个 `tempfile.NamedTemporaryFile`（`D3` 用例，`delete=True` 自动删除） |
| 常驻文件 | **0 个** |
| 目录 | `_impl` 内无 `output/`、无 `.db`、无 `.jsonl` |

### 5.8 Git 提交

```
branch: feature/v5-r3-impl
commit1: 0cc8567d2db0b027b7ea3a2cb6b0c9915abb2b86   (9 源文件 + 4 测试文件)
commit2: cb535b0e066708b85dc5d8d29f1c56cd830c3280   (双模块名守卫 C5，+24 行)

src/character/__init__.py           |   6 +
src/character/adapters/__init__.py  |  11 +
src/character/adapters/desktop.py   | 108 +
src/character/adapters/workbench.py | 115 +
src/character/event_protocol.py     | 163 +
src/character/interfaces.py         |  50 +
src/character/manager.py            | 232 +
src/character/models.py             | 113 +
src/character/state_mapper.py       |  92 +
```

### 5.9 生产基线对比

同 `b006_r01_report.md` §3.8：**`ALL_UNCHANGED`**（四文件哈希 + plans 198 全部一致）。

### 5.10 隔离证据

同 `b006_r01_report.md` §3.9：`sys.path` 主仓 0 条、`_impl/output` 未创建、`.db` 残留 0 个、主仓 `output/agent/` mtime 未变。

---

## 6. 一个必须说清的"完成度"

| 维度 | 状态 | 说明 |
|---|---|---|
| 模块存在且可 import | ✅ `IMPLEMENTED` | — |
| 单元测试通过 | ✅ `UNIT_TESTED` | 184 条 |
| 接入 Agent 事件流 | ❌ **未做** | 需要 `AgentEventAdapter`（读 DB），第一批清单未含 |
| 有 HTTP 入口 | ❌ **未做** | 无 `/api/v5/character` 端点；`snapshot()` 目前只有测试能调 |
| 前端消费 | ❌ **未做** | `workbench.html` 未改（本模块零前端改动） |
| 用户可见 | ❌ **未做** | 没有界面展示角色 |

**所以它是"一个能跑的状态机 + 两个能用的 Adapter"，不是"能看见的看板娘"。**

`INTEGRATED` 不成立，`ACCEPTED` 更不成立。如实标注。

---

## 7. 本模块新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R3-R02` | 双模块名混用会让 `CharacterState` 判定失败（已实测 `is False`）。当前靠"包内相对导入"约束，无运行时强制 | 中 |
| `B006R3-R04` | `step_succeeded` 不判定完成，若后端某路径不写 `task_finished`，角色会停在 `EXECUTING` | 低（生产 58 条 `task_finished` 覆盖） |
| `B006R3-R05` | `_seen` 有界 FIFO，被淘汰事件再次到达会被当新事件（有界内存的代价） | 低 |
| `B006R3-R06` | `Manager` 是进程内状态，无持久化；服务重启后角色回到 `IDLE` | 低（第一版允许） |
| `B006R3-R07` | 无调度器：`poll()` 没人调，角色不会自动更新 | 中（`B006R2-R17`） |

---

**文件状态：`IMPLEMENTED` + `UNIT_TESTED`**
**未接入 Agent。无 HTTP 入口。无前端消费。未标记 `INTEGRATED` / `ACCEPTED`。**
