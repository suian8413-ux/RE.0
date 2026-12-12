# RE.0 V5.0 阶段 0 — V4 架构迁移审计报告

| 项 | 内容 |
|---|---|
| 报告版本 | Phase 0 / 2026-11-05 |
| 审计对象 | RE.0 V4.3.1 最终代码 |
| **V4 稳定基线** | `9eda6dc56bc031f99a80a33514e5631cd969228f` |
| 依据 | 《RE.0 V5.0 总体架构与实施计划书》第九章阶段 0、第十五章正式启动指令 |
| 审计性质 | **只读架构迁移审计；不进入开发阶段** |
| 配套文件 | `v4_module_inventory.md`、`v5_migration_map.md`、`v5_technical_debt.md`、`phase0_review_report.md`（同目录） |

> **第二轮复核修订（2026-11-05）**：本文件已按 `phase0_review_report.md` §3 修改清单修正事实错误，重点是「LLM 是否进入 Agent 控制回路」这一结论（原表述过度概括），以及模块数、未跟踪文件数、技术债条目数等计数错误。原有经代码验证的正确结论全部保留。

---

## 1. 约束遵守情况（第十五章逐条核对）

| # | 启动指令要求 | 本次执行 | 结论 |
|---|---|---|---|
| 1 | 只读检查 V4 代码 | 仅使用文件读取、Git 只读命令（`rev-parse/log/cat-file/status/show --stat`）、`grep` 统计与目录列举 | ✅ |
| 2 | 不修改任何项目文件 | **未修改/删除/提交任何既有文件**；仅新建 `research/agent_upgrade_v5/phase0/` 下 4 份报告（阶段 0 要求交付物） | ✅ |
| 3 | 不安装依赖 | 未执行 `pip/npm` 等安装命令 | ✅ |
| 4 | 不迁移数据库 | 未连接、未写入 `output/agent/agent_context.db`；未执行任何 ALTER/INSERT | ✅ |
| 5 | 不重写 AgentRouter 或 Planner | 未改动一行 | ✅ |
| 6 | 不新增算法 | 未新增任何算法代码 | ✅ |
| 7 | 不直接进入开发阶段 | 本报告止于审计结论与阶段 1 准入建议 | ✅ |
| 8 | 生成完整架构审计报告 | 4 份报告齐备 | ✅ |
| 9 | 明确每个旧模块的保留/扩展/拆分/新增/废弃建议 | 25 个模块逐项标注，见 `v4_module_inventory.md` / `v5_migration_map.md` | ✅ |
| 10 | 提交报告和真实文件位置、代码证据 | 全部结论附 `路径:行号`；逐文件实际打开核对，未按文件名推断 | ✅ |

**未执行的动作（有意）**：未运行 pytest、未启动 Flask/VLM 服务、未跑 HTTP/浏览器 e2e、未做真实分割。原因是这些动作会写入 `output/`、日志或数据库，与「只读 / 不修改任何项目文件」冲突。因此本报告对**运行行为**的判定一律引用 V4.3.1 结项的既有可复核证据，并标注出处，不冒充本次实测。

---

## 2. 基线核实（只读 Git 证据）

```
$ git rev-parse HEAD
9eda6dc56bc031f99a80a33514e5631cd969228f

$ git log -1 --format='%H%n%ci%n%s'
9eda6dc56bc031f99a80a33514e5631cd969228f
2026-11-05 13:39:05 +0800
docs: V4.3.1 正式结项报告

$ git cat-file -t 9eda6dc56bc031f99a80a33514e5631cd969228f
commit
```

- 计划书指定的 V4 稳定基线与当前 HEAD **完全一致**，审计起点有效。
- 近 12 次提交末段：`b0e629b`(V4.3) → `b652b8b`(V4.3.1 分割闭环) → `5def934`(最终报告) → `fafad56`(结项修复) → `9eda6dc`(结项文档)。
- `research/agent_upgrade_v431/final_report.md:26` 宣告「V4 正式结项」；`:220` 明确「后续开发以 V5.0 Agent-first 总体架构方案为准」。
- 版本库规模：`git ls-files` = 310 个文件，其中 162 个 `.py`。
- 审计前工作树已有 **1 个已跟踪文件修改 + 8 个未跟踪文件**（7 个 `v431_*.log` + 1 个 `.workbuddy/memory/2026-11-05.md`；`git status --short --untracked-files=all | wc -l` = 9）。全部为 V4.3.1 期间产生，非本次；清单见 `v4_module_inventory.md` §6。第二轮复核（2026-11-05 20:46）再次确认该状态未变，且未做任何清理。

