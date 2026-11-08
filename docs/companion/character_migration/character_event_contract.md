# Character 事件契约（迁移版）

> RE0-CHARACTER-MIGRATION-001 · 交付文档 2/8

## 1. 事件词全集（15 词，写入点逐一核实）

| 事件词 | 类别 | 写入点（证据） | 载荷 |
|---|---|---|---|
| task_created | 任务 | TaskStore.create → add_event（store.py） | status=CREATED, detail=goal |
| task_started | 任务 | service.py:207 | status=RUNNING |
| task_confirmed | 任务 | service.py:149/:165 | status |
| task_finished | 任务 | service.py:243 + finish_task:466-471 | **status 多义**（见 §3） |
| task_failed | 任务 | service.py:196/:251 + finish_task | status=FAILED, detail=error 文本 |
| task_cancelled | 任务 | service.py:182 + finish_task | status |
| task_interrupted | 任务 | finish_task（重启恢复） | status=INTERRUPTED |
| task_rejected | 任务 | v5_agent_api（用户拒绝） | — |
| cancel_requested | 任务 | service.py:177 | — |
| step_started | 步骤 | V5 emit → agent_core.py:195-201 → record_event | step_id, detail=tool/reason |
| step_succeeded | 步骤 | 同上 | step_id |
| step_needs_confirmation | 步骤 | 同上 | step_id |
| step_skipped | 步骤 | 同上 | step_id |
| step_failed | 步骤 | 同上 | step_id, detail=reason |
| diagnostic_write | 其他 | 源码 0 命中，生产库实测 1 条（词不封闭实证） | — |

**协议封闭性**：未知事件词**不丢弃、不崩溃**——normalize 照常构造，manager 吸收并计 unknown（D5 粘性下同样吸收+计数，修复 F 后两条路径可观测性一致）。

## 2. 内部事件结构（task_events 行 → CharacterEvent）

TaskStore post-commit 通知的行快照字段（store.py add_event）：
`{event_id(自增,字符串), task_id, ts(秒级文本), event_type, step_id, status, detail(≤2000)}`
→ `normalize()`（event_protocol.py:90-142）→ CharacterEvent（status/status/detail 进 payload）。

- **dedup_key**：event_id 优先（M3 起 TaskStore 通知携带真实自增 id，审查 F3 修复）；缺失时 sha1(task_id|step_id|event_type|ts) 前 16 位。
- **detail 仅透传进 payload，不参与任何状态判定**（防异常文本影响状态机）。

## 3. task_finished 多义消歧（两表必须一致）

`TASK_FINISHED_STATUS_MAP`（state_mapper.py，10 条）：

| status | → CharacterState |
|---|---|
| COMPLETED | COMPLETED |
| WAITING_FOR_CONFIRMATION / WAITING_FOR_INPUT | WAITING_CONFIRMATION |
| FAILED | ERROR |
| CANCELLED / INTERRUPTED | WARNING |
| RUNNING / READY | EXECUTING |
| CREATED | THINKING |
| **REJECTED（F1 修复新增）** | **IDLE**（与 task_rejected 事件词同语义） |

**一致性守卫**：`manager._WAITING_TERMINAL_STATUS ⊆ TASK_FINISHED_STATUS_MAP.keys()`，由 `test_character_d5_stickiness.py::test_d5_17` 永久固化——manager 认定的权威终态必须在映射表有落点，否则粘性放行后会被 _apply 重新登记（"拒绝被吞"缺陷，对抗审查 F1）。

## 4. 重复/乱序语义

- 重复：dedup_key 幂等（有界 FIFO 200，淘汰后再达视为新事件——B006R2-R24 已登记边界）。
- 乱序：manager 不引时钟；迟到旧事件按正常映射（登记边界 B-M2-01：确认后迟到的 waiting 事件会重新进入等待，事件级过期过滤由 P3 Aggregator 的 seq 机制承担）。
- 同秒碰撞：M3 起通知带真实 event_id，已根治（F3）。

## 5. 与桌宠协议的关系

本契约是 RE.0 **内部**事件层。桌宠输出协议（六态、官方 4 字段 JSONL）属 P3，映射表见 P1《companion_state_mapping.md》——两侧词汇已验证可无损对接，本迁移不触碰桌宠侧。
