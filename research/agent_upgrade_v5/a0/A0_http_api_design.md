# A0 HTTP API 设计

**版本**：v1.0（2026-11-06）· 性质：设计文档（A1 实施前须经阶段门禁）
**核心红线**：复用 TaskService/SQLite 与 UnifiedToolService，**不新增任务事实源**；`teeth_viewer_web.html` 零改动约束延续。

---

## 一、总体接入方式

在 `src/server/` 新增独立蓝图 `v5_agent_api.py`（Flask Blueprint），注册于 app.py（一行挂载），不修改既有 24 条路由行为。V5Agent 从 `src/agent/v5/agent_core.py` 直接实例化，工具执行走 Phase 1.2 `UnifiedToolService`。

## 二、端点设计

| 端点 | 方法 | 功能 | 对应能力锚点 |
|---|---|---|---|
| `/api/v5/chat` | POST | 对话入口：直答/澄清/建计划/继续确认/重规划 | V5Agent.handle |
| `/api/v5/sessions/<sid>/messages` | GET | 会话消息历史（刷新恢复用） | WorkspaceContext |
| `/api/v5/plans/<plan_id>` | GET | 计划详情（含版本历史） | planner_v5 + context |
| `/api/v5/tasks/<task_id>/steps/<step_id>/confirm` | POST | 步骤级确认 | executor_v5 confirm_step |
| `/api/v5/tasks/<task_id>/replan` | POST | 目标变更重规划 | planner_v5.replan |
| `/api/v5/tasks/<task_id>/pause`、`/resume` | POST | 暂停/恢复 | **需新增执行器状态位**（见 §四） |
| `/api/v5/capabilities` | GET | 八工具四态 + 契约 | capability_report() |
| `/api/v5/samples/<sid>/artifacts` | GET | 产物追溯链 | files 表 + audit |

既有端点复用（**不重复建设**）：任务列表/详情/事件用 `/api/tasks*`；确认复用语义但步骤级确认走新端点；文件上传用 `/api/files`。

## 三、请求/响应协议

### POST /api/v5/chat

```json
// 请求
{ "session_id": "s_7f3a", "message": "分割这个病例并检查质量",
  "file_ids": ["f_0092"], "plan_id": null, "action": null }
// action ∈ {null:"新消息", "confirm":"确认步骤", "reject":"拒绝计划", "replan":"目标变更"}
// 响应（统一 envelope）
{ "ok": true,
  "type": "chat|clarify|plan|task_result|error",
  "session_id": "s_7f3a",
  "message": { "role": "agent", "text": "…" },
  "plan": { "plan_id": "plan_…", "version": 3,
            "steps": [ { "step_id": "s3", "action": "segmentation.run",
                         "depends_on": ["s2"], "status": "pending",
                         "requires_confirmation": true } ] },
  "task_id": "task_…",          // 建计划后返回
  "task_status": "WAITING_CONFIRMATION",
  "error": null }
```

错误 envelope：`{ok:false, error_code, error_message, detail}`，错误码沿用 V5 错误码（TOOL_NOT_FOUND / CONFIRMATION_REQUIRED / …）。

## 四、暂停/恢复的实现前提（设计约束）

V4 执行器为协作式取消（步骤边界生效）。暂停采用**同一边界语义**：`pause` 置执行器状态位 → 当前步骤完成后不再调度下一步 → 任务进入 PAUSED。**不实现步骤中途强停**（与工具系统契约一致，UI 文案如实）。此为 A1 实施项，需要 executor_v5 增加状态位并保持审计记录。

## 五、数据写入纪律（红线）

1. V5Agent 产生的任务一律写 **TaskService/SQLite**（task_* 命名空间），plan 快照沿用现有 `plans/` 存储约定或随 TaskService 持久化（A1 决定，二选一，不得第三存储）。
2. **禁止**向 `tasks.jsonl` 写入（AgentRouter 专用，V5 不碰）。
3. 所有工具调用经 UnifiedToolService → 审计自动落 audit.jsonl。

## 六、权限与确认映射

| 工具权限 | HTTP 行为 |
|---|---|
| READ（inspect/qc/search/capability） | 计划确认一次后步骤自动执行 |
| WRITE（segmentation/export） | 步骤 requires_confirmation=true，前端必须调用 confirm 端点 |
| confirm 参数缺省 | 返回 CONFIRMATION_REQUIRED，不执行 |
