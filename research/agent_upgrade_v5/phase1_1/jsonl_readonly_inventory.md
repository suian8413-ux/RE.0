# Phase 1.1-A：JSONL 只读盘点报告

| 项 | 内容 |
|---|---|
| 文件 | `D:/RE.0/output/agent/tasks.jsonl`（48167 B，mtime 2026-11-05 13:35） |
| 执行方式 | 纯只读逐行解析（Python json.loads），零修改 |
| 批次 | `p11a_20261106_0952` |

## 1. 基本统计

| 项 | 值 |
|---|---|
| 总行数 | 66 |
| 有效 JSON | 66（100%） |
| 无效/空行 | 0 |
| task_id 缺失 | 0 |
| task_id 重复 | 0 |
| 字段集 | 全部 66 行一致：`created_at, error_message, goal, output_paths, recorded_at, sample_ids, status, steps, task_id, task_type` |

## 2. 任务级状态分布（LegacyStatus 实测）

| 状态 | 行数 |
|---|---|
| succeeded | 13 |
| failed | 41 |
| needs_review | 12 |
| pending | 0（`taskstore.py:23` 词表声明存在，实际 0 条） |

## 3. 步骤级状态分布（StepStatus 实测）

66 条记录全部含 `steps`；步骤状态：`succeeded 36 / failed 41 / skipped 123 / needs_confirmation 12 / pending 20`。
→ **`skipped` 确认为步骤级状态**（写入点 `planner.py:283-329` 失败即停逻辑），与 v1.2 三方映射文档判定一致。

## 4. ID 命名空间

66 条 task_id 全部为 `plan_%Y%m%d_%H%M%S_xxxxxx`（生成点 `planner.py:125`）。写入方：`router.py:423-424`（Agent 主链路计划执行完毕）与 `router.py:442-444`（执行类计划），经 `taskstore.record_task` 追加。**仅记录含 SAFE_ACTION 的计划**（`taskstore.py:17-18`），纯只读计划不入 JSONL——这解释了 JSONL(66) < plans/(198)。

## 5. 发现的缺陷（新增登记）

**F-1｜`output_paths` 字段名与内容不符**：`taskstore.py:58-61` 将 `s["args"].get("sample_id")`（形如 `00OMSZGW`）写入 `output_paths` 字段。实测 26 个引用按路径检查 100% "不存在"，但引用的样本 `00OMSZGW` 在 `data/` 下真实存在（48 个文件命中）。该字段实际语义是"产出相关 sample_id"，属**命名缺陷而非数据丢失**。迁移设计（1.1-C）必须将其重命名或映射为正确语义，不得按文件路径迁移。

## 6. 与 SQLite 的关系（详见冲突报告）

- ID 交集 **0**；时间范围 2026-11-05 00:54:45 → 13:35:20（早于 SQLite 任务起点 08:44:52）。
- `needs_review`(07:03–07:52) 与 SQLite `WAITING_FOR_CONFIRMATION`(08:45–13:35) 时间窗完全不重叠，12/12 计数相同属巧合，**不是同一批任务的双写**。
- 两个查询面并存：`/api/tasks` 读 SQLite；聊天工具 `query_tasks`（`project_tools.py:176`）读 JSONL。

## 7. 第三存储发现

`output/agent/plans/` 存在 **198 个** `plan_*.json`（planner 持久化的全部计划，含只读计划）。即系统实际存在**三处任务/计划相关存储**：SQLite tasks、JSONL tasks、plans/ JSON。1.1-C 兼容设计须将其纳入统一盘点范围。
