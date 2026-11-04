# RE.0 前端能力审计（V4.1 第一步，只读）

> 审计时间：2026-11-05 06:55 ｜ 基准 commit：`9610301` ｜ 方法：真实代码路径核对，不凭文件名判断

## 1. 前端技术栈与结构

| 项 | 事实 |
|---|---|
| 技术栈 | **单文件原生 HTML+JS+CSS**：`src/ui/teeth_viewer_web.html`（3687 行）；Three.js 3D 查看器 |
| 路由/页面 | 无前端路由；单页多折叠面板（3D 视口 + 侧栏控制区 + 双聊天区） |
| 聊天界面 | **已有**：双模式聊天（"规则版"/"模型版"按钮，`chatAgentMode`），文件上传（回形针）、打字指示、引用渲染（`.chat-citations`）、图片渲染、y/n 确认按钮（`sendChatChoice`）、分割后自动加载 3D 视口 |
| 服务连接 | `serverBase` 可配置远端；fetch 调用清单见 §2 |

## 2. 已连接的后端 API（前端 fetch 实证）

`/agent/chat`（L2299）、`/agent/vlm/status`、`/segment`（L2511）、`/segment-enhanced`（L2911）、`/api/samples`（L2563）、`/api/teeth/<name>`（L2599）、`/api/download-to-desktop`、`/api/download-all-to-desktop`、`/preprocess-view`、`/cut-preview`。

## 3. 后端 Agent 能力现状（V3.0 收官后）

`src/server/app.py` 的 `/agent/chat`（L190）连接 **ChatAgent**（`src/agent/chat/agent.py`，规则/VLM 双模，意图分发约 20 种，`ChatReply` 含 text/intent/tool_calls/citations/pending_action/sample_name/images）。**该通道不含 V3.0 管道**（AgentRouter 权限拦截/planner/QC/taskstore/search_expanded）——V3.0 管道目前唯一入口是 `scripts/agent_pipeline.py`（CLI/REPL）。

## 4. 功能映射表（五态）

| 功能 | 后端 | 前端 | 状态 | 证据 |
|---|---|---|---|---|
| 专业问答 | ChatAgent + 4B（RAG 合成在 pipeline，不在 ChatAgent） | 聊天 UI 完整 | **CONNECTED**（缺 V3.0 增强检索与来源约束） | app.py:190 / html:2299 |
| 项目知识检索 | `search_docs`/`search_expanded`（BM25 421 文档） | citations 渲染已有 | **CONNECTED**（旧通道检索为旧版，无 project_map） | retriever.py / html:2138 |
| 样本查询 | list_samples / get_sample_info / `/api/samples` | 侧栏样本列表 + 3D 加载 | **VERIFIED** | html:2563 |
| 上下颌识别 | detect_jaw / JawClassifier | 聊天判颌 + 上传预检（file_preflight） | **CONNECTED** | agent.py:215 |
| 牙齿分割 | run_segmentation（SAFE_ACTION） | `/segment` 表单 + 聊天 + 3D 自动加载 | **VERIFIED** | html:2511 |
| 多步骤任务规划 | `planner.py`（TaskPlan 3 模板） | **无** | **BACKEND_ONLY** | planner.py |
| 任务执行状态展示 | execute_plan 步骤状态机 | **无**（旧聊天仅 tool_calls 名单） | **BACKEND_ONLY** | planner.py:execute_plan |
| 程序化质检 QC | `qc.py` 四类四态 + run_quality_control | **无** | **BACKEND_ONLY** | qc.py |
| 历史任务查询 | taskstore + query_task_history | **无** | **BACKEND_ONLY** | taskstore.py |
| Skills | SkillRegistry 8 个 | 无独立展示（聊天内隐式触发） | **BACKEND_ONLY** | skills/ |
| MCP | mcp_server 11 工具 | 无（对外协议，非前端职责） | **BACKEND_ONLY**（展示层 P1） | mcp_server/ |
| 危险操作保护 | 权限拦截（解释性拒绝）+ 确认流 | y/n 确认已有（旧通道）；V3.0 话术未接 | **CONNECTED**（部分） | router.py / html:2387 |
| 视觉能力边界 | F3 视觉声明 | **无** | **BACKEND_ONLY** | router.py |
| 3D 模型查看 | `/api/teeth` + output 静态服务 | Three.js 查看器 | **VERIFIED** | html:2599 |
| 训练指标 | read_training_metrics（MCP） | 无 | **BACKEND_ONLY** | mcp_server/server.py:165 |
| QC×任务关联 | qc + taskstore | 无 | **BACKEND_ONLY** | qc.py/taskstore.py |

统计：VERIFIED 3 / CONNECTED 4 / BACKEND_ONLY 9 / UI_ONLY 0 / NOT_IMPLEMENTED 0。

## 5. 关键问题清单

- **P-1（架构）**：前端聊天走旧 ChatAgent，V3.0 管道（Router/Planner/QC/TaskStore）对前端不可达 → 9 项 BACKEND_ONLY 的根因；
- **P-2**：旧通道 `/agent/chat` 的检索为旧版（无 project_map 知识地图、无同义词扩展）；
- **P-3**：管道无会话确认状态（needs_confirmation 后用户"确认"无法续跑）——需 confirm 透传；
- **P-4**：QC 四态/计划步骤/任务列表需要结构化 API（现有 /agent/chat 返回 ChatReply 结构，不含 plan/qc）。

## 6. 实施计划（P0 优先级）

| 步骤 | 内容 | 文件 |
|---|---|---|
| A | `AssistantPipeline.answer` 增加 `confirm` 透传 + 结构化输出（plan/qc/status/evidence） | scripts/agent_pipeline.py |
| B | app.py 新增 `POST /agent/v3/chat`（管道模式，agent_mode="router"）+ `GET /api/qc/<sample>` + `GET /api/tasks` | src/server/app.py |
| C | 前端：聊天加"专业版"第三模式；渲染计划步骤状态/QC 四态/status 徽章；确认按钮接 confirm | teeth_viewer_web.html |
| D | QC 面板 + 历史任务面板（侧栏折叠区，fetch /api/qc、/api/tasks） | teeth_viewer_web.html |
| E | 真实端到端验收 12 场景（V4.1 §六） | research/agent_upgrade_v4/frontend_e2e_report.md |

验收截图说明：本环境未安装浏览器自动化依赖（任务书 §十.8 禁擅自装大量依赖）；e2e 以**真实 HTTP 交互记录 + 前端渲染代码路径 + 服务端日志**为证据，截图项如实标记。

## 7. 接口/状态一致性预判

- 状态命名：管道 blocked ≠ HTTP 400——统一映射 {completed, needs_confirmation, blocked, failed, retrieved, ambiguous} → 前端徽章色系；
- QC 四态直接透传 qc.py 原值（不二次加工，杜绝 WARNING 显示成 PASS）；
- 计划步骤状态透传 planner 原值（pending/running/succeeded/failed/skipped/needs_confirmation）。
