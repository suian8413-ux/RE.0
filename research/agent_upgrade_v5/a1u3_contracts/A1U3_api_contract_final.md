# A1U3 统一 API 契约 · 最终冻结版（A1U3_api_contract_final.md）

**版本**：v2.0（整合版）· **日期**：2026-11-06 · **取代**：`a1u3/A1U3_api_contract.md` v1.0
**整合来源**：conversation_persistence / event / state / plan_version / task_service / frontend_technology / 3d_viewer 七专项契约 + A0 原始定义。冲突以本文件为最终裁决，分项契约提供细节。

## 1. 会话接口

| 端点 | 方法 | 状态 | 说明 |
|---|---|---|---|
| `/api/v5/chat` | POST | A1 新建 | 入口。请求：`{session_id?, message, file_ids?, plan_id?, action?}`（action ∈ null/confirm/reject/replan）。响应 envelope：`{ok, type: chat|clarify|plan|task_result|error, session_id, message, plan?, task_id?, task_status?, error}`。message ≤4000 字符；client_msg_id 幂等（conversation 契约 §4） |
| `/api/v5/sessions` | GET | A1 新建 | 最近会话列表（刷新恢复第①步） |
| `/api/v5/sessions/<sid>/messages` | GET | A1 新建 | `?after_seq=` 增量、≤200 条；数据源 chat_messages（D1 契约 §2） |
| `/api/v5/plans/<plan_id>` | GET | A1 新建 | 计划详情 + 版本列表（plan_snapshots，D4 契约） |

**会话 ID 规则**：客户端可传 session_id；缺省服务端生成（现状 uuid4，A1 规范化为 `s_<hex8>`，仅作用于 V5 新端点，不改变既有 conversation_id 行为）。

## 2. 任务接口

| 端点 | 方法 | 状态 | 说明 |
|---|---|---|---|
| 任务创建 | — | 经 chat | **无独立"创建任务"REST 端点**（任务由 chat 流程创建——A0 设计，维持不变） |
| `/api/tasks` | GET | **已有，零改动** | 列表（SQLite 优先 + JSONL 回退）；V5 任务同库自动可见 |
| `/api/tasks/<id>` | GET | 已有，零改动 | 详情 |
| `/api/tasks/<id>/confirm` | POST | 已有，零改动 | 任务级确认（V4 语义） |
| `/api/tasks/<id>/steps/<step_id>/confirm` | POST | A1 新建 | **步骤级确认**（幂等：重复确认 200 不双跑；终态 409） |
| `/api/tasks/<id>/pause`、`/resume` | POST | A1 新建（**NOT_IMPLEMENTED 直到执行器状态位合并**） | 步骤边界语义；实现前前端不渲染按钮（state 契约 §7） |
| `/api/tasks/<id>/replan` | POST | A1 新建 | 目标变更重规划；RUNNING 中 409；版本+1 + plan_snapshots 快照 |
| `/api/tasks/<id>/cancel` | POST | 已有，零改动 | 步骤边界取消（cancel_requested → 安全点停止） |
| `/api/tasks/<id>/events` | GET | 已有，零改动 | 时间线（event_id ASC，游标增量） |

任务状态输出：12 态词（state 契约层3）；六个新词按实现门槛逐个启用。

## 3. 文件与产物接口

| 端点 | 方法 | 状态 | 说明 |
|---|---|---|---|
| `POST /api/files` | POST | 已有，零改动 | 白名单上传（.obj/.stl/.ply，upload.py:20） |
| `GET /api/files/<file_id>` | GET | 已有，零改动 | 文件 card（不暴露直接路径访问给前端拼链） |
| `GET /output/<path>` | GET | 已有，零改动 | 产物静态访问（三维视口数据源；前端仅消费后端返回的引用） |
| `/api/download-to-desktop` | POST | 已有，零改动 | 下载到桌面（旧页面在用） |
| `/api/v5/samples/<sid>/artifacts` | GET | A1 新建 | 产物追溯链（files + audit 关联；QCReport 引用） |
| QC 报告获取 | GET | A1 新建 | 随 artifacts 端点返回（qc verdict/指标/复核状态三态分离，state 契约 §6） |

