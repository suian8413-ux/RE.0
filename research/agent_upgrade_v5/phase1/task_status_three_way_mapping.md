# RE.0 V5.0 三方状态映射表（C1 交付物 / v1.2）

| 项 | 内容 |
|---|---|
| 文档性质 | Phase 1.1-C 硬性交付物的**设计母版** |
| 版本 | v1.2 配套（2026-11-06） |
| 数据来源 | **仅真实代码与既有审计文档；未读取、未统计任何真实 SQLite/JSONL 业务记录** |
| 基线 | `9eda6dc`（V4.3.1） |

> **使用规则**：本表所有映射条目均标注核验状态。标注 `VERIFIED(代码)` 的条目已逐行核对源码；标注 `UNVERIFIED` 的条目**不得在实施中当作已确认**，列入 Phase 1.1-C 待核实清单，须以 1.1-A/1.1-B 真实盘点数据与 Phase 3 状态机设计最终确认。**禁止为补全表格而虚构映射。**

---

## 1. 三级状态模型定义

| 层级 | 定义 | 代码依据 | 词表 |
|---|---|---|---|
| **LegacyStatus** | 历史 JSONL 落盘的原始状态值 | `taskstore.py:22-23 _STATUS_MAP` | 任务级预期：`succeeded / failed / needs_review / pending`；步骤级见 §4 |
| **TaskStatus（V4 八态）** | 任务（计划）级状态 | `service.py:20-29 _PLAN_TO_TASK`；词表声明 `planner.py:60` | `READY / WAITING_FOR_INPUT / RUNNING / WAITING_FOR_CONFIRMATION / COMPLETED / FAILED / CANCELLED / INTERRUPTED` |
| **TaskStatus（V5 十二态目标）** | V5 目标任务状态集 | v1.2 §3.5.2（设计值，未实现） | `CREATED / PLANNING / WAITING_USER / WAITING_CONFIRMATION / QUEUED / RUNNING / PAUSED / COMPLETED / FAILED / CANCELLED / INTERRUPTED / NEEDS_REVIEW` |
| **StepStatus** | 步骤级状态（**独立体系，不跨级映射**） | `planner.py:34` | `pending / running / succeeded / failed / skipped / needs_confirmation` |

**跨级规则（强制）**：
- `skipped` 仅存在于 StepStatus，**禁止映射为任务级 `COMPLETED`**（`planner.py:283-329`：失败即停时后续步骤标记 skipped，语义是"未执行"，不是"成功"）。
- `needs_confirmation` 是 StepStatus 词汇；仅当计划级挂起时（`planner.py:373-374`）才经 `_PLAN_TO_TASK` 升为任务级 `WAITING_FOR_CONFIRMATION`，再经 `taskstore.py:23` 落盘为 `needs_review`。
- 步骤状态写入 JSONL 的 `steps[].status` 字段，与任务级 `status` 字段**分列统计**（Phase 1.1-B 要求）。

---

## 2. 映射表一：JSONL LegacyStatus（任务级）→ V4 TaskStatus

依据：`taskstore.py:22-23 _STATUS_MAP`（写侧）+ `service.py:20-29 _PLAN_TO_TASK`（读侧）串联推导。

| LegacyStatus | V4 TaskStatus | 语义解释 | 映射依据 | 核验状态 | 保留原值 | 未确定时处理 |
|---|---|---|---|---|---|---|
| `succeeded` | `COMPLETED` | JSONL 写入时计划已 completed（`_STATUS_MAP: completed→succeeded`） | `taskstore.py:22` | `VERIFIED(代码)` | 是（迁移时保留 source 原值） | — |
| `failed` | `FAILED` | 计划失败落盘 | `taskstore.py:22` | `VERIFIED(代码)` | 是 | — |
| `needs_review` | `WAITING_FOR_CONFIRMATION` | `_STATUS_MAP: needs_confirmation→needs_review`，即计划停在确认点 | `taskstore.py:23` | `VERIFIED(代码)` | 是 | — |
| `pending` | `READY` | `_STATUS_MAP: pending→pending` 落盘；计划未开始/非缺输入 | `taskstore.py:23`、`planner.py:227,240` | `VERIFIED(代码)` | 是 | — |
| `needs_confirmation`（若出现在任务级字段） | `WAITING_FOR_CONFIRMATION` | 计划级挂起状态直接落盘的 Possible 情形 | `service.py:24` | `UNVERIFIED`：`_STATUS_MAP` 无此输出，真实分布属 1.1-B | 是 | 归入隔离清单 |
| 其他任何词 | **不映射** | — | — | — | 是 | 标记 `UNMAPPED`，进冲突/隔离清单，禁止静默丢弃 |

