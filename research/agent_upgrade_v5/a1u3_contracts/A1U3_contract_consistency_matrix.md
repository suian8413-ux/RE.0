# A1U3 契约一致性矩阵（A1U3_contract_consistency_matrix.md）· v1.0

**日期**：2026-11-06 · **C2.9 交付物**：十份契约文档交叉核对结果。

## 1. 文档清单与版本

| # | 文档 | 版本 | 核对状态 |
|---|---|---|---|
| 1 | A1U3_conversation_persistence_contract.md | v1.0 | ✅ |
| 2 | A1U3_event_contract.md | v2.0（修订） | ✅ |
| 3 | A1U3_state_contract.md | v2.0（修订） | ✅ |
| 4 | A1U3_plan_version_contract.md | v1.0 | ✅ |
| 5 | A1U3_task_service_contract.md | v1.0 | ✅ |
| 6 | A1U3_frontend_technology_contract.md | v1.0 | ✅ |
| 7 | A1U3_3d_viewer_integration_contract.md | v1.0 | ✅ |
| 8 | A1U3_api_contract_final.md | v2.0（整合） | ✅ |
| 9 | 本文件（consistency_matrix） | v1.0 | — |
| 10 | A1U3_gate2_acceptance_report.md | v1.0 | ✅ |

注：第一道门的 `a1u3/` 三份 v1.0 契约由本目录 v2.0 取代（event/state/api_final）；`a1u3/` 目录整体保留为第一道门存档，未覆盖删除（满足第十五章"原 A0/U2 文档保留"与存档纪律）。

## 2. 关键声明交叉核对（计划书 §14.6：不得互相矛盾）

### 2.1 状态实现情况（跨文档一致）

| 声明 | 出现文档 | 一致性 |
|---|---|---|
| PAUSED = NOT_IMPLEMENTED，前端不得显示按钮 | state §3 T13/§7、api_final §2 pause 行、frontend §4 轮询不涉及、matrix 本行 | ✅ 四处口径一致 |
| CREATED 已实现（start 写入） | state §1a/§5、task_service §1.1（:146）、event §1.2 链路 | ✅ |
| task_cancelled/cancel_requested 代码已有 | event §1.2、state §3 T12/T17 | ✅ |
| NEEDS_REVIEW 为派生展示态，不入 tasks.status、T18 冻结禁止 | state §5/§6、api_final §2 状态输出注记、event §5（task_needs_review 属 QC/复核域事件） | ✅ |
| QUEUED/WAITING_USER 写入端未实现前 API 不得输出 | state §5、api_final §2 | ✅ |
| 事件先状态后事件、事件缺失不回滚状态 | event §4、task_service §3/§4 | ✅ |

### 2.2 数据对象关联（跨文档一致）

| 关系 | 权威文档 | 其他文档引用 | 一致 |
|---|---|---|---|
| Conversation→Message(seq)→Task→Plan(v)→Step→Event→Artifact | conversation §6 | plan_version §2（task_id 链）、api_final §1/§2 | ✅ |
| Message 与 Event 分离（工具事件不伪装消息） | conversation §5 | event §1 语义表 | ✅ |
| Plan 当前版=plan_json，历史=plan_snapshots（append-only） | plan_version §2 | task_service §1.2（list_plan_versions A1 项）、api_final §1 plans 端点 | ✅ |
| ToolCall 全量在 audit.jsonl，事件只存摘要引用 | event §3 | api_final §4 capabilities | ✅ |
| Artifact 与 QCReport 三态分离（verdict/review/acceptance） | state §6 | api_final §3 QC 行、frontend §6 QC 卡 | ✅ |

### 2.3 接口与模块（跨文档一致）

| 项 | 声明 | 一致 |
|---|---|---|
| app.py 唯一改动点=蓝图注册 | api_final §1（A1 新建端点归属蓝图）、frontend §2（静态伺服经 V5 蓝图） | ✅ |
| 轮询差异化（V4 900ms 不动 / V5 2s+30s） | api_final §6、frontend §4 poller、A0 决策延续 | ✅ |
| chat_messages 表结构与幂等键 | conversation §2/§4、api_final §1 messages 行 | ✅ |
| /output/<path> 为产物访问端点 | 3d §4、api_final §3 | ✅ |
| Three.js r160 + vendor 化为 A1 项（不触碰受保护文件） | 3d §1.3/§6、frontend §2 assets/ | ✅ |
| Mock 纪律（显式标记/不写生产/I0 禁用） | frontend §5、第二道门计划书 §11.2 | ✅ |

### 2.4 术语统一

session_id（V5 对话）与 conversation_id（存储列）关系已声明（api_final §1）；"任务状态/步骤状态/工具能力状态/QC 状态/人工复核状态/产物验收状态"六域分离在 state §6 固化，全站引用一致。

## 3. 发现并已消除的矛盾

| # | 曾存在的矛盾 | 处置 |
|---|---|---|
| C1 | 第一道门 v1.0 event 契约将 task_cancelled 列为"A1 新增"，而代码已有 | v2.0 改判"代码已有"（event §1.2） |
| C2 | 第一道门 v1.0 state 契约称 CREATED"未出现"，而 service.py:146 实际写入 | v2.0 修正为"已实现"（state §1a/§5） |
| C3 | 第一道门 v1.0 state 契约将 succeeded/skipped 混入 Task 状态讨论 | v2.0 明确 Step 专属词与 Plan/Step 归属（state §1 第二套） |
| C4 | 转换矩阵缺 PAUSED↔重启恢复关系 | v2.0 补 T16（PAUSED 驻留不受 _recover_stale 影响） |
| C5 | A0 大写事件词与生产小写词并存表述 | 两版均以小写为权威（event §2），A0 存档不改 |

## 4. 残留开放项（不构成契约矛盾）

| 项 | 级别 | 说明 |
|---|---|---|
| WAITING_USER 是否落库（建 Task 与否） | P2 设计决策 | state §5 给出推荐（不建 Task，对话级语义），A1 实施时最终确认 |
| PLANNING 是否落库（同步/异步规划） | P2 设计决策 | state §5：当前同步模式不写入；异步化时再启用 |
| GPU 健康检测接口缺失 | P2（R-LEG2） | health 端点如实 not_monitored |
| 牙位六态枚举后端实现 | P2（R-LEG1） | U3 标"设计语义"，A1 配套 |

**结论**：十份文档互相一致；无未解决 P0/P1 契约矛盾。
