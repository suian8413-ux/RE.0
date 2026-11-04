# 任务生命周期地图

> 基准 commit：`f45e21b` ｜ V3.0 状态：**统一任务记录系统未实现**（如实标记）

## 现状事实

- **无统一 task_id/状态机**：代码中不存在 task_history 查询工具；
- 现有事实数据源（可回答部分历史问题的依据）：
  1. `AuditLogger`（ToolRegistry 全部调用落盘，output/agent/ 下）——谁在何时调了什么工具、成败与耗时；
  2. `output/<sample>/manifest.json`——该病例的 jaw/mode/status/输入与权重 sha256/re0_git 版本；
  3. `output/<sample>/agent/`——metrics.json/render_summary.json/renders/reports 的存在性即产物事实。

## 当前可回答 / 不可回答

| 问题 | 可否 | 依据 |
|---|---|---|
| 这个病例是哪个模型版本生成的 | ✅ | manifest.model.path + re0_git |
| 这个病例有没有警告 | ✅ | manifest.warnings |
| 某工具最近调用是否成功 | ✅ | 审计日志 |
| 上一次分割任务成功了吗（跨病例） | ⚠️ 部分 | 只能扫 output/ 目录推断，无统一记录 |
| 哪些任务需要人工复核 | ❌ | 无 needs_review 状态字段 |

## V3.0 目标规范（阶段五建设，此处仅登记设计）

- 字段：task_id/task_type/input_path/model_version/parameters/created_at/started_at/completed_at/status/output_paths/qc_result/error_message
- 状态：pending/running/succeeded/needs_review/failed/cancelled
- 原则：优先复用 AuditLogger，不重复造轮子；回答历史问题必须来自真实记录，不得编造。
