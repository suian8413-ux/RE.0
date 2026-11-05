# RE.0 V4.3.1 只读审计报告

- 审计日期：2026-11-05
- 代码基线：`main` / `b0e629b11ad2a8ba38a8bd2b96c4f7d89f122b1c`（V4.3）
- 工作区状态：仅 `docs/notes/v43_flask.log` 被运行中的服务追加（`M`），无业务代码改动
- 审计方式：源码逐行追踪 + 进程内真实调用（只读）+ 现有运行日志/计划/任务记录取证 + 真实 HTTP 探测
- 审计边界：本报告不修改任何业务代码；所有"修复建议"仅停留在设计层
- 结论性质：第一轮交付（审计 + 复现证据 + 架构修改建议），等待人工审查后再进入实现

---

## 0. 结论摘要

RE.0 的底层能力是真实存在的：分割后端、14 类牙位产物、manifest、四态 QC、ToolRegistry 权限与审计均可运行，`output/` 中存在 14 颗牙的完整分割结果。**问题不在"模型不会分割"，而在"专业版对话链路无法把用户的一次上传稳定地送到分割工具，并把执行过程反馈回来"。**

七个问题的复现结论：

| 编号 | 问题 | 复现结论 | 一句话根因 |
|---|---|---|---|
| A | 身份认知 | REPRODUCED（部分通过） | 身份分支靠正则白名单；"你属于哪个项目""你能帮我做什么"漏网后进入 RAG |
| B | 界面认知 | REPRODUCED | 系统没有任何前端界面地图；界面问题被当成代码检索问题 |
| C | 能力询问误触发执行 | REPRODUCED（3/3） | "分割"关键词先命中 Skill，缺少参数直接返回 `blocked` |
| D | 上传后执行分割 | REPRODUCED | `file_path` 只注入计划器，从不注入 Skill 参数；确认重发又丢失文件 |
| E | 单独上传文件 | PARTIALLY_REPRODUCED | 专业版把纯文件消息当空查询走 RAG；规则版每次预检重载模型 13s+；全局锁串行；无超时 |
| F | 文件+文字同时发送 | PARTIALLY_REPRODUCED | 单次请求内可进入计划；跨请求（确认/追问）无文件上下文 |
| G | 任务动态调整 | REPRODUCED | 只有 3 个固定模板；无 task_id 续接、无计划版本、无暂停/取消 |

三个系统级根因（比单点 bug 更重要）：

1. **双栈并存，文件语义不一致。** 规则版 `ChatAgent` 有会话级文件记忆和 `pending_action` 确认闭环；专业版 `AssistantPipeline` 完全无会话状态，`file_path` 只活在一次 HTTP 请求里。两套入口能力不同、上下文不同、任务记录不同。
2. **"上下文 → 参数"这一层缺失。** 路由器只对 `query/symptom` 做自动填充（`AUTO_FILL_KEYS`），`input_path/sample_id` 一律不填。结果是 3 个 Skill 缺少参数来源：`segmentation-workflow` 与 `jaw-classification` 即使已上传文件也 `blocked`（文件只进计划器、不进 Skill 参数），`segmentation-quality-check` 在没有 sample_id 直调旁路时 `blocked`。
3. **执行与请求生命周期未解耦。** 计划在 Flask 请求线程内同步执行，全程持有 `_v3_pipeline_lock`；没有任务 ID、没有事件流、没有超时、前端没有 AbortController。任何一步慢，用户只能看到"正在思考…"。

最硬的业务证据：`output/agent/tasks.jsonl` 共 55 条任务记录，**`run_segmentation` 成功记录为 0 条**（7 条 `succeeded` 全部是 `report_and_export`，12 条 `needs_review` 停在确认，36 条 `failed` 中 32 条是伪网格"没有面片"）；而 `output/` 下真实存在 14 颗牙的分割结果——它们来自 `/segment` 与规则版聊天，不来自专业版 Agent 管道。

---

## 1. 审计范围与方法

### 1.1 只读边界

本轮执行的操作：

- 阅读 `src/agent/**`、`src/server/app.py`、`scripts/agent_pipeline.py`、`src/ui/teeth_viewer_web.html`、`run.py`、`evals/**`、`requirements.txt`
- 在 `D:/RE.0/.venv` 中以 `enable_vlm=False` 调用 `AssistantPipeline.answer()`，覆盖身份/能力/界面/执行/纯文件五类输入（不触发 4B 生成）
- 纯函数级复现：`classify` / `validate_params` / `build_plan` / `route_rule`
- 读取既有 `output/agent/plans/*.json`（141 份）、`output/agent/tasks.jsonl`（55 条）、`docs/notes/v43_flask.log`
- 真实 HTTP 探测：`GET /api/identity`、`GET /agent/vlm/status`、`POST /agent/v3/chat`

未执行的操作（如实声明）：

- 未运行一次真实的"上传 → 确认 → 分割"专业版端到端（需要授权测试数据；且按当前代码注定在确认环节丢文件）
- 未重复触发 4B 生成长请求（避免长时间占用 GPU；已有日志证据）
- 未做浏览器自动化截图（本轮为只读审计，浏览器级验收属于阶段七）
- 未修改任何业务代码、未删除/覆盖任何已有输出

### 1.2 代码基线

```
branch : main
commit : b0e629b11ad2a8ba38a8bd2b96c4f7d89f122b1c
subject: V4.3：身份认知系统+能力注册表+意图路由+未命中降级
status : M docs/notes/v43_flask.log（运行日志追加，非代码）
```

### 1.3 运行环境矩阵（重要发现）

机器上存在 4 套 Python，依赖并不一致：

| 解释器 | flask | mcp | torch | pydantic | trimesh | 用途 |
|---|---:|---:|---:|---:|---:|---:|---|
| `D:/RE.0/.venv` | OK | OK | OK | OK | OK | 唯一能同时跑 Flask + Agent 管道的环境 |
| `C:/Users/.../Python311`（全局） | OK | **缺失** | OK | OK | OK | 当前 8000 端口进程实际使用的解释器 |
| `D:/RE.0_agent/.venv` | 缺失 | 缺失 | 缺失 | OK | OK | 渲染（pyvista）专用 |
| `D:/RE.0_vlm_spike/.venv` | 缺失 | OK | — | — | — | VLM 服务专用 |

- `mcp` 未写入 `requirements.txt`（`grep -i mcp requirements.txt` 无结果）。
- 当前 PID 10588：`python.exe -u d:\RE.0\run.py`，解释器为全局 Python 3.11（无 `mcp`）。
- 实测 `POST /agent/v3/chat {"message":"你是谁"}` 立即返回：
  `{"code":1,"msg":"V3 管道失败: No module named 'mcp'"}`（HTTP 500）。
- 原因链：`src/agent/router/__init__.py` → `mcp_bridge` → `src/agent/mcp_server/server.py` → `from mcp.server.mcpserver import MCPServer`。**一个可选依赖把整条专业版链路变成硬依赖。**

`run.py` 不校验依赖，也没有在启动时做能力自检；用户看到的是"专业版整块不可用"，而不是一条可执行的修复提示。

### 1.4 证据来源

| 证据 | 路径 | 说明 |
|---|---|---|
| 计划快照 | `output/agent/plans/*.json`（141 份） | 每份含 goal/steps/args/status/error |
| 任务流水 | `output/agent/tasks.jsonl`（55 条） | 仅记录含 SAFE_ACTION 的计划 |
| 服务日志 | `docs/notes/v43_flask.log` | 07:53–08:19 的真实请求时间线、4B 权重加载 |
| 上传落盘 | `data/processed/agent_uploads/**` | 两种目录结构（规则版/专业版） |
| 真实产物 | `output/00OMSZGW/` | 14 颗牙 + manifest（success/lower/no_cut） |
| 验收脚本 | `evals/v4_stage9/e2e_frontend.py`、`evals/v42_stage6/http_e2e.py` | 解释了"12/12 通过"与"0 次成功分割"为何能并存 |

