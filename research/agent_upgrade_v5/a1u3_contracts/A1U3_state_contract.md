# A1U3 统一任务状态映射与转换矩阵（A1U3_state_contract.md）· 第二道门修订版 v2.0

**日期**：2026-11-06 · **对应差异项**：D3 · **取代**：`a1u3/A1U3_state_contract.md` v1.0
**代码证据**：全部状态词经现场核对（service.py / store.py / planner_v5.py / executor_v5.py / app.py），差异修正见 §8 修订记录。

## 1. 三套状态体系定义（分层如实）

### 第一套：SQLite tasks.status（服务端权威）

**分层声明（不得混淆）**：

| 层 | 状态词 | 证据 |
|---|---|---|
| 1a. 数据库实际出现过（生产 38 条） | COMPLETED(20) / WAITING_FOR_CONFIRMATION(12) / FAILED(3) / INTERRUPTED(3) | 生产库只读实测 |
| 1b. 代码允许写入（1a 之外） | CREATED（start 创建即写，service.py:146）、RUNNING（:149/:205）、CANCELLED（:184）、PLANNING（仅 _recover_stale 恢复逻辑预留识别，:55，无写入方） | service.py / store.py |
| 1c. 展示映射词（不落 tasks.status） | READY / WAITING_FOR_INPUT 为 `_PLAN_TO_TASK` 映射输出（service.py:20-29，用于 plan 内部态→任务态换算），生产 tasks.status 未出现 READY/WAITING_FOR_INPUT 记录 | service.py:20-29、226 |

> **修订记录（对 v1.0）**：v1.0 称"CREATED 未出现（现为 READY）"不准确——`TaskService.start` 实际写入 `status="CREATED"`（随后同步执行立即转 RUNNING，故生产 0 条驻留）。READY/WAITING_FOR_INPUT 是映射表条目而非落库主词。

### 第二套：V5 Plan/Step 内部状态（小写，不直接对外）

| 归属 | 词集 | 证据 |
|---|---|---|
| Plan.status | pending / running / needs_confirmation / completed / failed / cancelled / interrupted | planner_v5.py:165、executor_v5.py:63-142、_recover_stale:77（plan["status"]="interrupted"） |
| Step.status | pending / running / needs_confirmation / **succeeded** / failed / **skipped** / interrupted | executor_v5.py:63-119（succeeded/skipped 为 Step 专属词）、_recover_stale:74 |

> **修订记录（对 v1.0）**：v1.0 词表缺 succeeded/skipped/interrupted，且未区分 Plan/Step 归属——已按计划书 §5.1 要求补全并明确"内部 Step 状态不得直接映射为 Task 状态"。

### 第三套：V5 对外任务状态（V5 HTTP API 输出，12 态）

CREATED / PLANNING / WAITING_USER / WAITING_CONFIRMATION / QUEUED / RUNNING / PAUSED / COMPLETED / FAILED / CANCELLED / INTERRUPTED / NEEDS_REVIEW（职责论证见 §6）。

## 2. 三层映射（冻结）

### 层1：Legacy（第一套）→ V5 对外

| 第一套（tasks.status） | V5 对外 | 备注 |
|---|---|---|
| CREATED | CREATED | 同名直通 |
| RUNNING | RUNNING | 直通 |
| WAITING_FOR_CONFIRMATION | WAITING_CONFIRMATION | 词形规范化 |
| COMPLETED | COMPLETED | 直通 |
| FAILED | FAILED | 直通 |
| CANCELLED | CANCELLED | 直通 |
| INTERRUPTED | INTERRUPTED | 直通 |
| PLANNING（预留） | PLANNING | 预留直通 |
| READY / WAITING_FOR_INPUT（映射词） | QUEUED / WAITING_USER | 仅当未来写入时生效；当前不产生 |

### 层2：V5 内部（第二套）→ V5 对外（Task 级聚合规则）

