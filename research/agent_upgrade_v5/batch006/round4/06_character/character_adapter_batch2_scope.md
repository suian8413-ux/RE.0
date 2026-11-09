# Character System 第二批（Adapter 线）实施范围

**批次：** `V5-BATCH-20261107-006` 第四轮
**性质：** 范围汇总（**不含实施**）
**现状基线：** `D:\RE.0_v5_impl` @ `6732625`，`src/character/` 9 文件 / 890 行

---

## 1. 第一批到底交付了什么（避免重复评估）

| 模块 | 文件 | 行数 | 已验证 | 未验证 |
|---|---|---|---|---|
| 状态模型 | `models.py` | 113 | 10 态枚举、frozen dataclass | — |
| 事件协议 | `event_protocol.py` | 163 | 15 个真实事件词、`normalize`、`dedup_key` | — |
| 状态映射 | `state_mapper.py` | 92 | 事件→状态纯函数；`task_finished` 按 `payload.status` 消歧 | — |
| 管理器 | `manager.py` | 232 | 幂等去重、未知事件容忍、异常不上抛 | 多线程并发 |
| 接口 | `interfaces.py` | 50 | 6 方法 ABC | — |
| Workbench Adapter | `adapters/workbench.py` | 115 | 纯 JSON 快照（含 nav），零 HTML | **无消费端** |
| Desktop Adapter | `adapters/desktop.py` | 108 | 默认 `NONE`；目标存在也只 `NOT_IMPLEMENTED` | 无真实桌宠 |

**一句话：语义层（状态怎么算）已完成并测过；数据层（事件从哪来）与出口层（谁来用）都还没接。**

---

## 2. 三段未闭环

```
[1] 真实事件来源           [2] 状态计算            [3] 消费端
task_events 表  ──✗──▶  CharacterManager  ──✓──▶  WorkbenchAdapter ──✗──▶ 前端面板
（DB 里真有）            （已实现、已测）          （有快照、无人读）      （不存在）
                                                            │
                                                            └──✗──▶ DesktopAdapter（无真实桌宠）
```

- `[1]` 断：现在只能由测试手工构造 `CharacterEvent`，没有任何代码从 `task_events` 读取。
- `[2]` 通：128 项测试覆盖。
- `[3]` 断：`WorkbenchCharacterAdapter.snapshot()` 返回的 dict 没有调用方；前端 `workbench.html` 里 `character` 零命中。

---

## 3. 第二批候选（6 项，按"真实闭环价值 / 风险"排序）

### B2-1 事件读取器（只读）**← 建议首做**

| 项 | 内容 |
|---|---|
| 做什么 | 新增 `src/character/event_source.py`：把 `TaskStore` 的事件行（`task_events`）转成 `CharacterEvent`，供 Manager 消费 |
| 关键约束 | ① **只读**：`SELECT` only，无 `INSERT/UPDATE/DELETE`；② 不 import `TaskStore`（只接受 `rows: list[dict]`），保持依赖倒置；③ 无 DB 连接时返回 `[]` |
| 改哪些文件 | 新增 1 个（`event_source.py`），不改任何现有文件 |
| 规模 | ~80 行 + ~40 行测试 |
| 风险 | 低（纯函数 + 只读） |
| 依赖 | 无新授权（在已批的 `src/character/` 内） |
| 测试 | 用临时 sqlite 建 `task_events` → 插 5 行 → 断言事件序列与状态推进；再断言"函数体内无写语句" |

---

### B2-2 只读 HTTP 出口 `GET /api/v5/character`

| 项 | 内容 |
|---|---|
| 做什么 | 新增只读端点：`?session_id=` 或 `?task_id=` → 返回 `CharacterState` + adapter 快照 |
| 改哪些文件 | **`src/server/v5_agent_api.py`（服务端代码，需新授权）** + 新增 ~50 行 |
| 规模 | ~50 行 + ~30 行测试（Flask `test_client`，**不起服务**） |
| 风险 | **中**：第一次让 `src/server` 依赖 `src/character`（此前静态守卫断言"零引用"，需同步改守卫） |
| 依赖 | **需要授权**：R2-D06 当时裁定"接受无 HTTP 入口"，本项推翻它 |
| 备选 | B2-2'：不做 HTTP，改为 `CharacterManager` 由 `agent_core` 在事件回调里顺带更新（进程内），出口只留 Adapter |

---

### B2-3 前端角色面板（默认关闭）