---

## 2. 当前系统架构

### 2.1 模块清单

| 模块 | 路径 | 关键类/函数 | 真实状态 |
|---|---|---|---|
| 规则版 Agent | `src/agent/chat/agent.py` | `ChatAgent.respond` / `_dispatch` / `_execute_action` | 已实现，含会话记忆与确认闭环 |
| 规则意图路由 | `src/agent/chat/router.py` | `route_rule` | 已实现，约 20 个意图，正则/关键词 |
| 上传预检 | `src/agent/chat/preflight.py` | `preflight_file` | 已实现；每次调用重载判颌模型 |
| 会话记忆 | `src/agent/chat/memory.py` | `ChatMemory` | 进程内、按 session_id；无持久化 |
| 专业版管道 | `scripts/agent_pipeline.py` | `AssistantPipeline.answer` | 已实现；**无会话状态、无文件上下文** |
| Agent Router | `src/agent/router/router.py` | `AgentRouter.route` | 已实现；身份/能力/视觉/计划/旁路/Skill/检索七段式 |
| 分类器 | `src/agent/router/classifier.py` | `classify` | 已实现；关键词命中 + 消解表 |
| 调度器 | `src/agent/router/dispatcher.py` | `validate_params` / `run_skill` | 已实现；缺参直接 blocked |
| 计划器 | `src/agent/planner.py` | `build_plan` / `execute_plan` / `save_plan` | **仅 3 个固定模板**，无动态规划 |
| 任务存储 | `src/agent/taskstore.py` | `record_task` / `query_tasks` | 追加式 JSONL；无状态机/版本/事件 |
| Skills | `src/agent/skills/*.py` | 8 个 Skill | 实现完整，但 3 个在对话里不可达 |
| 工具注册表 | `src/agent/tools/registry.py` | `ToolRegistry.call` | 已实现；`timeout_s` 声明但**从未执行** |
| 项目工具 | `src/agent/tools/project_tools.py` | 13 个工具 | 已实现；分割/渲染/报告/质检真实可用 |
| 分割后端 | `src/agent/backends/segmentation.py` | `SegmentationBackend.run` | 已实现；复用 `predict_single`，不重写推理 |
| QC | `src/agent/qc.py` | `run_full_qc` | 已实现；四态真实、口径克制 |
| MCP | `src/agent/mcp_server/server.py` | `build_server` | 11 个**只读**工具；不含分割 |
| RAG | `src/agent/rag/*` | `RagRetriever.search_expanded` | BM25，已实现；无界面知识 |
| 身份 | `src/agent/config/assistant_identity.py` | `identity_text` | 已实现；能力声明超前于实际入口 |
| 能力注册表 | `src/agent/capabilities/registry.py` | `get_capabilities` | 已实现；状态语义有问题（见 9.2） |
| 审计 | `src/agent/io/audit.py` | `AuditLogger` | 已实现，JSONL |
| 前端 | `src/ui/teeth_viewer_web.html` | 4087 行 | 三套聊天 + 手动面板 + QC/任务/MCP 折叠面板 |

### 2.2 两条对话链路

```
【规则版 / 模型版】 POST /agent/chat
  app.py:203 agent_chat
    ├─ 保存上传 → data/processed/agent_uploads/<session>/<rand>/<name>
    ├─ _get_chat_agent(session_id)                    # 每 session 一个 ChatAgent
    └─ ChatAgent.respond(text, file_path, file_name)
         ├─ memory.set_file + preflight_file           # 13~24s，同步
         ├─ pending_action? → y/n 确认 → _execute_action
         ├─ route_rule(text, current_sample, file_path)
         └─ _dispatch → registry.call('run_segmentation', confirm=True)
              └─ SegmentationBackend.run → predict_single → output/<sample>/

【专业版】 POST /agent/v3/chat
  app.py:296 agent_v3_chat
    ├─ 保存上传 → data/processed/agent_uploads/v3/<rand>/<name>
    ├─ with _v3_pipeline_lock:                          # 全程串行
    │    pipeline = _get_v3_pipeline()                  # 首次构造 + 可能加载 4B
    │    out = pipeline.answer(message, confirm, file_path)
    │         └─ AgentRouter.route(query, params={}, confirm, file_path)
    │              ├─ 危险/身份/能力/闲聊/视觉 前置分支
    │              ├─ build_plan(query, root, file_path)     ← 唯一接收 file_path 的地方
    │              │    ├─ needs_input → status=blocked
    │              │    └─ execute_plan → save_plan → record_task
    │              ├─ sample_id 直调旁路
    │              ├─ classify → run_skill(params={})        ← file_path 不在这里
    │              └─ unknown → MCPBridge.search_code → retrieved
    │                   └─ _answer_with_rag → RagRetriever + Qwen2VLClient（可 1~3 分钟）
    └─ 返回一次性 JSON（计划已执行完，无中间进度）
```

关键差异：规则版把"文件"放进 `ChatMemory`，专业版把"文件"放进 `build_plan` 的参数；前者跨轮存活，后者只在这一条 HTTP 请求内有效。

### 2.3 专业版逐段调用链（含行号）

1. `src/server/app.py:308-334`：读取 `request.files["file"]`，校验扩展名与空文件，`secure_filename`，落盘 `data/processed/agent_uploads/v3/<8hex>/<name>`，返回体只带 `uploaded_file`（basename）。
2. `src/server/app.py:343-346`：`with _v3_pipeline_lock:` 包住整个 `pipeline.answer`。
3. `scripts/agent_pipeline.py:96-100`：`self.router.route(query, confirm=confirm, file_path=file_path)`；**没有 params，没有 session_id**。
4. `src/agent/router/router.py:319-321`：`params = dict(params or {})` —— 调用方不给就是空。
5. `src/agent/router/router.py:347-374`：`build_plan(query, root, file_path)`；命中模板才把 `input_path` 写进步骤参数。
6. `src/agent/planner.py:163-241`：`execute_plan` 同步逐步执行；`run_segmentation` 首次 `confirm=False` 返回 `confirmation_required` → 计划 `needs_confirmation` 并返回。
7. `src/agent/router/router.py:383-412`：未命中模板则 `classify` → `run_skill(params)`；`dispatcher.validate_params` 发现 `input_path` 缺失 → `blocked`。
8. `src/agent/router/router.py:414-421`：unknown → `_retrieval_fallback`；随后 `agent_pipeline.py:124-127` 走 RAG。

### 2.4 工具 / Skill / MCP 清单

13 个本地工具：
`list_samples`、`get_sample_info`、`get_metrics`、`get_render_summary`、`detect_jaw`、`explain_fdi`、`search_docs`、`run_quality_control`、`query_task_history`、`run_segmentation`(SAFE)、`render_sample`(SAFE)、`prepare_report`(SAFE)、`export_report`(SAFE)。

8 个 Skill：
`codebase-exploration`、`debugging`、`dental-domain`、`jaw-classification`、`model-training`、`project-onboarding`、`segmentation-quality-check`、`segmentation-workflow`。

MCP 11 个工具（8 个 `readOnlyHint=True`；`run_jaw_classifier` / `prepare_sample_report` / `export_sample_report` 为受限执行）：
`list_project_files`、`search_project_code`、`read_project_file`、`get_file_outline`、`get_git_status`、`get_git_diff`、`read_training_metrics`、`list_model_checkpoints`、`run_jaw_classifier`、`prepare_sample_report`、`export_sample_report`。

**MCP 不暴露分割工具。** `/api/mcp/status` 的"11 工具"与能力注册表的"13 工具"是两套清单，前端没有解释二者关系。

