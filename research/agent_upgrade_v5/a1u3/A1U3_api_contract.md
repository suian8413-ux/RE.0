# A1U3 API 契约（A1U3_api_contract.md）· 冻结版 v1.0

**日期**：2026-11-06 · **权威依据**：A0_http_api_design.md v1.0 + 代码核对（preflight §2/§3）
**红线**：不新增第二套任务事实源；V5 任务只写 SQLite task_*；绝不写 tasks.jsonl；既有 24 条路由行为零改动。

## 1. 端点总表

### 1.1 V5 新增端点（A1 实施，Blueprint `v5_agent_api.py` 注册于 app.py +1 行）

| 端点 | 方法 | 功能 | 后端锚点 |
|---|---|---|---|
| `/api/v5/chat` | POST | 对话入口：直答/澄清/建计划/继续确认/重规划 | V5Agent.handle |
| `/api/v5/sessions/<sid>/messages` | GET | 会话消息历史（seq 重建，≤200 条） | **D1：A1 新增 chat_messages 表** |
| `/api/v5/plans/<plan_id>` | GET | 计划详情（含版本历史） | planner_v5 + 版本留存（D4） |
| `/api/v5/tasks/<task_id>/steps/<step_id>/confirm` | POST | 步骤级确认（幂等） | executor confirm_step / confirm_and_continue |
| `/api/v5/tasks/<task_id>/replan` | POST | 目标变更重规划 | planner_v5.replan |
| `/api/v5/tasks/<task_id>/pause`、`/resume` | POST | 暂停/恢复（步骤边界语义） | **A1 新增执行器状态位** |
| `/api/v5/capabilities` | GET | 八工具四态 + 契约 + 最近检测时间 | ToolRegistry.capability_report() |
| `/api/v5/samples/<sid>/artifacts` | GET | 产物追溯链 | files 表 + audit |

### 1.2 复用端点（零改动，不重复建设）

| 端点 | 用途 | 前端场景 |
|---|---|---|
| `POST /api/files` / `GET /api/files/<id>` | 白名单文件上传/详情 | 病例导入（U3.4） |
| `GET /api/tasks` / `GET /api/tasks/<id>` | 任务列表/详情（V5 任务同源可见） | 任务中心（U3.3） |
| `GET /api/tasks/<id>/events` | 事件时间线 | Event 展示 |
| `POST /api/tasks/<id>/confirm` / `/cancel` | 任务级确认/取消 | 任务控制 |
| `POST /segment`、`/segment-enhanced` | 快速分割旁路 | 快速分割入口（保留） |
| `/agent/chat`、`/agent/v3/chat` | 旧聊天入口 | 兼容保留（U3 主对话走 /api/v5/chat） |

## 2. 核心协议（POST /api/v5/chat）

```json
// 请求
{ "session_id": "s_7f3a", "message": "分割这个病例并检查质量",
  "file_ids": ["f_0092"], "plan_id": null,
  "action": null }   // null=新消息 | confirm=确认步骤 | reject=拒绝 | replan=目标变更
// 响应（统一 envelope）
{ "ok": true,
  "type": "chat|clarify|plan|task_result|error",
  "session_id": "s_7f3a",
  "message": { "role": "agent", "text": "…" },
  "plan": { "plan_id": "plan_…", "version": 3,
            "steps": [ { "step_id": "s3", "action": "segmentation.run",
                         "depends_on": ["s2"], "status": "pending",
                         "requires_confirmation": true } ] },
  "task_id": "task_…",
  "task_status": "WAITING_CONFIRMATION",   // §state_contract 12 态词
  "error": null }
// 错误 envelope
{ "ok": false, "error_code": "…", "error_message": "…", "detail": {…} }
```

限制（A0 §五安全）：message ≤ 4000 字符（超长 400）；file_ids 归属校验（跨会话 403）；单会话 plan 版本历史 ≤ 50。

## 3. 权限与确认映射（冻结）

| 工具权限 | 工具 | HTTP 行为 |
|---|---|---|
| READ | model.inspect / jaw.classify / segmentation.qc / artifact.inspect / project.search / capability.list | 计划确认一次后步骤自动执行 |
| WRITE | segmentation.run / model.export | 步骤 requires_confirmation=true，前端必须调 confirm 端点 |
| confirm 缺省 | — | 返回 CONFIRMATION_REQUIRED，不执行 |

幂等：重复 confirm 返回 200 + 当前状态，不双跑；终态任务 confirm/pause/cancel 返回 409 + 权威状态；RUNNING 中 replan 返回 409。

## 4. 统一错误协议（计划书 §4.5 十三类 → 错误码，冻结）

| 错误码 | HTTP | 场景 | 前端展示 |
|---|---|---|---|
| INVALID_PARAM | 400 | 参数错误/超长/格式非法 | 表单级提示 |
| FILE_NOT_FOUND | 404 | 文件不存在 | "文件不存在，请重新上传" |
| FILE_TYPE_UNSUPPORTED | 415 | 格式不在白名单 | 列出支持格式 |
| TOOL_NOT_FOUND | 404 | 工具未注册 | 如实告知不可用，不编造 |
| TOOL_UNAVAILABLE | 503 | DEGRADED/UNAVAILABLE | 展示原因 + 最近检测时间 |
| PERMISSION_DENIED | 403 | 权限不足/跨会话引用 | 提示并阻止 |
| CONFIRMATION_REQUIRED | 409 | 未确认即请求执行 WRITE | 呈现确认门禁 |
| INVALID_STATE_TRANSITION | 409 | 非法状态迁移 | 展示当前权威状态 |
| MODEL_INFERENCE_FAILED | 502 | VLM 推理失败 | 区分于任务失败 |
| GPU_UNAVAILABLE | 503 | GPU 不可用 | 如实降级提示 |
| TASK_EXECUTION_FAILED | 500 | 任务执行失败 | 失败原因 + replan 建议 |
| ARTIFACT_GENERATION_FAILED | 500 | 产物生成失败 | 指向失败步骤 |
| QC_FAILED | 200（业务态） | QC FAIL | verdict 如实展示，不标合格 |
| DB_ERROR | 500 | 数据库错误 | 重试建议 + 服务状态入口 |
| INTERNAL_ERROR | 500 | 服务内部错误 | 通用错误 + 日志引用 |

禁止所有错误统一显示"任务失败"；错误 envelope 携带 `detail`（含 tool_id/step_id/建议动作）。

## 5. 轮询与状态同步（冻结，不引入 SSE/WebSocket）

| 场景 | 策略 |
|---|---|
| 活动任务（QUEUED/RUNNING/WAITING_*） | 每 2s `GET /api/tasks/<id>` |
| 会话页激活 | 每 30s `GET /api/v5/sessions/<sid>/messages` |
| 变更检测锚点 | Task(status, updated_at, plan_version) / Plan(version, steps_signature) / Session(last_seq) 三元组 |
| 轮询失败 | 指数退避至 30s 上限，UI 提示"连接中断，自动重试中"；恢复后强制全量拉取一次 |
| 停止条件 | 任务进入终态（COMPLETED/FAILED/CANCELLED/INTERRUPTED）后停止任务轮询 |
| 页面刷新恢复 | sessions → active tasks → last_seq 三步重建，全部取自服务端 |

**冻结确认**：本契约经用户确认联合核对报告后生效；变更走计划书 §4.6 流程（原因/影响面/兼容方案/版本号/测试更新/通知对方线）。
