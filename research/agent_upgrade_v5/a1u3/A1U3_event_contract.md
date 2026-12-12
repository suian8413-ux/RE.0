# A1U3 事件协议契约（A1U3_event_contract.md）· 冻结版 v1.0

**日期**：2026-11-06 · **权威依据**：A0_event_protocol.md + 生产 task_events 实测 12 种真实词（baseline §2）
**修正（preflight D2）**：事件类型词以**生产真实小写下划线风格为权威**；A0 文档中的大写词仅为文档表述，不进入实施。

## 1. 事件存储（冻结）

- 表：SQLite `task_events`（复用现有，schema 不破坏：event_id/task_id/ts/event_type/step_id/status/detail）。
- append-only；任务状态以 tasks 表为唯一权威（事件仅为轨迹）。
- detail 只存摘要与状态，**不存医学影像内容**（隐私纪律）；截断上限 2000 字符（现有实现 store.py:320）。

## 2. 事件类型权威词表

### 2.1 已存在词（生产 357 条实测，零改动）

| 事件词 | 生产条数 | 语义 |
|---|---|---|
| task_created | 38 | 任务创建 |
| task_started | 60 | 任务开始执行 |
| task_finished | 58 | 任务完成 |
| task_failed | 1 | 任务失败（含原因） |
| task_confirmed | 24 | 用户确认 |
| task_interrupted | 3 | 中断（重启恢复） |
| step_started | 135 | 步骤开始 |
| step_succeeded | 93 | 步骤成功 |
| step_needs_confirmation | 36 | 步骤等待确认 |
| step_skipped | 3 | 步骤跳过（已完成保留） |
| step_failed | 2 | 步骤失败 |
| diagnostic_write | 1 | 诊断性写入记录 |

### 2.2 A1 新增词（延续小写风格，补齐计划书 §4.3 事件覆盖）

| 事件词 | 语义 | 触发 |
|---|---|---|
| task_planning_started | Agent 开始规划 | V5Agent 进入 PLANNING |
| plan_generated | 计划生成（含版本） | planner 产出 |
| task_awaiting_user | 等待用户补充 | WAITING_USER |
| task_rejected | 用户拒绝计划 | chat action=reject |
| task_queued | 进入队列 | confirm 后 |
| task_paused / task_resumed | 暂停/恢复 | pause/resume（A1 状态位） |
| tool_call_started / tool_call_finished | 工具调用开始/结束 | executor 每次调用（含 tool_id、耗时、DEGRADED 原因） |
| plan_revised | 重规划版本递增 | replan（保留 succeeded 步骤标记） |
| qc_completed | QC 完成 | segmentation.qc 后（含 verdict 摘要） |
| artifact_created | 产物生成 | 真实输出文件落盘（含路径引用，不含内容） |
| task_needs_review | 进入待人工复核 | NEEDS_REVIEW |

## 3. 计划书 §4.3 十八项事件覆盖核对

| 计划书要求事件 | 覆盖词 |
|---|---|
| 任务创建 | task_created |
| Agent 开始规划 | task_planning_started（新） |
| 计划生成 | plan_generated（新） |
| 等待用户补充 | task_awaiting_user（新） |
| 等待确认 | step_needs_confirmation ✅ |
| 用户确认/拒绝 | task_confirmed ✅ / task_rejected（新） |
| 进入队列 | task_queued（新） |
| 步骤开始 | step_started ✅ |
| 工具调用开始/结束 | tool_call_started/finished（新） |
| 步骤完成或失败 | step_succeeded/step_failed ✅ |
| 任务暂停/恢复 | task_paused/task_resumed（新） |
| 任务取消 | task_cancelled（新） |
| QC 完成 | qc_completed（新） |
| 产物生成 | artifact_created（新） |
| 任务最终完成 | task_finished ✅ |

## 4. 事件查询与前端消费

- 查询端点复用 `GET /api/tasks/<id>/events`（:534，零改动），A1 新端点不重复提供事件查询。
- 前端时间线按 event_id 升序渲染（store.py:328 现有排序）；增量拉取以本地最大 event_id 为游标。
- 事件仅轨迹展示，**不得**由前端据事件推导任务状态（状态唯一来自 tasks 表）。

**冻结确认**：经用户确认后生效；新增事件词须更新 §2 并走契约变更流程。
