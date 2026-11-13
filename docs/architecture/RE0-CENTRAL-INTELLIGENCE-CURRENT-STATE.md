# RE0-CENTRAL-INTELLIGENCE-CURRENT-STATE — 中央智能决策系统现状审计（Phase 0）

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001
审计对象：`feature/v5-central-intelligence-001` @ `5d4fa76`（= V5 融合终态 `2e656f3` + Phase 1 后端独立审计）
worktree：`D:\RE.0_central_intel`
审计方式：四路并行深度代码审计（4B 调用链 / Agent Runtime / 工具体系 / 病例上下文与服务面）+ 既有审计报告（`docs/migration/RE0-V5-PHASE1-BACKEND-AUDIT-001/`）交叉核对。全部结论以真实代码 文件:行号 为据。

---

## 1. Git 与现场基线

| 项 | 值 |
|---|---|
| 主 worktree | `D:\RE.0` @ `feature/v5-ui-morphicons-001`（ae9e22e，**不含**融合成果，有并行 Agent 未提交 UI 工作——本任务禁触） |
| 融合线 | `feature/v5-integration` @ `5d4fa76`（本任务基线；含融合 `2e656f3` + 后端独立审计） |
| 本任务 worktree | `D:\RE.0_central_intel` @ `feature/v5-central-intelligence-001`（自 `5d4fa76` 新建，0 dirty） |
| worktree 总数 | 19 个（含 detached 基线）；本任务只操作自己的 worktree |
| 融合线审计裁定 | PASS_WITH_WARNINGS，无 P0/P1（`docs/migration/RE0-V5-PHASE1-BACKEND-AUDIT-001/09_risk_register.md`） |
| 已知风险 R-01 | main 已前进（755c84e→ccbb13e→morphicons 线），V5 正式切换前须 main→integration 合并——**流程项，不属于本任务范围** |

---

## 2. 4B 模型真实身份与调用链

### 2.1 模型身份

| 项 | 值 | 证据 |
|---|---|---|
| 模型 | **Qwen3-VL-4B-Instruct**（默认；回退 Qwen2-VL-2B-Instruct） | `src/agent/vlm/qwen2vl.py:10-12,36-42` |
| 权重 | `D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct`（8.27GB bf16，实测在位） | 同上 + 权重目录 config.json |
| 推理框架 | HuggingFace transformers（实测 5.20.2）+ AutoProcessor + qwen-vl-utils；NF4 bitsandbytes 量化（>6GiB 自动开） | `qwen2vl.py:45-46,146-223` |
| 部署形态 | 独立 venv（`D:\RE.0_vlm_spike\.venv`）独立进程，HTTP `127.0.0.1:8010`；主进程经 `HttpVLMClient`（/generate 180s、/health 3s，无重试）调用 | `run.py:82-150`、`scripts/vlm_service.py`、`src/server/app.py:333-341` |
| 上下文 | 256K（max_position_embeddings=262144）；**代码层零 token 预算管理** | 权重 config.json |
| 工具调用 | **无原生 function calling**；纯 prompt 约定 JSON + 字符串提取 + 一轮修复重试 | `vlm/prompts.py:27-87`、`qwen2vl.py:321-336` |
| 多轮记忆 | **多轮上下文从未进入模型**——`chat/memory.py` 只落盘，`recent()` 零调用；每次调用无状态单轮 | `chat/memory.py:19,30-36` |
| 实测基线 | 4B-NF4 router 正确率 1.0（2B 0.875），VRAM 峰值 4.16GB（RTX 5060 Laptop 8GB） | `docs/notes/vlm_4b_validation_results.json` |

### 2.2 三条调用链现状

**链路 A（V5 工作站，默认入口，本任务主战场）——完全没有接入 4B：**

```
POST /api/v5/chat (v5_agent_api.py:153)
→ V5Agent.handle() (agent_core.py:124)
   ├─ classify() 纯 regex 15 类意图 (v5/intent.py:171)
   ├─ 直答 identity/chitchat/capability 全硬编码 (agent_core.py:147-157)
   ├─ V5Planner.build_plan() 按 intent.kind if-else 组装固定步骤 (planner_v5.py:104-284)
   ├─ V5Executor.execute() 单遍循环 (executor_v5.py:51-189)
   │    → UnifiedToolService.call (unified.py:88) → ToolExecutor (executor.py:93)
   │      pydantic 校验→授权门禁→call_with_timeout→output_schema 校验→审计
   └─ _summarize() 逐字段模板拼接 (agent_core.py:548-597)
```

