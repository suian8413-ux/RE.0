# A1U3 联合基线清单（A1U3_baseline_inventory.md）

**日期**：2026-11-06 · **性质**：A1+U3 阶段 0 联合核对交付物（只读盘点，零生产改动）

## 1. Git 与工作区

| 项 | 值 |
|---|---|
| 实施工作区 | worktree `D:/RE.0_v5_phase1_2`，分支 `feature/v5-phase1.2-tool-system` |
| HEAD | `cfdd114a937dc4ef375be3385495950a53248216`（docs: Phase 2 验收报告） |
| 提交链 | 9eda6dc → 2db0d51 → 3352751 → cfdd114 |
| 主工作区 | `D:/RE.0` main@9eda6dc（本轮零改动；仅日志/记忆文件未跟踪） |
| 提交链工作树状态 | 干净（无未提交代码变更） |

## 2. 生产数据完整性（本轮只读复核）

| 对象 | 基线 | 本轮复核 | 一致 |
|---|---|---|---|
| `output/agent/tasks.jsonl` | 66 行 / 48167 B | 66 行 / 48167 B / sha256 `38ea2509…` | ✅ |
| `output/agent/agent_context.db` | sha256 `247fc0a7…` | 483328 B / sha256 `247fc0a7…` | ✅ |
| `output/agent/plans/` | 198 个文件 | 198 | ✅ |

生产库只读查询结果（`mode=ro`）：
- tasks 共 38 条，全部 `task_` 前缀；status 分布：COMPLETED 20 / WAITING_FOR_CONFIRMATION 12 / FAILED 3 / INTERRUPTED 3。
- task_events 共 357 条；事件词（真实）：`task_created`(38)、`task_started`(60)、`task_finished`(58)、`task_confirmed`(24)、`step_started`(135)、`step_succeeded`(93)、`step_needs_confirmation`(36)、`step_skipped`(3)、`step_failed`(2)、`task_failed`(1)、`task_interrupted`(3)、`diagnostic_write`(1)。
- conversations 35 条、files 98 条。

## 3. 后端代码现状

| 模块 | 路径 | 状态 |
|---|---|---|
| Flask 服务 | `src/server/app.py` | 24 条路由，零改动约束 |
| TaskService | `src/agent/runtime/service.py` | V4 编排；`_PLAN_TO_TASK` 八态映射（:20-29） |
| TaskStore/FileStore | `src/agent/context/store.py` | SQLite 四表：files / conversations / tasks / task_events（schema :22-75）；tasks 无独立 steps 表，steps 嵌于 plan_json |
| V5Agent | `src/agent/v5/agent_core.py` | `handle(text, context, confirm_step, should_cancel)` :53；`replan_and_execute` :114；`confirm_and_continue` :136；**尚未接 HTTP、尚未落库** |
| Planner V5 | `src/agent/v5/planner_v5.py` | `replan(previous, new_goal)` :110（版本递增，succeeded 保留） |
| Executor V5 | `src/agent/v5/executor_v5.py` | `execute(plan, context, confirm_step, should_cancel)`；ExecutionReport{status: completed/failed/waiting_confirmation}；**无 pause/resume 状态位（A0 已声明为 A1 实施项）** |
| WorkspaceContext | `src/agent/v5/context.py` | 内存 dataclass（files/set_plan/note_result/note_artifact）；**无 session_id/messages 持久化** |
| CapabilityResolver | `src/agent/v5/capability_resolver.py` | 包装 `ToolRegistry.capability_report()` 四态 |
| ToolRegistry | `src/agent/tools/registry.py` | `capability_report()` :106；specs() 冻结契约 |
| UnifiedToolService | `src/agent/tools/unified.py` | 八工具别名映射；统一审计 |

既有 API 锚点（app.py）：`/agent/chat`:249、`/api/files`:381、`/api/files/<id>`:411、`/api/tasks/<id>`:505、`/api/tasks/<id>/confirm`:514、`/api/tasks/<id>/cancel`:525、`/api/tasks/<id>/events`:534、`/api/tasks`:631（:648-660 旧状态展示映射，保持不动）、`/segment`:758、`/segment-enhanced`:867。

## 4. 前端与三维链路现状

| 项 | 值 |
|---|---|
| 三维查看器 | `src/ui/teeth_viewer_web.html`（Three.js；受保护文件，零改动约束） |
| 前端形态 | 服务端渲染 HTML + 原生 JS；900ms 轮询 `/api/tasks/<id>`；EventSource=0（U0 实测） |
| 双聊天入口 | `/agent/chat` + `/agent/v3/chat`（requestMode 双入口，VERIFIED，保留） |
| 快速分割 | `/segment`、`/segment-enhanced` 旁路（VERIFIED，保留） |

## 5. U2 设计稿基线

| 项 | 值 |
|---|---|
| 版本 | v1.1（2026-11-06，九页面） |
| 位置 | `research/agent_upgrade_v5/u2/U2_high_fidelity_design/`（00~08 九 HTML） |
| 配套 | 参考图存档 `comparison/reference_image_original.jpg`（1120×720）、`comparison.html`、`U2_reference_image_analysis.md`、`U2_revision_report_v1_1.md`、`U2_cross_page_consistency_report.md`、screenshots/ 6 张真实截图、`v1_0/` 归档 |
| 参考图对照结论 | 主工作台九大区域结构一致（本轮截图目检复核）；差异均为已声明语义替换（CT 三视图→STL/QC 概览、牙位 11–47、AI 文案 QC 化、新增确认门禁） |

## 6. A0 接口蓝图基线

版本 v1.0（2026-11-06），五份文档：`A0_http_api_design.md`、`A0_state_sync_design.md`、`A0_event_protocol.md`、`A0_legacy_compatibility.md`、`A0_integration_test_plan.md`。差异核对结论见 `A1U3_preflight_report.md` §3。

## 7. 既有测试资产

| 套件 | 数量 | 最近结果 |
|---|---|---|
| test_tool_executor_v5 | 27 用例 | 27/27 |
| test_v5_agent_core | 10 用例 | 10/10 |
| test_agent_chat | 19 | 19/19 |
| test_agent_router | 29 | 29/29 |
| test_vlm_router / test_vlm_backend | 11 / 38 | 全过 |
| 生产回归面 | 36 测试文件 / 330 用例 | 主工作区全过（6 文件为环境依赖预存失败，见 R0 报告） |