> 注：JSONL 中出现的 `skipped` 属步骤级（见 §4），任务级字段若发现 `skipped` 属异常记录，进隔离清单。

---

## 3. 映射表二：V4 TaskStatus → V5 TaskStatus（正向）

| V4 TaskStatus | V5 目标状态 | 语义解释 | 映射依据 | 核验状态 | 保留原值 | 未确定时处理 |
|---|---|---|---|---|---|---|
| `READY` | **`QUEUED`（建议）** | 计划已生成且非缺输入，单 worker 排队待执行；与 CREATED（刚创建）不同 | `service.py:21`（pending→READY）、`planner.py:227,240` | `VERIFIED(代码语义)`；`UNVERIFIED(终态)`——V5 QUEUED 精确语义待 Phase 3 状态机定义 | 是 | 若 Phase 3 定义 QUEUED 语义不符，回退候选 `CREATED`，须重新核定 |
| `WAITING_FOR_INPUT` | `WAITING_USER` | 等待用户补充输入 | `service.py:22`（needs_input→WAITING_FOR_INPUT）、`planner.py:227` | `VERIFIED(代码语义)` | 是 | — |
| `RUNNING` | `RUNNING` | 同名同义 | `service.py:23` | `VERIFIED(代码)` | 是 | — |
| `WAITING_FOR_CONFIRMATION` | `WAITING_CONFIRMATION` | 仅命名差异（去 `FOR`），语义完全相同 | `service.py:24` | `VERIFIED(代码)` | 是（历史数据保留 V4 原名） | — |
| `COMPLETED` | `COMPLETED` | 终态 | `service.py:25` | `VERIFIED(代码)` | 是 | — |
| `FAILED` | `FAILED` | 终态 | `service.py:26` | `VERIFIED(代码)` | 是 | — |
| `CANCELLED` | `CANCELLED` | 终态（用户取消） | `service.py:27` | `VERIFIED(代码)` | 是 | — |
| `INTERRUPTED` | `INTERRUPTED` | 终态（重启恢复标记） | `service.py:28`、`service.py:46-50 _recover_stale` | `VERIFIED(代码)` | 是 | — |
| （V4 无此状态） | `CREATED` | V5 新态：任务已创建未规划 | — | `UNVERIFIED`（Phase 3 定义） | — | 仅适用于 V5 新任务 |
| （V4 无此状态） | `PLANNING` | V5 新态：规划中 | — | `UNVERIFIED`（Phase 3 定义） | — | 同上 |
| （V4 无此状态） | `PAUSED` | V5 新态：用户暂停 | — | `UNVERIFIED`（Phase 3 定义） | — | 同上 |
| （V4 无此状态） | `NEEDS_REVIEW` | V5 新态：需人工复核 | — | `UNVERIFIED`（Phase 3 定义；V5 语义要求 QC 异常/人工审核进入） | — | 同上；**禁止把历史 `needs_review` 直接等同此态**（历史 needs_review 真实语义是"待确认"） |

---

## 4. 映射表三：V5 TaskStatus → V4 兼容展示状态（反向）

背景：前端任务历史展示依赖 `app.py:648-660` 的展示词映射（V4 现有展示词：`succeeded/failed/cancelled/interrupted/needs_review/running/pending/needs_input`）。**受 C4 前端零改动约束，V5 新态的展示兼容只能由后端映射层扩展实现，不得修改 HTML。**