---

## 3. V4 真实架构还原（与 V5 七层架构对照）

### 3.1 实际调用链（由源码反推，非推测）

```
浏览器 src/ui/teeth_viewer_web.html（4478 行单文件，Three.js 0.160 via unpkg）
   │ requestMode === 'router' → POST /agent/v3/chat（专业版主链路）
   │ 其他模式（rule / vlm）   → POST /agent/chat （第二套管线）
   ▼
src/server/app.py（1333 行单文件 Flask，24 个 @app.route）
   │
   ├─【专业版主链路】_get_v3_pipeline() → scripts/agent_pipeline.py::AssistantPipeline
   │     └─ AgentRouter (router/router.py) ← 纯正则/规则路由，本链路 LLM 不参与
   │           ├─ 身份/能力/闲聊 → assistant_identity / capabilities.registry
   │           ├─ 危险意图 → 解释性拒绝
   │           ├─ build_plan() → 确定性四模板
   │           │      └─ TaskService.start() → SQLite tasks + task_events
   │           │             └─ TaskExecutor(单 worker) → execute_plan()
   │           │                    └─ ToolRegistry.call() → 14 个工具
   │           │                           └─ run_segmentation → SegmentationBackend.run()
   │           │                                  └─ inference/predictor.py::predict_single
   │           │                                         └─ STL/GLB/manifest.json
   │           │             └─ _verify() manifest 核验 + qc.run_full_qc()
   │           ├─ Skill 分类 → dispatcher.run_skill() → 8 个 Skill → ToolRegistry
   │           └─ 未命中 → 只读检索回退 + RAG → 4B 合成文本（**本链路**仅此处用 LLM）
   │
   └─【第二套管线】_get_chat_agent(session_id, agent_mode) → ChatAgent (chat/agent.py:46)
         ├─ agent_mode="rule" → route_rule() 纯规则意图（chat/router.py:100）
         ├─ agent_mode="vlm"  → VLMRouter.route()（vlm/router.py:40）
         │       └─ router_messages() + client.generate_json()（JSON-in-content 工具选择）
         │              → validate_router_payload() → _to_route() 工具/参数映射
         │              → 失败/缺参/非法工具 → ChatAgent 回退规则路由或自然语言兜底
         ├─ VLMResponder 改写模板回答（chat/agent.py:151-169）
         ├─ QCEvaluator 视觉分析（chat/agent.py:298-320）
         └─ ChatAgent._call() → ToolRegistry.call()（chat/agent.py:450）
                └─ 含独立分割确认流 + _unique_chat_output_dir，**不经过 TaskService**
   ▼
前端 setInterval 900ms 轮询 /api/tasks/<id>（SSE 端点已存在但前端未消费）
```

> **第二轮复核重要更正**：第一轮曾写「LLM 未进入 Agent 控制回路 / 4B 只负责知识问答文本合成」。该表述对**专业版主链路**成立，但对整个系统**不成立**：`/agent/chat` 的 `agent_mode="vlm"` 是可达的 HTTP 入口，由 `app.py:179-233` 装配 `VLMRouter`，由 `chat/agent.py:136-148` 用于意图/工具选择，并已有小规模真实模型评测证据（详见 `phase0_review_report.md` §4 关键事实 F1、§5 门槛 D）。V5 的真实缺口是**动态规划/任务图/目标约束的结构化输出与 V5 规模下的模型能力验证**，不是「从零建立结构化输出」。

### 3.2 V5 七层 → V4 落地情况