| 项 | 内容 |
|---|---|
| 做什么 | `src/ui/v5/js/character.js`（~70 行）轮询 B2-2，渲染 10 态徽标；`workbench.html` 加一个 `<div id="charPanel">` |
| 开关 | `FEATURE_FLAGS.character_panel: false`（与 `confirm_actions` 同机制，默认不渲染） |
| 风险 | 低（纯展示、默认关） |
| 依赖 | 依赖 B2-2；若 B2-2 不做则本项无数据源 |

---

### B2-4 Desktop Adapter 传输层

| 项 | 内容 |
|---|---|
| 做什么 | 定义 `DesktopTransport` 协议（`send_state/drain_events`），实现一个 `NullTransport`；真实桌宠接入时只换实现 |
| 现状 | `probe()` 已返回 `NONE`/`NOT_IMPLEMENTED`，本项只是把"将来怎么接"写成接口 |
| 规模 | ~60 行 |
| 风险 | 低，但**价值也低**（无真实桌宠，等于再写一层空壳） |
| 建议 | **本批不做**。等用户明确桌宠程序后再做，否则是纸面工程 |

---

### B2-5 并发安全（Manager 加锁）

| 项 | 内容 |
|---|---|
| 做什么 | `CharacterManager` 的 `consume` 在多线程（Flask 多 worker / TaskExecutor 回调）下无锁；补 `threading.RLock` |
| 规模 | ~15 行 |
| 风险 | 低 |
| 价值 | 中：一旦 B2-2 上线，端点与事件回调会并发进 Manager |

---

### B2-6 持久化（**不建议**）

| 项 | 内容 |
|---|---|
| 做什么 | 新建 `character_state` 表 |
| 为什么不做 | 违反"第一版允许进程内状态，不新增生产持久化表"（第三轮指令第四章第 10 条）；且会引入 P3 迁移议题 |

---

## 4. 推荐组合（最小可验证闭环）

**推荐：`B2-1 + B2-5 + B2-3'`（不含 B2-2）**

| 项 | 理由 |
|---|---|
| `B2-1` | 把"真实事件"接上，这是当前最大的空洞；零风险 |
| `B2-5` | 为并发做准备，15 行 |
| `B2-3'` | 面板先读**前端已有**的 `/api/v5/chat` 响应（`task_status` + `plan`），不新增端点；`/api/v5/chat` 已在返回 `task_status`，足够驱动 10 态里的 6 个 |

**这样做的代价：** 只靠 `/api/v5/chat` 响应，拿不到"步骤级"事件（`step_started`/`step_succeeded`），因此 `EXECUTING` 只能靠轮询 `/api/tasks/<id>` 的状态推。**接受这个降级**，因为它的前提是"不新增服务端代码"。

**若你希望角色能实时跟着步骤走**，就必须上 `B2-2`（新增端点）—— 那是另一个授权级别。

---

## 5. 第二批必须遵守的边界（沿用第一批）

| # | 边界 | 检查方式 |
|---|---|---|
| 1 | `src/character` 不得被 `src/agent` / `src/server` 引用（若批 B2-2 则改为"单向允许 server→character"） | 静态守卫 |
| 2 | 零 SQL 写语句 | `grep -E "INSERT\|UPDATE\|DELETE"` |
| 3 | 零新依赖 | `requirements.txt` 未变 |
| 4 | 未知事件不得让 Agent 失败 | 测试 T10 类用例 |
| 5 | 不接 LangGraph | 静态守卫 |
| 6 | 不新增持久化表 | 无 `CREATE TABLE` |
| 7 | 包内相对导入 / 外部 `src.character.*` | 双模块名守卫 C5 |

---

## 6. 需要你裁定的 3 项

| ID | 事项 | 选项 |
|---|---|---|
| `R4-D01` | 第二批是否采用推荐组合（`B2-1 + B2-5 + B2-3'`，不新增端点） | A：采用（推荐）／B：加 `B2-2`（新增 `GET /api/v5/character`）／C：只做 `B2-1` |
| `R4-D02` | `B2-3'` 的角色面板是否默认 `FEATURE_FLAGS.character_panel = false` | A：默认关（推荐，与 `confirm_actions` 一致）／B：默认开 |
| `R4-D03` | `B2-4`（Desktop 传输层）本批是否跳过 | A：跳过（推荐，无真实桌宠）／B：先写接口 |

---

**文件状态：`SCOPE_ONLY`**
**本轮未新增任何 `src/character/` 代码。**
