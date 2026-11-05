# V4.3.1 实施报告（核心业务执行链路）

- 实施日期：2026-11-05
- 代码基线：`main` / `b0e629b11ad2a8ba38a8bd2b96c4f7d89f122b1c`
- 本轮范围：只修复核心业务执行链路；不全面重构、不做动态任务编排/界面认知/完整项目知识
- 约束遵守：未修改模型权重与训练数据；未重写 `predict_single` 与分割核心算法；未伪造路径/进度/结果；分割输出全部使用唯一目录

---

## 1. 改动总览

本轮把专业版从"一次性 HTTP 请求 + 无状态管道"改为"文件上下文 + 任务记录 + 按 task_id 确认 + 后台执行 + 轮询进度"的最小闭环，同时保留规则版既有语义。

### 1.1 改造前（问题链）

```
上传 → 存盘（路径只活在本请求）
     → /agent/v3/chat(message, file_path)
     → Router：file_path 只进 build_plan
     → 未命中计划 → classify → Skill(params={}) → blocked 缺少 input_path
     → 命中计划 → 同步执行到 run_segmentation → needs_confirmation
     → 前端确认只重发文本（无文件）→ 新计划缺 input_path → blocked
     → 纯文件消息 → 空查询 → RAG/4B → 分钟级无响应
```

### 1.2 改造后（当前实现）

```
POST /api/files
  → 真实保存到 data/processed/agent_uploads/v431/<token>/<name>
  → 网格解析校验（顶点/面片/尺度）
  → FileStore 登记：file_id / actual_storage_path / conversation_id / mesh / available_actions
  → 返回文件卡 + 真实可用操作（牙齿分割/检查后分割/模型检查）

POST /agent/v3/chat {message, file_id|session_id, action}
  → 解析 FileContext（显式 file_id 或"这个文件"指代）
  → params.input_path = 真实路径（唯一注入点）
  → build_plan（segment_only / mesh_check / segment_and_check）
  → 含 run_segmentation 的计划 → TaskStore 建任务 → 执行到首个 SAFE_ACTION
  → 返回 task_id + 计划 + 等待确认

POST /api/tasks/<id>/confirm
  → TaskService 从原计划 resume（跳过已完成步骤）
  → 后台单 worker 执行 run_segmentation
  → 每步写 task_events；完成后 manifest 核验 + QC
  → 前端轮询 /api/tasks/<id>，展示真实步骤状态与结果卡
```

---

## 2. 文件级修改

### 2.1 新增模块

| 文件 | 职责 |
|---|---|
| `src/agent/context/store.py` | SQLite 文件上下文 + 任务 + 事件存储（`output/agent/agent_context.db`）。FileStore：file_id、真实路径、sha256、校验状态、conversation 最近文件；TaskStore：task_id、status、plan_version、plan_json、events。连接使用 `_session()` 提交并关闭，避免 Windows 下句柄泄漏。 |
| `src/agent/context/upload.py` | 上传保存 + 网格校验。`actual_storage_path` 来自真实保存；空文件/伪网格/非法扩展名拒绝并清理目录；生成 `mesh` 元数据与可用操作。 |
| `src/agent/features/registry.py` | 功能可用性判定：按真实 ToolRegistry、真实权重文件、文件校验结果生成 `available_actions` / `unavailable_actions`；`capability_answer()` 输出"能力 + 支持格式 + 条件 + 限制"。 |
| `src/agent/runtime/executor.py` | 任务执行隔离：单 worker 线程池 + 取消标记；聊天/只读请求不再与重任务共用一把全局锁。 |
| `src/agent/runtime/service.py` | 任务编排：start/confirm/cancel/payload；状态映射；计划 resume；步骤事件；manifest/STL/GLB/FDI 核验；任务摘要；重启后超 30 分钟无更新的 RUNNING 任务标记失败。 |

### 2.2 修改模块