| V5 层 | V4 对应 | 现状判定 |
|---|---|---|
| 用户交互层 | 单 HTML + Flask 路由 | `IMPLEMENTED`（已实现且 V4 结项验证），但物理上未分层 |
| Agent 核心层 | `AgentRouter` + `planner.py` + `TaskService` + （另一管线的）`VLMRouter` | **部分**：执行与结果评估较完整；`VLMRouter` 在第二套管线中已有 LLM 工具选择/参数生成；但**无独立 Goal Understanding / Context Manager / 动态 Planner / Evaluator&Replanner 模块**，专业版主链路完全无 LLM 规划 |
| 工具调度层 | `tools/registry.py` + `tools/project_tools.py` | `IMPLEMENTED`：权限/校验/超时/审计/统一 envelope 已有；缺 status/version/output_schema/dependencies/产物登记 |
| AI 算法工具 / 工程工具 / 知识工具 | 14 个工具 + `qc.py` + RAG/MCP | `IMPLEMENTED`（14 个工具），但按 V5 命名规范（如 `segmentation.run`）尚未统一 |
| 项目知识与数据层 | `docs/project_kb/`(7 篇)、`src/agent/rag/`、`retrieval/`、`capabilities/` | `IMPLEMENTED`：静态知识与运行时状态已有分离雏形 |
| 任务与产物管理层 | `context/store.py`（files/conversations/tasks/task_events） | **部分**：Task/Event 有，**Artifact/ToolCall/QCReport 缺失** |
| （横切）SSE | `app.py:534` 端点 + 前端 900ms 轮询 | `IMPLEMENTED`（后端）/`NOT_IMPLEMENTED`（前端消费） |

**一句话结论（第二轮修订）**：V4 已经具备「工具调度 + 任务编排 + 结果核验」的可靠骨架，并**在第二套聊天管线中已有 LLM 驱动的结构化工具选择基础**（`VLMRouter` + `validate_router_payload` + 小规模真实模型评测）；但**专业版主链路的理解与规划仍由正则 + 四套固定模板承担，且全系统没有动态任务图/目标约束输出**。V5 的核心工作量是「把已有的结构化输出能力扩展到目标理解与动态规划层，并统一到一条主链路」与「把文件升级为可追溯产物体系」，而不是从零重建执行链，也不是从零建立 JSON 工具调用。

---

## 4. 十大核心子系统审计结论

> 详细代码证据与行号见 `v4_module_inventory.md`；此处给出结论与处置。

| # | 子系统 | 真实位置 | 当前能力（已核实） | 与 V5 目标的关键差距 | 处置 |
|---|---|---|---|---|---|
| 1 | V4.3.1 最终代码 | Git `9eda6dc` + `research/agent_upgrade_v431/*` | 312/312 回归、HTTP 14/14、浏览器 10 步、重启恢复、并发专项 | 无 | **保留**（回归基线） |
| 2 | AgentRouter | `src/agent/router/router.py` | 规则前置拦截 + 三层路由 + 只读检索回退；文件参数唯一注入点 | 关键词匹配，非目标理解；无结构化 goal/constraints；无多轮任务指代 | **保留 + 扩展**（新增上层 Goal/Context，不重写） |
| 3 | Planner | `src/agent/planner.py` | 4 类确定性模板 + 依赖 + resume + 事件 + 唯一输出目录 | 无动态规划、无运行中改计划、plan_version 恒为 1 | **扩展**（并列 v2，保留 v1 回归） |
| 4 | ToolRegistry | `src/agent/tools/registry.py` | READ/SAFE_ACTION/DANGEROUS、Pydantic 校验、确认、超时、审计、统一 envelope | 无 tool_id/version/status/output_schema/side_effects/dependencies；无结果验证与产物登记；超时线程不可强杀 | **扩展**（阶段 1 主战场） |
| 5 | SegmentationBackend | `src/agent/backends/segmentation.py` | 输入校验、自动判颌、cut/no_cut、覆盖保护、磁盘扫描生成 manifest、原子写 | 未以标准工具 schema 暴露；产物未登记为 Artifact | **保留**（`predict_single` 在 :175 确认保留）+ 加 adapter |
| 6 | TaskStore | `src/agent/context/store.py::TaskStore` | SQLite 四表、plan_version、worker_id、事件流、写重试 | 状态跳转无约束；step/artifact/tool_call/qc_report 无独立表；与 `taskstore.py` JSONL 双写 | **扩展**（阶段 3）+ **废弃** JSONL |
| 7 | FileStore | `src/agent/context/store.py::FileStore` + `context/upload.py` | file_id、真实路径、sha256、网格真实解析校验、会话最近文件 | 只管上传原始文件，不管中间/最终产物；无来源链 | **扩展**为 ArtifactStore |
| 8 | QC | `src/agent/qc.py` | 四类四态质检、PASS≠医学正确、NOT_EVALUATED 不编造 | QCReport 不落库、不绑定 task/artifact；`missing_teeth` 命名易与临床缺牙混淆 | **保留 + 扩展** |
| 9 | 前端 3D Viewer | `src/ui/teeth_viewer_web.html` | Three.js 真实网格、单牙显隐/配色、文件卡/任务卡/QC 面板、动态入口 | 4478 行单文件；Three.js 依赖 unpkg CDN；900ms 轮询；仅 3 个动态动作；无五区划分 | **保留 + 拆分**（查看器不动） |
| 10 | API 与测试体系 | `src/server/app.py`、`tests/`(34)、`evals/`(13)、`research/agent_upgrade_v431/` | 24 个路由、SSE 兼容端点、312/312 + 14/14 + 浏览器 e2e + 重启/并发专项 | 单文件 Flask；`/segment`、`/segment-enhanced` 绕过工具层；e2e 为一次性脚本未入 CI | **拆分/收敛 + 扩展** |