**结论（任务书 §2.2 特别检查项的回答）：当前 Agent 的规划/下一步决策全部是硬编码规则，4B 从不参与 V5 链路的任何决策。** 代码作者自知（`planner.py:12`「计划是确定性模板，本阶段不做自由规划与运行中改计划」）。

**链路 B（旧查看器聊天「模型版」）——4B 唯一参与决策的链路：** 纯文本且规则路由未截流时，`VLMRouter.route()` 做一次单轮意图分类（四选一 JSON），失败落回规则路由（`chat/agent.py:118-152`）；回答再由 `VLMResponder` 改写润色（失败静默保留模板，`responder.py` + `agent.py:170-173`——已登记的半静默降级点）。

**链路 C（看图 QC）：** `QCEvaluator.analyze_sample`（三视图+12 项确定性指标 → JSON 质检报告），模型数字被程序化指标硬校验（漏报自动补写、越界分数强拉回，`vlm/validators.py:109-115,219-302`）——「模型发现 ∪ 规则指标」，不存在看图编数。

### 2.3 静默降级/伪动态清单（审计发现，编号 D1-D32 见审计原始记录）

关键项：
- **D4** responder 改写失败真静默（不进 HTTP 响应）——`agent.py:170-173`
- **D6** 带网格路径的分割请求绕过模型直接规则提取——`vlm/router.py:41-48`
- **D8-D11** 代码强制改写模型 QC 分数/补写发现——`validators.py`（有标注，非伪造）
- **D20** 两条链路对 4B 视觉能力口径自相矛盾——`router/router.py:222-254` vs 链路 C
- **D31** 零上下文长度管理（当前单轮 prompt 小，实际不炸，代码层无防护）

---

## 3. Agent Runtime 审计（融合线，质量较高）

### 3.1 架构与文件

| 模块 | 位置 | 职责 |
|---|---|---|
| V5Agent 门面 | `src/agent/v5/agent_core.py:32-54,124-200` | handle() 主流程：票据预检→意图→规划→执行→落库→签票 |
| GrantAuthority | `src/agent/v5/authorization.py` | 一次性票据：256bit token、11 项绑定校验（plan/version/step/tool/args_digest/task/principal/conversation…）、同点重签压制、revoke_plan、find_live 幂等、审计脱敏（token 只记前 6 位） |
| V5Planner | `src/agent/v5/planner_v5.py:104-284,290-367` | 模板计划 + replan（version+1、需确认步骤不得降级） |
| V5Executor | `src/agent/v5/executor_v5.py:51-189` + 评估器 :195-378 | 单遍执行 + 逐步真实评估（分割牙数>0 三源、QC FAIL 判失败、产物数>0）——「不谎报成功」 |
| UnifiedToolService | `src/agent/tools/unified.py` | V5 tool_id 别名→V4 真实工具，同一执行内核 |
| ToolExecutor | `src/agent/tools/executor.py:93-222` | pydantic 校验→状态门禁→票据门禁→超时→契约校验→审计 |
| TaskService/TaskStore | `src/agent/runtime/service.py`、`src/agent/context/store.py` | SQLite（WAL、迁移链 v1-v6、IMMEDIATE 事务、写重试）；终态集 TERMINAL |
| 启动恢复 | `src/agent/v5/recovery.py:172-279` | 只读事实源 + reconcile；待确认→重签票；票据不落盘（ADR-004） |
| Character | `src/character/`（interfaces/manager/integration/adapters） | 单向展示投影，绝不写任务状态；P3 JSONL 桌宠通道（`pet_channel.py`，只写状态词不写业务数据） |

### 3.2 任务状态机（实际观测值）

