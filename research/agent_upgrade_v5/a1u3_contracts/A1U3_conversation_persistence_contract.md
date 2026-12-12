# A1U3 会话消息持久化契约（A1U3_conversation_persistence_contract.md）

**版本**：v1.0 · **日期**：2026-11-06 · **对应差异项**：D1 · **性质**：契约冻结稿（第二道门），非代码实施授权
**代码证据基线**：worktree HEAD `cfdd114`，全部结论经现场核查（store.py / app.py / agent_core.py）。

## 1. 数据库归属核实（计划书 §3.2 逐项）

| 核实项 | 现场结论 | 代码位置 |
|---|---|---|
| Conversation 实际存储位置 | `output/agent/agent_context.db`（FileStore/TaskStore 共用同一 `_BaseStore`，同一库） | `src/agent/context/store.py:82-95`（db_path = root/output/agent/agent_context.db） |
| conversations 表结构 | 仅 3 列：`conversation_id TEXT PK / last_file_id TEXT / updated_at TEXT`——是"会话最近文件指针表"，不是对话存储 | `store.py:42-46` |
| Conversation ID 生成规则 | 客户端传入优先（`session_id` 或 `conversation_id`），服务端缺省 `str(uuid.uuid4())`；无统一前缀命名 | `app.py:434-436、449-450、388-389` |
| 是否存在可复用消息存储 | **不存在**。全库仅 files/conversations/tasks/task_events 四表；WorkspaceContext 为内存 dataclass（files/set_plan/note_result/note_artifact），V5Agent.handle 返回 dict 即丢弃 | `store.py:22-75`、`src/agent/v5/context.py:16-58` |
| 数据库之间的关系 | 单库四表；files 与 conversations 经 last_file_id 弱关联；tasks.conversation_id 与 files.conversation_id 同一命名空间 | `store.py:23-75` |
| Task 与 Conversation 关联方式 | `tasks.conversation_id` 列（DEFAULT ''）；`TaskService.start(plan, conversation_id=…)` 传入；生产库 38 条任务全部可按会话归属 | `store.py:50`、`runtime/service.py:137-155` |

**结论**：确认无现成消息表，按统一方案在**同一库**（agent_context.db）新增 `chat_messages` 表；不创建独立对话数据库（计划书红线）。

## 2. 表结构（冻结设计，A1 实施）

```sql
CREATE TABLE IF NOT EXISTS chat_messages (
    message_id      TEXT PRIMARY KEY,          -- msg_<uuid4hex16>
    client_msg_id   TEXT NOT NULL DEFAULT '',  -- 幂等键（客户端生成，见 §4）
    conversation_id TEXT NOT NULL,
    seq             INTEGER NOT NULL,          -- 会话内严格递增
    role            TEXT NOT NULL,             -- user | assistant | tool | system
    content         TEXT NOT NULL,             -- 文本内容（不存医学影像数据）
    message_type    TEXT NOT NULL DEFAULT 'text',  -- text | clarify | plan_card | tool_progress | error
    task_id         TEXT NOT NULL DEFAULT '',  -- 关联任务，可为空
    metadata_json   TEXT NOT NULL DEFAULT '{}',-- plan 摘要/step 引用等结构化附加
    created_at      TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_messages_seq
    ON chat_messages(conversation_id, seq);        -- seq 唯一性约束
CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_messages_client
    ON chat_messages(client_msg_id)
    WHERE client_msg_id != '';                     -- 幂等（部分唯一索引）
CREATE INDEX IF NOT EXISTS idx_chat_messages_conv
    ON chat_messages(conversation_id, message_id);
```

字段评估对照（计划书 §3.3）：九个建议字段全部采纳，另增 `client_msg_id`（幂等键）。`metadata_json` 只存引用与摘要（plan_id/version、step_id、artifact 路径引用），不重复保存 tasks/task_events 已有事实，不存影像内容。

## 3. 消息序号规则

1. `seq` 在同一 conversation 内**严格递增，从 1 开始**，步长 1。
2. 不同 conversation 各自独立计数，允许相同 seq 值。
3. 分配方式：同一事务内 `SELECT COALESCE(MAX(seq),0)+1 FROM chat_messages WHERE conversation_id=?` 后 INSERT。SQLite 单写者模型（现有 WAL + busy_timeout=30000，`store.py:93-94`）保证并发串行化；`(conversation_id, seq)` 唯一索引在极端竞争下以约束冲突兜底，冲突时重试（沿用 `_retry_write` 模式，`store.py:227-241`）。

## 4. 幂等策略

| 场景 | 机制 |
|---|---|
| 用户重复点击提交 / 网络超时重试 | 前端为每条用户消息生成 `client_msg_id`（UUID，一次会话输入一次生成，重试复用）；服务端命中部分唯一索引时**返回既有消息**（200，幂等），不落新行 |
| 生成方式 | UUID4 hex，前端 API Client 统一生成（见 frontend_technology_contract）；范围：全局唯一，永久保留（部分唯一索引即存储） |
| 消息写入失败 | 返回真实错误（DB_ERROR envelope），**不得静默丢弃或假装成功**；前端提示重试 |
| Agent 回复 | 由服务端生成（无 client_msg_id），与用户消息在同一逻辑流程内写入；写入失败时用户消息保留、回复缺失，刷新后按 seq 重建可见差异（如实呈现） |