---

## 5. V5 目标能力矩阵（严格按 §11 四态标注）

| V5 §1.3 目标 | V4 现状 | 状态 | 证据 / 说明 |
|---|---|---|---|
| 任务理解（自然语言目标 + 多轮上下文） | 专业版正则模式 + 4 类模板；第二套管线 `vlm` 模式由 LLM 做意图/工具分类（固定工具集，非 V5 式 goal/constraints）；`ChatMemory` 12 轮 | **NOT_IMPLEMENTED**（V5 式结构化目标理解）/ `IMPLEMENTED`（意图分类与会话记忆） | `router.py:260-272`、`planner.py:135`、`chat/memory.py:19`、`app.py:196-233`、`vlm/router.py:40-69` |
| LLM 结构化工具选择 / 参数生成（§8.1） | `VLMRouter` 输出 JSON-in-content，`validate_router_payload` 校验；仅 `/agent/chat` 的 vlm 模式可达 | `IMPLEMENTED`（代码）+ `VERIFIED`（小规模真实模型评测，**非 V5 规模**） | `vlm/router.py:40-69,82-161`、`vlm/validators.py:53,69-102`、`vlm/prompts.py:27-40`、`app.py:224-230`、`docs/notes/vlm_4b_validation_results.json` |
| 自主规划（根据目标/文件/工具生成任务图） | 四类固定模板；V3.0 能力审计记录「无多步计划生成」 | **NOT_IMPLEMENTED** | `planner.py:12` 明确「不做自由规划」；`research/agent_upgrade/model_capability_baseline.md:39` T01~T02 = 0 通过 / 2 部分 |
| 动态调整（改目标/暂停/改计划/复用已完成） | `resume` 可从确认点续跑；`cancel` 步骤边界生效 | **IMPLEMENTED**（局部）/ `NOT_IMPLEMENTED`（改计划） | `planner.py:271-277`、`known_issues.md:58-59` |
| 工具调用（统一注册与调度） | 14 工具 + 统一 `ToolRegistry.call()` | **VERIFIED**（实现 + V4 结项运行证据） | `tools/registry.py:138`、`test_qc_module` 14 工具、HTTP 闭环 |
| 结果验证（输出存在/结构/不允许虚报成功） | `TaskService._verify()` 6 项 manifest 核验 + `qc.run_full_qc()` + `ToolResult.ok` | **VERIFIED** | `runtime/service.py:383-428`、`final_report.md:73-76` |
| 文件管理（原始 + 中间 + 最终统一） | 仅原始上传文件入库；产物只在磁盘 | **NOT_IMPLEMENTED** | `context/store.py:23-38`，全仓无 `artifact_id` |
| 任务管理（状态/步骤/事件/历史恢复） | SQLite tasks + task_events + worker_id 重启恢复 | **VERIFIED**（单进程） | `runtime/service.py:46-133`、`restart_recovery_report.md` |
| 用户交互（对话/上传/确认/3D） | 全部具备 | **VERIFIED** | `final_report.md:110-119` 浏览器 10 步 |
| 扩展能力（缺牙/状态/修复） | 无 | **NOT_IMPLEMENTED** | `v4_module_inventory.md` §5 |
| 权限分级 L0/L1/L2 | READ / SAFE_ACTION / DANGEROUS 三级 + 危险意图解释性拒绝 | **IMPLEMENTED**（语义与 V5 略有差异：V4 按工具权限，V5 按操作风险，需映射） | `tools/registry.py:29-32`、`router.py:180-197` |
| SSE 事件推送 | 后端端点存在（DB 0.8s 轮询），前端 900ms 轮询 | **IMPLEMENTED**（后端）/ **NOT_IMPLEMENTED**（前端消费） | `app.py:534-564`、`teeth_viewer_web.html:2795` |
| 能力查询真实来源 | 四态聚合真实注册表 | **VERIFIED** | `capabilities/registry.py:111-134`、`test_assistant_identity` 18/18 |
| 身份问答 / 普通知识问答不误判为工具调用 | 有专门前置分支 | **VERIFIED** | `router.py:379-388`、`test_intent_routing` 17/17 |
| 多进程 / 可中断执行 / 长任务 900s 真实超时 | 单 worker 线程、协作式取消 | **BLOCKED / 未充分验证** | `known_issues.md:43-49`、`tools/registry.py:66-67` |
| 独立测试集与评价指标（缺牙等新工具） | 无 | **NOT_IMPLEMENTED** | — |