### 2.5 已实现 / 部分实现 / 仅注册未生效

| 级别 | 项目 |
|---|---|
| 已实现且真实可用 | 分割后端、`/segment`、`/segment-enhanced`、QC 四态、`/api/qc`、任务查询、审计日志、判颌、FDI 解释、导出 | 
| 已实现但入口受限 | `run_segmentation`（专业版不可达）、`run_quality_control`（不在计划里）、`render_sample`（需确认 + pyvista 环境）、`query_task_history`（无计划步骤使用） |
| 部分实现 | Planner（模板化）、TaskStore（无状态机）、Capability（状态语义偏差）、身份（正则脆弱）、文件上传（无注册表/无校验） |
| 仅注册未实现 | 动态任务编排、计划版本、暂停/恢复/取消、实时进度、上传后功能推荐、界面地图、任务详情 |

---

## 3. 前端界面地图（真实结构）

### 3.1 面板与入口

| 区域 | DOM id | 行号 | 打开方式 | 真实行为 |
|---|---|---:|---|---|
| 自动/手动切换 | `modeManualBtn` / `modeAutoBtn` | 1330-1331 | 点击 | 切换侧栏布局 |
| 聊天（三模式） | `chatMessagesRule/Vlm/Router` | 1346-1348 | 顶部三个按钮 | 规则版/模型版/专业版 |
| 附件 | `chatAttach` / `chatFileInput` | 1354-1356 | 回形针 | 选中即本地解析并预览，不自动发送 |
| 手动：牙列类型 | `jawType` | 1377 | 下拉 | lower/upper |
| 手动：AI 分割 | `dropZone` / `uploadAndSegment()` | 1401-1421 | 选择文件 + 按钮 | 调 `/segment` |
| 手动：本地查看 | `pathLocal` | 1429-1472 | 路径切换 | 本地解析 / 预处理 / 切割预览 |
| 分割结果 | `serverTeethSection` | 1476-1496 | 分割后显示 | 单牙列表、全部显示、下载 |
| 历史分割记录 | `samplesSection` | 1499-1508 | 折叠 | `/api/samples` |
| 质检报告 QC | `qcBody` / `qcSampleInput` | 1510-1526 | 折叠 + 输入病例 ID | `/api/qc/<id>` |
| 历史任务 | `tasksBody` | 1528-1548 | 折叠 + 筛选 | `/api/tasks` |
| MCP 工具状态 | `mcpBody` | 1550-1565 | 折叠 | `/api/mcp/status` |
| 模型信息 | `statsBody` | 1567-1599 | 折叠 | 顶点/面片/牙齿数/图例 |

### 3.2 显示条件（关键）

```css
/* teeth_viewer_web.html:1094-1100 */
#sidebar.auto-mode .sidebar-header,
#sidebar.auto-mode .sidebar-footer { display: none; }
.sidebar-body.auto-mode > .sidebar-section { display: none !important; }
#autoPanel { display: none; }
.sidebar-body.auto-mode #autoPanel { display: flex; }
```

进入"自动模式"（聊天所在模式）后，**所有 `.sidebar-section` 被强制隐藏**：QC 面板、历史任务、MCP 状态、模型信息、历史分割记录全部不可见。用户在专业版聊天里问"QC 面板在哪""历史任务在哪"，真实答案是"切到手动模式后展开左侧折叠区"，而系统没有任何地图能回答这一点。

### 3.3 四层区分

| 层次 | 现状 |
|---|---|
| 1. 代码里存在的界面 | 12 个面板/区域，见 3.1 |
| 2. 当前页面实际显示的界面 | 自动模式只有聊天；手动模式显示上传与结果，QC/任务/MCP 默认折叠 |
| 3. 用户有权限使用的界面 | 无登录/角色系统，所有本机用户等价；写操作靠 SAFE_ACTION 确认 |
| 4. 当前版本真正可用的功能 | 上传+`/segment` 可用；专业版对话分割不可用；QC/任务/MCP 面板可用但被自动模式隐藏 |

"能力面板"**不存在**：只有聊天欢迎语（`addChatWelcome` 拉 `/api/identity`）与侧栏"模型信息"，没有独立能力页。

### 3.4 上传入口的真实事件顺序

```
选择文件（chatFileInput change, 2781-2794）
  → pendingChatFiles[mode] = file
  → renderChatFileChip
  → await loadLocalMesh(file)          # 主线程解析 OBJ/STL/PLY，全屏 loading overlay
用户点发送（sendChatMessage → sendChatText）
  → 规则/模型版：POST /agent/chat（multipart）
  → 专业版：POST /agent/v3/chat（multipart）
  → 请求结束前 chatBusy=true，输入框与发送按钮禁用
```

### 3.5 前端缺口

1. 无请求超时/AbortController（仅 2066 行的服务器探活有 5s 超时）。
2. 无进度容器；`renderPlanSteps` 只在**响应返回后**渲染，进度文字明确写"步骤完成比例，非耗时进度"（2374-2377）。
3. 无上传结果卡；只追加一行"已接收上传文件：xxx（已通过格式与空文件校验）"（2659-2663）。
4. 无功能推荐；上传成功后没有任何可点击的"牙齿分割/模型检查/QC"按钮。
5. 确认按钮只重发文本（2448-2453），不携带 file/task_id。
6. `renderPlanSteps` 使用 `innerHTML` 拼接 `plan.goal`（即用户原话）与 `s.error`（可能含路径），存在 XSS 风险；且 2418-2419 行 `style` 与 `style2` 写错，计划卡片样式失效。
7. `setChatAgentMode` 切到专业版时 toast 仍显示"已切换到规则版"（2289）。

---

## 4. 七类问题复现

> 复现环境：`D:/RE.0/.venv`（依赖完整），`AssistantPipeline(enable_vlm=False)`，避免 4B 生成长请求。
> 说明：`enable_vlm=False` 只影响"未命中后是否用 4B 合成"，不影响路由、计划、Skill、参数校验与工具调用，因此足以复现 A/B/C/D/F/G。

### 问题 A：身份认知

| 输入 | 期望 | 实测 | 结论 |
|---|---|---|---|
| 你是谁？ | 身份卡 | `completed`，返回身份配置全文 | PASS |
| 你是什么模型？ | 模型名 | `completed`，Qwen3-VL-4B-Instruct（量化） | PASS |
| 你属于哪个项目？ | 身份卡 | `retrieved` → 检索到 `docs/agent/project_map/task_lifecycle.md` | FAIL |
| 你能帮我做什么？ | 能力清单 | `retrieved` → 检索到 `docs/training/data_spec.md` 的"不做什么"章节 | FAIL |

证据（进程内实测）：

```
'你属于哪个项目？' -> retrieved | 【docs/agent/project_map/task_lifecycle.md | 当前可回答（V3.0 §方向四 目标场景对照）】
'你能帮我做什么？' -> retrieved | 【docs/training/data_spec.md | 不做什么】 ### 不做什么 ...
```

根因：

- 身份识别是正则白名单（`router.py:247-251`），只覆盖"什么项目"等固定说法，`哪个项目` 漏网。
- 能力识别是另一组白名单（`router.py:252-257`），`你能帮我做什么` 不匹配 `你能做什么`，于是落到 RAG。
- RAG 语料里没有"身份/能力"文档，BM25 仍会返回最相似的无关片段（"不做什么"），形成"答非所问但看起来有出处"。

影响：身份认知在 V4.3 的 18/18 测试中通过，但测试用的是白名单原句；同义表达一换就退化。这正是任务书 §2.2 所说"不能只靠固定问答样本"的原因。

补充：`identity_text()`（`assistant_identity.py:99-104`）声称"发起分割与渲染"，但专业版当前无法完成一次分割。能力声明超前于入口实现，属于"不真实的能力声明"。

