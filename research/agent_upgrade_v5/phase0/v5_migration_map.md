# RE.0 V5.0 阶段 0 — V4→V5 迁移映射表（Migration Map）

- 基线：`9eda6dc56bc031f99a80a33514e5631cd969228f`
- 原则（计划书 §13.1）：**先审计 → 再设计 → 小步修改 → 自动测试 → 真实场景验收 → 再进入下一阶段**
- 核心约束（§13.2）：V4 稳定的牙齿分割、文件上传、QC、任务管理、3D Viewer、身份与能力认知必须作为**回归基线**。
- 本文件只做映射设计，**不含任何代码改动**。
- **总原则（第二轮复核强化）**：V5 **必须建立在 V4 已验证的确定性执行骨架上，而不是推倒重来**。`ToolRegistry` / `TaskService` / `qc.py` / `SegmentationBackend`+`predict_single` / V4.3.1 真实分割闭环一律**不重写**；需要重构的模块必须在本表说明必要性、影响范围、替代方案与回归要求（见 A05/A06/A14/A15/A16/A17/A24/A27 的「主要风险」列与 §3 冻结契约、§4 回归基线）。

> **第二轮复核修订（2026-11-05）**：按 `phase0_review_report.md` §3 修改清单补正 A21/A22/A23 对 `VLMRouter` 的描述、A24 路由数、§3 冻结契约遗漏的消费方，并新增 A05 关于 `specs()` 影响 VLM 路由的风险。原有正确结论保留。

---

## 1. 主映射表：V4 旧模块 → V5 处置

处置定义：**保留**＝不改接口与行为；**扩展**＝保留现有接口，在其上加能力；**拆分**＝把单文件/混合职责切分为多个模块，行为等价；**新增**＝V4 不存在，从零建；**废弃**＝停止使用并给出兼容退路。

