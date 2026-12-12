# Companion P1-D：Companion Adapter 架构设计（companion_adapter_design.md）

> RE0-COMPANION-P1 · 交付物 4/10 · 设计文档（不构成实施授权）
> 前置事实：TaskService 无观察者机制（本次 grep 核验 0 命中）；TaskStore.add_event 是全量咽喉点（store.py:311-322）

---

## 1. 职责链（规划书 7.2 的落地形态）

```
TaskStore.add_event（既有，唯一咽喉点，INSERT task_events）
        │  ① post-commit 通知（P3 新增的最小挂钩面）
        ▼
CompanionEventTap（新增，进程内，纯内存）
        │  ② 组装 companion.event/v1 内部事件（seq 单调）
        ▼
CharacterEventConsumer ──▶ CharacterManager（feature 分支已有，10 态状态机）
        │                    （consume/map_event/去重/降级，全部已有实现）
        ▼
Aggregator（新增，聚合多任务 → 展示态优先级，state_mapping §5）
        │  ③ 聚合状态 / tool 归属 / 超时
        ▼
CompanionAdapter（新增，实现 ICharacterAdapter 语义的桌宠出口）
        │  ④ 白名单过滤 → 桌宠六态映射 → 变化检测
        ▼
JsonlWriter（新增，独立线程 + 有界队列）
        │  ⑤ 追加写 / 轮转 / keepalive
        ▼
%APPDATA%\dsh-pet-standalone-webm-chat\agent-events\re0.jsonl
        │  （桌宠 CustomAgentMonitor 只读 tail，1.5s）
        ▼
桌宠表现（动画/气泡/音效）
```

明确不采用的方案（对规划书 7.1 的回应）：
- ❌ 把写文件逻辑塞进 TaskService 核心方法——挂钩面收敛为"add_event 之后的一次回调通知"（§4），Writer 完全独立模块；
- ❌ 长期轮询 SQLite 的独立进程——不引入第二进程、不猜事件；
- ❌ 桌宠读 RE.0 数据库 / 调 RE.0 API——单向文件通道，桌宠侧零 RE.0 依赖。

## 2. 模块规格（P3 实施蓝图，预计 ~400 行新代码）

### 2.1 CompanionEventTap
- 位置：`src/companion/`（新包，与 src/character 同级；合流后 import src.character）。
- 挂钩：在 `TaskStore.add_event` 的 `_do()` 成功返回后调用 `self._notify(...)`（3 行改动：一个订阅者列表 + try/except 包裹，**订阅者异常绝不影响写库**）。备选方案见 §4。
- 职责：组装内部事件（seq=itertools.count 单调）；分发给订阅者（CharacterConsumer）；自身无状态。

### 2.2 CharacterEventConsumer
- 持有 CharacterManager（或多个，按 conversation/task 分组——第一期单实例单 Manager + bind_task 即可）。
- CharacterEvent 构造用 event_protocol.normalize()（已有实现，兼容 task_events 行与 emit dict 两形态）。
- **消费隔离契约**：consume 的全部异常由 Manager 内部降级吸收（已有实现），Consumer 外层再加一道 try/except（双保险，任何异常 → channel_degraded 计数，不外抛）。

### 2.3 Aggregator
- 输入：Manager.current() + 任务登记表（task_id → {state, last_seq, terminal_status}）。
- 输出：`PresentationState(state: 六态词, tool: str)`。
- 实现 state_mapping §5 的优先级/超时/过期过滤；**持锁粒度**：单锁保护登记表与状态计算，计算纯内存微秒级，无 IO。
- 超时用惰性检查（每次事件到达 + keepalive tick 时扫描），不引入定时器风暴。

### 2.4 CompanionAdapter（桌宠出口）
- 复用 feature 分支 `ICharacterAdapter` 6 方法签名（initialize/update_state/notify/interact/probe/shutdown）——**语义对齐既有接口**，P2 合流后直接实现该 ABC，保证与未来其他载体（workbench）同构。
- 职责：Aggregator 输出 → 官方协议行（event_contract §7 形态）→ 变化检测 → 交给 Writer。
- `probe()`：检查事件目录可写性 + 上次写出健康度，返回真实 Capability（不伪造 AVAILABLE——沿用 desktop.py 纪律）。