| V5 状态 | 兼容展示词（建议） | 依据 | 核验状态 |
|---|---|---|---|
| `COMPLETED` | `succeeded` | `app.py:649` | `VERIFIED(代码)` |
| `FAILED` | `failed` | `app.py:650` | `VERIFIED(代码)` |
| `CANCELLED` | `cancelled` | `app.py:651` | `VERIFIED(代码)` |
| `INTERRUPTED` | `interrupted` | `app.py:652` | `VERIFIED(代码)` |
| `WAITING_CONFIRMATION` | `needs_review` | `app.py:653` | `VERIFIED(代码)` |
| `RUNNING` | `running` | `app.py:655` | `VERIFIED(代码)` |
| `CREATED` | `pending` | `app.py:656` | `VERIFIED(代码)`（语义近似：均非运行中） |
| `WAITING_USER` | `needs_input` | `app.py:654`（WAITING_FOR_INPUT→needs_input） | `VERIFIED(代码语义)` |
| `QUEUED` | `pending`（建议复用） | — | `UNVERIFIED`：1.1-C 结合前端展示行为确认 |
| `PLANNING` | `pending`（建议复用） | — | `UNVERIFIED` |
| `PAUSED` | 无现有展示词 | — | `UNVERIFIED`：需后端扩展展示词（不改 HTML 的前提下经 API 字段传递），或复用 `needs_input`（语义不符，慎用） |
| `NEEDS_REVIEW` | `needs_review`（词已存在，但语义不同：V5=人工复核，V4 展示词=待确认） | — | `UNVERIFIED`：语义冲突须在 1.1-C 裁决；必要时后端新增独立展示词字段 |

---

## 5. 映射表四：StepStatus 独立映射（不跨级）

依据：`planner.py:34`（词表）、`planner.py:263-329 execute_plan`（状态流转）。

| StepStatus | 语义 | 代码依据 | 核验状态 |
|---|---|---|---|
| `pending` | 步骤未开始 | `planner.py:34`；resume 时重置（:276） | `VERIFIED(代码)` |
| `running` | 步骤执行中 | `planner.py:34` | `VERIFIED(代码)` |
| `succeeded` | 步骤成功 | `planner.py:273,290,390` | `VERIFIED(代码)` |
| `failed` | 步骤失败（失败即停） | `planner.py:283-289` | `VERIFIED(代码)` |
| `skipped` | **因失败/依赖跳过而未执行**（非成功） | `planner.py:283-329`、`:295` step_skipped 事件 | `VERIFIED(代码)`；**禁止映射为任务级 COMPLETED** |
| `needs_confirmation` | 步骤等待用户确认 | `planner.py:370-374` | `VERIFIED(代码)` |

> V5 步骤级状态集（Phase 3 `steps` 表）尚未定义。本表仅确立"步骤状态独立、不跨级映射、skipped 不得当成功"三原则；V5 StepStatus 设计属 Phase 3 交付物。

---

## 6. Phase 1.1-C 待核实清单（UNVERIFIED 汇总）

| # | 待核实项 | 核实所需数据 | 归属 |
|---|---|---|---|
| 1 | `READY→QUEUED` 终态确认（QUEUED 精确语义） | Phase 3 状态机设计 | 1.1-C 登记 / Phase 3 核定 |
| 2 | V5 新四态（CREATED/PLANNING/PAUSED/NEEDS_REVIEW）进入/退出条件 | Phase 3 状态机设计 | 同上 |
| 3 | `QUEUED/PLANNING/PAUSED/NEEDS_REVIEW` 的兼容展示词 | `app.py:648-660` 行为分析 + 用户裁决（受 C4 约束） | 1.1-C |
| 4 | `needs_confirmation` 在 JSONL 任务级字段的真实分布 | 1.1-B 盘点 | 1.1-B |
| 5 | `skipped` 在 JSONL 的层级分布（预期仅步骤级） | 1.1-B 盘点 | 1.1-B |
| 6 | SQLite `tasks.status` 真实取值分布 | 1.1-A 盘点（Backup API 快照） | 1.1-A |
| 7 | 未在词表内的异常状态值 | 1.1-A/1.1-B 盘点 | 1.1-D 冲突清单 |

**本表不得作为真实迁移依据**；真实迁移（Phase 3）必须以 1.1-C 完成核实后的终版映射表为准。