| 文件 | 关键修改 |
|---|---|
| `src/agent/planner.py` | 新增 `segment_only` 与 `mesh_check` 模板；`TaskPlan` 增加 `file_id` / `plan_version`；`PlanStep` 增加 `optional`（QC 未注册时可跳过）；执行前为 `run_segmentation` 生成唯一 `output_dir`；`detect_jaw` 结果回填 `jaw`；分割结果回填 `sample_id` 给 manifest/QC 步骤；新增 `resume` / `on_event` / `should_cancel` / `root_dir`；用户可见的确认文案不再暴露 `confirm=True`。 |
| `src/agent/router/router.py` | `route(..., defer_plan=False)`；文件上下文 → `params["input_path"]` 唯一注入；新增"能力询问"同义识别（"你能帮我分割牙齿吗"等）；`needs_input` 取代内部 `blocked`；计划命中时可交给任务服务；只读计划保持同步执行；MCP 检索桥改为可选。 |
| `src/agent/router/__init__.py` | `MCPBridge` 惰性导出，未安装 `mcp` 时不再导致整个 router 包不可导入。 |
| `scripts/agent_pipeline.py` | `answer()` 支持 `params/conversation_id/file_id/task_service`；处理 `planned` / `needs_input`；能力回答支持字符串；客户端/检索器惰性初始化加锁，但不再锁住 `answer`。 |
| `src/server/app.py` | 新增 `/api/files`、`/api/files/<id>`；`/agent/v3/chat` 支持 `file_id/session_id/action` 与纯文件卡；新增 `/api/tasks/<id>`、`/confirm`、`/cancel`、`/events`(SSE)；`/api/tasks` 合并新任务库；规则版按 session 加锁；移除专业版全局锁；上传统一走网格校验。 |
| `src/agent/tools/project_tools.py` | 新增 `check_mesh`（READ，复用 `qc.run_input_qc`）；`run_segmentation.timeout_s` 默认 900s，可用 `RE0_SEG_TIMEOUT` 覆盖。 |
| `src/agent/tools/registry.py` | `ToolSpec.timeout_s` 真正生效：守护线程执行 + `join(timeout)`，超时返回 `timeout` 错误；不会阻塞调用方（线程无法安全强杀，已在代码注释与报告中说明）。 |
| `src/agent/tools/jaw_classifier.py` | 判颌模型按 `(path, device, input_size)` 缓存；预检从每次 13s+ 降为一次加载。 |
| `src/agent/backends/segmentation.py` | 自定义 `output_dir` 时 `sample_id = output_dir.name`，修复 manifest 与真实目录不一致导致的 `get_sample_info` 找不到病例。 |
| `src/agent/qc.py` | `agent/reports/` 改为可选产物：缺失记 WARNING（"尚未导出报告"），不再让刚完成的分割必然 QC FAIL。 |
| `run.py` | 启动前依赖自检（flask/torch/pydantic/trimesh/mcp）；缺失时打印当前解释器与推荐解释器并退出；`server.app` 导入移到自检之后。 |
| `requirements.txt` | 增加 `mcp>=1.0`。 |
| `src/ui/teeth_viewer_web.html` | 专业版上传即校验并渲染文件卡（真实操作按钮）；任务卡（等待确认/执行中/完成/失败）与确认/取消；900ms 轮询；请求 `AbortController` 超时（上传 120s / 对话 180s / 确认 20s）；异步欢迎语不再覆盖后加卡片；任务卡自动滚动；QC 面板按真实内容展开并滚动；确认错误文案不再透传内部参数；`needs_confirmation` 用琥珀色而非错误红。 |
| `tests/*` | 更新既有断言（needs_input、14 工具、能力回答格式、计划可审计）；新增 `tests/test_v431_execution.py`；重写 `tests/test_v42_upload.py` 为真实网格上下文回归。 |
| `evals/v431_stage_e2e/http_e2e.py` | 新增 HTTP 级真实分割闭环验收（12 项断言，输出 `docs/notes/v431_http_e2e.json`）。 |

---

## 3. 文件上下文模型

`FileStore` 记录字段（任务书 §4.1）：

| 字段 | 说明 |
|---|---|
| `file_id` | `file_<16hex>`，稳定可寻址 |
| `original_filename` | 用户原始文件名（保留中文） |
| `stored_filename` / `actual_storage_path` | 真实保存结果；不根据原文件名拼接 |
| `file_type` / `file_size` / `sha256` | 类型、字节数、内容摘要 |
| `upload_status` / `validation_status` / `validation_detail` | stored / valid 或 invalid |
| `conversation_id` | 会话关联；只用于查询，不参与路径 |
| `upload_timestamp` | 上传时间 |
| `mesh_json` | 顶点数、面片数、extents |
| `available_actions` | 由真实能力计算的操作列表 |

会话最近文件：`conversations(conversation_id, last_file_id)`。**只有显式 `file_id` 或消息含"这个文件/该文件/上传的/这个模型"时才复用最近文件**，避免"查病例"被最近上传文件劫持。

