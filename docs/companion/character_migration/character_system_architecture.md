# Character System 架构（迁移版）

> RE0-CHARACTER-MIGRATION-001 · 交付文档 1/8
> 基线 main@83c2897 · 迁移分支 feature/character-system-migration@69f3fe6

## 1. 模块全景

```
src/
├── character/                      # 角色系统（本迁移交付，纯标准库）
│   ├── __init__.py                 # 包契约（零依赖 + 反向依赖契约声明）
│   ├── models.py                   # CharacterState(10态) + 4 frozen dataclass
│   ├── event_protocol.py           # 15 事件词 + normalize + dedup_key
│   ├── state_mapper.py             # map_event 纯函数 + SIMPLE_MAP(12) + TASK_FINISHED_STATUS_MAP(10)
│   ├── manager.py                  # CharacterManager 状态机（RLock + D5 粘性 + 有界去重）
│   ├── interfaces.py               # ICharacterAdapter 6 方法 ABC
│   ├── integration.py              # 【M3 新增】CharacterRuntime：监听器→Manager→Adapter
│   └── adapters/
│       ├── workbench.py            # JSON 快照 Adapter（含 nav 深链）
│       └── desktop.py              # 桌宠出口占位（probe 永不 AVAILABLE）
├── agent/context/store.py          # TaskStore【M3 扩展：+事件监听器，+约55行】
└── server/app.py                   # 【M3 扩展：+组合根单点接线 _attach_character_runtime】
```

## 2. 数据流（运行期）

```
三代 Agent 链路（V3 chat / V4 planner / V5 core）
        │ 全部经 TaskStore.add_event（唯一事件咽喉点）
        ▼
TaskStore（SQLite task_events 写入，WAL）
        │ post-commit 旁路通知（监听器列表，异常吞）
        ▼
CharacterRuntime._on_event（integration.py，永不抛异常）
        │ normalize(task_events 行) → CharacterEvent
        ▼
CharacterManager.consume（去重 → D5 粘性 → map_event → _apply）
        ▼
CharacterState（10 态）
        │ 广播 update_state
        ▼
Adapters（workbench 快照 / desktop 占位 / 未来桌宠出口）
```

## 3. 职责边界

| 模块 | 负责 | 明确不负责 |
|---|---|---|
| TaskStore | 事件持久化 + post-commit 通知 | 不知道 Character 存在；不解析事件语义 |
| CharacterRuntime | 事件转接、生命周期、异常隔离 | 不写库、不调用工具、不确认 |
| CharacterManager | 状态机、去重、粘性、降级 | 不读时钟、不持久化、不反向修改任务 |
| state_mapper | 事件→状态纯映射 | 不做粘性决策（粘性在 manager） |
| Adapters | 状态表现输出 | 不执行医学算法、不绕过权限 |

## 4. 关键设计裁定

1. **单一事件咽喉点**：三代链路 15 事件词全部经 `TaskStore.add_event`（对照 service.py / agent_core.py 写入点逐一核实）→ 监听器一次挂接全覆盖。
2. **组合根单点**：`app.py::_get_task_service` 是全服务唯一构造 TaskService 的地方（v5 蓝图注入同一实例）→ Character 接线单点化，C3 守卫可精确豁免。
3. **粘性在 manager 层**：map_event 保持纯函数（无任务上下文）；多任务等待聚合需要集合状态，只能在 manager（对抗审查 F1 修复后两表一致，D5-17 守卫固化）。
4. **通知是旁路**：监听器异常被吞、写失败不通知（自检 2 实证）、通知不改变写库结果。
5. **Character 可选**：导入失败 → app 静默降级（`_character_runtime=None`），服务与任务零影响。

## 5. 与 P1 规划的对应

P1《companion_adapter_design.md》中推荐的挂钩方案 A（TaskStore 订阅者）+职责链 Tap→Consumer→Manager→Adapter 在本迁移中落地为：store 监听器（=Tap）→ CharacterRuntime._on_event（=Consumer）→ CharacterManager（=既有）→ Adapters。P1 的 JsonlWriter/Aggregator 属 P3（桌宠 JSONL 通道），本迁移刻意不含（任务书 §4.5 桌宠保护）。
