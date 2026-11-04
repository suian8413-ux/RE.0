# 任务生命周期地图

> 基准 commit：V3.0 阶段五后（2026-11-05）｜ V3.0 状态：**轻量版已实现**（复用阶段三计划器，不重复造轮子）

## 现状事实（2026-11-05 更新）

- **任务记录已实现**：`src/agent/taskstore.py` —— 执行类计划（含 SAFE_ACTION 动作）完成后自动写入 `output/agent/tasks.jsonl`（JSONL 追加）；
- **字段**：task_id / task_type / goal / sample_ids / status / created_at / recorded_at / steps(含 error) / error_message / output_paths；
- **状态机**：succeeded / failed / needs_review（等待用户确认）/ pending（cancelled 预留）；
- **查询工具**：`query_task_history`（READ 权限，注册表第 13 个工具）——支持 status / sample_id / limit 过滤；
- **诚实性**：无记录时如实返回 total=0；纯只读检查计划不入库；回答历史问题必须来自 tasks.jsonl。

## 当前可回答（V3.0 §方向四 目标场景对照）

| 问题 | 可否 |
|---|---|
| 上一次分割/报告任务成功了吗 | ✅ |
| 哪些任务需要人工复核 | ✅（status=needs_review） |
| 最近有哪些任务失败 | ✅ |
| 这个结果由哪个模型版本生成 | ✅（manifest.model + re0_git） |
| 某个任务的输出在哪 | ✅（output_paths） |
| 两次结果对比 | ⚠️ 需配合 metrics 逐项对比（待增强） |

## 历史说明

阶段一审计时"统一任务记录系统未实现"（当时仅有 AuditLogger + manifest 事实源）；阶段五按"优先复用"原则基于阶段三计划器落盘实现。
