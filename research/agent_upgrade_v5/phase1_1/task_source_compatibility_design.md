# Phase 1.1-E：任务事实源兼容设计（迁移预览配套）

批次：`p11a_20261106_0952`｜性质：设计文档，零执行。

## 1. 现状查询面清单（已核验）

| 查询面 | 数据源 | 代码位置 |
|---|---|---|
| `/api/tasks`（HTTP 任务历史） | SQLite 优先，SQLite 有映射行时不回退 JSONL | `app.py:660-688` |
| 聊天工具 `query_tasks` | JSONL | `project_tools.py:176`、`taskstore.py:68-95` |
| 任务详情/事件 | SQLite tasks/task_events | `context/store.py` |
| 计划调试 | `plans/*.json` 文件 | planner 持久化 |

## 2. 兼容策略（Phase 1.2/2 期间，不迁移数据）

1. **双查询面共存但职责明确**：SQLite = 在线任务生命周期；JSONL = 历史计划执行事实（经 `query_tasks` 供聊天问答）。禁止在 Phase 1.2/2 新增任何向 JSONL 的状态性写入或向 SQLite 的计划级写入（避免制造第三事实源）。
2. **`/api/tasks` 不改动**（前端零改动约束的连带要求）：现状回退逻辑保持原样；统一入口收敛推迟到 Phase 3 迁移时一次完成。
3. **V5 新状态只在后端内存/新代码使用**，出 API 边界前映射回 V4 展示词（见三方映射 §4）。
4. **禁止双写**：现有代码无 SQLite/JSONL 同任务双写（冲突报告 §2 已排除）；任何 Phase 1.2/2 新代码不得引入。
5. **`plans/` 目录**：保持 planner 现有持久化行为不变，Phase 2 新 Planner 可复用该目录但不得改变既有文件命名语义。

## 3. 迁移方案骨架（Phase 3，需独立授权）

见 `task_source_conflict_report.md` §4：新增 `archived_plan_runs` 类归位表 + 批次幂等 + 仅 INSERT 回滚 + DB-01~DB-10 验收。JSONL `output_paths` 按 F-1 更正语义后映射。

## 4. 遗留 UNVERIFIED

同三方映射 §6（U-01 展示词、U-02 READY 终态、U-03 plans/ 关联度）。
