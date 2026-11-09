# RE.0 V5.0 阶段 0 — V4 模块清单（Module Inventory）

- 审计基线：`9eda6dc56bc031f99a80a33514e5631cd969228f`（`docs: V4.3.1 正式结项报告`）
- 审计方式：**只读**。逐个打开源码并核对行号，未按文件名推断职责。
- 版本库规模：310 个受版本控制文件，其中 162 个 `.py`。
- 证据标记（沿用 V5.0 计划书 §11）：
  - `VERIFIED(代码)` = 本次逐行打开源码确认；
  - `VERIFIED(运行)` = V4.3.1 结项材料中有真实运行证据，已注明出处；
  - `IMPLEMENTED` = 代码存在但本次未运行验证（阶段 0 只读约束）；
  - `BLOCKED` = 受阶段 0 约束不执行；
  - `NOT_IMPLEMENTED` = 仓库中不存在。
- 处置建议取值：**保留 / 扩展 / 拆分 / 新增 / 废弃**。
- 模块总数：**M01~M25，共 25 个**（第二轮复核更正第一轮主报告误写的「26 个」）。

> **第二轮复核修订（2026-11-05）**：按 `phase0_review_report.md` §3 修改清单修正 M17/M18/M20 对 VLM 路由的遗漏、§4 审计日志路径、§6 未跟踪文件计数。原有正确结论保留。

---

## 0. 目录实况（纠正计划书中的隐含假设）

| 路径 | 实际内容 | 证据 |
|---|---|---|
| `api/` | **空目录**（0 文件） | `ls -la api/` |
| `frontend/` | **空目录**（0 文件） | `ls -la frontend/` |
| `configs/` | **空目录**（0 文件） | `ls -la configs/` |
| `src/server/app.py` | 全部 HTTP API，1333 行单文件 Flask 应用 | `app.py:49` `app = Flask(...)`；路由见 M22 |
| `src/ui/teeth_viewer_web.html` | 全部前端，4478 行单文件（HTML+CSS+ES Module） | `teeth_viewer_web.html:1764` importmap |
| `src/agent/` | Agent / 工具 / 存储 / 检索 / VLM 全部逻辑 | 92 个 `.py` 中的大部分 |

> 结论：V4 不是「前端层 + API 层 + Agent 层」三层分离部署，而是 **一个 Flask 进程 + 一个单文件 HTML + 一套 Python Agent 包**。V5 的七层架构是逻辑分层，落地时必须先解决物理边界问题（见 `v5_technical_debt.md` TD-15）。

---

## 1. 十大必查子系统

### M01 — V4.3.1 最终代码基线

| 项 | 内容 |
|---|---|
| 真实位置 | Git 仓库 `D:\RE.0`，HEAD `9eda6dc56bc031f99a80a33514e5631cd969228f` |
| 代码证据 | `git log -1` → `2026-11-05 13:39:05 +0800 docs: V4.3.1 正式结项报告`；`git cat-file -t 9eda6dc...` → `commit` |
| 权威材料 | `research/agent_upgrade_v431/final_report.md`（结项报告）、`test_report.md`、`known_issues.md`、`v4_acceptance_checklist.md`、`restart_recovery_report.md`、`browser_e2e_report.md` |
| 已验证能力 | 312/312 单元回归、HTTP 真实闭环 14/14、浏览器 10 步、重启恢复（单进程）、并发专项（`final_report.md:145-155`） |
| 证据等级 | `VERIFIED(代码)` + `VERIFIED(运行)` |
| V5 处置 | **保留**（作为回归基线，禁止破坏）；建议阶段 1 前打 tag |