### 2.5 JsonlWriter
- **独立守护线程 + `queue.Queue(maxsize=64)`**：调用方（Adapter）put_nowait，队列满 → 丢最新 + dropped 计数（联动是锦上添花，不反压业务）。
- 写入：`open(path, "a", encoding="utf-8")` 常驻句柄（O_APPEND 语义，单行 ≤200B 原子性在 Windows 追加模式下由 OS 保证到"无交错半行"级别；跨进程交错由单写者锁排除，见 §5.3）；每行 flush。
- 轮转：size > 1MB → 关闭句柄 → rename re0.jsonl→re0.jsonl.1（覆盖旧 .1）→ 重开。失败 → 保留旧文件继续追加（降级，审计计数）。
- keepalive：线程内 60s tick；距上次写出 ≥ 10 分钟且有状态可申明 → 重申一行。
- 启动：确保目录存在（`Path.mkdir(parents=True, exist_ok=True)`——**桌宠侧不建目录，Writer 必须建**，event_contract §6）；失败 → channel_offline + 60s 退避重试。
- **对调用方永不抛异常**（契约，同桌宠桥接"绝不阻塞宿主"）。

## 3. 同步/异步/队列/Outbox 选型结论

| 方案 | 评估 | 结论 |
|---|---|---|
| 同步直写（在 add_event 调用栈内写文件） | 最简单；但磁盘抖动会拖慢任务事件路径（每次事件 +1~5ms 磁盘延迟，V5 同步执行链内放大） | ❌ |
| 队列+独立写线程（本设计） | 事件路径零新增阻塞（put_nowait ~µs）；写失败天然隔离；实现 ~80 行 | ✅ **采用** |
| Outbox 表（SQLite 落盘待发） | 提供"RE.0 崩溃也不丢事件"的持久化保证；但需要新表+清理任务，且事件文件不是事实源（丢了无所谓，状态靠重演恢复） | ❌ 过度设计 |
| 独立 tail 进程 | 零侵入 RE.0；但多进程、双份路径解析、与"不做第二事实源"原则冲突 | ❌（规划书 7.1 亦否） |

**丢失容忍论证**：事件文件非业务事实源（security §8.4）。任何丢失场景的恢复路径 = "RE.0 下次状态变化/重启重演/keepalive 10 分钟内纠正"。因此队列内存态 + 丢弃计数足够，无需 Outbox。

## 4. 挂钩面选型（P3 唯一的 RE.0 侵入点）

| 方案 | 侵入 | 覆盖完整性 | 风险 |
|---|---|---|---|
| **A. TaskStore.add_event post-commit 订阅者（推荐）** | store.py +4 行（订阅者列表 + 通知调用，try/except 全包） | **100%**：三代链路 15 词全经此点（本次核查） | 持久层出现通知职责（分层洁癖问题）；订阅者异常必须吞（设计已含） |
| B. TaskService 统一经 record_event + service 级订阅 | service.py 改造 + V4 六处 `self.tasks.add_event` 调用点改为 `self.record_event` | 100%（改造后） | 触碰核心服务多处调用点，P3 侵入面大；可与 phase1.1 G1 统一时顺路做 |
| C. SQLite 触发器/独立 tail | 零代码侵入 | 100% | 规划书明确不建议（独立进程猜事件） |

**推荐 A**：最小侵入、全量覆盖、失败隔离最易证明。B 列为 P2/G1 之后的演进项。无论 A/B，**订阅者签名**统一为 `(record: dict) -> None`（字段即 task_events 行），由 Tap 层组装内部事件。

## 5. 故障隔离设计（规划书 7.3 十一条逐条）