- Task：CREATED / READY / WAITING_FOR_INPUT / PLANNING / RUNNING / WAITING_FOR_CONFIRMATION / COMPLETED / FAILED / CANCELLED / INTERRUPTED（10 值，无中央枚举，散落字符串）
- Plan：pending / needs_input / running / needs_confirmation / completed / failed / cancelled / interrupted（8 值）
- Step：pending / running / succeeded / failed / skipped / needs_confirmation / interrupted（7 值）

### 3.3 已有防护（可复用）

单工具超时（900/600/300/120s）、步骤级取消检查、同确认点单票、票据一次性消费、重规划作废旧票、终态任务票作废、参数摘要绑定、输出目录唯一化、重启恢复不盲目重跑、SSE 600s deadline、迁移备份+版本超前拒启、上传白名单、pydantic 双向契约校验、单 worker 队列、会话文件归属校验。

### 3.4 缺失（本任务须补）

1. **无任务级总时长/循环上限**——replan 可无上限反复调用，无频控
2. **无重复调用检测**（同任务同工具同参数去重表缺失）
3. **幂等性声明未落地**（registry 自检承认 M3-B 遗留差距）
4. **V5 chat 路径无取消**；`/api/tasks/<id>/cancel` 对 chat 任务会把库状态写成 CANCELLED 而实际线程仍在跑（状态与现实脱钩）
5. **会话上下文 dict 无锁**（`_v5_state["contexts"]`，v5_agent_api.py:111-117）
6. **超时工具线程不可杀**（Python 线程本质限制，已知）

### 3.5 双状态机问题（重要架构事实）

V4 编排（后台线程 + READY/WAITING_FOR_INPUT 词表）与 V5 编排（同步 + CREATED 词表）**共生共存**于同一 TaskService/同一张表，另有 API 层第三份拼写漂移映射（WAITING_CONFIRMATION 缺 FOR_，v5_agent_api.py:272-277）。运行时同一任务只有一条链路处理，但任何按状态串判断的代码都可能踩不一致。**本任务不得新建第二套状态机**（任务书 §4.3 铁律）；后续改造以 V5 编排为主链、映射表收敛为 V5 词表。

---

## 4. 工具体系审计

### 4.1 注册工具 21 个（全部真实实现，无虚构）

- **V4 项目工具 14 个**（`src/agent/tools/project_tools.py`）：list_samples / get_sample_info / get_metrics / get_render_summary / detect_jaw（真实 .pth CNN）/ check_mesh / explain_fdi / search_docs（BM25）/ run_quality_control / query_task_history / **run_segmentation**（requires_confirmation, 900s）/ **render_sample**（600s）/ **prepare_report**（300s）/ **export_report**（120s）
- **医学影像工具 7 个**（`src/agent/tools/imaging_tools.py`，12 项契约完备）：validate_imaging_input / **collect_imaging_result**（确认+幂等）/ list_artifacts / get_artifact / get_qc_report / get_viewport_manifest / export_artifacts（确认+显式 non_idempotent）
- **V5 统一层 8 个 tool_id**（`unified.py` 别名 + capability.list），全部委托同一 ToolExecutor

### 4.2 run_segmentation 真实推理链（全链无桩）

```
project_tools.py:472 _run_segmentation（path_guard）
→ backends/segmentation.py:90 SegmentationBackend.run（格式白名单 .obj/.stl/.ply；jaw=auto→真实 CNN models/jaw_classifier_latest.pth 置信 0.70；mode=auto→标注 JSON 有无）
→ src/inference/predictor.py:1679 predict_single
   预处理: load_mesh→trim_crown_only(0.5mm)→PCA 归一→voxelize 128³→双通道(占据+凹度)
   前向:   torch.inference_mode + amp.autocast → UNet3D(src/train/model.py:72, out=15=背景+14牙)
   后处理: 闭运算/保最大连通/距离过滤→三线性概率采样→补洞→滤孤岛→凹槽吸附
   导出:   export_teeth_split → tooth_<FDI>.stl/.glb
→ manifest.json（磁盘扫描产物生成 fdi_ids + SHA-256 + re0_git）
→ 自动 _prepare_report（三视图+metrics.json）
权重：models/finetuned/{lower,upper}_unet_best.pth（实测在位）
```

### 4.3 契约两代并存