### M02 — AgentRouter（意图路由门面）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/router/router.py`，509 行 |
| 关键符号 | `RouteResult`（:35）、`AgentRouter`（:92）、`route()`（:358） |
| 代码证据 | 硬编码正则意图：`_IDENTITY_PATTERNS`（:260-264）、`_CAPABILITY_PATTERNS`（:265-270）、`_GENERAL_PATTERNS`（:271-272）；危险意图规则表 `_PERMISSION_RULES`（:180-197）；视觉边界 `_VISUAL_PATTERNS`（:198-200）；能力询问判定 `_looks_like_capability_question()`（:338-356） |
| 路由顺序 | 危险意图拦截(:373) → 身份/能力/闲聊(:379-388) → 视觉边界(:391) → `build_plan` 模板(:396-457) → sample_id 直调旁路(:461-464) → Skill 分类(:466) → 只读检索回退(:502-509) |
| 文件上下文注入 | `route():366-369`，`file_path → params["input_path"]`，注释写明「唯一注入点」 |
| 确认语义 | :412-436 `defer_plan=True` 时把含写操作的计划交给 `TaskService`；:437-454 同步执行路径 |
| 实际性质 | **本模块本身是纯规则/正则路由，不调用 LLM 做意图理解**。`scripts/agent_pipeline.py:115-117` 直接 `router.route(...)`。**注意（第二轮补充）**：这不代表全系统无 LLM 路由——`/agent/chat` 的 `vlm` 模式由 `app.py:224-230` 装配 `VLMRouter`，见 M17/M20 |
| 证据等级 | `VERIFIED(代码)`；行为 `VERIFIED(运行)`（`test_agent_router` 29/29、`test_intent_routing` 17/17） |
| V5 处置 | **保留 + 扩展**。保留为「确定性安全前置 + 快路径」；在其之上**新增** Goal Understanding / Context Manager，不原地重写（计划书 §15.5） |

### M03 — 分类器与调度器 / Skills 层

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/router/classifier.py`（`Classification`:30、`classify()`:45）、`src/agent/router/dispatcher.py`（`required_keys`:36、`validate_params`:65、`run_skill`:76、`DispatchOutcome`:55）、`src/agent/router/mcp_bridge.py`（`MCPBridge`:20） |
| Skills | `src/agent/skills/__init__.py:32-41` 注册 **8 个** Skill；`src/agent/skills/base.py` 定义 `SkillSpec`:29、`StepRecord`:45、`SkillResult`:53、`SkillContext`:70、`Skill`:84、`SkillRegistry`:134 |
| 代码证据 | 触发方式为 `SkillRegistry.match_query()`（由 `router.py:466` 调用），基于触发词匹配，不是 LLM 工具选择 |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（`test_agent_skills` 122/122） |
| V5 处置 | **保留**（作为可选领域工作流）；V5 统一工具系统建立后，Skill 与 Tool 的职责边界需**拆分**明确：Skill = 复合流程模板，Tool = 原子能力 |

### M04 — Planner（任务规划器）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/planner.py`，401 行 |
| 关键符号 | `PlanStep`:28、`TaskPlan`:55（`plan_version: int = 1` 在 :65）、`_find_sample_id`:86、`unique_output_dir`:105、`build_plan`:131、`execute_plan`:256、`save_plan`:395 |
| 代码证据 | 文件头 :12 明确写「**计划是确定性模板，本阶段不做自由规划与运行中改计划**」；`build_plan():135` docstring「只覆盖『检查/分割/报告/渲染』四类明确目标」；四个模板分别是 `mesh_check`(:156)、`segmentation`(:169)、`report_and_export`(:213)、`render_only`(:231)，无匹配则 `return None`(:243) |
| 已有正向能力 | `PlanStep.depends_on`(:33)、`optional`(:37)、失败即停(:365-381)、`resume`(:271-277)、`on_event`/`should_cancel`(:246-253)、唯一输出目录(:105-119)、jaw/sample_id 回填(:345-364) |
| 缺口 | 无动态规划、无 plan_version 递增（只在 :269-270 兜底设为 1）、无依赖重算、无运行中改计划 |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（`test_task_planner` 11/11、`test_v431_execution` 18/18） |
| V5 处置 | **扩展**（同一文件增加 v2 规划器或并列新模块），保留 v1 模板为回归基线；阶段 0 **不重写** |