| # | 要求 | 设计落实 |
|---|---|---|
| 1 | 文件写入失败不使任务失败 | Writer 独立线程 + 全路径 try/except + 永不外抛；add_event 订阅通知也有 try/except 双包 |
| 2 | 桌宠进程关闭不影响 RE.0 | 通道无握手、无回执；桌宠死活对 Writer 不可见也不关心 |
| 3 | 桌宠读取延迟不阻塞 Agent | 文件是单向缓冲；桌宠 1.5s 轮询节奏与 Writer 无耦合 |
| 4 | 重复事件不导致状态回退 | Manager dedup（已有）+ 聚合层 seq 过期过滤 + Writer 变化检测（三层，event_contract §4） |
| 5 | 进程重启后恢复合理状态 | 启动重演：读 TaskService 活跃任务 → 重算聚合态 → 强制写一行（state_mapping §5）；无需持久化 Adapter 自身状态 |
| 6 | 事件文件损坏可检测 | Writer 写前 json.dumps 序列化成功才落盘（结构性损坏不可能）；文件级损坏（外部篡改/磁盘问题）→ 桌宠侧逐行 decode errors="replace" 容忍（agent_link:1535），坏行被跳过，不影响后续行 |
| 7 | 事件目录权限受控 | 目录位于用户 %APPDATA%（继承用户 ACL）；Writer 创建时不放宽权限；不写入任何共享/网络路径（路径白名单校验，security 文档 §4） |
| 8 | （补充）Adapter 自身异常不影响 Agent | 全链"永不外抛"契约 + 审计计数；P3 验收场景 X-9 |
| 9 | （补充）RE.0 多实例防双写 | 进程锁文件 `agent-events/re0.writer.lock`（msvcrt.locking 独占；拿不到锁 → channel_offline 不写），防两实例交错写 |
| 10 | （补充）时钟回拨 | 不依赖 ts 做任何排序/判定（seq 单调 + 状态机判定），ts 仅展示 |
| 11 | （补充）测试期误发 | 环境变量 `RE0_COMPANION_EVENTS_DIR` 可重定向输出目录（默认才指向桌宠目录），单测用临时目录；未设且检测到 pytest/RE0_COMPANION_DISABLE=1 → 完全禁用 |

## 6. 生命周期

```
RE.0 启动（TaskService 构造后装配）
  → CompanionEventTap.start()：登记订阅者、启动 Writer 线程
  → 状态重演：payload() 查询活跃任务 → Aggregator 重算 → 强制写一行
运行期：add_event → Tap → Consumer/Manager → Aggregator →（变化检测）→ Writer
RE.0 优雅退出（atexit / Flask teardown）
  → 写 sleeping 一行 → Writer 线程 flush + 停止（≤2s 超时，超时放弃）
异常退出：无任何动作（OS 保证已 flush 的行不丢）
```

## 7. 可观测性（最小集）

- 审计：`output/_agent/audit.jsonl` 追加 `companion.*` 记录（channel_offline/channel_recovered/dropped/errors/rotation），字段仅计数与状态词，无内容。
- `probe()`：返回 `{available, last_write_ts, dropped, errors, degraded_reason}`——供未来 RE.0 设置页/健康检查展示（属 P4 可选项）。
- **不打日志到 RE.0 主日志的 INFO 级**（避免日志噪音）；DEBUG 级可开关。

## 8. 与桌宠侧的对接清单（P3 用户操作，非代码）

1. 用户在桌宠 `config.json` → `agent_link.custom_agents` 追加 `{"key":"re0","name":"RE.0 工作站","path":"C:/Users/<用户>/AppData/Roaming/dsh-pet-standalone-webm-chat/agent-events/re0.jsonl"}`（或让桌宠默认路径 + RE.0 写默认路径，path 可省略为官方默认位置——按官方文档，自定义通道 path 支持任意路径；用默认 agent-events 目录时桌宠约定路径即 re0.jsonl）。
2. 重启桌宠，右键菜单"Agent 联动"开启 RE.0 开关。
3. 验证：RE.0 跑一个分割任务 → 桌宠依次 thinking → working（工具气泡）→ attention（若有确认）→ idle（完成通知）。
