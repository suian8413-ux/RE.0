# A1U3 状态机契约（A1U3_state_contract.md）· 冻结版 v1.0

**日期**：2026-11-06 · **权威依据**：计划书 §4.3 + 生产 SQLite 实测（见 baseline §2）+ 代码现状
**纪律**：前端只渲染不推导；非法迁移服务端 409 + 当前权威状态；不得新增后端不存在的状态。

## 1. 权威状态集合（V5 HTTP API 输出词，大写）

计划书 §4.3 十二态。按"后端现状"分三级：

| # | 状态 | 后端现状 | A1 处置 |
|---|---|---|---|
| 1 | CREATED | 未出现（现为 READY） | A1：任务记录创建时刻写入（映射自 READY 语义） |
| 2 | PLANNING | 未出现 | A1：Agent 规划期间写入 |
| 3 | WAITING_USER | 未出现（V4 词 WAITING_FOR_INPUT） | A1：映射 WAITING_FOR_INPUT→WAITING_USER 输出 |
| 4 | WAITING_CONFIRMATION | ✅ 已落库 12 条 | 直接输出 |
| 5 | QUEUED | 未出现（V4 词 READY） | A1：确认后入队（映射自 READY 的排队语义） |
| 6 | RUNNING | ✅ 代码可产生（当前库 0 条：重启恢复已清理） | 直接输出 |
| 7 | PAUSED | 未出现 | A1：executor_v5 新增状态位（步骤边界语义，A0 §四） |
| 8 | COMPLETED | ✅ 已落库 20 条 | 直接输出 |
| 9 | FAILED | ✅ 已落库 3 条 | 直接输出 |
| 10 | CANCELLED | ✅ 代码可产生（当前库 0 条） | 直接输出 |
| 11 | INTERRUPTED | ✅ 已落库 3 条 | 直接输出（重启恢复语义，V4.3.1 已实现 _recover_stale） |
| 12 | NEEDS_REVIEW | 未出现 | A1：QC FAIL/待人工复核时写入（不得用 FAILED 冒充） |

**冻结规则**：V5 API 只输出上表 12 词；其中"未出现"的 6 词在对应 A1 写入端合并前不得出现在任何响应中（前端分支允许预留但不可达）。旧 `/api/tasks` 展示映射（app.py:648-660）保持不动，V4 词不经 V5 API 泄漏。

## 2. 双向映射表（实施与展示用）

| V5 API 词 | SQLite/代码词 | Plan/Step 内部词 | 前端展示词（中性中文） |
|---|---|---|---|
| CREATED | READY（创建时） | pending | 已创建 |
| PLANNING | RUNNING（规划中标记） | planning（A1 新增内部词） | 规划中 |
| WAITING_USER | WAITING_FOR_INPUT | needs_input | 等待补充信息 |
| WAITING_CONFIRMATION | WAITING_FOR_CONFIRMATION | needs_confirmation | 等待确认 |
| QUEUED | READY（确认后） | pending | 排队中 |
| RUNNING | RUNNING | running | 运行中 |
| PAUSED | PAUSED（A1 新增） | paused（A1 新增） | 已暂停 |
| COMPLETED | COMPLETED | completed | 已完成 |
| FAILED | FAILED | failed | 失败 |
| CANCELLED | CANCELLED | cancelled | 已取消 |
| INTERRUPTED | INTERRUPTED | interrupted | 已中断 |
| NEEDS_REVIEW | NEEDS_REVIEW（A1 新增） | needs_review | 待人工复核 |

历史 JSONL 小写词（succeeded 等）**不出现在 V5 接口**（A0 §四已定）。

## 3. 状态机（服务端权威，合法迁移）

```text
CREATED → PLANNING → WAITING_CONFIRMATION ──confirm──→ QUEUED → RUNNING → COMPLETED
   │           │                                          │          │
   │           └→ WAITING_USER ──用户补充──→ PLANNING      │          ├→ PAUSED ⇄ RUNNING（A1）
   │                                                      │          ├→ FAILED ──replan──→ 新版本 PLANNING
   │                                                      │          ├→ CANCELLED（终态）
   │                                                      │          └→ INTERRUPTED（重启恢复）
   └→ CANCELLED                              WAITING_CONFIRMATION ──reject──→ CANCELLED
                                             RUNNING/FAILED/QC FAIL → NEEDS_REVIEW（A1）
```

每态允许的用户操作（前端据此渲染按钮，其他操作一律隐藏）：

| 状态 | 允许操作 |
|---|---|
| CREATED/PLANNING | 取消 |
| WAITING_USER | 补充信息（chat action=null）、取消 |
| WAITING_CONFIRMATION | 确认（步骤级 confirm）、拒绝（reject）、replan |
| QUEUED | 取消 |
| RUNNING | 暂停（A1）、取消；replan 返回 409 |
| PAUSED | 恢复（A1）、取消 |
| NEEDS_REVIEW | 人工复核提交、replan、取消 |
| COMPLETED/FAILED/CANCELLED/INTERRUPTED | replan（FAILED/INTERRUPTED）；COMPLETED 可发起新任务；终态对 confirm/pause/cancel 返回 409 |

## 4. 六类独立状态（不得混淆——计划书 §4.3）

| 状态域 | 来源 | 说明 |
|---|---|---|
| 任务状态 | tasks.status | 上表 12 态 |
| 步骤状态 | plan_json 内 step.status | pending/planning/running/needs_confirmation/completed/failed/cancelled/interrupted/paused/needs_review |
| 工具能力状态 | capability_report() | AVAILABLE/DEGRADED/UNAVAILABLE/NOT_IMPLEMENTED 四态 |
| QC 状态 | qc verdict | PASS/WARNING/FAIL/NOT_EVALUATED（qc.py 真实输出） |
| 人工复核状态 | 独立字段（A1 新增） | PENDING_REVIEW/IN_REVIEW/REVIEWED（设计语义，U2 已声明） |
| 产物验收状态 | 独立字段（规划中） | 前端不将 QC PASS 自动转 ACCEPTED（U2 v1.1 契约） |

## 5. FDI / 牙位语义（冻结，承接 qc.py:143）

- 模型支持范围：11–17、21–27、31–37、41–47；18/28/38/48 = UNSUPPORTED（no_wisdom 契约，出现即 FAIL）。
- 牙位六态（DETECTED/NOT_DETECTED/UNSUPPORTED/…）为设计语义建议，后端当前仅 Check 级输出——U3 实施时前端标注来源，A1 配套实现前展示值标"设计语义"。
- 未检出 ≠ 临床缺失；不支持 ≠ 普通缺失；QC PASS ≠ 临床验收合格。

**冻结确认**：本契约自用户确认 A1U3 联合核对报告后生效；变更须走计划书 §4.6 契约变更流程。