| Plan.status（内部） | V5 对外 TaskStatus | 聚合说明 |
|---|---|---|
| pending | CREATED / QUEUED | 已创建未执行 = CREATED；确认后入队 = QUEUED（A1 写入） |
| running | RUNNING | — |
| needs_confirmation | WAITING_CONFIRMATION | — |
| completed | COMPLETED | 全部 Step succeeded |
| failed | FAILED | 任一不可恢复失败 |
| cancelled | CANCELLED | — |
| interrupted | INTERRUPTED | 重启恢复 |

**Step 状态不直接映射 Task 状态**（计划书 §5.2 铁律）：Task 处于 RUNNING 时，其下 Step 可同时处于 succeeded/running/pending——前端展示"步骤条"逐 Step 渲染，Task 徽标只有一个（RUNNING）。Step.status→前端展示词映射单独一列（见层3 附表）。

### 层3：V5 对外 → 前端展示词 + 允许操作

| V5 对外 | 展示词（中性中文） | 允许的用户操作（其余隐藏） | 实现情况 |
|---|---|---|---|
| CREATED | 已创建 | 取消 | ✅ 代码已有（start 写入） |
| PLANNING | 规划中 | 取消 | ⚠️ 恢复逻辑预留；同步规划模式下仅在请求处理瞬间存在 |
| WAITING_USER | 等待补充信息 | 补充信息、取消 | ⚠️ 当前澄清不建 Task（见 §5） |
| WAITING_CONFIRMATION | 等待确认 | 确认、拒绝、replan | ✅ 已落库 12 条 |
| QUEUED | 排队中 | 取消 | ❌ A1 实施项（submit 后写入） |
| RUNNING | 运行中 | 暂停(❌未实现则不显示)、取消 | ✅ |
| PAUSED | 已暂停 | 恢复、取消 | ❌ NOT_IMPLEMENTED（§7） |
| COMPLETED | 已完成 | 发起新任务 | ✅ |
| FAILED | 失败 | replan、取消 | ✅ |
| CANCELLED | 已取消 | replan | ✅ 代码可产生 |
| INTERRUPTED | 已中断 | 人工处理后 replan | ✅ 已落库 3 条 |
| NEEDS_REVIEW | 待人工复核 | 复核提交、replan | ❌ 派生态（§6） |

Step.status 展示附表：pending=待执行 / running=执行中 / needs_confirmation=等待确认 / succeeded=已完成 / failed=失败 / skipped=已跳过 / interrupted=已中断。

## 3. 状态转换矩阵（完整，含实现情况）

