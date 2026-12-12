# A0 状态同步设计

**版本**：v1.0（2026-11-06）· 事件模型见 `A0_event_protocol.md`，本篇专注客户端—服务端状态一致性。

---

## 一、状态权威分层

| 层 | 权威 | 说明 |
|---|---|---|
| 任务状态 | SQLite tasks 表 | 唯一权威，前端永不本地推导 |
| 计划内容 | plans 存储（plan_id+version） | 版本历史由 WorkspaceContext 留存 |
| 对话流 | v5 会话存储（session_id → messages seq） | 刷新后按 seq 重建 |
| 工具状态 | capability_report 运行时 | 不缓存到本地超过 30s |

## 二、同步锚点与变更检测

客户端对每个关注对象记录三元组：

```text
Task:   (status, updated_at, plan_version)
Plan:   (version, steps_signature)   # steps_signature = hash(step statuses)
Session: (last_seq)
```

轮询响应中携带三元组；任一变化触发局部重渲染（执行条/计划卡/对话流），全页不重载。

## 三、时序场景

### 3.1 正常执行

```text
POST /api/v5/chat (action=null, 生成计划)
→ {type:"plan", plan_id, version:3, task_status:"WAITING_CONFIRMATION"}
→ UI 呈现确认门禁
POST /api/v5/tasks/<id>/steps/s1/confirm
→ RUNNING → 轮询捕获 STEP_STARTED/STEP_COMPLETED → 执行条步进
→ TASK_COMPLETED → 产物通知卡
```

### 3.2 等待确认期间用户修改目标

```text
POST /api/v5/chat (action=replan, message=新目标)
→ 服务端：replan() → version+1，succeeded 步骤保留标记
→ 响应携带新 plan + task_status="WAITING_CONFIRMATION"
→ UI 计划卡更新并显示"v4 · 已保留 2 个已完成步骤"
```

### 3.3 页面刷新恢复

见 `A0_event_protocol.md` §3.3：按 sessions → active tasks → last_seq 三步重建，所有状态取自服务端。

### 3.4 冲突与竞态

- 用户在 RUNNING 中 replan：服务端返回 409 + 当前状态，前端提示"任务执行中，可先暂停或取消"。
- 双标签页同时 confirm：幂等设计（第二个返回 200 + 当前状态），不双跑。
- 轮询失败（网络）：指数退避至 30s 上限，UI 显示"连接中断，自动重试中"，恢复后强制全量拉取一次。

## 四、任务状态展示映射（U-01 约束）

服务端返回 V5 状态词；前端展示词沿用中性中文文案（排队中/运行中/等待确认/已完成/失败/已取消/已中断/待复核/已暂停）。旧 JSONL 小写状态词（succeeded 等）不出现在 V5 接口中；`/api/tasks` 旧任务的展示映射维持 `app.py:648-660` 现状不动。

## 五、性能预算

- chat 响应（不含工具执行）：P95 < 3s（规划为规则引擎，无模型调用）。
- 轮询单次 < 100ms（索引命中 task_id）。
- 会话消息重建 ≤ 200 条（更早的折叠为"查看更早消息"按钮，SQLite 深分页）。