- imaging 7 工具：output_schema 被 executor 强制核对、幂等如实分层
- V4 14 工具：6 字段冻结契约；idempotency 全 unknown、无 output_schema（声明落后于实现，实现层幂等闸门其实良好）

### 4.4 三个 registry 关系（无冲突，互补）

`tools/registry.py`（ToolSpec+ToolRegistry，执行内核权威）← `v5/capability_resolver.py`（V5 四态包装）← `capabilities/registry.py`（V4 聚合面）+ `features/registry.py`（上传交互面）。数据源都是真实注册表/真实文件。

---

## 5. 专业能力真实状态

### 5.1 牙齿分割（生产主力）——真实、可用

见 §4.2。QC 四类程序化检查（`src/agent/qc.py`：input/result/output/task，四态不降级）+ VLM 视觉层（数字被硬校验）+ prepare_report 数据供给层，三层分工明确。

### 5.2 缺牙识别——当前分支无；`feature/v5-missing-tooth-001` 分支有真实实现

当前分支仅有：期望全集−检出的朴素减法（`vlm/evaluator.py:79`，注释自知"分割未检出≠缺牙"）+ VLM 缺牙 finding 硬约束（不许编造）。

missing 分支（HEAD 91b38a6）**真实实现**（非 stub）：
- `src/missing/states.py` 七态（PRESENT/MISSING/SUSPECTED_MISSING/UNDETERMINED/OUT_OF_SCAN/IMPACTED_OR_UNERUPTED/UNSUPPORTED）+ ToothEvidence/ToothFinding（禁止单一 MISSING 布尔）
- `src/missing/engine.py` 八规则决策表 R0-R8（智齿不默认缺、视野外、阻生、修复体不判缺、嵴低平+间隙判 MISSING≥0.75、连续缺牙降级 UNDETERMINED 引文献、对称缺→SUSPECTED≤0.6、证据不足兜底）+ 矛盾证据 -15% 惩罚
- `src/missing/arch.py` 14 槽位模板 + 匈牙利匹配；`src/missing/pipeline.py` v1 证据链（E1 分割质心 + E3 邻间隙比 + 弓曲线拟合 + 缺位插值[明确标注非真实中心]）；`src/missing/mesh_evidence.py` E2 骨证据 v2（嵴顶相对深度分段校准）
- `src/server/missing_api.py` 4 端点真实任务化（task_id/事件/FAILED 如实落库）
- 测试 7 套件（自述"不依赖权重/网络"），自报 v1 限制：修复体/阻生检测器未接入→UNDETERMINED 占比高（诚实兜底设计）

**判定：符合任务书 §3.2「已实现」标准的是几何证据引擎 v1； trained 缺牙识别模型不存在，model_info 必须如实声明。**

### 5.3 牙齿修复——全库零实现

仅 missing 分支决策表 R4 留有 `kind="restoration"` 证据槽位（无任何代码产生该证据）。任务书要求的业务边界调查（龋损充填/缺失修复/牙冠/固定桥/种植/修复体设计）只能落到 NOT_CONFIGURED 契约预留。

### 5.4 CBCT/DICOM——**不存在**（任务书预期的重大缺口）

全库无 case_id、无 CBCT/DICOM/NIfTI 读取（grep 零命中）。系统输入是 OBJ/STL/PLY 网格。任务书 §8「原始 CBCT 基础信息读取」在当前资产下**不可接入**，只能 NOT_CONFIGURED + 如实登记，不得伪造。

---

## 6. 病例上下文体系

- **没有 case 实体——sample 即病例**。数据散在四处：`output/agent/agent_context.db`（files/conversations/tasks/task_events/task_artifacts/chat_messages，迁移 v1-v6）、`artifacts/artifact_registry.sqlite3`（artifacts/qc_reports/samples，v1-v3）、磁盘 `output/<sample_id>/`（manifest.json + tooth_*.stl/glb + agent/metrics.json）、遗留 `output/agent/tasks.jsonl`
- V5 会话上下文 `WorkspaceContext`（v5/context.py）纯内存，重启即丢
- RAG（BM25 文档/代码检索）与 project_retrieval 均不索引病例业务数据
- 已有读路径可复用：`taskstore.py:69 query_tasks`、`store.py:371 tasks_of_sample`、`artifacts.py:106 sample_from_manifest`、imaging_tools 的 list_artifacts/get_qc_report/get_viewport_manifest
- **病例上下文组装机制（Phase 6）的最佳落点**：跨四源只读聚合器 + v5_artifacts_api 同款 Blueprint 模式；持久化如需新表走迁移链 v7