| ID | V4 模块（真实路径） | V5 目标组件 | 处置 | 目标形态 / 建议路径 | 阶段 | 前置条件 | 主要风险 |
|---|---|---|---|---|---|---|---|
| A01 | Git `9eda6dc` 全仓 | V4 回归基线 | **保留** | 打 tag `v4.3.1-baseline`；`research/agent_upgrade_v431/` 保持只读引用 | 0→1 | 报告确认 | 无 |
| A02 | `src/agent/router/router.py` `AgentRouter` | 确定性安全前置 + 快路径 | **保留 + 扩展** | 不改 `route()` 签名；新增 `Goal Understanding` 层调用它或绕过它；危险意图/身份/能力分支保持原样 | 2 | A01、A12 | 直接重写会破坏 29/29 路由与 17/17 意图回归 |
| A03 | `src/agent/router/{classifier,dispatcher,mcp_bridge}.py` | 领域工作流模板 | **保留** | 保持 Skill 分类/调度；V5 中定位为「复合流程模板」，与原子 Tool 区分 | 2 | A05 工具契约稳定 | Skill 与 Tool 职责重叠 |
| A04 | `src/agent/skills/*`（8 个） | 复合流程模板库 | **保留** | 不改 `SkillRegistry` 接口 | 2 | — | 与动态 Planner 生成计划重复 |
| A05 | `src/agent/tools/registry.py` `ToolRegistry` / `ToolSpec` | 统一 Tool Registry（§4.1） | **扩展** | 保留 `PermissionLevel`、`ToolResult`、`call()`、`specs()`；给 `ToolSpec` 增加 `tool_id, version, status, input_schema, output_schema, side_effects, dependencies, permissions, timeout_s`；新增生命周期钩子（状态检查→入参校验→权限→执行→结果验证→产物登记→事件写入） | **1** | A01 | 改 `call()` 返回契约会同时打断 14 个工具、`planner.execute_plan`、`TaskService` **以及 `ChatAgent._call()`（`chat/agent.py:450`）**；改 `specs()` 字段集会改变 `app.py:225 → VLMRouter → router_messages()` 的提示词，可能影响 VLM 工具选择（第二轮补充，见 TD-31） |
| A06 | `src/agent/tools/project_tools.py`（14 工具，607 行） | 按工具族拆分 | **拆分** | 建议 `src/agent/tools/impl/{model,jaw,segmentation,qc,export,knowledge,capability}.py`；`build_registry()` 保持同名同返回 | 1 | A05 字段冻结 | 拆分时确保 `ToolSpec.name` 与权限、超时值逐项不变（`project_tools.py:136-202`） |
| A07 | `run_segmentation` 工具（`project_tools.py:179-186`） | `segmentation.run`（P0 第一个标准工具） | **扩展** | 增加 `tool_id="segmentation.run"`、`version`、`status` 探测（权重文件存在性）、`output_schema`（复用 `schemas.py::SegmentationResult`）、产物登记 | 1 | A05、A09 | 900s 超时与线程不可强杀（TD-10） |
| A08 | `detect_jaw` / `check_mesh` / `run_quality_control` | `jaw.classify` / `model.inspect` / `segmentation.qc`（P0） | **扩展** | 仅补 schema 与状态，不换 handler | 1 | A05 | `check_mesh` 与 `qc.run_input_qc` 有职责重叠，需明确边界 |
| A09 | `src/agent/backends/segmentation.py` `SegmentationBackend` | `segmentation.run` 的 adapter | **保留** | **不修改**；`predict_single`（`src/inference/predictor.py`，在 `backends/segmentation.py:175` 调用）继续作为底层能力 | 1~6 | — | 统一格式白名单（TD-17：backend 多 `.off`） |
| A10 | `src/agent/schemas.py`（Manifest / SegmentationResult） | 工具 `output_schema` 样板 | **保留 + 扩展** | 增加 `schema_version` 演进策略；Manifest 作为 Artifact 来源证据 | 1 | — | 旧 `output/` 目录已有 `schema_version="1.0"`，需向后兼容 |
| A11 | `src/agent/context/store.py::FileStore` + `context/upload.py` | ArtifactStore 的输入侧 | **扩展** | 保留 `files` 表与 `file_id`；新增 `artifacts` 表（`artifact_id, conversation_id, task_id, step_id, original_filename, storage_path, file_type, artifact_type, source_artifact_id, producing_tool, validation_status, created_at`） | **3** | A05 产物登记钩子 | 磁盘已有大量历史产物，需定义回填/不回填策略 |
| A12 | `src/agent/context/store.py::TaskStore`（SQLite） | TaskStore / Plan / Step / EventStore | **扩展** | 保留四表；新增 `plans(plan_id, plan_version, ...)`、`steps`、`tool_calls`、`qc_reports`；`tasks` 增加状态机约束与 `conversation_id` 外键语义 | **3** | A05、A11 | 必须与 `taskstore.py` 收敛，禁止双事实源 |
| A13 | `src/agent/taskstore.py`（JSONL，91 行） | — | **废弃** | 停止 `record_task()` 写入（调用点在 `router.py:423,443`）；`query_task_history` 工具改为查 SQLite；保留一个版本的只读兼容查询 | 3 | A12 上线 | 历史 `output/agent/tasks.jsonl` 数据需要一次性迁移或声明不迁移 |
| A14 | `src/agent/planner.py` `TaskPlan/PlanStep/execute_plan/save_plan` | 动态 Planner（任务图） | **扩展** | 保留 v1 模板与 `execute_plan()` 为回归基线；并列新增 `planner_v2`（目标→能力解析→任务图→版本递增→依赖重算）；`plan_version` 真正递增 | 2→3 | A05、A12、A16 | 现有 `plan_version` 恒为 1（TD-02）；`save_plan()` 与 DB `plan_json` 双写（TD-28）需收敛 |
| A15 | `src/agent/runtime/service.py` `TaskService` | Executor + Evaluator + Replanner 宿主 | **保留 + 扩展** | `_verify()`(:383)、`_artifact_state()`(:88)、`_recover_stale()`(:46) 是现成的结果评估/恢复基础；在其上增加 QC 驱动的 replan 决策与 `INTERRUPTED/NEEDS_REVIEW` 处理 | 2→3 | A12、A14 | 重跑涉及重复产物，必须加幂等键与安全策略检查（§3.3） |
| A16 | `src/agent/runtime/executor.py` `TaskExecutor` | 执行调度器（隔离层） | **扩展** | 单 worker 线程 → 可管理子进程 + 租约/心跳（解决 TD-10/11/12）；`should_cancel` 语义保留 | 3 | A12 | Windows 子进程与 GPU 资源释放需实测 |
| A17 | `src/agent/qc.py` | QC / 结果验证 | **保留 + 扩展** | 判定逻辑不动；新增 `QCReport` 落库、绑定 `artifact_id/task_id`、置信度/不确定性表达；把 `missing_teeth` 检查项改名或加文档以避免临床语义混淆 | 1→4 | A11 | 不可把 `PASS` 当医学正确（`qc.py:10`） |
| A18 | `src/agent/capabilities/registry.py` | Capability Resolver（§2.2C） | **扩展** | 四态常量已与 V5 一致；补运行时健康探测（权重/依赖/服务）、版本、输入要求、依赖、需确认标记；移除「SAFE_ACTION 一律 DEGRADED」的静态推导 | 1→2 | A05 `status` 字段 | 不能让 LLM 自行编造工具（`router.py` 现有能力问答回归 18/18） |
| A19 | `src/agent/features/registry.py` `available_actions()` | 前端动态入口（§6.2） | **扩展** | 从「文件校验 + 权重 + 工具名」扩到「当前文件 + 任务状态 + 可用工具 + 权限 + 已有产物 + 工作区状态」；不可用项仍给真实原因 | 3→6 | A11、A12、A18 | 目前仅 3 个动作且 `qc` 恒不可用（:171-174） |
| A20 | `src/agent/config/assistant_identity.py` | 身份认知 | **保留 + 扩展** | 更新角色描述为 Agent-first 平台；模型信息仍动态读真实配置 | 2 | A22 | 身份文案变更会影响 18/18 身份测试，需同步更新断言 |
| A21 | `scripts/agent_pipeline.py::AssistantPipeline` | 专业版主链路的 LLM 接入点 | **扩展** | 保留 `_answer_with_rag()` 知识问答链路；新增「结构化目标输出 → 校验 → 计划」路径；**复用**已有的 `VLMRouter`/`validate_router_payload`/JSON-in-content 基础，而非另起一套；LLM 仍不得直接伪造工具结果（§3.2） | 2 | A22 模型能力评估 | 已有 8 题路由评测（4B-NF4 `router_json_rate=1.0`/`router_correct_rate=1.0`）与 20 题工具评测（`format_ok_rate=1.0`），但**样本量小、未覆盖 V5 式 goal/多步计划**（第二轮更正；见门槛 D） |
| A22 | `src/agent/vlm/*`（含 `router.py::VLMRouter`、`validators.py`、`prompts.py`、`http_client.py`）、`rag/*`、`retrieval/*`、`mcp_server/*` | 模型与知识系统（§8） | **保留 + 扩展** | 静态知识（docs/project_kb、rag/retrieval）与运行时状态（TaskStore/ArtifactStore）严格分离；**`VLMRouter` 已是 LLM 工具选择/参数生成/澄清/异常兜底的可复用基础**，`specs()` 输出即其提示词输入 | 2→6 | A05 `specs()` 冻结 | 不能用 RAG 回答实时任务状态（§8.3）；改 `specs()` 字段会静默改变 VLM 路由行为，需回归 `test_vlm_router` 与 4B 路由评测 |
| A23 | `src/agent/chat/{agent,router,memory,guardrails,preflight,persona}.py` + `app.py:179-233` | 第二套聊天管线（规则/VLM 双模） | **拆分/收敛** | 阶段 2 明确唯一入口（建议 `/agent/v3/chat`）；`/agent/chat` **保留为兼容端点并标记 deprecated，不直接删除**；VLM 模式的结构化输出能力应迁移复用而非丢弃 | 2 | A02、A21、A22 | 两套意图规则（`chat/router.py:100` / `vlm/router.py:40` 与 `router/router.py:358`）会产生不一致回答；**`/agent/chat` 的分割确认流不经过 `TaskService`，直接删除会破坏 V4.3.1 可回归的分割路径**（第二轮补充，见门槛 C） |
| A24 | `src/server/app.py`（1333 行，**24** 个 `@app.route`；第二轮更正原「30」） | API 层 | **拆分** | Blueprint 化（建议 `src/server/blueprints/{chat,files,tasks,qc,viewer}.py`）；路由路径与响应字段保持不变 | 3→6 | A12 | 前端 `teeth_viewer_web.html` 大量硬编码 URL，需逐一回归 |
| A25 | `app.py:758 /segment`、`:867 /segment-enhanced` | 直连推理旁路 | **拆分/收敛** | 登记为技术债；统一为调用 `segmentation.run` 工具，阶段 1 不删除 | 1→3 | A05 | 绕过权限/审计/产物登记，违反 §4.2 |
| A26 | `src/server/app.py:534 /api/tasks/<id>/events` | SSE 事件推送（§6.3） | **扩展** | 后端已是 SSE 协议，但内部为 0.8s DB 轮询（:543-559）；改为事件队列推送；事件体补 `tool_id/step_id/timestamp` | 3 | A12 EventStore | SSE 只传状态事件，不展示思维链（§6.3） |
| A27 | `src/ui/teeth_viewer_web.html`（4478 行） | Agent 工作台五区 | **保留 + 拆分** | **Three.js 查看器部分不动**；把聊天/计划/工具能力/文件产物/3D 五区拆为模块；`setInterval(tick,900)`(:2795) → `EventSource`；Three.js 本地化去 unpkg(:1764) | 3→6 | A26 | 4478 行单文件重构风险高，建议渐进式切片 |
| A28 | `tests/`(34) + `evals/`(13) + `research/agent_upgrade_v431/` | 五层验收体系（§11） | **保留 + 扩展** | 312/312 与 HTTP 14/14、浏览器 10 步作为回归基线；新增工具层/Agent 层/Artifact 层/状态机/恢复用例；把 e2e 脚本纳入 CI | 1~6 | — | 不得用 `IMPLEMENTED` 代替 `VERIFIED` |
| A29 | `api/`、`frontend/`、`configs/`（空目录） | — | **废弃** | 删除空目录或补 README 说明，避免误导后续开发 | 1 | A01 | 无 |
| A30 | `run.py` / `requirements.txt` / `README.md` | 部署配置 | **保留 + 扩展** | 三套 venv 与硬编码 `D:\RE.0_agent` / `D:\RE.0_vlm_spike` 外置为配置（TD-18） | 1 | — | 多环境部署可移植性 |
| A31 | `src/agent/io/audit.py::AuditLogger` | ToolCall 记录 | **扩展** | 现有审计日志未与 `task_id/step_id` 关联（`ToolResult.audit_id` 已存在），补齐关联即成为 `ToolCall` 记录 | 3 | A12 | 需保证审计写入失败不影响工具执行（`registry.py:156-157`） |
| A32 | 无 | Goal Understanding / Context Manager / Evaluator&Replanner / ArtifactStore / 状态机 / 缺牙等新工具 / 修复辅助 | **新增** | 建议 `src/agent/core/{goal,context,planner_v2,executor,evaluator,replanner}.py`、`src/agent/store/artifacts.py`、`src/agent/tools/impl/dental_analysis/*` | 2~5 | A05、A12、A21 | 阶段 2 前必须先验证现有 4B 的结构化输出能力（§8.2） |

