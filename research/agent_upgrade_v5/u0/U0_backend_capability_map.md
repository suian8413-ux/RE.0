# U0 后端能力地图

**审计基线**：`main @ 9eda6dc`（生产）+ `feature/v5-phase1.2-tool-system @ cfdd114`（V5 代码）。
**方法**：路由清单实测（24 条）、模块调用链追踪、六态分类。

---

## 一、Flask 路由清单（24 条，实测）

| 分组 | 路由 | 能力 | 状态 |
|---|---|---|---|
| Agent | POST `/agent/chat` (:249) | ChatAgent 主对话（VLM/Rule 双模式） | IMPLEMENTED / VERIFIED |
| Agent | POST `/agent/v3/chat` (:421) | v3 对话（前端 requestMode 默认） | IMPLEMENTED / VERIFIED |
| Agent | GET `/agent/vlm/status` (:689) | VLM 后端状态 | IMPLEMENTED / VERIFIED |
| Agent | GET `/api/identity` (:328) | 身份与能力声明 | IMPLEMENTED / VERIFIED |
| 任务 | GET `/api/tasks` (:631) | 任务列表（SQLite 优先，无映射才回退 JSONL） | IMPLEMENTED / VERIFIED；**JSONL 66 条历史不可见（TD-01）** |
| 任务 | GET `/api/tasks/<id>` (:505)、POST confirm (:514)、cancel (:525)、events (:534) | 任务详情/确认/取消/事件 | IMPLEMENTED / VERIFIED |
| 文件 | POST `/api/files` (:381)、GET `/api/files/<id>` (:411) | 上传白名单 obj/stl/ply | IMPLEMENTED / VERIFIED |
| 分割 | POST `/segment` (:758)、`/segment-enhanced` (:867) | 直接分割旁路（**绕过工具层**） | IMPLEMENTED / VERIFIED |
| 查看 | POST `/preprocess-view` (:1040)、`/cut-preview` (:1143) | 预处理/切割预览 | IMPLEMENTED / UNVERIFIED（端到端充分性） |
| 产物 | GET `/api/samples` (:967)、`/api/teeth/<s>` (:991)、`/api/qc/<s>` (:567)、`/output/<p>` (:1228) | 样本/牙位/QC/静态产物 | IMPLEMENTED / VERIFIED |
| 下载 | POST `/api/download-to-desktop` (:1248)、`-all-` (:1275) | 桌面下载 | IMPLEMENTED / VERIFIED |
| 页面 | GET `/` (:739)、`/viewer` (:745) | 单页应用 | IMPLEMENTED / VERIFIED |
| 生态 | GET `/api/mcp/status` (:578) | MCP 工具状态 | IMPLEMENTED / VERIFIED |

## 二、模块层能力

| 模块 | 职责 | V5 变化 |
|---|---|---|
| AgentRouter | `plan_*` 链路：planner → execute_plan → TaskStore.record_task（JSONL） | 未变（消费者，零改动） |
| ChatAgent | 双模式对话，`_call()` 消费 `registry.call`/`specs()` | 未变（零改动） |
| VLMRouter | `app.py:225` `VLMRouter(client, registry.specs())` | 未变（零改动） |
| TaskService | `task_*` 链路：SQLite tasks/task_events/files/conversations | 未变 |
| ToolRegistry | 注册+查询+call facade | **V5 改造**：protocol/executor/unified 分离，facade 兼容（R0 已复核） |
| **V5Agent（v5/ 六模块）** | 意图/上下文/能力解析/规划/执行/重规划 | **已实现但未接入 HTTP**（app.py 中 v5 引用 0 命中）——A1 范围 |

## 三、V5 新增能力（cfdd114，未暴露 HTTP）

| 能力 | 入口 | 状态 |
|---|---|---|
| `capability.list` 四态报告 | `UnifiedToolService` / `ToolRegistry.capability_report()` | IMPLEMENTED / VERIFIED（27 项测试） |
| 八工具统一调用 | `UnifiedToolService.call(ToolCallRequest)` | IMPLEMENTED / VERIFIED |
| V5Agent.handle | `src/agent/v5/agent_core.py` | IMPLEMENTED / VERIFIED（10 场景）/ **UNVERIFIED（HTTP 环境）** |
| 动态重规划 | `planner_v5.replan()` | IMPLEMENTED / VERIFIED（测试） |

## 四、数据链路

- SQLite：38 tasks / 454 events / 98 files / 35 conversations（Phase 1.1 实盘）。
- JSONL：66 条 `plan_*`（AgentRouter 链路专用）。
- plans/：198 个计划 JSON（第三存储，F-3）。
- **三者关系**：见 Phase 1.1 盘点与 P3 约束（ID 交集 0，不得简单合并）。

## 五、A0 设计输入要点

1. V5Agent 接入应复用 TaskService/SQLite 持久化与统一工具内核，**不新增事实源**（计划书 §7.3 红线）。
2. `/api/tasks/<id>/events` 已有事件端点（:534），A0 可评估 SSE 化或轮询兼容。
3. `/segment`、`/segment-enhanced` 旁路在 U3 后建议收敛（阶段 0 建议，非本阶段强制）。