---

## 4. 任务与确认

### 4.1 状态映射

| TaskStore 状态 | 触发条件 |
|---|---|
| `CREATED` | 任务创建 |
| `RUNNING` | 后台执行中 / 已确认 |
| `WAITING_FOR_CONFIRMATION` | 计划停在 SAFE_ACTION（`run_segmentation` / `render_sample`） |
| `WAITING_FOR_INPUT` | 计划缺 `input_path` / `sample_id` |
| `COMPLETED` | 所有步骤 succeeded/skipped，且 manifest 核验通过 |
| `FAILED` | 步骤失败、超时、核验失败、重启中断 |
| `CANCELLED` | 用户取消（未执行或步骤安全点） |

`plan_version` 字段已落库（当前固定 1）；计划快照写入 `plan_json`；每步事件写入 `task_events`（`step_started/step_succeeded/step_failed/step_needs_confirmation/task_confirmed/task_finished/...`）。

### 4.2 API

| 方法 | 路径 | 行为 |
|---|---|---|
| POST | `/api/files` | 上传 + 校验 + 文件卡 + 可用操作 |
| GET | `/api/files/<file_id>` | 读取文件上下文 |
| POST | `/agent/v3/chat` | 文件关联 + 计划/任务；纯文件返回 `waiting_for_user` |
| GET | `/api/tasks/<task_id>` | 任务详情 + 计划 + 事件 + 结果 + 核验 |
| POST | `/api/tasks/<task_id>/confirm` | 按 task_id 续跑（不重发文本/文件） |
| POST | `/api/tasks/<task_id>/cancel` | 取消（步骤安全点生效） |
| GET | `/api/tasks/<task_id>/events` | SSE 事件流（前端当前用轮询，接口已预留） |

### 4.3 执行隔离

- 专业版 `/agent/v3/chat` 不再持有全局锁；
- 规则版按 `session_id` 加锁（保护 ChatMemory），不同会话互不阻塞；
- 分割/渲染进入 `TaskExecutor` 单 worker 队列，避免 GPU 竞争，同时不阻塞其他聊天；
- 判颌模型缓存，上传预检不再每次重载。

---

## 5. 分割计划与真实执行

当前 `segment_only` 计划：

1. `detect_jaw`（READ）→ 结果回填 `run_segmentation.jaw`
2. `run_segmentation`（SAFE，确认后执行；唯一 `output_dir`）
3. `get_sample_info`（READ，manifest 与单牙产物核验）
4. `run_quality_control`（READ，四态 QC；工具缺失时可选跳过）

`segment_and_check` 额外在第一步前插入 `check_mesh`（网格完整性）。

manifest 核验（`TaskService._verify`）：

- 输出目录存在；
- `manifest.json` 存在且可解析；
- STL 数 == manifest `fdi_ids` 数；
- STL 与 GLB 成对；
- 不出现 18/28/38/48；
- `sample_id` 非空。

核验失败 → 任务 `FAILED`，不把"工具返回 ok"当成业务成功。

---

## 6. 前端交互（专业版）

1. 选择文件 → `POST /api/files`（不自动分割）→ 文件卡：
   - `牙齿分割`、`检查后分割`、`模型检查`、`在 3D 中查看`；
   - 不可用项显示原因（如"分割质量检查：需要先完成一次分割"）；
   - 显示 `file_id`。
2. 点击操作 → 携带 `file_id` + `action` 发起聊天请求。
3. 后端返回 `task_id` → 任务卡：
   - 等待确认：显示 4 个步骤 + `确认执行/取消`；
   - 执行中：900ms 轮询 `/api/tasks/<id>`，步骤状态来自后端事件；
   - 完成：显示 sample_id、牙数、颌位/模式/manifest/QC、输出目录、`3D 加载`/`QC 报告`。
4. `确认执行` 调 `/api/tasks/<id>/confirm`，不再重发文本。
5. 请求超时/异常：`AbortController` 中断等待，清理 typing 与按钮状态，提示"服务端可能仍在执行，可在历史任务查看"。

---

## 7. 行为变更（兼容性说明）