> 说明：本审计**不使用 `IMPLEMENTED` 代替 `VERIFIED`**。凡标注 `VERIFIED` 的项均给出 V4.3.1 结项的真实运行证据路径；仅读到代码而无运行证据的标 `IMPLEMENTED`。

---

## 6. 关键差距与阻断项（按对阶段 1 的影响排序）

1. **专业版主链路未用 LLM 做理解与规划**（第二轮修订）。`scripts/agent_pipeline.py:115-117` 直接调 `router.route()`；`:297-326` 中 `client.generate()` 只用于 `_answer_with_rag()` 的知识问答文本合成。但**不能据此说系统没有 LLM 控制回路**：`/agent/chat` 的 vlm 模式由 `app.py:224-230` 装配 `VLMRouter`，`chat/agent.py:136-148` 用它做工具选择，且已有 8 题路由评测（`router_json_rate=1.0`、`router_correct_rate=1.0`）与 20 题工具评测（`format_ok_rate=1.0`）。V5 阶段 2 应**复用并扩展**这套结构化输出基础，而非从零建立；真正待验证的是 V5 式 `goal/constraints/multi-step plan` 输出与更大规模样本（门槛 D）。
2. **两套任务事实源与双聊天管线并存**（第二轮精确化）。SQLite `TaskStore` 与 JSONL `taskstore.py` **按执行路径分流写入，并非同一任务双写**：`TaskService`（SQLite）记录任务化的分割/渲染计划；`record_task()`（JSONL）记录非 defer 路径的同步计划（CLI/REPL 及部分 HTTP 分支）。真正的不一致在于**读取侧**：`/api/tasks` 优先 SQLite、仅当 SQLite 无映射行才回退 JSONL（`app.py:633-686`），而 `query_task_history` 工具只读 JSONL（`project_tools.py:354-355`）——真实分割任务在 JSONL 视图中不可见。详见 `phase0_review_report.md` §5 门槛 B。`/agent/chat` 与 `/agent/v3/chat` 则是两条都能触发真实分割的入口（后者经 TaskService，前者直连工具层）。
3. **产物不可追溯**。磁盘上已有 1300 张 PNG、678 STL、677 GLB、312 JSON（`output/`），但数据库只登记上传文件，无 `source_artifact_id` / `producing_tool`。V5 §5.2 的来源链需要一个新建的 ArtifactStore 与回填策略。
4. **物理分层缺失**。`api/`、`frontend/`、`configs/` 为空目录，所有 HTTP 与 UI 分别在两个超大单文件里。V5 的七层若只做逻辑分层，阶段 6 的前端五区改造将非常困难。
5. **确定性执行器的边界**。线程超时不可强杀、取消只在步骤边界生效、单进程 `worker_id` 恢复假设，都是医疗三维数据场景的高风险点，必须在阶段 3 前给出方案（子进程 + 租约/心跳 + 幂等键）。
6. **能力状态是静态推导**。`capabilities/registry.py:34-35` 把所有 `SAFE_ACTION` 一律标 `DEGRADED`，不探测模型权重/依赖/服务健康度；V5 §2.2C 要求状态来自「真实注册表和运行状态」，需要补运行时探测。
7. **命名与语义混淆风险**。`qc.py:133` 的 `missing_teeth` 是产物完整性检查；若阶段 4 直接复用该名字做临床缺牙识别，会违反「不能把牙齿分割结果直接当成缺牙识别结果」。