| # | 当前 | 目标 | 触发条件 | 事件词 | 用户操作 | 实现情况 |
|---|---|---|---|---|---|---|
| T1 | CREATED | PLANNING | Agent 开始规划 | task_planning | 无 | ⚠️ 同步规划模式下 CREATED→(规划在请求内)→直接后续态；PLANNING 写入仅在引入异步规划时需要 |
| T2 | PLANNING | WAITING_USER | 缺少必要信息（intent.missing） | task_waiting_user | 补充信息 | ❌ 当前澄清不建 Task（V5 _clarify 直接返回）；A1 若建 Task 则写入 |
| T3 | PLANNING | WAITING_CONFIRMATION | 计划生成且含确认步骤 | plan_created | 确认/拒绝 | ✅ 等价链路已验证（V5 handle→needs_confirmation；V4 生产 12 条） |
| T4 | PLANNING | QUEUED | 计划生成且全部步骤免确认 | task_queued | 无 | ❌ A1 实施项 |
| T5 | WAITING_USER | PLANNING | 用户补充信息后继续规划 | — | 补充信息 | ❌ 同 T2 |
| T6 | WAITING_CONFIRMATION | QUEUED | 用户确认 | task_confirmed + task_queued | 确认 | ⚠️ V4 confirm→RUNNING 直接推进（service.py:158-169）；QUEUED 中间态为 A1 增强 |
| T7 | WAITING_CONFIRMATION | CANCELLED | 用户拒绝 | task_rejected / task_cancelled | 拒绝 | ⚠️ reject 动作 A1 实施（chat action=reject） |
| T8 | QUEUED | RUNNING | Executor 取到任务开始执行 | task_started | 无 | ✅（V4 无 QUEUED 停留） |
| T9 | RUNNING | COMPLETED | 所有必要步骤成功 **且 manifest 核验通过** | task_finished | 无 | ✅ 含 _verify 产物核验（service.py:230-241） |
| T10 | RUNNING | FAILED | 不可恢复执行错误 / 核验失败 / 未捕获异常 | task_failed | 无 | ✅（_run 兜底） |
| T11 | RUNNING | INTERRUPTED | 服务重启，遗留 RUNNING → 恢复策略 | task_interrupted | 人工处理后 replan | ✅（_recover_stale，不盲目重跑） |
| T12 | RUNNING | CANCELLED | 步骤边界取消生效 | task_cancelled（先 cancel_requested） | 取消 | ✅（executor.should_cancel 协作式） |
| T13 | RUNNING | PAUSED | 暂停请求在步骤边界生效 | task_paused | 暂停 | ❌ NOT_IMPLEMENTED（§7） |
| T14 | PAUSED | RUNNING | 恢复机制生效 | task_resumed | 恢复 | ❌ NOT_IMPLEMENTED |
| T15 | PAUSED | CANCELLED | 暂停中取消 | task_cancelled | 取消 | ❌ NOT_IMPLEMENTED（随 §7 实施） |
| T16 | PAUSED | INTERRUPTED | 服务重启（PAUSED 驻留） | —（恢复策略不改写） | 人工处理 | ⚠️ _recover_stale 仅处理 RUNNING/CREATED/PLANNING → **PAUSED 天然驻留不受重启影响**（设计确认） |
| T17 | CREATED | CANCELLED | 未规划即取消 | task_cancelled | 取消 | ✅（cancel 对非运行任务直接置 CANCELLED） |
| T18 | COMPLETED | NEEDS_REVIEW | **不设此转换**（论证见 §6） | — | — | ❌ 冻结禁止 |

**非法转换清单**（服务端 409 INVALID_STATE_TRANSITION + 权威状态）：一切未列入上表者。高频非法示例：对 COMPLETED/FAILED/CANCELLED/INTERRUPTED 执行 confirm/pause/resume；对终态 replan 之外的推进；RUNNING→RUNNING 重复启动；WAITING_CONFIRMATION→COMPLETED（跳过执行）。

## 4. V4 展示映射兼容（app.py:648-660）

旧 `/api/tasks` 的 display 映射（COMPLETED→succeeded 等 8 词）**冻结不动**，仅服务 V4 前端；V5 API 不复用该映射（V5 输出 12 态词）。两套展示词并存期间，U3 页面一律消费 V5 层3 展示词。

## 5. 六个新状态实现门槛（逐一论证，计划书 §5.4）

| 状态 | 需新增写入逻辑？ | 定位 | 需新增事件？ | 需新增字段？ | 新转换 | 前端交互 |
|---|---|---|---|---|---|---|
| CREATED | **无需**（start 已写 :146） | 真实落库态 | 无（task_created 已有） | 无 | T1/T17 | "已创建"徽标 |
| PLANNING | 仅当引入异步规划；当前同步规划在请求内完成，**不写入** | 预留（_recover_stale 已识别） | task_planning（A1，仅在写入时） | 无 | T1/T2/T3/T4 | 规划中 spinner |
| WAITING_USER | A1 决策：澄清阶段是否建 Task——**推荐不建**（澄清是纯对话），Task 仅在信息齐备后创建 → WAITING_USER 作为**对话级语义**由 message_type=clarify 表达，不落 tasks.status | 对话级/派生 | task_waiting_user（若落库） | 无 | T2/T5 | 补充信息输入框 |
| QUEUED | **需**（A1：submit 后写 QUEUED，执行前停留） | 真实落库态 | task_queued | 无 | T4/T6/T8 | "排队中"徽标 |
| PAUSED | **需**（executor 状态位 + pause/resume 端点）——整体 NOT_IMPLEMENTED | 真实落库态（设计已定） | task_paused/task_resumed | 无 | T13/T14/T15/T16 | 按钮**不显示**直至实现 |
| NEEDS_REVIEW | 不写 tasks.status（§6 论证） | 派生展示态 | task_needs_review（QC/复核事件，独立域） | 无（复核字段属 QC 域） | 无（不入任务状态机） | "待复核"徽标（来自 QC/复核数据） |