### M05 — ToolRegistry（统一工具注册中心，已有雏形）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/tools/registry.py`，201 行 |
| 关键符号 | `PermissionLevel`（:29，READ / SAFE_ACTION / DANGEROUS）、`ToolError`:35、`ToolResult`:40、`ToolExecutionError`:49、`ToolTimeout`:58、`_call_with_timeout`:62、`ToolSpec`:90、`ToolRegistry`:101 |
| 已具备 | Pydantic 入参校验(:169-172)、确认门(:174-177)、超时(:180-187)、异常统一包装(:188-200)、审计 `audit_id`(:141,147-157)、`ToolResult` 统一 envelope(:158-160)、`specs()` 生成 JSON Schema 给 VLM(:124-136) |
| 缺失字段 | 无 `tool_id` 命名空间（仅扁平 name）、无 `version`、无 `status`(AVAILABLE/DEGRADED/UNAVAILABLE/NOT_IMPLEMENTED)、无 `output_schema`、无 `side_effects`、无 `dependencies`、无结果验证钩子、无产物登记 |
| 关键限制 | :66-67 注释「Python 无法安全强杀线程，超时后后台线程可能继续运行」 |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（`ToolSpec.timeout_s` 单元验证、`known_issues.md:33`） |
| V5 处置 | **扩展**（阶段 1 主战场）。保留 `call()` 契约，只加字段与生命周期钩子，避免破坏 14 个现有工具 |