完整清单（31 项，含第二轮复核新增 TD-31）见 `v5_technical_debt.md`。

---

## 7. 阶段 0 验收自检（计划书 §9 阶段 0 验收四条）

| 验收要求 | 自检结果 | 证据 |
|---|---|---|
| 每个核心模块都有真实代码位置 | ✅ 25 个模块（M01~M25）全部给出 `路径:行号` 与关键符号；第二轮复核更正原「26」计数错误 | `v4_module_inventory.md` §1 §2 |
| 明确标注保留、扩展、拆分、新增、废弃 | ✅ 五类处置全部使用，逐模块标注 | `v5_migration_map.md` 主表；`v4_module_inventory.md` 处置列 |
| 不允许只根据文件名推断模块功能 | ✅ 逐文件实际打开：`router.py`(509行)、`planner.py`(401行)、`tools/registry.py`(201行)、`project_tools.py`(607行)、`backends/segmentation.py`(259行)、`context/store.py`(351行)、`taskstore.py`(91行)、`runtime/service.py`(428行)、`runtime/executor.py`(58行)、`qc.py`(246行)、`capabilities/registry.py`(151行)、`features/registry.py`(175行)、`context/upload.py`、`schemas.py`、`chat/memory.py`、`chat/router.py`、`skills/__init__.py`、`assistant_identity.py`、`scripts/agent_pipeline.py`(359行)、`src/server/app.py`(1333行，路由全量枚举)、`src/ui/teeth_viewer_web.html`(4478行，关键调用点定位)、`run.py`、`README.md` | 本报告 §4 + inventory |
| 不修改 V4 核心代码 | ✅ `git status --short --untracked-files=no` 审计前后一致（仅审计前既有的 `M docs/notes/v43_flask.log`），未产生新的已跟踪文件改动 | 本报告 §1、§2 |

---

## 8. 阶段提交物清单（计划书 §13.3 要求逐项对应）

| §13.3 要求 | 阶段 0 对应内容 |
|---|---|
| 修改文件清单 | 第一轮：**新增 4 个报告**（无修改、无删除 V4 文件）。第二轮复核：**修正这 4 份报告的事实错误 + 新增 `phase0_review_report.md`**；合计 5 个报告文件，仍无任何 V4 业务代码/配置/数据改动。逐条修改位置与原因见 `phase0_review_report.md` §3 |
| 架构变化说明 | **无架构变化**（审计阶段，V4 代码零改动） |
| 实现报告 | 本报告 §3「V4 真实架构还原」+ §4「十大子系统审计结论」 |
| 测试报告 | **本次未执行测试**（只读约束）。回归基线引用 `research/agent_upgrade_v431/test_report.md`（312/312、HTTP 14/14、浏览器 10 步）、`restart_recovery_report.md`、`browser_e2e_report.md` |
| 真实运行证据 | 本次：Git HEAD/对象类型/提交历史/工作树状态、逐文件源码与行号。历史：V4.3.1 结项的 HTTP 闭环 `task_20261105_133343_d1e27654`（14 颗牙、25.2s、14/14 断言）、浏览器 10 步截图 `screenshots/01~10`、重启恢复 13:05 受控测试 |
| 未完成问题 | `v5_technical_debt.md`（31 项：TD-01~TD-31）+ `research/agent_upgrade_v431/known_issues.md` B 类 10 项 / C 类 12 项；门槛 A~D 状态见 `phase0_review_report.md` §5 |
| Git commit hash | `9eda6dc56bc031f99a80a33514e5631cd969228f`（审计基线，未产生新提交） |