### 问题 B：界面认知

| 输入 | 实测 | 结论 |
|---|---|---|
| 这个面板在哪里？ | `failed skill=codebase-exploration`；文本检索 0 条 | FAIL |
| 能力面板在哪里？ | 同上，0 条 | FAIL（且该面板不存在） |
| 我怎么查看历史任务？ | `retrieved` → 返回 `docs/project_kb/06_faq.md` 的"怎么查看质检结果"（讲的是 get_metrics 工具） | FAIL |
| MCP 状态在哪里？ | `completed`，证据是 `capabilities/registry.py:64`、`mcp_server/server.py:43` | 答成代码位置，不是界面位置 |

根因：

1. 没有任何"界面地图"数据结构（DOM id、入口、显示条件、事件）。
2. 没有 `UI_NAVIGATION` 意图；`这个面板在哪里` 里的"在哪"命中 `codebase-exploration` 的触发词（`skills/codebase_exploration.py:27`），被当成源码检索。
3. RAG 语料只有工程文档，没有 UI 文档。
4. 真实答案还受 CSS 影响（自动模式隐藏全部面板），系统对此一无所知。

### 问题 C：能力询问与执行请求混淆

三条任务书原句全部复现为同一内部错误：

```
'你能帮我分割牙齿吗？' -> blocked skill=segmentation-workflow / 缺少输入：['input_path']
'你会做牙齿分割吗？'   -> blocked skill=segmentation-workflow / 缺少输入：['input_path']
'RE.0 支持自动分割吗？' -> blocked skill=segmentation-workflow / 缺少输入：['input_path']
```

正确对照（能命中能力分支的问法）：

```
'你能分割牙齿吗？' -> completed: 能力【run_segmentation】状态：DEGRADED
                     调用 SegmentationBackend 执行分割
                     写操作工具，执行前需要用户确认
```

根因链：

1. `router.py:252-257` 的能力白名单不含"你能帮我分割"，三条问法都没进能力分支。
2. 进入 `build_plan`：模板要求"分割"且含"检查/质检/结果/质量"之一（`planner.py:83-84`）；三条问法只有"分割"，不命中 → 返回 None。
3. `classify` 命中唯一 Skill `segmentation-workflow`（触发词"分割"，`skills/segmentation_workflow.py:22`）。
4. `run_skill` 的 `params` 来自调用方，而调用方（pipeline）从不传参数 → `validate_params` 报 `input_path` 缺失 → `blocked`。
5. 前端把 `blocked` 直接展示为"缺少输入：['input_path']"。

为什么这是"能力询问"而不是"执行请求"：用户没有给文件、没有说"帮我做"，语义是询问可行性。系统应回答"能，支持 .obj/.stl/.ply，需要你先上传/给路径，我会自动判颌；分割前会请你确认"，而不是抛内部参数错误。

附加问题：能命中能力分支时，返回的是"工具卡"（name/status/description），没有支持格式、前置条件、耗时、会产出什么；`DEGRADED` 的真实含义是"需要确认"，对用户是误导。

### 问题 D：上传文件后执行分割

复现方式：使用**真实存在的** 180225 顶点 / 359917 面片 OBJ（`data/processed/agent_uploads/615f8685.../00OMSZGW_lower.obj`），模拟专业版"上传后说：帮我分割这个文件"。

```
'帮我分割这个文件。' file -> blocked skill=segmentation-workflow
                            缺少输入：['input_path']
```

即：**即使 `file_path` 已经作为参数传进 `AgentRouter.route`，Skill 也拿不到它。**

根因（参数丢失的确切位置）：

| 位置 | 代码 | 行为 |
|---|---|---|
| 1 | `agent_pipeline.py:99` | 只传 `query/confirm/file_path`，没有 `params` |
| 2 | `router.py:319-321` | `params = dict(params or {})` → `{}` |
| 3 | `router.py:347-356` | `file_path` 只交给 `build_plan` |
| 4 | `router.py:394-399` | `AUTO_FILL_KEYS = ("query","symptom")`，**不含 `input_path`** |
| 5 | `dispatcher.py:65-73` | `input_path` 为空 → `blocked`，不进入 Skill |

所以问题不在"Router 没收到文件"，而在"Router 从未把文件写进 Skill 参数"。修复不应改错误文案，而应在"上下文 → 参数"层做统一注入。

计划路径也不是全能：只有查询同时含"分割"和"检查/质检/结果/质量"才生成计划。下列真实说法都不生成计划：

```
'帮我分割这个文件'          -> 无计划 -> Skill -> blocked
'先检查模型完整性'          -> 无计划 -> 未知 -> RAG
'先不要分割，先让我看看模型' -> 无计划 -> Skill -> blocked
'暂停刚才的任务'            -> 无计划 -> 未知 -> RAG
'把刚才的计划改一下'        -> 无计划 -> 未知 -> RAG
```

任务记录佐证：55 条任务中 `run_segmentation` 成功 0 条；12 条 `needs_review` 全部停在"等待确认"（10 条分割、2 条渲染）；36 条 `failed` 中 32 条是 `detect_jaw` 报"网格没有面片"（上传了空壳文件，见风险 11.3），4 条是路径不存在；7 条 `succeeded` 全部是 `report_and_export`。

### 问题 E：单独上传文件

复现结论：PARTIALLY_REPRODUCED（机制与返回内容已复现；未重复触发 4B 长生成）。

进程内实测（专业版，纯文件、无文字）：

```
'' + file -> retrieved
reply: 项目文档暂未收录与该问题直接相关的资料。如涉及 RE.0 具体实现细节，建议换个说法再试；通用概念我可以直接解答。
```

期望：文件接收/校验/保存/会话关联成功后，返回文件卡（名称、大小、类型、判颌、可用操作），进入 `waiting_for_user`，不自动分割。

真实行为链：

1. 前端选择文件即执行 `loadLocalMesh`，在主线程解析网格（`3756-3866`）；大 OBJ 会长时间占满主线程，loading overlay 无法重绘，看起来"卡住"。
2. 用户按发送（空文本 + 附件）→ `sendChatText` 放行（2597-2598）→ `POST /agent/v3/chat`。
3. 后端 `message=""`、`file_path` 有效 → `pipeline.answer("")`。
4. `router.route("")`：身份/能力/闲聊/视觉都不命中；`build_plan("")` 返回 None；`classify("")` 返回 `unknown 空查询`；进入检索回退。
5. `answer` 对 `retrieved` 调 `_answer_with_rag("")`：`RagRetriever.search` 遇到空 token 直接返回 `[]`（`rag/retriever.py:25-27`）。
6. `if self.client is None` 会**加载 4B**（`agent_pipeline.py:249`）。日志证据：08:09:18 开始 `Loading weights: 713`，08:10:27 才返回 200，单次加载 69s。
7. 没有命中片段 → 用身份 system prompt + 空 user 消息生成 → 返回一段与文件无关的话。

日志时间线（`docs/notes/v43_flask.log`）：

```
08:08:45 POST /agent/v3/chat 200
08:09:18 Loading weights 0% ... 713
08:10:27 POST /agent/v3/chat 200          # 69s 权重加载发生在请求内
08:13:25 POST /agent/v3/chat 200          # 距上一次 178s
08:16:27 POST /agent/v3/chat 200          # 距上一次 182s
```

三个叠加因素：

- 专业版纯文件没有专门分支，被当作"空查询"走 RAG；
- RAG 未命中时仍加载/调用 4B（本可先返回"资料未收录"）；
- 前端无超时、`chatBusy` 锁死输入框，用户只能看到"正在思考…"。

对照：规则版对纯文件是**正确**的（`route_rule` 的 `if not raw: file_preflight`，`chat/router.py:140-142`），实测：