---

## 2. 按阶段排列的迁移路径

### 阶段 1 — 统一工具系统（P0）

```
A05 扩 ToolSpec 字段 ──► A06 拆 project_tools ──► A07/A08 首个标准工具
        │                        │                        │
        └──► A18 Capability Resolver 加运行时状态       └──► A31 审计关联预留
        └──► A17 QCReport 落库设计（不强制实现）
        └──► A29/A30 清理空目录与硬编码配置
```

**不可破坏的契约**：`ToolRegistry.call(name, arguments, confirm) -> ToolResult{ok, tool, data, warnings, error, audit_id}`；14 个工具名、权限级别、超时值、`requires_confirmation` 全部保持不变。

**验收锚点**（§9 阶段 1）：分割工具脱离聊天界面独立调用；规则版/专业版复用同一底层能力；非法参数被拒；失败不返回 `success=true`；结果可追溯。

### 阶段 2 — Agent 核心升级（P0）

```
A22 复用已有 VLMRouter / validate_router_payload（JSON-in-content 工具选择基础）
   └─► 门槛 D：先做 V5 规模的结构化输出独立评测（不训练、不微调、不启动推理本轮）
A21 在专业版主链接入「结构化目标输出 → 校验 → 计划」
   ├─► A32 新增 Goal Understanding（输出 goal/target_artifacts/constraints/requires_confirmation）
   ├─► A32 新增 Context Manager（查真实 FileStore/TaskStore/ArtifactStore，不靠聊天记录猜测）
   ├─► A18 Capability Resolver 提供真实工具清单
   ├─► A14 planner_v2（并列，不删 v1）
   ├─► A15 TaskService 承载 Executor/Evaluator/Replanner
   └─► A02 AgentRouter 退为「确定性前置 + 快路径」，A23 收敛双入口
```