## 5. Message 与 Task/Event 分离（职责冻结）

以"用户说：帮我分割下颌牙齿"为例：

| 时刻 | Message（对话流） | Task（任务事实） | Event（执行轨迹） |
|---|---|---|---|
| 用户提交 | 1 条 user Message（content=原文） | 尚无（规划前） | 无 |
| Agent 规划完成 | 1 条 assistant Message（type=plan_card，metadata 含 plan_id/version/step 摘要，task_id 关联） | TaskService 创建 Task | task_created |
| 确认执行 | — | 状态推进 | task_confirmed / task_queued 等 |
| 工具执行 | 可选 1 条 tool Message（type=tool_progress，仅摘要文案） | 步骤状态更新 | step_started / tool_call_started… |
| 完成 | assistant Message（task_result 摘要） | COMPLETED | task_finished |

**纪律**：工具事件不得伪装成 user/assistant 消息；工具真实输入输出与执行状态以 ToolCall（executor 记录 + audit.jsonl）与 task_events 为准；Message 只承载对话呈现。工具进度消息允许省略（Event 时间线是权威轨迹）。

## 6. Conversation 与 Task 关系

- 一个 Conversation 可产生 0..N 个 Task（`tasks.conversation_id`）。
- Message.task_id 将单条消息锚定到任务（可为空：纯问答消息）。
- 关系链：Conversation → Message(seq) → Task → Plan(v) → Step → Event → Artifact。对象职责表（计划书 §2.2）在本契约中落实为：**Conversation=会话容器，Message=对话内容，Task=交办事实，Event=执行轨迹**，四者不混存、不互仿。

## 7. 会话恢复流程（冻结）

```text
页面加载
 ① GET /api/v5/sessions（最近会话；A1 新端点，按 chat_messages/conversations 归集）
 ② GET /api/v5/sessions/<sid>/messages?after_seq=<n>（≤200 条，深分页折叠"查看更早消息"）
 ③ GET /api/tasks?active=1（活动任务：CREATED/PLANNING/WAITING_*/QUEUED/RUNNING/PAUSED）
 ④ 有 WAITING_CONFIRMATION → 执行条呈现确认按钮（来自服务端状态）
 ⑤ RUNNING → 执行条恢复进度（轮询接入）
 ⑥ 对话流按 seq 重建；关联 Task 的最新状态以 tasks 表为权威，不从 Message 推导
```

服务重启后：chat_messages 与 tasks 均持久于同一 SQLite，天然恢复；上个进程遗留 RUNNING 任务由 `_recover_stale` 标记 INTERRUPTED（service.py:46-84，V4.3.1 已实现），恢复流程如实呈现"已中断，需人工处理"。

## 8. 错误处理

| 错误 | 行为 |
|---|---|
| seq 约束冲突（并发竞争） | 重试（_retry_write 模式，4 次退避）；仍失败返回 DB_ERROR |
| client_msg_id 重复 | 幂等返回既有消息，不报错 |
| 超长 content（>4000 字符） | 400 INVALID_PARAM（对齐 A0 安全限制） |
| conversation 不存在 | 首条消息即创建（服务端按 session_id 归集）；不返回 404 |
| 写库失败 | 500 DB_ERROR + detail；绝不静默丢失 |

## 9. 迁移方案

1. `CREATE TABLE IF NOT EXISTS` 幂等建表（沿用 `_ensure_schema` 模式，store.py:107-117），服务启动自动执行。
2. 迁移前自动备份：复制 agent_context.db → `output/agent/backup/db_backup_<timestamp>.db`（A1 实施项，执行前登记双哈希）。
3. 回滚方案：`DROP TABLE IF EXISTS chat_messages;`（纯新增表，删除无生产数据损失）；备份文件可整体还原。
4. 生产执行时机：仅在用户授权 A1 实施后，先在测试库（worktree 方案 A）验证迁移脚本。

## 10. 测试方案（A1 执行）

| # | 用例 | 验收 |
|---|---|---|
| M1 | 连续写入 3 条消息 | seq = 1,2,3 严格递增 |
| M2 | 并发 10 线程同会话写入 | 无重复 seq，全部落库（约束冲突重试生效） |
| M3 | 相同 client_msg_id 重试 5 次 | 仅 1 行，幂等返回 |
| M4 | 服务重启后按 seq 恢复 | 消息完整、顺序正确、task_id 关联有效 |
| M5 | 超长消息 | 400 明确错误 |
| M6 | 会话隔离 | 跨 conversation 不可见对方消息 |
| M7 | Message 与 Task 关联 | plan_card 消息含正确 task_id/plan_id |
| M8 | 迁移回滚 | DROP 后重跑迁移，无残留错误 |

**冻结确认**：本契约经用户审查确认后冻结；变更走计划书 §4.6 契约变更流程。