```
纯文件 -> intent=file_preflight | 23.7s
"00OMSZGW_lower.obj 这个文件，我判断是下颌（置信度 0.929）...你想让我分割，还是先在右边看看？"
```

但 23.7s 的等待没有任何进度提示，且预检每次重载判颌模型（见 6.3）。

### 问题 F：文件与文字同时发送

结论：PARTIALLY_REPRODUCED。

- 同一请求内，`file_path` 能进入计划：`output/agent/plans/plan_20261105_075256_a24f4a.json` 的 `s1/s2` 均带真实绝对路径，`detect_jaw` 成功。
- 但跨请求没有任何关联：
  - 前端确认按钮只重发文本（`teeth_viewer_web.html:2448-2453`），不带文件；
  - 专业版接口不接收 `session_id`，管道无会话状态；
  - 重复发送同一文件会新建 `<8hex>` 目录，无去重、无 file_id。
- 因此"文件+文字"的效果取决于**是否在同一个 HTTP 请求里**，而不是取决于会话。用户的自然操作（先传后说、先说服后传、确认）都会丢上下文。

未做：并发/竞态压力测试（同一 session 两个请求同时到达）。代码层风险已明确：`_chat_lock`（规则版）与 `_v3_pipeline_lock`（专业版）都是全局锁，不存在同一 session 的并发写保护，只存在"全服务器串行"。

### 问题 G：任务动态调整

复现：

```
'先检查模型完整性'            -> 无计划 -> unknown -> RAG
'先不要分割，先让我看看模型'  -> 无计划 -> Skill(分割) -> blocked
'暂停刚才的任务'              -> 无计划 -> unknown -> RAG
'把刚才的计划改一下'          -> 无计划 -> unknown -> RAG
```

根因不是"模型不会规划"，而是**没有可被修改的任务对象**：

1. `build_plan` 是 3 个 if 模板（`planner.py:82-160`），没有"在已有计划上增删步骤"的入口。
2. 每次请求生成新的 `plan_id`（时间戳+随机），不复用、不续接；`output/agent/plans/` 已有 141 份，同一 goal 反复生成不同 plan。
3. 没有 `task_id` 在前后端之间传递；`/agent/v3/chat` 请求体只有 `message/confirm`。
4. 没有 `task_plan_version`、没有计划前后快照、没有变更原因。
5. 没有 `PAUSED/MODIFYING/CANCELLED` 状态，也没有取消 API；`execute_plan` 是同步 for 循环，运行中无法插入新指令。
6. 已完成步骤不会保留（因为根本没有"同一任务"的概念），每次都从头 `detect_jaw`。

因此任务书 §6.2 的示例（先分割 → 再上传 → 再改计划 → 先别分割）在当前架构下无法表达。

---

## 5. 文件上传 → 分割：完整数据流与丢失点

### 5.1 专业版

| 阶段 | 代码 | 输入 | 输出 | 是否丢失 |
|---|---|---|---|---|
| 浏览器选择文件 | `teeth_viewer_web.html:2781` | File | `pendingChatFiles[router]` | 否 |
| 本地预览 | `loadLocalMesh:3756` | File | three.js geometry | 否（但阻塞主线程） |
| 发送 | `sendChatText:2621-2643` | text + File | multipart | 否 |
| 服务端保存 | `app.py:308-334` | multipart | 绝对路径（局部变量） | **响应只回 basename** |
| 管道调用 | `agent_pipeline.py:99` | query/confirm/file_path | RouteResult | 否（仅本请求） |
| 计划器 | `planner.py:86,114-117` | file_path | step.args.input_path | 仅模板命中时 |
| Skill 调度 | `router.py:394-403` | params={} | blocked | **是（第 1 个丢失点）** |
| 确认重发 | `teeth_viewer_web.html:2450` | 纯文本 | 新请求无 file | **是（第 2 个丢失点）** |
| 分割执行 | `project_tools.py:400` | input_path/jaw/mode/output_dir | manifest+STL+GLB | 计划未传 jaw/mode/output_dir |
| 结果回传 | `agent_pipeline.py:104-109` | plan dict | JSON | 计划已执行完，无中间态 |

计划步骤参数的真实形态（来自 `plan_20261105_075256_a24f4a.json`）：

```json
s1 detect_jaw      args={"input_path": "...case.stl"}          -> succeeded
s2 run_segmentation args={"input_path": "...case.stl"}          -> needs_confirmation
s3 get_metrics      args={}                                     -> pending
s4 get_render_summary args={}                                   -> pending
```

三个次生问题：

1. `s1` 已经算出 jaw，`s2` 的 `jaw` 仍是默认 `auto` → 后端二次判颌（重复耗时，且可能低置信度抛错）。
2. `s2` 没有 `mode`：默认 `auto` → 无同名标注时 `no_cut`，与预检给出的建议无关。
3. `s2` 没有 `output_dir`：默认写入 `output/<sample_id>`；若该目录已存在且非空，`SegmentationBackend` 直接 `FileExistsError`（`backends/segmentation.py:146-151`）。规则版有 `_unique_chat_output_dir` 规避（`chat/agent.py:656-678`），专业版没有。

### 5.2 规则版（对照）

规则版链路是完整的：文件存 `ChatMemory.current_file_path` → `route_rule` 用 `active_file` 生成 `run_segmentation` 参数 → `pending_action` → 用户回 `y` → `_execute_action(confirm=True)` → 工具执行 → `memory.set_sample`。实测"帮我分割这个文件"能正确生成待确认动作，并提示"原结果已存在，本次写入新目录"。

结论：**不需要新造一套执行体系，需要把规则版已验证的"文件上下文 + 确认 + 唯一输出目录"语义上移到共享层，供专业版复用。**

### 5.3 参数丢失的 5 个确切位置

1. `agent_pipeline.py:99`：调用 `route` 时没有 `params`。
2. `router.py:32`：`AUTO_FILL_KEYS` 只有 `query/symptom`。
3. `router.py:347`：`file_path` 只进 `build_plan`，不进 Skill。
4. `teeth_viewer_web.html:2450`：确认只重发文本，不带文件/task_id。
5. `app.py:347`：响应只有 `uploaded_file` basename，没有 `file_id/path/session`，前端即使想带也无从带起。

---

## 6. 单独上传文件后持续加载的原因（分层）

### 6.1 前端层

- 选择文件即 `loadLocalMesh`（`3756`），OBJ 用 `parseObjText` 在主线程逐行解析；180k 顶点量级会阻塞 UI，overlay 动画停帧，视觉上就是"卡死"。
- 聊天请求没有 `AbortController`/超时；`chatBusy` 一旦为 true，发送按钮与输入框一直禁用（`2606-2610`）。
- 400/500 之外的"慢"没有任何中间态；`thinkingText` 只有两种文案（2611-2612）。

### 6.2 服务端层（专业版）

- 纯文件消息被当空查询 → RAG → `self.client` 懒加载 4B（69s）→ 生成（分钟级）。
- `_v3_pipeline_lock` 包住整个 `answer`（`app.py:343`），任何第二个请求都要排队。
- Flask 开发服务器 + 同步执行，没有任务队列；HTTP 连接就是任务生命周期。

### 6.3 服务端层（规则版）

- `preflight_file` 每次调用 `JawClassifier.load()`（`preflight.py:62`），`load()` 没有缓存；实测连续两次分别 13.4s / 13.3s（同一个 180k OBJ）。
- `_chat_lock` 同样是全局锁（`app.py:242`），预检 + 分割期间阻塞所有会话。
- 分割本身 1–3 分钟，前端只有"正在思考…"。

### 6.4 超时层