**必须保留的负向用例**（§9 阶段 2）：「你是谁」→ 身份回答；「你有哪些能力」→ 查真实注册表；普通知识问题不被误判为工具调用。对应回归：`test_assistant_identity` 18/18、`test_intent_routing` 17/17。

### 阶段 3 — 动态任务管理（P0）

```
A12 扩 SQLite（plans/steps/artifacts/tool_calls/qc_reports + 状态机）
   ├─► A13 废弃 JSONL（router.py:423,443 两处调用点）
   ├─► A11 ArtifactStore（来源链：原始→预处理→分割→单牙→分析→修复候选）
   ├─► A16 子进程 + 租约/心跳 + 幂等键
   ├─► A26 SSE 真推送 ──► A27 前端 EventSource
   └─► A19 动态入口按任务状态生成
```

**状态机**：V4 `_PLAN_TO_TASK`（`runtime/service.py:20-29`）已有 8 态，V5 §5.3 要求 12 态（含 `PLANNING`、`QUEUED`、`PAUSED`、`NEEDS_REVIEW` 等）。建议在 `TaskStore.update()` 增加合法跳转表，禁止非法跳转；每次变更写 `task_events`。

### 阶段 4/5 — 专业分析工具与修复辅助（P1/P2）

全部为 **新增**（A32），且必须独立输入 Schema、独立输出 Schema、独立测试集与评价指标、置信度/不确定性表达、3D 可视化、人工审核。禁止把 `qc.py` 的产物完整性检查或分割结果直接当作缺牙识别/临床结论。

