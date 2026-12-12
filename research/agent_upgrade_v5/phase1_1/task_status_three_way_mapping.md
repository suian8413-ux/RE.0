# Phase 1.1-B：三方状态映射表（真实数据核验版）

本文件将 v1.2 的映射设计（`phase1/task_status_three_way_mapping.md`）按 `p11a_20261106_0952` 批次真实数据升级为**已核验**状态。三级模型不变：LegacyStatus（JSONL 原始词）/ TaskStatus（任务级）/ StepStatus（步骤级）。

## 1. 实测词表（替代设计期候选清单）

| 层级 | 实测词（出现次数） | 声明处 |
|---|---|---|
| JSONL 任务级 | succeeded(13) / failed(41) / needs_review(12) | `taskstore.py:22-23` `_STATUS_MAP` |
| JSONL 步骤级 | succeeded(36) / failed(41) / skipped(123) / needs_confirmation(12) / pending(20) | `planner.py:34` |
| SQLite 任务级 | COMPLETED(20) / WAITING_FOR_CONFIRMATION(12) / FAILED(3) / INTERRUPTED(3)；READY/WAITING_FOR_INPUT/RUNNING/CANCELLED 0 条 | `service.py:20-29` |
| 计划级（planner 内存） | pending / needs_input / running / needs_confirmation / succeeded / failed / cancelled | `planner.py:60` |

## 2. 映射一：JSONL LegacyStatus → V4 TaskStatus（已核验）

| JSONL | V4 | 语义依据 | 核验状态 |
|---|---|---|---|
| succeeded | COMPLETED | `_STATUS_MAP` completed→succeeded 的逆映射 | VERIFIED(代码+数据) |
| failed | FAILED | 同上 | VERIFIED(代码+数据) |
| needs_review | WAITING_FOR_CONFIRMATION | `_STATUS_MAP` needs_confirmation→needs_review；`service.py` needs_confirmation→WAITING_FOR_CONFIRMATION | VERIFIED(代码)；数据侧两时间窗不重叠，仅语义映射 |
| pending | READY | `_STATUS_MAP` 声明、`service.py:21` pending→READY | VERIFIED(代码)；数据 0 条 |

## 3. 映射二：V4 → V5（沿用 v1.2 核定值）

COMPLETED→COMPLETED；FAILED→FAILED；CANCELLED→CANCELLED；INTERRUPTED→INTERRUPTED；WAITING_FOR_CONFIRMATION→WAITING_CONFIRMATION（仅命名差异）；READY→QUEUED（建议值，Phase 3 核定）；WAITING_FOR_INPUT→WAITING_USER；RUNNING→RUNNING。V5 的 CREATED/PLANNING/PAUSED/NEEDS_REVIEW 在 V4 无对应来源（新增态）。

## 4. 映射三：V5 → V4 展示兼容（前端零改动约束下）

前端 `teeth_viewer_web.html` 零改动 ⇒ V5 新态经后端映射为 V4 展示词：CREATED/PLANNING/QUEUED→展示 READY 语义、WAITING_USER→WAITING_FOR_INPUT 语义、PAUSED→RUNNING(暂停标注) 或 NEEDS_REVIEW→WAITING_FOR_CONFIRMATION 语义。**具体展示词属 UNVERIFIED**，须在 Phase 2 改造 `/api/tasks` 响应层时按 `app.py:648-660` 现有映射逐词核对（对应 v1.2 登记 U-01）。

## 5. StepStatus 独立映射（禁止并入任务级）

| 步骤级 | 处理 |
|---|---|
| succeeded/failed | 保留原值 |
| skipped | 保留原值，**禁止**推导任务级 COMPLETED |
| needs_confirmation | 保留原值 |
| pending | 保留原值 |
| 未知词 | 隔离 + NEEDS_REVIEW 类标记，不静默丢弃 |

## 6. UNVERIFIED 清单（转入 Phase 2/3）

- U-01：V5 新态的前端展示映射词（`app.py:648-660` 需逐词核对）。
- U-02：READY→QUEUED 的终态选择（Phase 3 迁移实施时核定）。
- U-03：`plans/` 198 个计划文件与 JSONL/SQLite 的关联度（本批次仅登记清单，未逐文件解析）。