- `ToolSpec.timeout_s` 在 4 个工具上声明（300/600/300/120），但 `ToolRegistry.call` 从未读取它（`registry.py:56-65`、`105-161`）。
- 只有 `render` 子进程有 600s 超时；分割、报告、导出都没有。
- HTTP 客户端 `HttpVLMClient` 有 180s，但进程内 `Qwen2VLClient.generate` 没有超时。

### 6.5 结论

"一直转圈"不是单点 bug，而是四层同时缺失：前端无超时/无进度、服务端同步执行、模型加载在请求内、工具无超时。任何一层单独修都不够。

---

## 7. 为什么上传牙颌模型后没有牙齿分割入口

1. **前端没有"上传结果卡"组件。** 上传成功后只追加一行文本（`app.py:347` → `teeth_viewer_web.html:2659-2663`），没有按钮、没有 `available_actions`。
2. **后端没有返回可用操作。** `/agent/v3/chat` 的响应字段是 `status/steps/evidence/plan/reply/...`，没有 `file`、没有 `available_actions`、没有 `feature_id`。
3. **能力注册表没有参与对话。** `capabilities/registry.py` 只在身份/能力接口与 `_route_capability` 使用，上传流程完全不查它。
4. **没有功能注册表。** 没有"文件类型 + 校验结果 + 权限 + 工具状态 → 可用功能"的映射，前端无法安全地渲染按钮（也避免了装饰性按钮，但代价是核心入口消失）。
5. **自动模式隐藏了手动分割入口。** 即使用户想退回手动面板，`auto-mode` CSS 把它全部隐藏，必须先切"手动"。

结果：用户上传后唯一能做的是"猜一句自然语言"，而那句自然语言恰好会 `blocked`（问题 D）。

---

## 8. 为什么现有任务系统不能动态调整

| 任务书要求 | 现状 | 差距 |
|---|---|---|
| 任务状态机（CREATED/WAITING_FOR_INPUT/READY/PLANNING/WAITING_FOR_CONFIRMATION/RUNNING/PAUSED/MODIFYING/COMPLETED/FAILED/CANCELLED） | 只有 `pending/needs_input/running/completed/failed/needs_confirmation`（计划）+ `succeeded/failed/needs_review/pending`（任务） | 缺 5 个状态；无转移条件表 |
| 每次状态变化记录 previous/current/timestamp/reason/event | 只在计划结束后写一条 `tasks.jsonl` | 无事件流、无时间戳、无原因 |
| 计划版本 +1、保存前后计划 | 无 `plan_version` 字段 | 完全缺失 |
| 执行中修改（未开始可调、可暂停、不可中断要等安全点） | `execute_plan` 同步 for 循环，无插队入口 | 无法在执行中接收新指令 |
| 已完成步骤保留、不重复执行 | 每次请求新建 plan，从 `detect_jaw` 重跑 | 无任务身份，谈不上保留 |
| 并发控制与重复事件保护 | 全局锁串行；无幂等键 | 有串行、无幂等 |
| 确认闭环 | 确认按钮重发文本 → 新 plan → 丢文件 | 断链 |

`TaskPlan` 只是一次执行的记录结构，不是可寻址、可恢复、可修改的任务对象。

---

## 9. 现有能力与缺失能力

### 9.1 功能注册表（草案，供阶段六落地）

| feature_id | 名称 | 前端入口 | API/工具 | 真实状态 | 说明 |
|---|---|---|---|---|---|
| `tooth_segmentation` | 牙齿分割 | 手动"进行牙齿分割"；规则版聊天 | `/segment`、`run_segmentation` | AVAILABLE（入口受限） | 后端真实可用；专业版对话不可达 |
| `model_integrity_check` | 模型完整性检查 | 无 | `qc.run_input_qc`（未注册为工具） | NOT_IMPLEMENTED | 只有 QC 内部函数，未暴露 |
| `jaw_detection` | 颌位识别 | 无独立入口 | `detect_jaw` | DEGRADED | 工具可用，结果不回填分割步骤 |
| `segmentation_qc` | 分割质量检查 | QC 面板；`/api/qc` | `run_quality_control` | AVAILABLE | 四态真实；计划未使用 |
| `render_overview` | 三视图/渲染 | 结果卡按钮（仅完成时） | `render_sample`/`prepare_report` | DEGRADED | 需确认 + pyvista 环境 |
| `export_report` | 报告导出 | 无直接按钮 | `export_report` | AVAILABLE | 计划模板可触发 |
| `task_history` | 历史任务 | 折叠面板 | `/api/tasks` | DEGRADED | 只记录计划任务；无详情/状态机 |
| `mcp_status` | MCP 状态 | 折叠面板 | `/api/mcp/status` | DEGRADED | 依赖 `mcp` 包；自动模式隐藏 |
| `file_upload` | 文件上传 | 回形针/拖拽 | `/agent/chat`、`/agent/v3/chat` | DEGRADED | 无 file_id/会话关联/网格校验 |
| `chat_segmentation` | 对话式分割 | 专业版聊天 | `/agent/v3/chat` | UNAVAILABLE | 参数链路断裂 |
| `progress_feedback` | 实时进度 | 无 | 无 SSE/WS | NOT_IMPLEMENTED | 无事件、无任务查询 |
| `dynamic_replan` | 动态任务调整 | 无 | 无 | NOT_IMPLEMENTED | 固定模板 |
| `ui_navigation` | 界面导航问答 | 聊天 | 无界面地图 | NOT_IMPLEMENTED | 答成代码检索 |
| `capability_qa` | 能力问答 | 聊天 | `/api/identity` | DEGRADED | 正则脆弱、回答不含条件 |

### 9.2 能力状态语义问题

- `capabilities/registry.py:34-35`：所有 SAFE_ACTION 工具一律标 `DEGRADED`，理由只是"需要确认"。这把"权限流程"误读成"能力降级"，导致"分割能力 DEGRADED"这种对用户无意义的结论。
- `capabilities/registry.py:48-61`：所有 Skill 一律 `AVAILABLE`，没有检查其必需参数是否可达。`segmentation-workflow` 在专业版对话里 100% blocked，却显示 AVAILABLE，违反任务书 §3.3"不能将仅有代码入口、但没有真实执行能力的功能标记为 AVAILABLE"。
- `_local_tools` 每次调用都新建 `ProjectToolbox`，`/api/identity` 里 `get_capabilities` 被调用两次（一次取明细、一次取摘要），存在重复初始化。

---

## 10. 测试与验收现状：为什么 12/12 与 0 次成功可以并存

`evals/v4_stage9/e2e_frontend.py` 的 E3：

```python
# 3 真实分割任务（缺参 → 诚实 blocked；完整参数路径由计划器覆盖）
record("E3", "分割任务缺参提示", r.get("status") == "blocked"
       and bool(plan.get("missing_inputs")), ...)
```

即：**"缺少 input_path 被 blocked"被定义为通过。** 验收套件没有一条"上传文件 → 确认 → run_segmentation 成功 → manifest → QC → 3D 加载"的闭环用例。

`evals/v42_stage6/http_e2e.py` 的 U5：

```python
# U5 上传后缺参消解（上传了文件 → 不再缺 input_path，直接进入执行/确认）
record("U5", ..., r.get("code") == 0 and not plan.get("missing_inputs"), ...)
```

只断言"计划里不缺参数"，不断言"真的执行了"。且 U1 用 `b"solid v42\nendsolid v42\n"` 这种**无面片**的伪 OBJ 只验证上传成功，直接导致后续 `detect_jaw` 报"网格没有面片"。

E9/E10 只测"渲染等待确认"和"未确认不执行"，没有测"确认后按 task_id 继续执行"。

测试基础设施也不标准：三套解释器都没有 `pytest`，测试是 `python tests/xxx.py` 的脚本；没有 CI 入口。

