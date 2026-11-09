# A0 事件协议与状态同步设计

**版本**：v1.0（2026-11-06）

---

## 一、事件推送决策

现状：前端为 900ms 轮询（`/api/tasks/<id>`），无 SSE（EventSource=0，U0 实测）。`/api/tasks/<id>/events` 已有事件端点（:534）。

**决策：A1 阶段采用"轮询为主 + 长轮询增强"，不引入 SSE**。理由：

1. 前端零改动约束——现有轮询代码保留兼容，新 UI（U3）再切换到新机制。
2. V4 已知风险 B-03（断网/500 时 loading 清理）在轮询模型下更易做幂等处理。
3. SSE 需要连接管理、代理配置与重连语义，作为 Phase 3+ 优化项单独评估。

## 二、事件模型

事件统一写入 SQLite `task_events`（复用现有表，schema 增量）：

```json
{ "event_id": 1024, "task_id": "task_…",
  "event_type": "STEP_STARTED|STEP_COMPLETED|STEP_FAILED|STEP_SKIPPED|PLAN_CONFIRMED|PLAN_REVISED|AWAITING_CONFIRMATION|TASK_COMPLETED|TASK_FAILED|TASK_CANCELLED|TASK_PAUSED|TASK_RESUMED",
  "step_id": "s3", "payload": { …摘要… }, "created_at": "…" }
```

规则：
- payload 只存摘要与状态，**不存医学影像内容**（隐私纪律）。
- 事件为 append-only；状态以 tasks 表为权威（事件仅为轨迹）。

## 三、状态同步设计

### 3.1 客户端同步循环（U3 新 UI 采用）

```text
每 2s GET /api/tasks/<task_id>（活动任务时）
  → 比对本地 task_status/version → 变化则刷新执行条与计划卡
每 30s GET /api/v5/sessions/<sid>/messages（会话页激活时）
```

变化检测锚点：`updated_at` + `status` + `plan_version` 三元组。

### 3.2 状态机（服务端权威）

```text
CREATED → WAITING_CONFIRMATION → QUEUED → RUNNING → COMPLETED
                                    ├→ FAILED（可 replan → 新版本 RUNNING）
                                    ├→ CANCELLED（终态）
                                    ├→ PAUSED ⇄ RUNNING
                                    └→ INTERRUPTED（重启恢复）
```

合法迁移在服务端校验（非法迁移返回 409 + 当前权威状态），前端只渲染不推导。

### 3.3 刷新恢复流程

```text
页面加载 → GET /api/v5/sessions（最后会话）
        → GET /api/tasks?active=1（活动任务）
        → 有 WAITING_CONFIRMATION → 执行条呈现确认按钮（从服务端状态，非本地猜测）
        → RUNNING → 执行条恢复进度
        → 会话消息按 seq 重建对话流
```

## 四、并发与幂等

- confirm 端点幂等：重复确认返回当前状态（200），不重复触发执行。
- 取消/暂停对终态任务返回 409 + 权威状态。
- 单任务单执行者（max_workers=1 延续），同一 task_id 的并发写请求以 SQLite 事务串行化。

## 五、安全

- 新端点仅监听本地回环（延续现有部署形态）。
- file_ids 校验归属（files.conversation_id 与 session 绑定），防跨会话引用。
- 上限：message ≤ 4000 字符；单会话计划版本历史 ≤ 50（超出截断最旧，SQLite 留档）。