---

## 7. 服务器与前端

- Flask（`src/server/app.py:49`），端口 8000；VLM 服务 8010；run.py 默认开 `/v5/pages/workbench.html`
- V5 蓝图：`/api/v5/chat|files|sessions|sessions/<sid>/messages|plans/<pid>|capabilities|health|startup` + artifacts 蓝图 6 端点（samples/<id>/artifacts|qc|viewport-manifest、tasks/<id>/artifacts、artifacts/<id>[/file]）
- V4 端点并存：/agent/chat（模型版旧链）、/agent/v3/chat、/api/tasks/<id>[/confirm|cancel|events]（伪 SSE=0.8s 轮询）
- Character：任务状态权威=TaskStore，Character 单向投影（`integration.py:5-9` 红线）；生产只挂 CompanionPetAdapter；Character 页轮询 `/api/v5/character`
- 测试：45 个独立可执行脚本（`python tests/test_xxx.py`，44 Python + 1 mjs），无 pytest 配置；核心：test_v5_agent_core / test_tool_executor_v5(27 用例) / test_v431_recovery / test_char_full_chain(12 链路) 等

---

## 8. 真实缺口汇总（→ 后续 Phase 的输入）

| # | 缺口 | 任务书对应 | 严重度 |
|---|---|---|---|
| G1 | V5 主链 0 次模型调用，4B 不参与任何决策 | Phase 1/3 核心 | **最高** |
| G2 | 无动态工作流循环（观察→再决策不存在；replan 仅用户手动触发） | Phase 3 | **最高** |
| G3 | 4B 无原生 function calling / guided decoding / 多轮上下文管理 | Phase 1/3 | 高 |
| G4 | 工具契约两代并存（V4 无 output_schema/幂等声明） | Phase 2 | 中 |
| G5 | 缺牙分析未在基线（分支上已有真实 v1 引擎） | Phase 5 | 中 |
| G6 | 修复能力零实现（只能预留） | Phase 5 | 如实预留 |
| G7 | CBCT/DICOM 读取不存在 | Phase 4 | 如实预留 |
| G8 | 病例上下文无聚合点、会话上下文易失 | Phase 6 | 中 |
| G9 | 无任务级循环/时长护栏、重复调用检测 | Phase 3/7.3 | 高 |
| G10 | 双状态机三映射未收敛 | Phase 3 | 中（不得新建第二套，收敛即可） |
| G11 | 静态预留页（缺牙/修复工作区）不存在 | Phase 7 | 中 |
| G12 | V5 chat 无取消；cancel 端点状态脱钩 | §7.4-9 | 中 |
| G13 | 多轮记忆形同虚设（memory.recent 零调用） | Phase 6 | 中 |

## 9. 可复用资产清单（改造不动它们）

GrantAuthority 全套、ToolExecutor 门禁内核、V5Executor 评估器、TaskStore/迁移框架、recovery、Character 单向投影 + P3 通道、21 个真实工具、分割推理全链、QC 三层、RAG 基建、missing 分支引擎（可移植）、4B HTTP 服务与 HttpVLMClient/generate_json 模式。

## 10. 本任务改造范围声明（最小风险路径）

1. **不动**：授权核心语义、QC 阈值、分割算法与权重、生产库、其他 Agent 的 morphicons UI 工作（主 worktree 的脏文件）
2. **新建**：4B 决策层（V5Brain，规则回退 fail-closed）、病例上下文组装器、缺牙/修复工具注册与静态页、护栏（循环/时长/重复调用）、测试
3. **收敛**：状态映射以 V5 词表为准（新增收敛代码，不删 V4 兼容路径）
4. **移植**：missing 分支 src/missing/* + missing_api.py + 测试（引擎自包含，无 UI 依赖）→ 工具化接入
