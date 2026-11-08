# Character 状态转换规范（迁移版，含 D5 粘性）

> RE0-CHARACTER-MIGRATION-001 · 交付文档 3/8

## 1. 10 个角色状态

`IDLE, LISTENING, THINKING, PLANNING, EXECUTING, WAITING_CONFIRMATION, COMPLETED, WARNING, ERROR, OFFLINE`（models.py:25-41）

可达性：9 态由事件驱动；**PLANNING 有意不可达**（真实事件流无对应词，B006R2-R09）；LISTENING 设计为前端本地态；OFFLINE 经 offline() 显式进入。

## 2. 事件 → 状态映射（state_mapper，纯函数）

SIMPLE_MAP 12 条单义 + TASK_FINISHED_STATUS_MAP 10 条消歧（见事件契约 §3）+ HOLD_EVENTS={step_skipped} 保持当前 + 未知词保持当前不降级 ERROR。

## 3. D5 粘性规则（manager 层，本迁移核心修复）

### 3.1 规则

当 `_state == WAITING_CONFIRMATION`：

| 输入 | 行为 |
|---|---|
| `task_confirmed` | 离开 → EXECUTING |
| `task_rejected` | 离开 → IDLE |
| `task_failed` | 离开 → ERROR |
| `task_cancelled` | 离开 → WARNING |
| `task_interrupted` | 离开 → WARNING |
| `task_finished(status ∈ {COMPLETED,FAILED,CANCELLED,INTERRUPTED,REJECTED})` | 离开 → 对应终态 |
| `task_finished(status ∈ {WAITING_FOR_CONFIRMATION,WAITING_FOR_INPUT})` | 保持（重申等待登记） |
| `task_finished(其他 status)` / status 缺失 | 保持（不猜测） |
| `step_needs_confirmation` | 保持（重申等待登记） |
| 其余一切（task_created/task_started/step_started/step_succeeded/step_skipped/cancel_requested/未知词） | **吸收**（protected+1，状态不变，不改绑任务） |

- `cancel_requested` 只是请求（可能被拒），**不构成离开**——以 task_cancelled 终态为准。
- `keepalive` 属 P3 Writer 层机制，不进本协议。
- **多任务聚合口径**：`_waiting` 集合登记所有等待任务；权威离开后若集合仍非空 → 维持等待（吸收计数）；集合空 → 放行映射。
- 投影不变式：`_apply` 在状态落定后同步维护 `_waiting`（进等待即登记、离开即清除）；进入等待必经 _apply、离开必因集合空（对抗审查核验"误放行不存在"）。

### 3.2 失效与清理

`offline()` 与 `_degrade()` 清空 `_waiting`（连接级失效/降级后登记不可信）；`reset()` 清空。`bind_task` 不触碰集合（状态由事件驱动）。

### 3.3 已登记边界

| 边界 | 说明 |
|---|---|
| B-M2-01 | 无时钟层：确认后迟到的 waiting 事件会重新进入等待；事件级过期过滤由 P3 Aggregator seq 承担 |
| B-M2-02 | 空 task_id 权威事件 `clear()` 整个集合（当前生产者全带 task_id，不可达；审查 F11 登记） |
| B-M2-03 | task_status 保留最后已知词（既有 T8 语义：确认事件不带 status 时不清洗） |

## 4. 异常路径

consume 三层 try/except：dedup 结构异常 / mapper 异常 / _apply 异常 → `_degrade`（WARNING + is_degraded + 原因截断 200 字符 + errors 计数 + **清空等待集合**）——**任何内部异常不向外抛**（契约，T13 用例）。

## 5. 测试矩阵覆盖（tests/test_character_d5_stickiness.py，44 项）

D5-01 进入；D5-02/03/04 过程事件与未知词吸收；D5-05 确认退出；D5-06 拒绝退出（即"普通 idle"的唯一真实来源）；D5-07 失败；D5-08 cancel_requested 保持+终态退出；D5-09 中断；D5-10 完成消歧 5 例（含 REJECTED 端到端）；D5-11 重复；D5-12 乱序；D5-13 多任务隔离与聚合；D5-14 四线程并发收敛不变式；D5-15 offline/reset；D5-16 空 task_id 语义；D5-17 双表一致性守卫。

与 mission M2 测试清单的两处对齐说明（"场景与真实协议不相容时说明原因"）：普通 idle 覆盖场景在 15 词协议下不存在非权威来源（task_rejected 即权威），由 D5-06 承载；keepalive 非 Manager 协议词，由未知词吸收用例 D5-04 覆盖。