**纪律重申**：不得仅在 API 返回值中输出这些状态就宣称支持——除 CREATED/PLANNING(预留)/NEEDS_REVIEW(派生) 外，QUEUED/PAUSED/WAITING_USER(落库方案) 的写入端实现前，API 不得输出。

## 6. NEEDS_REVIEW 职责边界论证（计划书 §5.6 专项）

四个概念**分离建模**：

| 概念 | 承载 | 词集 |
|---|---|---|
| Task 执行是否完成 | tasks.status | COMPLETED / FAILED / … |
| QC 是否通过 | QC verdict（qc.py 真实输出） | PASS / WARNING / FAIL / NOT_EVALUATED |
| 是否需要人工复核 | 复核状态（QC 域独立字段/记录，A1 设计） | PENDING_REVIEW / IN_REVIEW / REVIEWED |
| 产物是否被最终接受 | 产物验收状态（规划中，前端不得从 PASS 自动推导 ACCEPTED） | ACCEPTED / REJECTED / UNCONFIRMED |

**论证：COMPLETED → NEEDS_REVIEW 不允许（T18 冻结禁止）**。理由：① 任务完成是执行事实，状态回退违背权威状态单调性；② Task 含 5 个 Step 时 QC 仅关联产物 Step，整任务回退语义错误；③ 与 U2 v1.1 已冻结的"QC 三态分离"前端契约冲突。**替代方案（采纳）**：V5 对外的 NEEDS_REVIEW 为**派生展示态**——当 task.status=COMPLETED 且该任务产物存在 PENDING_REVIEW/未验收记录时，API 在任务详情的 `review` 子对象中返回复合状态；tasks.status 保持 COMPLETED。十二态词表中 NEEDS_REVIEW 保留为该派生结果的输出词（出现在 review 域，不出现在主 status 字段），不伪造状态机。

## 7. Pause / Resume 能力边界（NOT_IMPLEMENTED 声明）

**当前实现：无**（executor_v5 无状态位、无端点）。本节仅冻结语义设计，代码实施属 A1（授权后）：

1. **进入方式**：`POST /api/v5/tasks/<id>/pause` → 服务端置执行器状态位（内存 flag + tasks.status=PAUSED 落库）。
2. **生效边界**：当前步骤执行完毕后暂停（协作式，与 cancel 同语义）；**不实现工具中途强停**（与工具系统契约一致，UI 文案如实）。
3. **运行中工具**：不允许中断（步骤边界生效意味着最长等待一个完整工具调用）。
4. **已完成步骤**：全部保留（plan_json 中 succeeded 不动）；恢复后从首个非终态步骤继续。
5. **重启恢复**：PAUSED 不在 `_recover_stale` 处理清单（RUNNING/CREATED/PLANNING）内 → 重启后保持 PAUSED（T16 设计确认，V4.3.1 恢复逻辑天然兼容）。
6. **幂等**：对 PAUSED 重复 pause → 200 幂等；对 RUNNING 重复 resume → 200 幂等；终态 pause/resume → 409。
7. **前端纪律**：实现合并前，U3 不得渲染暂停/恢复按钮（NOT_IMPLEMENTED 不暴露）。

## 8. 修订记录

| 版本 | 变更 |
|---|---|
| v1.0 | 初版三层映射与 12 态框架 |
| **v2.0（本版）** | ① CREATED 修正为"代码已实现"；② READY/WAITING_FOR_INPUT 改判为映射词非落库词；③ Step 词表补全 succeeded/skipped/interrupted 并区分 Plan/Step 归属；④ 新增 18 行完整转换矩阵（含实现情况列）与非法转换清单；⑤ NEEDS_REVIEW 论证改为派生展示态、冻结 T18；⑥ Pause/Resume 专项边界（含 T16 重启兼容确认）；⑦ 六新状态实现门槛表 |

**冻结确认**：经用户审查确认后冻结；变更走契约变更流程。