### 阶段 6 — 全系统验收（P0）

按 §11 五层（工具/Agent/任务/前端/业务）逐层标注 `VERIFIED / IMPLEMENTED / BLOCKED / NOT_IMPLEMENTED`，产出计划书列出的 6 份报告与完整测试数据、截图。

---

## 3. 接口契约清单（迁移期间冻结）

| 契约 | 定义位置 | 消费方 | 冻结要求 |
|---|---|---|---|
| `ToolResult` envelope + `specs()` 输出 | `tools/registry.py:40-46`、`:124-136` | `planner.execute_plan`、`router._route_sample`、`pipeline._format_skill`、**`ChatAgent._call()`（`chat/agent.py:450`）**、**`app.py:225 → VLMRouter → router_messages()`** | 字段不删不改类型；`specs()` 现有字段集保持兼容，新增字段不得改变 `arguments_schema` 语义 |
| `AgentRouter.route()` | `router/router.py:358-361` | `scripts/agent_pipeline.py:115`、`tests/test_agent_router.py` | 签名与 `RouteResult.status` 取值不变 |
| `TaskPlan.to_dict()` / `from_dict()` | `planner.py:67-83` | `TaskService`、`save_plan()`、前端计划渲染 | 已有字段不删；新增字段须可缺省 |
| `TaskService.start/confirm/cancel/payload` | `runtime/service.py:137/158/171/256` | `app.py:421`、前端任务卡 | 响应字段保持兼容 |
| `manifest.json` | `schemas.py:33-45`、`backends/segmentation.py:216-247` | `get_sample_info`、`_verify()`、`qc.py`、前端 3D | `schema_version="1.0"` 向后兼容 |
| HTTP 路由路径与响应体 | `src/server/app.py` | `src/ui/teeth_viewer_web.html`（硬编码 URL） | 路径不变；新增字段可加 |
| `PermissionLevel` | `tools/registry.py:29-32` | 14 个 ToolSpec、能力注册表 | 保留三级；V5 L0/L1/L2 做映射而非替换 |