---

## 9. 结论与阶段 1 准入建议

**审计结论：V4.3.1 基线有效、可迁移，V5.0 阶段 0 验收通过（自评，待确认）。**

- V4 已稳定提供：统一工具调用契约、真实分割能力、任务/事件持久化、结果核验与四态 QC、文件上传上下文、3D 可视化、身份与能力认知。这些是 V5 的**回归基线**，阶段 1~3 必须以「不破坏」为硬约束。
- V5 真正需要从零建立的是：**V5 式目标理解（goal/constraints/target_artifacts）、上下文管理、动态规划/重规划、产物体系（Artifact）、状态机**。已有的 `VLMRouter` / `validate_router_payload` / JSON-in-content 工具调用应**复用扩展**，并补齐 V5 规模下的模型能力验收（门槛 D），不是从零建立。
- 最经济的迁移路径是「**在现有确定性骨架之上加一层 Agent 智能，并把文件升级为产物**」，而不是重写。理由：现有 `ToolRegistry.call()` / `TaskService` / `_verify()` 已经满足「工具确定性执行、QC 负责验证」，恰好是计划书 §3.2 中不可交给 LLM 的部分。

**阶段 1（统一工具系统）准入建议（仅建议，不执行）**：

1. 先由用户确认 `phase0_review_report.md` §5 的四项门槛决策：**B（SQLite 为唯一事实源 + JSONL 历史迁移策略）**、**C（`/agent/v3/chat` 为正式入口 + 旧入口兼容）**、**D（4B 模型独立评测方案批准）**；TD-23（工作树遗留改动）只登记不清理，TD-19/TD-17 属文档/白名单一致性修正。
2. 以 `run_segmentation` 为第一个标准工具样板，为 `ToolSpec` 补齐 `tool_id/version/status/input_schema/output_schema/side_effects/dependencies`，**保持 `call()` 返回契约不变**。
3. 建立工具独立调用验收：脱离聊天界面直接调用、非法参数拒绝、失败不返回 `success=true`、结果可追溯。
4. 明确 `/segment`、`/segment-enhanced` 两条绕过工具层的直连推理路由的收敛方式（登记，不在阶段 1 强行删除，避免破坏 V4 回归基线）。
5. 阶段 1 完成并经确认后，方可进入阶段 2。

> 按第十五章规定：**阶段 0 审计报告经确认后，才能进入阶段 1。** 本报告不触发任何开发动作。

---

## 10. 附：本次使用过的只读证据命令（可复核）

```
git -C D:/RE.0 rev-parse HEAD
git -C D:/RE.0 log -1 --format='%H%n%ci%n%s'
git -C D:/RE.0 cat-file -t 9eda6dc56bc031f99a80a33514e5631cd969228f
git -C D:/RE.0 log --oneline -12
git -C D:/RE.0 status --short --untracked-files=no / --untracked-files=all
git -C D:/RE.0 show --stat 9eda6dc / 5def934 / fafad56
git -C D:/RE.0 ls-files | wc -l
ls -la src/ api/ frontend/ configs/ src/server/ src/ui/ tests/ evals/ docs/ research/
wc -l <关键源码文件>
grep -n "^class |^def " src/agent/**/*.py
grep -n "@app.route|ToolSpec(|..." src/server/app.py src/agent/tools/project_tools.py
```