### M06 — 已注册工具集 ProjectToolbox

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/tools/project_tools.py`，607 行；`ProjectToolbox`:112；`_register_tools()`:134-202；`build_registry()`:581 |
| 数量 | `ToolSpec(` 出现 **14 次**（:136,140,144,148,152,156,161,165,169,174,179,187,192,198）—— 注意 `capabilities/registry.py:25` 注释仍写「当前 13 个」，已过期 |
| 清单 | READ(10)：`list_samples`、`get_sample_info`、`get_metrics`、`get_render_summary`、`detect_jaw`、`check_mesh`、`explain_fdi`、`search_docs`、`run_quality_control`、`query_task_history`；SAFE_ACTION(4)：`run_segmentation`(需确认, 900s, :179-186)、`render_sample`(需确认, 600s)、`prepare_report`(300s)、`export_report`(120s) |
| 代码证据 | :101 `_ALLOWED_INPUT_SUFFIXES = {".obj",".stl",".ply"}`；:204-209 `sample_id` 正则校验（路径安全） |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（`test_qc_module` 14 工具、HTTP 闭环） |
| V5 处置 | **拆分**（阶段 1）：把 14 个 handler 从单文件拆为按工具族分模块；`segmentation.run` 作为第一个标准工具样板 |

### M07 — SegmentationBackend（分割后端）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/backends/segmentation.py`，259 行；`SegmentationBackend`:68、`run()`:72 |
| 底层能力 | `src/inference/predictor.py::predict_single`，在 :175-181 被调用，注释「复用原有预测流程，不修改 predictor.py」—— **计划书 §4.3 要求保留的 `predict_single` 确认仍在** |
| 代码证据 | 输入校验(:73-82)、自动判颌(:84-101, `resolve_auto_jaw`, 置信阈值 0.70)、cut/no_cut 模式(:105-125)、自定义输出目录时 `sample_id = output_dir.name`(:140-147)、覆盖保护(:150-165)、从磁盘扫描 STL/GLB 生成 manifest(:188-234)、原子写 `manifest.json`(:236-247)、返回 `SegmentationResult`(:249-259) |
| 格式白名单 | :20 `ALLOWED_EXTENSIONS = {".obj",".stl",".ply",".off"}`（**比上传层多 `.off`**，见 TD-17） |
| manifest | `src/agent/schemas.py:33-45` 定义字段：`sample_id/jaw/mode/status/input{path,sha256}/model{path,sha256}/re0_git/fdi_ids/teeth/warnings/detected`，`schema_version="1.0"` |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（14 STL + 14 GLB + manifest，14 颗牙，`final_report.md:66-77`） |
| V5 处置 | **保留**（底层算法能力不动）；在其上**扩展**为标准工具 `segmentation.run` 的 adapter |

### M08 — TaskStore（SQLite 版）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/context/store.py::TaskStore`，:221-351；同文件 `_BaseStore`:82、`FileStore`:120 |
| 库位置 | :85 `output/agent/agent_context.db`（WAL + busy_timeout，:90-95）；schema 在 :22-75 |
| 表 | `files`(:23)、`conversations`(:42)、`tasks`(:48)、`task_events`(:65)；`tasks` 含 `plan_version`(:55)、`plan_json`(:56)、`worker_id`(:58)；兼容旧库 `ALTER TABLE` 在 :111-117 |
| 能力 | `create`:243、`update`:265、`get`:295、`add_event`:311、`events`:324、`list`:332、`TERMINAL`:224、SQLite 瞬时锁重试 `_retry_write`:227 |
| 缺口 | `update()` 不校验状态跳转合法性（:265-293 直接 UPDATE）；无 `steps`/`artifacts`/`tool_calls`/`qc_reports`/`plans` 独立表；无 Conversation 领域对象（`conversations` 只存 `last_file_id`） |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（`test_v431_recovery` 13/13、`restart_recovery_report.md`） |
| V5 处置 | **扩展**（阶段 3 主战场）：在现有库上加表与状态机，不新建第二套存储 |

### M09 — FileStore（文件上下文）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/context/store.py::FileStore`，:120-218 |
| 字段 | `file_id`、`original_filename`、`stored_filename`、`actual_storage_path`、`file_type`、`file_size`、`sha256`、`upload_status`、`validation_status`、`validation_detail`、`conversation_id`、`mesh_json`、`available_actions`(:23-38) |
| 代码证据 | :136 `str(Path(actual_storage_path).resolve())` 真实路径；:186-195 `get_last_for_conversation()` 会话最近文件；:212-218 `sha256_of()` |
| 上传校验 | `src/agent/context/upload.py:20` 白名单、:30-58 `validate_mesh()` 真实解析（拒绝空网格/尺度异常）、:66 `save_uploaded_file()` |
| 缺口 | 无 `artifact_id`、无 `task_id` 关联、无 `source_artifact_id`、无 `producing_tool`、无 `artifact_type`、无 `validation_status` 的 VALID 枚举化；**只登记上传的原始文件，不登记任何中间/最终产物** |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（`test_v42_upload` 16/16、`known_issues.md:13-19`） |
| V5 处置 | **扩展**：以 `files` 表为基础增建 `ArtifactStore`，保留 `file_id` 语义并做映射 |

### M10 — QC（程序化质检）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/agent/qc.py`，246 行 |
| 关键符号 | 四态常量 :19-20 `PASS/WARNING/FAIL/NOT_EVALUATED`；`Check`:25、`QCReport`:33、`run_input_qc`:66、`run_result_qc`:109、`run_output_qc`:175、`run_task_qc`:207、`run_full_qc`:234 |
| 铁律 | :10「程序质检 PASS ≠ 医学正确；无法评估的项标 NOT_EVALUATED，不编造」；:245 结果附同样说明 |
| API | `src/server/app.py:567 /api/qc/<sample_id>`；作为工具 `run_quality_control`（`project_tools.py:169-173`） |
| 风险点 | :133-139 的 `missing_teeth` 检查是「manifest 预期牙位 vs 实际 STL 文件」的**产物完整性**检查，**不是临床缺牙识别**，不可与 V5 `missing_tooth.analyze` 混用（TD-20） |
| 缺口 | `QCReport` 是内存 dataclass，**无持久化表**；不与 `task_id`/`artifact_id` 绑定 |
| 证据等级 | `VERIFIED(代码)`；`VERIFIED(运行)`（`test_qc_module` 14/14、QC 面板截图 `08_qc_report.png`） |
| V5 处置 | **保留 + 扩展**：保留判定逻辑，新增 QCReport 落库、来源绑定与不确定性表达 |

---

## 2. 支撑模块（同样逐个核对）

| 编号 | 模块 | 真实位置 / 关键行 | 实际职责（来自代码） | 证据 | 处置 |
|---|---|---|---|---|---|
| M11 | `src/agent/taskstore.py` | :26 `tasks_path()` → `output/agent/tasks.jsonl`；:35 `record_task()`；:69 `query_tasks()` | **第二套任务记录**（JSONL 追加），仅记录含 SAFE_ACTION 的计划，状态映射 :22-23 | `VERIFIED(代码)`；`test_task_store` 10/10 | **废弃**（阶段 3 统一到 SQLite，保留只读查询兼容一个版本） |
| M12 | `src/agent/runtime/service.py` | 428 行；`_PLAN_TO_TASK`:20-29、`TaskService`:32、`_recover_stale`:46、`_artifact_state`:88、`start`:137、`confirm`:158、`cancel`:171、`_run`:186、`payload`:256、`_verify`:383 | 任务编排：创建/确认/取消/事件/manifest 核验/重启恢复 | `VERIFIED(代码)`；`test_v431_execution` 18/18、`test_v431_recovery` 13/13 | **保留 + 扩展**（V5 Executor/Evaluator 的现实基础） |
| M13 | `src/agent/runtime/executor.py` | :17 `TaskExecutor`、:19 `ThreadPoolExecutor(max_workers=1)`、:41 `cancel()`、:45 `should_cancel()` | 单 worker 队列隔离重任务，协作式取消标记 | `VERIFIED(代码)`；并发专项 `VERIFIED(运行)` | **扩展**（阶段 3 改子进程/租约/心跳） |
| M14 | `src/agent/capabilities/registry.py` | :13-16 四态常量；:24 `_local_tools`、:48 `_skills`、:64 `_mcp_tools`、:91 `_special`、:111 `get_capabilities()`、:128 `check_capability()` | 聚合真实注册表回答「有哪些能力」，四态与 V5 §2.2C 完全一致 | `VERIFIED(代码)`；`test_assistant_identity` 18/18 | **扩展**：加运行时健康探测/版本/依赖/输入要求；现状 SAFE_ACTION 一律硬编码 DEGRADED（:34-35） |
| M15 | `src/agent/features/registry.py` | :32 `model_status()`、:43 格式白名单、:57 `capability_answer()`、:83 `file_card()`、:102 `available_actions()` | 按真实工具+真实权重+校验结果生成**动态入口**（V5 §6.2 已有雏形） | `VERIFIED(代码)`；浏览器文件卡 `VERIFIED(运行)` | **扩展**：从「按文件」扩到「按任务状态/产物/权限」 |
| M16 | `src/agent/context/upload.py` | :20 `_ALLOWED`、:30 `validate_mesh()`、:66 `save_uploaded_file()` | 上传落盘 + 真实网格解析校验 + 失败清理 | `VERIFIED(代码)`；PLY/伪 OBJ 用例 `VERIFIED(运行)` | **保留** |
| M17 | `src/agent/chat/agent.py` + `chat/router.py` + `chat/memory.py` + `src/server/app.py:179-233` | `ChatAgent`:46（`vlm_router` 参数 :51/:64）、`respond()`:73、`self.vlm_router.route(text)`:138、`VLMResponder`:160-165、`QCEvaluator`:306-309、`_call()`:448-450、`_execute_action()`:845；`route_rule()`:100；`ChatMemory`:12（`max_turns=12`） | **第二套聊天管线，规则/VLM 双模**（`app.py:196-233`：`agent_mode="vlm"` 或 `RE0_CHAT_VLM=1` 时装配 `VLMRouter`）；自带会话记忆；**含独立分割确认流，不经过 `TaskService`** | `VERIFIED(代码)`；`test_agent_chat`、`test_vlm_router`（FakeVLMClient，非真实模型评测） | **拆分/收敛**：与 `/agent/v3/chat` 并存，阶段 2 明确唯一入口并保留旧入口兼容 |
| M18 | `scripts/agent_pipeline.py` | 359 行；`AssistantPipeline`:37、`answer()`:105、`_answer_with_rag()`:297、:316/:325 `client.generate()` | **专业版主链路**端到端：`AgentRouter` + `TaskService` + RAG + 4B 合成；**在该链路内** LLM 只用于 `_answer_with_rag()` 的检索问答文本合成（不是全系统结论） | `VERIFIED(代码)` | **扩展**：阶段 2 接入 Goal/Plan/Replan，保留 RAG 链路 |
| M19 | `src/agent/config/assistant_identity.py` | :16 `_IDENTITY`、:44 `_resolve_model_path()`（默认 `Qwen3-VL-4B-Instruct`）、:86 `get_identity()`、:107 `identity_system_prompt()` | 身份唯一权威来源，模型信息动态读真实配置 | `VERIFIED(代码)`；身份 18/18 | **保留 + 扩展**（V5 身份需同步更新为 Agent-first 平台） |
| M20 | `src/agent/vlm/*`、`rag/*`、`retrieval/*`、`mcp_server/*` | `vlm/qwen2vl.py:138 Qwen2VLClient`、`:321 generate_json()`；`vlm/http_client.py:18 HttpVLMClient`、`:73 generate_json()`；**`vlm/router.py:28 VLMRouter`、`:40 route()`、`:82 _to_route()`**；**`vlm/validators.py:53 extract_json()`、`:69 validate_router_payload()`**；**`vlm/prompts.py:27 router_messages()`**；`vlm/responder.py:42 VLMResponder`；`vlm/evaluator.py:85 QCEvaluator`；`rag/index.py:34 build_index()`；`mcp_server/server.py:283 build_server()` | VLM 客户端、**LLM 结构化工具选择(JSON-in-content)/参数生成/校验与异常兜底**、回答改写、视觉 QC、BM25 项目检索、MCP 只读检索桥 | `VERIFIED(代码)`；真实模型小规模评测 `docs/notes/vlm_4b_validation_results.json`（4B-NF4：8 题路由，`router_json_rate=1.0`、`router_correct_rate=1.0`）；`test_vlm_router.py` 为 FakeVLMClient 契约测试；`test_mcp_server` 29/29、`test_agent_rag` 4/4 | **保留 + 扩展**（V5 阶段 2 应复用此结构化输出基础，而非从零建立） |
| M21 | `src/agent/schemas.py` | `SegmentationRequest`:7、`ToothOutput`:15、`DetectedInfo`:21、`Manifest`:33、`SegmentationResult`:48 | 分割输入/输出/manifest 的 Pydantic 契约 | `VERIFIED(代码)` | **保留 + 扩展**（作为 `output_schema` 样板） |
| M22 | `src/server/app.py` | 1333 行；路由详见下表 | 全部 HTTP API + 页面托管 | `VERIFIED(代码)`；HTTP 14/14 | **拆分**（阶段 3/6）：Blueprint 化，阶段 0 不动 |
| M23 | `src/ui/teeth_viewer_web.html` | 4478 行；:1764 Three.js `0.160.0` via unpkg importmap；:1778 `THREE.Scene`；:2795 `setInterval(tick, 900)`；:3027 `/agent/v3/chat`；:3078 `/agent/chat` | 单文件 3D 工作台：上传、聊天、计划、任务、QC、Three.js 查看器 | `VERIFIED(代码)`；浏览器 10 步 `VERIFIED(运行)` | **保留 + 拆分**：Three.js 查看器不动，UI 拆为五区并接 SSE |
| M24 | `tests/` + `evals/` + `research/agent_upgrade_v431/` | 34 个 `test_*.py`、13 个评测 `.py`；`evals/v431_stage_e2e/{http_e2e,concurrency_check,restart_recovery}.py` | 回归基线 + HTTP/浏览器/重启/并发专项 | `VERIFIED(代码)`；312/312、14/14、10 步 | **保留 + 扩展**：新增工具层/Agent 层/任务层/Artifact 层验收用例 |
| M25 | `run.py`、`requirements.txt`、`README.md` | `run.py:25-42` 依赖自检、:45-50 端口 8000/8010、:52 `VLM_PYTHON` 硬编码；`README.md:32-38` 三套 venv | 启动与部署说明 | `VERIFIED(代码)` | **保留 + 扩展**：阶段 1 配置外置 |

---

## 3. Flask API 全量路由（M22 展开）

来源：`src/server/app.py`，逐条 `grep -n "@app.route"` 结果；`grep -c "^@app.route"` = **24** 个路由装饰器（下表按相邻路径合并展示）。**第二轮复核（2026-11-05）确认**：全文件无 `@app.get` / `@app.post` / `add_url_rule` 等其他注册方式；24 条规则经 `sort | uniq -c` 检查**无重复**；下表 19 行覆盖全部 24 条，无遗漏。

| 行号 | 路由 | 用途 | V5 处置 |
|---|---|---|---|
| 249 | `POST /agent/chat` | 规则/VLM 双模聊天（第二套管线） | 保留，阶段 2 收敛 |
| 328 | `GET /api/identity` | 身份 + 能力摘要（真实注册表） | 保留 |
| 381 | `POST /api/files` | 文件上传 → `FileStore` | 保留 |
| 411 | `GET /api/files/<file_id>` | 文件上下文读取 | 保留 |
| 421 | `POST /agent/v3/chat` | **专业版主入口**：文件→计划→任务→确认 | 保留/扩展 |
| 505 | `GET /api/tasks/<id>` | 任务详情（plan/events/progress/verification） | 保留 |
| 514 | `POST /api/tasks/<id>/confirm` | 按 task_id 确认续跑 | 保留 |
| 525 | `POST /api/tasks/<id>/cancel` | 取消 | 保留 |
| 534 | `GET /api/tasks/<id>/events` | **SSE 已存在**，但实现是 0.8s 轮询 DB（:543-559） | 扩展为真事件推送 |
| 567 | `GET /api/qc/<sample_id>` | 四态 QC | 保留 |
| 578 | `GET /api/mcp/status` | MCP 状态诚实性 | 保留 |
| 631 | `GET /api/tasks` | 任务列表 | 保留 |
| 689 | `GET /agent/vlm/status` | VLM 服务状态 | 保留 |
| 739 / 745 | `GET /`、`/viewer` | 页面托管 | 保留 |
| 758 / 867 | `POST /segment`、`/segment-enhanced` | 直连推理（绕过 Agent 工具层） | **拆分/收敛**（绕过统一工具系统的旁路） |
| 967 / 991 | `GET /api/samples`、`/api/teeth/<name>` | 病例与单牙文件 | 保留 |
| 1040 / 1143 | `POST /preprocess-view`、`/cut-preview` | 预处理可视化 | 保留 |
| 1228 | `GET /output/<path>` | 产物静态托管 | 保留（需路径安全复核） |
| 1248 / 1275 | `POST /api/download-to-desktop`、`download-all` | 下载到桌面 | 保留 |

---

## 4. V5 目标对象 → V4 现状速查

| V5 §5.1 对象 | V4 是否有 | 真实位置 / 结论 |
|---|---|---|
| Conversation | 部分 | `context/store.py:42-46` 仅 `conversation_id + last_file_id + updated_at`，无领域对象 |
| Artifact | **NOT_IMPLEMENTED** | 全仓 `grep artifact_id` 无命中；只有上传文件表 |
| Task | 有 | `context/store.py:48-61` SQLite `tasks` |
| Plan | 有（内嵌） | `TaskPlan`（`planner.py:55`），存为 `tasks.plan_json` + `output/agent/plans/*.json` |
| Step | 有（内嵌） | `PlanStep`（`planner.py:28`），**只在 plan_json 里，无独立表** |
| Event | 有 | `context/store.py:65-74` `task_events` 表 + `TaskService._on_event`（:210-218） |
| ToolCall | **NOT_IMPLEMENTED**（无独立记录对象/表） | 只有 `output/_agent/audit.jsonl`（**第二轮更正路径**：`src/agent/io/audit.py:1,15` `AuditLogger.path = <output_root>/_agent/audit.jsonl`；实际文件 `output/_agent/audit.jsonl` 存在，`output/agent/audit.jsonl` 不存在）。记录字段仅 `audit_id/timestamp/tool/permission/arguments/ok/error/duration_ms`，**未与 task_id/step_id 关联** |
| QCReport | 有类无表 | `qc.py:33` 内存 dataclass，无持久化 |

---

## 5. 空/未实现能力（V5 阶段 4、5 全部为新增）

| V5 工具 | 状态 | 证据 |
|---|---|---|
| `tooth.detect` / `tooth.identify` | `NOT_IMPLEMENTED` | 全仓无对应模块；现有 `fdi_ids` 来自分割模型输出的 14 类标签（`README.md:3-6`），不是独立牙位识别工具 |
| `missing_tooth.analyze` | `NOT_IMPLEMENTED` | `qc.py:133` 的 `missing_teeth` 是产物完整性检查，语义不同 |
| `tooth.status.analyze` / `dental_arch.analyze` | `NOT_IMPLEMENTED` | 无模块 |
| 修复辅助（阶段 5 全部） | `NOT_IMPLEMENTED` | 无模块 |
| `capability.list` / `project.search` 标准工具 | 部分 | 有函数 `capabilities/registry.py:111`、`tools/project_tools.py:165 search_docs`，但未注册为 V5 规范工具 |
| 动态重新规划 / 运行中改计划 / 暂停恢复 | `NOT_IMPLEMENTED` | `planner.py:12` 明确声明不做；`known_issues.md:58-59` 列入 V5 |

---

## 6. 审计前工作区状态（非本次产生）

```
 M docs/notes/v43_flask.log
?? .workbuddy/memory/2026-11-05.md
?? docs/notes/v431_final_server.log
?? docs/notes/v431_final_server2.log
?? docs/notes/v431_final_test_run.log
?? docs/notes/v431_final_test_run2.log
?? docs/notes/v431_restart_server.log
?? docs/notes/v431_server.log
?? docs/notes/v431_server_8021.log
```

共 **1 个已跟踪文件修改 + 8 个未跟踪文件**（7 个 `docs/notes/v431_*.log` + 1 个 `.workbuddy/memory/2026-11-05.md`；`git status --short --untracked-files=all | wc -l` = **9**）。**第二轮复核更正**：第一轮此处误写「9 个未跟踪 / wc -l = 10」，实际第一行 `M` 也被 `wc -l` 计入，故 9 行 = 1 修改 + 8 未跟踪。这些均为 V4.3.1 结项期间产生的日志/记忆文件，**在本次审计开始前即已存在**；2026-11-05 20:46 第二轮复核再次确认状态未变。阶段 0 未修改、未删除、未提交任何既有文件；`final_report.md:199` 也记录「用户原有 `docs/notes/v43_flask.log` 未被提交或覆盖」。阶段 1 开始前应由用户单独确认处置方式，不得由开发 Agent 自行清理。