结论：现有测试度量的是"回答是否诚实"，不是"业务是否闭环"。这与任务书 §12.4 的要求正好相反。

---

## 11. 风险分析

### 11.1 P0（阻断核心业务）

1. 专业版对话分割 0 成功率（参数链路 + 确认丢文件 + 输出目录冲突）。
2. 纯文件消息触发 RAG/4B，分钟级无响应，前端无超时。
3. `mcp` 未声明依赖；用全局 Python 启动时整条专业版 500。
4. 工具 `timeout_s` 不生效；分割/渲染可能无限挂起。
5. 无任务身份，无法恢复/取消/审计执行过程。

### 11.2 P1（严重体验/正确性）

6. 每次上传预检重载判颌模型（13s+），全局锁串行。
7. 自动模式隐藏 QC/任务/MCP 面板，用户找不到入口。
8. 能力状态语义失真（SAFE_ACTION→DEGRADED，Skill 全 AVAILABLE）。
9. 计划不传 jaw/mode/output_dir，重复判颌 + 覆盖冲突 + 精度口径漂移。
10. 计划里的"质量检查"是 `get_metrics`，不是四态 QC；`run_quality_control` 未接入。
11. 上传只校验扩展名与非空，不校验网格可解析/面片数；坏文件把失败推迟到执行阶段。

### 11.3 P2（安全/卫生）

12. `renderPlanSteps`/`appendRouterReply` 用 `innerHTML` 拼接用户原话（plan.goal）与错误信息，存在 XSS。
13. `_chat_agents` 无上限、无 TTL；`_v3_pipeline` 单例无健康检查。
14. 两个上传目录结构并存（`agent_uploads/<session>/<rand>` 与 `agent_uploads/v3/<rand>`），无清理策略。
15. `requirements.txt` 与真实运行环境脱节（mcp、pyvista、transformers 均未声明）。
16. 计划卡片 `style2=` 写法错误，样式失效。

---

## 12. 架构修改建议（不含代码）

### 12.1 目标架构：五个新增的"薄层"，不推翻 V4.3

```
┌─────────────────────────────────────────────────────────────┐
│ 前端：上传卡 / 计划卡 / 进度卡 / 任务详情 / 功能按钮          │
│  - 所有按钮携带 file_id / task_id，不携带裸路径               │
└───────────────▲─────────────────────────────────────────────┘
                │ SSE: /api/tasks/<id>/events
┌───────────────┴─────────────────────────────────────────────┐
│ API 层（app.py）                                             │
│  POST /agent/chat  → 立即返回 {task_id | reply, file_id}      │
│  POST /api/tasks/<id>/confirm | cancel | modify              │
│  GET  /api/tasks/<id> | /events                              │
└───────────────▲─────────────────────────────────────────────┘
                │
┌───────────────┴─────────────────────────────────────────────┐
│ 新增薄层                                                      │
│  1) FileContextStore   文件注册表（file_id→真实路径/校验/会话）│
│  2) ConversationStore  conversation_id→file_ids/task_ids      │
│  3) TaskStore v2       状态机 + plan_version + events.jsonl   │
│  4) Executor           后台线程/队列，与 HTTP 解耦             │
│  5) FeatureRegistry    功能→入口→工具→状态→可用条件            │
│     + UIMap            面板/按钮/显示条件（供 UI_NAVIGATION）   │
└───────────────▲─────────────────────────────────────────────┘
                │
┌───────────────┴─────────────────────────────────────────────┐
│ 复用现有：AgentRouter / Planner / Skills / ToolRegistry /     │
│          SegmentationBackend / QC / AuditLogger / RAG / MCP   │
└─────────────────────────────────────────────────────────────┘
```

原则：**不改推理与分割核心，只补"上下文—任务—事件"三件事。**

### 12.2 分阶段落地（对齐任务书阶段三~八）

**阶段三（P0，先打通链路）**

1. 新增 `FileContext`：上传成功后写入 `file_id / original_filename / actual_storage_path / type / size / sha256 / conversation_id / validation_status / available_actions`；响应返回 `file_id` 与 `file_name`，**不返回可由前端拼路径的裸名**。
2. `AssistantPipeline.answer(query, conversation_id, file_ids, task_id, confirm)`；在进入 `route` 前，把 `file_ids` 解析为 `params={"input_path": ...}`，与 `AUTO_FILL_KEYS` 分离（文件参数不允许模型猜）。
3. `/agent/v3/chat` 必须接收 `session_id`；与规则版共用同一个 `conversation_id` 语义。
4. 纯文件消息在路由前短路：`FILE_UPLOAD` → 返回文件卡 + `available_actions`，状态 `WAITING_FOR_USER`。绝不进入 RAG/4B。
5. 依赖自检：启动时检查 `flask/mcp/torch/pydantic`，缺失即 fail-fast 并打印应使用的解释器；`mcp` 写入 requirements 或改为可选导入（`router/__init__.py` 不应因 MCP 不可用而整体不可导入）。

**阶段四（P0，任务化）**

6. `TaskStore v2`：`task_id` 持久化；状态机（至少 CREATED/WAITING_FOR_INPUT/READY/PLANNING/WAITING_FOR_CONFIRMATION/RUNNING/PAUSED/COMPLETED/FAILED/CANCELLED）；每次转移写 `events.jsonl`（previous/current/timestamp/reason/event_id）。
7. `plan_version` + 计划快照；修改计划只允许在"未开始/安全点"，已完成步骤保留。
8. 确认按 `task_id` 续跑，不再重发文本；幂等键防重复确认。
9. `Executor`：`POST` 只创建任务并返回 `task_id`；执行在后台；`GET /api/tasks/<id>` 可轮询；`GET /events` 用 SSE 推送真实事件。

**阶段五（P0/P1，业务闭环）**

10. 计划器补齐参数流：`detect_jaw` 结果写入 `run_segmentation.jaw`；`mode` 来自预检；`output_dir` 冲突时自动新建唯一目录；`segment_and_check` 增加 `run_quality_control` 步骤；增加 `model_integrity_check`（复用 `qc.run_input_qc`）。
11. 上传后由 `FeatureRegistry` 生成按钮：牙齿分割 / 模型检查 / QC / 颌位识别；每个按钮的 `enabled` 由"文件校验 + 工具状态 + 权限"计算，未实现功能不渲染。
12. 前端：上传卡、功能按钮、计划卡（带版本/步骤状态）、进度卡（SSE）、结果卡、任务详情；按钮与聊天共用同一个 `task_id/file_id`。

**阶段六（P1，认知）**

13. `FeatureRegistry`（JSON/YAML）+ `UIMap`（面板、DOM id、显示条件、事件、权限）作为**数据文件**，由 `UI_NAVIGATION` 意图直接读取；界面变更时同步更新，不靠模型猜。
14. 能力回答改为"能力 + 支持格式 + 前置条件 + 产物 + 限制"，而不是工具卡；`DEGRADED` 仅用于"真实降级"，"需确认"单独用 `requires_confirmation` 表达。
15. 身份/能力识别从"正则白名单"改为"白名单 + 语义兜底"：先规则，规则未命中再交给小型分类器/关键词打分；不得直接落 RAG。

**阶段七（验收口径修订，必须做）**

16. 删除"blocked 即通过"的断言；新增唯一核心用例：
    `上传合法 OBJ → 文件卡 → 计划 v1 → 确认 → RUNNING 事件 → manifest 14 颗 → QC PASS/WARNING → 3D 加载成功`。
17. 新增能力询问断言：三条问法必须 `status != blocked` 且不产生任何 tool call。
18. 新增纯文件断言：≤3s 返回文件卡，且不触发 RAG/4B。
19. 新增确认断链断言：确认请求必须携带 `task_id`，执行后 `tasks.jsonl` 出现 `run_segmentation=succeeded`。
20. 浏览器级验收必须保留截图与操作日志；HTTP 测试不得冒充浏览器验收。