> 共 **7 条**冻结契约（第二轮复核逐行核对，未增删）。**补充回归要求**：阶段 1 修改 `ToolSpec`/`specs()` 后，必须同时复跑 `test_agent_tools`、`test_agent_router`、`test_vlm_router`、`test_agent_chat`，并复核 `/agent/chat` 的 `vlm` 与 `rule` 两种模式，以及 `/agent/v3/chat` 主链路——因为两条链路共用同一个 `ToolRegistry`（见 TD-31）。

---

## 4. 回归基线（阶段 1~6 每阶段都必须复跑）

来源：`research/agent_upgrade_v431/{final_report,test_report}.md`。

| 基线 | 证据 |
|---|---|
| 单元/回归 14 套件 312/312 | `test_report.md:28-44`、`docs/notes/v431_final_test_run3.log` |
| HTTP 真实分割闭环 14/14 | `test_report.md:64-77`、`docs/notes/v431_http_e2e.json` |
| 浏览器 10 步 + 3D 真实网格 | `browser_e2e_report.md`、`screenshots/01~10_viewer.png` |
| 重启恢复（单进程）RUNNING→INTERRUPTED | `restart_recovery_report.md`、`tests/test_v431_recovery.py` |
| 身份与能力认知 | `test_assistant_identity` 18/18、`test_intent_routing` 17/17 |
| 并发隔离 | `evals/v431_stage_e2e/concurrency_check.py`、`docs/notes/v431_concurrency.json` |
| 真实分割产物样例 | `output/00OMSZGW_v431_20261105_133345`（14 STL + 14 GLB + manifest，QC WARNING） |

> 阶段 0 未复跑上述任何一项（只读约束）。阶段 1 起每阶段验收必须真实运行，不得引用本报告作为新的运行证据。

---

## 5. 阶段 0 明确禁止事项（带入阶段 1 的红线）

1. 禁止一次性全面重写：所有迁移必须小步、可回滚。
2. 禁止新建与 `context/store.py` 冲突的第二套任务/产物存储；`taskstore.py` 只做收敛，不做增强。
3. 禁止让 LLM 直接调用 Python 函数或伪造 `ToolResult.ok=True`（§3.2、§4.2）。
4. 禁止把 `IMPLEMENTED` 当 `VERIFIED`（§11）。
5. 禁止覆盖既有 `output/<sample_id>`：`unique_output_dir()`（`planner.py:105-119`）与 `SegmentationBackend` 覆盖保护（:150-165）必须保留。
6. 禁止把算法预测结果直接等同临床结论；修复候选必须有人审（§4.5、§7.4）。
7. 禁止在阶段验收中临时塞入新需求，先登记再排期（§13.4）。
8. 禁止直接删除 `/agent/chat` 或停用其 `vlm` 模式：它是 V4.3.1 已可回归的第二条真实分割/工具调用链，且承载唯一的 LLM 结构化工具选择实现；只能先加兼容层与 deprecation 标记（第二轮补充）。

---

## 6. 处置分类汇总

每个模块 ID（A01~A32）按**主要处置动作**归类一次，合计 32 项。

| 处置 | 数量 | 模块 ID |
|---|---|---|
| 保留 | 7 | A01, A03, A04, A09, A10, A22, A28 |
| 扩展 | 17 | A02, A05, A07, A08, A11, A12, A14, A15, A16, A17, A18, A19, A20, A21, A26, A30, A31 |
| 拆分 | 5 | A06, A23, A24, A25, A27 |
| 新增 | 1 | A32（Goal / Context / Planner-v2 / Evaluator / Replanner / ArtifactStore / 状态机 / 缺牙与修复工具，一组） |
| 废弃 | 2 | A13（JSONL taskstore）、A29（三个空目录） |
| **合计** | **32** | — |

> 注：部分模块同时带次要动作（如 A02「保留 + 扩展」、A27「保留 + 拆分」），主表中已写明；上表只按主要动作计数，避免重复。所有「扩展」类均以**保留现有接口契约**为前提（见 §3 冻结清单）。