## 4. 能力与健康接口

| 端点 | 方法 | 状态 | 说明 |
|---|---|---|---|
| `/api/v5/capabilities` | GET | A1 新建 | 八工具四态（AVAILABLE/DEGRADED/UNAVAILABLE/NOT_IMPLEMENTED）+ 权限/超时/副作用/最近检测时间/不可用原因；数量口径 15=14 Legacy+1 新增（7 别名不重复计数） |
| `/api/v5/health` | GET | A1 新建 | 六层分离：进程存活 / API 可达 / Agent Core 正常 / 模型加载状态 / 工具注册与可执行 / GPU 状态。**每层独立判定**；GPU 无真实检测接口时该层返回 `"status": "not_monitored"`（不得谎报可用）（R-LEG2） |

**纪律**：服务进程存活 ≠ 系统可用；四类健康（进程/Agent/模型/工具）不得互相替代。

## 5. 统一错误响应（冻结）

```json
{ "ok": false, "error_code": "<码>", "error_message": "<用户可读>", "detail": {…调试边界…} }
```

| error_code | HTTP | 可重试？ | 需用户操作 |
|---|---|---|---|
| INVALID_PARAM | 400 | 否 | 修正输入 |
| FILE_NOT_FOUND / FILE_TYPE_UNSUPPORTED | 404 / 415 | 否 | 重新上传 |
| TOOL_NOT_FOUND / TOOL_UNAVAILABLE | 404 / 503 | 视原因 | 查看能力页 |
| PERMISSION_DENIED | 403 | 否 | — |
| CONFIRMATION_REQUIRED | 409 | 否 | 确认门禁操作 |
| INVALID_STATE_TRANSITION | 409 | 否 | 按权威状态操作 |
| MODEL_INFERENCE_FAILED / GPU_UNAVAILABLE | 502 / 503 | 是 | 稍后重试 |
| TASK_EXECUTION_FAILED / ARTIFACT_GENERATION_FAILED | 500 | replan 建议 | 查看失败步骤 |
| QC_FAILED | 200（业务态） | — | 人工复核 |
| DB_ERROR / INTERNAL_ERROR | 500 | 是（退避） | 服务状态页 |

用户可读信息不得统一显示"任务失败"；调试 detail 不含医学影像内容。

## 6. 轮询协议（差异化周期，冻结）

**评估结论**（计划书 §10.6 要求不搞一刀切 900ms）：V4 页面 900ms 轮询保持不动（兼容冻结）；V5 新 UI 按对象差异化：

| 对象 | 周期 | 停止条件 |
|---|---|---|
| 活动任务（CREATED/PLANNING/WAITING_*/QUEUED/RUNNING） | 2s（GET /api/tasks/<id>） | 进入终态 COMPLETED/FAILED/CANCELLED/INTERRUPTED |
| 会话消息（页面激活时） | 30s（messages?after_seq） | 页面关闭 |
| 能力/健康 | 30s | 页面隐藏（document.hidden 暂停） |
| 失败退避 | 指数退避至 30s 上限，UI 提示"连接中断，自动重试中" | 恢复后强制全量拉取一次 |
| 变更检测 | 三元组：Task(status, updated_at, plan_version)；Plan(version, steps_signature)；Session(last_seq) | 变化才局部重渲染 |
| 页面切换 | 离开页面时终止该页 poller（poller.js 统一管理） | — |
| 重复请求 | AbortController 取消旧请求 + client_msg_id 防重 | — |

**明确不引入 SSE/WebSocket**（A0 决策延续；SSE 作为 Phase 3+ 优化项单独评估）。

## 7. 冻结与变更

- 本契约为 A1/U3 并行实施的唯一接口依据；A0 原始文档保留存档（不覆盖）。
- 变更流程：原因 → 影响面（前端页面/后端模块）→ 兼容方案 → 版本递增 → 测试更新 → 通知对方线（计划书 §4.6）。
- 未列入本契约的端点/字段不得在实施中擅自增加。

**冻结确认**：经用户审查确认后生效。
