# A1U3 事件命名与事件结构契约（A1U3_event_contract.md）· 第二道门修订版 v2.0

**日期**：2026-11-06 · **对应差异项**：D2 · **取代**：`a1u3/A1U3_event_contract.md` v1.0（差异修正见 §6 修订记录）
**代码证据**：`store.py:65-73`（表结构）、生产 357 条实测、`runtime/service.py`（事件写入点逐一核对）。

## 1. 当前事件类型清单（生产实测 + 代码可产生，权威）

### 1.1 生产已落库（12 种，357 条）

| 事件词 | 条数 | 语义 | 写入位置 |
|---|---|---|---|
| task_created | 38 | 任务创建 | service.start → tasks.create |
| task_started | 60 | 任务开始执行 | _run_inner |
| task_finished | 58 | 任务结束（含最终状态） | _run_inner |
| task_confirmed | 24 | 用户确认 | start/confirm |
| task_interrupted | 3 | 服务重启中断 | _recover_stale |
| task_failed | 1 | 任务异常失败 | _run 兜底 |
| step_started | 135 | 步骤开始 | execute_plan on_event 回调 |
| step_succeeded | 93 | 步骤成功 | 同上 |
| step_needs_confirmation | 36 | 步骤等待确认 | 同上 |
| step_skipped | 3 | 步骤跳过（已完成保留） | 同上 |
| step_failed | 2 | 步骤失败 | 同上 |
| diagnostic_write | 1 | 诊断性写入 | 历史调试 |

### 1.2 代码已实现、生产暂未出现（2 种）

| 事件词 | 语义 | 写入位置 |
|---|---|---|
| cancel_requested | 运行中取消请求（安全点停止） | service.cancel（:176-180） |
| task_cancelled | 未执行任务直接取消 | service.cancel（:181-185） |

> **修订记录（对 v1.0）**：v1.0 曾将 `task_cancelled` 列为"A1 新增词"，经现场核对**代码已存在**（service.py:184），予以纠正。

## 2. 事件命名规范（冻结）

- 风格：**小写 + 下划线**（与生产一致）；A0 文档大写词仅为文档表述，不进入实施。
- 结构：`<对象>_<动作>`，对象 ∈ {task, step, tool_call, plan, qc, artifact}。
- 新增词不得改变既有词语义；语义扩展必须走契约变更流程。

## 3. 事件 Schema（现有字段够用，不重构生产表）

现有 `task_events` 六字段可完整回答计划书 §4.2 六问：

| 问题 | 字段 | 说明 |
|---|---|---|
| 属于哪个 Task | task_id | 索引 idx_events_task |
| 发生了什么 | event_type | §1 词表 |
| 发生时间 | ts | 服务端时间（`now_text()`），**前端禁止本地时间模拟** |
| 由谁/哪个模块触发 | detail | 摘要注明来源（如 "用户按 task_id 确认执行" / "confirm={bool}"） |
| 对应哪个 Step | step_id | 空 = 任务级事件 |
| 对应哪个 ToolCall | detail（JSON 摘要） | tool_id / 耗时 / DEGRADED 原因写入 detail；ToolCall 全量记录在 audit.jsonl（UnifiedToolService），事件只存引用摘要 |
| 是否携带额外信息 | status + detail | status=目标状态词；detail 截断 2000 字符（store.py:320） |

**决策**：不新增列（保持与生产 schema 完全兼容）；结构化摘要以 JSON 字符串入 detail（现有 `task_interrupted` 已示范该用法，service.py:82）。

## 4. 事件与状态变化的一致性策略（计划书 §4.3）

### 4.1 现状（如实）

状态更新（tasks.update）与事件写入（tasks.add_event）是**两次独立 SQLite 事务**（各自 `_session` 提交）。无跨表原子事务。

### 4.2 冻结策略

1. **顺序纪律：先状态，后事件**——事件记录"已发生的真实状态变化"；状态写入失败时不写事件（不记录未发生的变化）。
2. **事件是轨迹，tasks 表是权威**：事件写入失败（瞬时 SQLite 错误）经 `_retry_write` 重试 4 次；仍失败时状态保持权威、事件缺失如实接受，**不回滚状态、不伪造事件**。
3. **兜底**：执行路径任何未捕获异常落库 FAILED + task_failed 事件（`_run`，service.py:186-196）——不存在"假 RUNNING"。
4. **事件驱动状态禁止**：前端与后端均不得由事件反推状态（状态唯一来源 tasks.status）。
5. **先完成声明禁止**：不允许出现 task_finished 事件后工具实际失败——execute_plan 全部步骤成功才产生完成状态（V4 语义），COMPLETED 前还有 manifest 核验（_verify，service.py:383）。

## 5. A1 新增事件词（冻结，延续小写风格）

| 事件词 | 语义 | 触发点（A1 实施时接入） |
|---|---|---|
| task_planning | Agent 开始规划 | V5Agent 收到任务类意图、build_plan 调用前 |
| plan_created | 计划生成（v1） | build_plan 返回后 |
| plan_revised | 重规划版本递增 | planner.replan 返回后（detail 含 new_version、kept_steps、drop_steps、change_reason） |
| task_waiting_user | 等待用户补充信息 | 澄清分支（intent.missing） |
| task_rejected | 用户拒绝计划 | chat action=reject |
| task_queued | 进入执行队列 | 确认后 executor.submit 前（配合 QUEUED 状态） |
| task_paused / task_resumed | 暂停/恢复 | Pause/Resume 机制实施时（见 state_contract §7，当前 NOT_IMPLEMENTED） |
| tool_call_started / tool_call_completed / tool_call_failed | 工具调用三态 | executor_v5 每次调用前后（detail 含 tool_id、耗时、结果摘要） |
| qc_completed | QC 完成 | segmentation.qc 步骤后（detail 含 verdict 摘要） |
| artifact_created | 产物生成 | 真实输出文件存在性确认后（detail 含路径引用，不含内容） |

## 6. 修订记录

| 版本 | 变更 |
|---|---|
| v1.0（2026-11-06 上午） | 初版：确立"生产小写词为权威"；误将 task_cancelled 列为新增 |
| **v2.0（本版）** | ① task_cancelled/cancel_requested 改判为"代码已有"；② 补充事件写入位置证据列；③ 新增事务一致性策略（§4）；④ 新增 ToolCall 关联规则（audit.jsonl 引用）；⑤ 补充 §5 新增词与 Pause/Resume 联动说明 |

## 7. 查询与排序规则（冻结）

- 端点复用 `GET /api/tasks/<id>/events`（app.py:534，零改动）。
- 排序：`event_id ASC`（store.py:328 现状）；前端增量拉取以本地最大 event_id 为游标。
- 上限：单次 300 条（events 默认 limit）；更早历史按需分页。
- 事件时间线仅作轨迹展示；状态徽标一律取自 tasks 表。

**冻结确认**：经用户审查确认后冻结。