| 变更 | 原因 | 影响 |
|---|---|---|
| 空壳/损坏网格上传返回 400 | 之前只校验扩展名，失败推迟到执行 | 旧测试 `test_v42_upload` 已更新；真实用户获得即时错误 |
| 缺 `input_path` 返回 `needs_input` 而非 `blocked` | `blocked` 是内部调度语义 | 前端显示"请先上传"，不再展示 `缺少输入 ['input_path']` |
| `run_segmentation` 默认超时 300→900s | 笔记本 CPU/GPU 争用下实测可能超过 5 分钟 | 避免真实分割被误杀；可用 `RE0_SEG_TIMEOUT` 调整 |
| `agent/reports/` 缺失由 FAIL 改 WARNING | 报告是可选导出产物，不属于分割结果有效性 | 新分割 QC 为 WARNING（"尚未导出报告"），不再必然 FAIL |
| 只读计划不创建任务 | 病例查询/网格检查不需要确认 | 保持旧查询体验；只有分割/渲染进入任务卡 |
| `check_mesh` 新工具（13→14） | 支持"先检查完整性" | 能力注册表/QC 测试已更新 |

---

## 8. 未完成 / 未纳入本轮

- 动态任务编排：运行中改计划、暂停/恢复、计划版本递增、依赖重算（字段与接口已预留，未实现 UI/逻辑）。
- SSE 前端消费：后端 `/events` 已实现，前端当前使用轮询。
- 界面认知地图、项目结构索引、完整功能注册表（本轮只实现了文件级 `available_actions` 与能力回答）。
- 多轮上下文中的 task_id 指代（"刚才那个任务"）；当前只支持会话最近文件。
- 浏览器离线化：前端 Three.js 仍从 unpkg CDN 加载；代理阻断时页面模块无法启动（测试时用 `--no-proxy-server` 规避）。属于遗留风险。
- 认证/权限：仍为本机单用户模型。

---

## 9. 关键设计取舍

1. **不复制分割系统**：任务执行仍走 `ToolRegistry → run_segmentation → SegmentationBackend → predict_single`，只补上下文与编排。
2. **确认按 task_id，不按文本**：计划与文件都落库，确认只改变任务状态，避免"重发文本丢文件"。
3. **唯一输出目录**：`output/<base>_v431_<timestamp>[_n]`，不覆盖 `output/<sample_id>`；真实产物可追溯。
4. **超时是调用方边界**：Python 线程无法安全强杀，超时只保证调用方/任务不永久挂起；被超时的分割线程可能继续写盘（已在代码注释与本报告声明）。
5. **QC 不虚报**：`agent/reports/` 缺失记 WARNING；`PASS ≠ 医学正确` 的声明保留。

---

*本报告只描述本轮实际改动；未完成项在最终报告中再次列明。*

---

## 10. V4 结项补充（提交 fafad56）

最终结项检查中发现的可靠性/显示问题，已做最小修复：

1. **任务 worker_id**：TaskStore 新增 `worker_id`；TaskService 启动生成新 worker；重启后旧 worker 的 `RUNNING/CREATED/PLANNING` 任务立即判定 `INTERRUPTED`，不等 30 分钟。
2. **恢复前产物检查**：`_artifact_state` 检查输出目录、manifest、STL/GLB/FDI 数；完整/不完整分别给出"需人工确认/需人工处理"，不自动重跑。
3. **SQLite 写重试**：`TaskStore._retry_write` 对 `readonly/locked/busy` 做 4 次退避重试，每次重开连接。
4. **执行异常兜底**：`TaskService._run` 包住整个执行流程；任何异常（含 `task_started` 写入失败）都尽力落库 `FAILED` + `task_failed`，不再假 `RUNNING`。
5. **执行中计划快照**：`_on_event` 在写事件的同时更新 `plan_json`，轮询/重启可看到 `run_segmentation.running`。
6. **前端修复**：
   - 任务历史详情改用独立 `toggleTaskDetail`（原 `toggleCollapse` 对无图标 div 无效）；
   - 任务历史面板渲染后重算 `maxHeight`，不再只显示一行；
   - `loadQcReport/loadTaskHistory/loadMcpStatus` 显式挂到 `window`，手动面板刷新按钮可用；
   - 任务状态新增 `INTERRUPTED`，详情显示 artifact_state。
7. **测试**：新增 `tests/test_v431_recovery.py`（13 项）；`test_v42_upload` 增至 16 项（PLY/会话隔离/先文字后文件）；`test_v431_execution` 增至 18 项（迟到写入）；HTTP 闭环增至 14 项（重复确认 409、file_id 保留）。

最终全量：312/312；HTTP 14/14；浏览器 10 步；重启/并发专项通过。
