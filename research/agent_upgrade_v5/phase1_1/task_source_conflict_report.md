# Phase 1.1-C/D：任务 ID 与冲突分析报告 + 迁移预览

批次：`p11a_20261106_0952`｜性质：只读分析与设计，**未执行任何真实迁移**。

## 1. ID 关系矩阵（实测）

| 关系 | 数量 | 结论 |
|---|---|---|
| SQLite 有、JSONL 有（同 ID） | **0** | 无交集 |
| JSONL 独有 | 66 | 全部 `plan_*` |
| SQLite 独有 | 38 | 全部 `task_*` |
| 同 ID 内容一致 / 冲突 | 0 / 0 | 不适用 |
| JSONL 无效记录 | 0 | — |
| 重复 task_id | 0 | — |

**核心结论（修正 TD-01 的影响评估）**：TD-01 不是"同 ID 双事实源冲突"，而是**两条独立写入链路 + 两个不相交 ID 命名空间**：
- 链路 A（AgentRouter 聊天计划）：`planner.py:125` 生成 `plan_*` → 执行 → `router.py:423/442` `record_task` → `tasks.jsonl`；查询面 = 聊天工具 `query_tasks`（`project_tools.py:176`）。
- 链路 B（TaskService 任务系统）：`service.py:139` 生成 `task_*` → SQLite tasks/task_events；查询面 = `/api/tasks`（`app.py:660-688`，SQLite 有行时不回退 JSONL）。

因此 `/api/tasks` 对 66 条 JSONL 历史 100% 不可见——TD-01 的真实范围是"**两个平行任务世界**"，而非"部分历史被隐藏"。

## 2. 逻辑对应性核查（排除同任务双写）

- goal 文本交集仅 1 个（最多配对 2 条 / 共 104 条）。
- 时间窗：JSONL 00:54 起（含 SQLite 上线前的会话）；needs_review 与 WAITING_FOR_CONFIRMATION 时间窗完全不重叠。
- 结论：**JSONL 与 SQLite 是不同业务活动的记录，不存在需要冲突裁决的同源任务**。此结论直接简化 Phase 3 迁移设计（无 ID 冲突清单、无状态冲突清单）。

## 3. 孤立/缺失记录核查

- JSONL 66 条全部有 steps 与 goal；无效记录 0。
- JSONL `output_paths` 26 个"路径"实际为 sample_id（F-1 缺陷），样本 `00OMSZGW` 真实存在于 `data/`（48 个文件）→ 无产物丢失。
- SQLite 38 任务全部有 task_events 覆盖，无孤立任务行。
- `plans/` 198 个计划文件为第三存储（多数为只读计划，不入 JSONL）。

## 4. 迁移预览（Phase 3 实施，本阶段仅设计）

**前置更正**：两套记录语义不同——JSONL 是"计划执行事实"（含步骤明细、产物 sample 引用），SQLite tasks 是"任务生命周期"（含事件流、确认、恢复）。迁移目标不是逐行搬移，而是建立统一模型后按类型归位：

| 来源 | 处置建议 | 规则 |
|---|---|---|
| SQLite tasks(38) / task_events(454) | 原样保留，作为权威任务表 | 无需迁移 |
| JSONL 66 条 | 迁移为"历史计划执行记录"（建议新表 `archived_plan_runs` 或扩展 task_events 附表） | 保留原始 status 词与原始 JSON 行号引用；`output_paths` 按 F-1 更正语义后存 sample_ids |
| plans/ 198 个 | 只读归档登记，不迁移内容 | 以文件清单+hash 登记为准 |
| ID 冲突 | 不存在 | 无需裁决规则 |
| 状态冲突 | 不存在 | 无需裁决规则 |

**幂等策略**：以 `源记录标识 = (store_type, original_line_no/plan_id)` + 迁移批次 ID 建唯一约束；重复执行批次产生 0 新增。
**回滚策略**：迁移仅 INSERT 新表/新行，不 UPDATE/DELETE 既有行 → 回滚 = 删除批次 ID 对应行（Backup API 快照兜底）。
**验收标准**：沿用 v1.0 方案 DB-01~DB-10（原 JSONL 保留、快照可恢复、数量可解释、幂等、API 不再依赖 JSONL 在线回退、历史可查询、回滚验证）。

## 5. 数据安全审计摘要

全程只读：Backup API 快照 1 次（原库 hash 前后一致）、副本 immutable 只读连接、JSONL 纯文本解析、零写操作、零服务启停。唯一副作用为只读连接在 WAL 库上创建 0 字节 `-wal`/`-shm`（无数据影响，已登记并补记规程）。