### 12.3 不建议做的事

- 不要重写分割/推理/后处理；它们已被验证可用。
- 不要用"更好的 Prompt"替代参数注入与任务状态；问题在代码层。
- 不要给前端加没有后端行为的装饰按钮。
- 不要为通过测试而删除 `blocked` 语义；`blocked` 应保留给"确实缺关键参数"，但要由系统先尝试从上下文补齐。
- 不要把 MCP 的 11 个工具（8 只读 + 3 受限执行）说成"能执行分割"——其中没有分割工具。

### 12.4 建议保留的既有设计

- `ToolRegistry` 的 READ/SAFE_ACTION/DANGEROUS 与审计；
- `SegmentationBackend` 复用 `predict_single` 的做法；
- QC 的四态与"PASS ≠ 医学正确"的声明；
- `AssistantPipeline` 对 `status` 的诚实映射；
- 规则版的 `pending_action` + 唯一输出目录逻辑（上移复用，不重写）。

---

## 13. 结论与待确认事项

### 13.1 结论

1. V4.3 的"身份/能力/意图"是**表层补丁**：命中白名单时表现良好，同义表达即退化。
2. V4.2 的"文件上传"只完成了"存盘"，没有完成"上下文"：没有 file_id、没有会话关联、没有参数注入。
3. V3.0 的"任务计划"是**一次性执行脚本**，不是可寻址、可恢复、可修改的任务系统。
4. 因此任务书要求的"上传 → 计划 → 确认 → 分割 → QC → 3D"在当前代码中**不可能端到端成立**，与模型能力无关。
5. 修复重点应放在"上下文层 + 任务层 + 事件层"，而不是继续扩意图白名单。

### 13.2 需要人工确认的事项

1. 是否批准按 12.2 的阶段三~五实施（新增 FileContext/TaskStore v2/Executor/FeatureRegistry）。
2. 真实分割验收使用哪一份授权数据（建议用 `00OMSZGW_lower.obj`，输出写入新的唯一目录，不覆盖 `output/00OMSZGW`）。
3. 是否允许在阶段七启动浏览器自动化（Playwright/浏览器控制）并保留截图。
4. 专业版是否保留"规则版/模型版/专业版"三入口，还是收敛为"专业版 + 内部回退"（当前三套上下文语义是主要复杂度来源）。
5. `mcp` 依赖的处置方式：写入主环境依赖，还是改为可选导入（建议后者 + 启动自检）。

---

## 附录 A：复现命令与原始输出

### A.1 身份/能力/界面/执行（进程内，不触发 4B）

```bash
cd /d/RE.0
D:/RE.0/.venv/Scripts/python.exe - <<'PY'
import sys
sys.path.insert(0,'D:/RE.0'); sys.path.insert(0,'D:/RE.0/src')
from scripts.agent_pipeline import AssistantPipeline
pipe = AssistantPipeline(enable_vlm=False)
for q in ["你是谁","你属于哪个项目？","你能帮我做什么？",
          "你能帮我分割牙齿吗？","你会做牙齿分割吗？","RE.0 支持自动分割吗？",
          "这个面板在哪里？","能力面板在哪里？","我怎么查看历史任务？","MCP 状态在哪里？"]:
    out = pipe.answer(q)
    print(q, '->', out['status'], '|', (out.get('reply') or '')[:120])
PY
```

关键输出：

```
你属于哪个项目？ -> retrieved | 【docs/agent/project_map/task_lifecycle.md ...
你能帮我做什么？ -> retrieved | 【docs/training/data_spec.md | 不做什么】...
你能帮我分割牙齿吗？ -> blocked | 缺少输入：['input_path']
你会做牙齿分割吗？ -> blocked | 缺少输入：['input_path']
RE.0 支持自动分割吗？ -> blocked | 缺少输入：['input_path']
这个面板在哪里？ -> failed skill=codebase-exploration | 文本检索 0 条
能力面板在哪里？ -> failed skill=codebase-exploration | 文本检索 0 条
我怎么查看历史任务？ -> retrieved | docs/project_kb/06_faq.md（讲 get_metrics）
MCP 状态在哪里？ -> completed | 证据 src/agent/capabilities/registry.py:64
```

### A.2 上传后执行分割（真实文件）

```bash
D:/RE.0/.venv/Scripts/python.exe - <<'PY'
import sys
sys.path.insert(0,'D:/RE.0'); sys.path.insert(0,'D:/RE.0/src')
from scripts.agent_pipeline import AssistantPipeline
p='data/processed/agent_uploads/615f8685-eceb-4fc2-82b7-0827b80a5202/c97fd18f/00OMSZGW_lower.obj'
pipe=AssistantPipeline(enable_vlm=False)
print(pipe.answer("帮我分割这个文件。", file_path=p)['reply'])
print(pipe.answer("", file_path=p)['reply'])
PY
```

输出：

```
[router] blocked skill=segmentation-workflow（恢复建议 1 条）
  缺少输入：['input_path']

项目文档暂未收录与该问题直接相关的资料。...
```

### A.3 确认重发丢文件（纯函数）

```
有文件: ('segment_and_check', 'pending', [])
无文件: ('segment_and_check', 'needs_input', ['input_path（待分割网格文件路径...）'])
```

### A.4 预检重复加载模型

```
call1: 13.4s jaw=lower conf=0.929349
call2: 13.3s jaw=lower conf=0.929349
```

### A.5 当前服务 500

```bash
curl -s -X POST http://127.0.0.1:8000/agent/v3/chat \
  -H "Content-Type: application/json" --data-binary '{"message":"你是谁"}'
# {"code":1,"msg":"V3 管道失败: No module named 'mcp'"}
```

### A.6 任务记录统计

```
tasks 55 Counter({'failed': 36, 'needs_review': 12, 'succeeded': 7})
tasks with run_segmentation succeeded: 0
plans 141
```

---

## 附录 B：关键证据文件

| 文件 | 用途 |
|---|---|
| `output/agent/plans/plan_20261105_075256_a24f4a.json` | 文件已进入计划、`run_segmentation` 停在 needs_confirmation |
| `output/agent/plans/plan_20261105_075256_6e1044.json` | 伪 OBJ 导致 `detect_jaw` 报"网格没有面片" |
| `output/agent/tasks.jsonl` | 55 条任务、0 条分割成功 |
| `docs/notes/v43_flask.log` | 69s 权重加载、178–182s 响应间隔 |
| `data/processed/agent_uploads/v3/<8hex>/` | 专业版上传落盘，无注册表 |
| `data/processed/agent_uploads/<session>/<rand>/` | 规则版上传落盘，另一种结构 |
| `output/00OMSZGW/manifest.json` | 真实成功产物（14 颗、lower、no_cut） |
| `evals/v4_stage9/e2e_frontend.py:69-74` | "blocked 即通过"的验收口径 |
| `evals/v42_stage6/http_e2e.py:100-108` | U5 只断言"不缺参数" |

---

## 附录 C：术语

- **规则版**：`/agent/chat`，`ChatAgent` + `route_rule`，有会话记忆与确认。
- **专业版**：`/agent/v3/chat`，`AssistantPipeline` + `AgentRouter`，有 Skills/计划/QC，无会话状态。
- **计划（plan）**：`TaskPlan`，一次请求内生成的步骤序列。
- **任务（task）**：`tasks.jsonl` 中的一条记录，由计划结束后写入；当前不可寻址。
- **SAFE_ACTION**：写操作权限级别，需 `confirm=True`。
- **blocked**：Skill 参数校验失败，未执行任何工具。

---

*本报告为只读审计产物，未修改任何业务代码。下一步需人工审查并批准阶段三的实施范围。*
