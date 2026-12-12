# RE.0 V5.0 阶段 0 — 技术债与风险清单（Technical Debt）

- 基线：`9eda6dc56bc031f99a80a33514e5631cd969228f`
- 来源：本次只读代码审计（逐文件核对行号） + `research/agent_upgrade_v431/known_issues.md` + `final_report.md` §8/§10
- 严重度：**S0**＝**阻断阶段 1 启动** / **S1**＝阻断后续阶段（2~3）或阶段 1 必须给出方案 / **S2**＝可延后（阶段 4~6） / **S3**＝仅需记录、非代码缺陷
- 状态：`OPEN`（V4 遗留，未处理）/ `KNOWN`（V4 结项已登记）/ `BY_DESIGN`（V4 有意的范围边界，V5 需新建）
- 条目数：**TD-01~TD-31，共 31 项**（TD-31 为第二轮复核新增）。分布见 §7。
- 本文件只登记，**不修复**。

> **第二轮复核修订（2026-11-05）**：按 `phase0_review_report.md` §3 修改清单修正 TD-01（双写表述）、TD-04（重大事实错误）、TD-06/TD-30 严重度、TD-23 计数、TD-16 证据，并新增 TD-31（阶段 1 回归保护遗漏）。原有正确结论保留；严重度重分配是为了区分「阻断阶段 1」与「阻断后续阶段」，不是降低问题重要性。

---

## 1. 架构与事实来源类

| ID | 严重度 | 技术债 | 代码/材料证据 | 对 V5 的影响 | 建议阶段 | 状态 |
|---|---|---|---|---|---|---|
| TD-01 | **S0** | **两套任务事实源并存（第二轮精确化：按执行路径分流写入，并非同一任务双写）**：SQLite `TaskStore` 记录 `TaskService` 任务化的分割/渲染计划；JSONL `taskstore.py` 由 `record_task()` 记录非 defer 路径的同步计划，且 `plan_worth_recording()` 只收含 SAFE_ACTION 的计划。状态词汇也不同（`succeeded/needs_review/failed/pending` vs `CREATED/RUNNING/…`） | `src/agent/context/store.py:221-351`；`src/agent/taskstore.py:19-23,30-66`；写入点 `router/router.py:423-424,443-444`；`runtime/service.py` 无 JSONL 引用；**读取侧**：`app.py:633-686` `/api/tasks` 优先 SQLite、仅当无映射行才回退 `query_tasks()`；`project_tools.py:354-355` `query_task_history` 只读 JSONL；`output/agent/tasks.jsonl` 实测 66 行、`agent_context.db` 483328 字节 | 同一「历史任务」问题在不同入口得到不同答案：真实分割任务（SQLite）在 `query_task_history` 视图中不可见；若 SQLite 有任意记录，66 条 JSONL 历史在 `/api/tasks` 中被整体隐藏。阶段 3 新增 Artifact/Step/Event 前必须先确定唯一事实源 | 1（**确定事实源方向与历史保护策略**）/ 3（实际收敛） | `OPEN` |
| TD-02 | S1 | `plan_version` 字段存在但**从不递增** | `planner.py:65` 默认 1、`:269-270` 仅兜底设为 1；`context/store.py:55` 列、`:280-282` 支持写入但无调用方传增量；`service.py:146` 固定传 1 | §5.4 要求「修改计划时递增 plan_version 并保留旧计划」，当前无实现基础 | 3 | `OPEN` |
| TD-03 | S1 | 计划是**确定性四模板**，无自由规划、无运行中改计划 | `planner.py:12` 文件头明确声明；`:131-243` 四个模板 + `return None` | §2.2D / §3.3 的核心目标全部未实现 | 2→3 | `KNOWN`（`known_issues.md:58`） |
| TD-04 | **S1**（第二轮由 S0 下调：属阶段 2 阻断项，不阻断阶段 1） | **专业版主链路未用 LLM 做理解/规划；但全系统并非「LLM 未进入控制回路」**（第二轮更正第一轮重大事实错误） | 主链路：`scripts/agent_pipeline.py:115-117` 直接调 `router.route()`、`:297-326` `client.generate()` 仅在 `_answer_with_rag()`，意图为正则 `router/router.py:260-272`。**反证**：`app.py:196-233` 在 `agent_mode="vlm"` 时装配 `VLMRouter(client, registry.specs())`；`chat/agent.py:136-148` 用其做工具选择、`:151-169` VLMResponder 改写、`:306-309` QCEvaluator 视觉分析；`vlm/router.py:40-69,82-161` + `vlm/validators.py:53,69-102` + `vlm/prompts.py:27-40` 实现 JSON-in-content 工具调用/参数生成/校验/异常兜底；真实模型评测 `docs/notes/vlm_4b_validation_results.json`（4B-NF4 8 题，`router_json_rate=1.0`、`router_correct_rate=1.0`）、`docs/notes/config_c2_results.json`（tools n=20 `format_ok_rate=1.0`） | 真实缺口是「V5 式 goal/constraints/多步任务图的结构化输出」与「V5 规模下的模型能力验收」，以及「LLM 能力未统一到专业版主链路」；**不是从零建立 JSON 工具调用**。`model_capability_baseline.md:39` 已记录 T01~T02 任务规划 0 通过/2 部分 | 2 | `OPEN` |
| TD-05 | S1 | 意图识别硬编码正则与关键词，且**两套并存** | `router/router.py:180-197`（危险规则）、`:260-272`（身份/能力/闲聊）、`:338-356`（能力问法）；`chat/router.py:100-... route_rule` | §2.2A「不允许只依靠关键词匹配」；新增意图需改代码；两套规则可能产生不一致回答 | 2 | `OPEN` |
| TD-06 | **S1**（第二轮由 S0 下调：属阶段 3 阻断项；阶段 1 只需在 ToolSpec 预留产物登记钩子） | **无 Artifact 体系**：只登记上传原始文件，中间/最终产物只在磁盘 | `context/store.py:23-38` files 表字段；全仓 `grep artifact_id / source_artifact / producing_tool / ArtifactStore` 无命中；`output/` 实际有 1300 PNG / 678 STL / 677 GLB / 312 JSON | §5.2 来源链（原始→预处理→分割→单牙→分析→修复候选）无法追溯 | 3 | `OPEN` |
| TD-07 | S1 | 无 `ToolCall` / `QCReport` 持久化 | `qc.py:33` QCReport 为内存 dataclass；`io/audit.py:12 AuditLogger` 有 `audit_id`（`tools/registry.py:141`）但未与 `task_id/step_id` 关联；`context/store.py` 无对应表 | §5.1 八类对象缺两类；执行记录与质检结论不可按任务检索 | 3 | `OPEN` |
| TD-08 | S1 | **任务状态机无约束**：`update()` 可写任意 status | `context/store.py:265-293` 直接拼 UPDATE；`TERMINAL` 集合(:224) 只在 `service.py:173` 的 cancel 分支使用；`_PLAN_TO_TASK`(:20-29) 只有 8 态 | §5.3 要求 12 态并「限制非法跳转」 | 3 | `OPEN` |
| TD-09 | S1 | `ToolSpec` 缺 V5 §4.1 要求的全部元数据 | `tools/registry.py:90-98` 仅有 name/description/permission/arguments_model/handler/requires_confirmation/timeout_s/tags；无 `tool_id/version/status/output_schema/side_effects/dependencies`；无结果验证与产物登记钩子 | 阶段 1 主战场；工具能力无法被 Capability Resolver 与 Planner 可靠查询 | 1 | `OPEN` |
| TD-10 | S1 | 工具超时**线程不可强杀**，可能产生迟到产物 | `tools/registry.py:62-86`，注释 :66-67 明确「Python 无法安全强杀线程」；`known_issues.md:44` 单元桩证明超时后线程仍写文件 | 长时间分割 + 产物登记会造成「工具报失败但磁盘后来出现文件」，直接违反「不允许虚报成功」 | 3（方案）/ 1（登记） | `KNOWN` |
| TD-11 | S1 | 重启恢复假设**单进程**，`worker_id` 多进程会误判 | `runtime/service.py:42-43,46-86`；`known_issues.md:48`「多进程会误判另一进程的活跃任务」 | §12 风险表「长时间计算→独立进程或可管理 worker」；任务恢复需租约/心跳 | 3 | `KNOWN` |
| TD-12 | S1 | 取消只在**步骤边界**生效，分割内部不可中断 | `runtime/executor.py:41-47` 协作式标记；`planner.py:282-289` 步骤前检查；`known_issues.md:47` | §3.3「用户要求暂停」在执行中无法即时生效 | 3 | `KNOWN` |
| TD-13 | S2 | SSE 后端是 **0.8s DB 轮询**，前端是 **900ms HTTP 轮询** | `app.py:534-564`（`time.sleep(0.8)` + `events(task_id)` 全量扫）、`:536` docstring「前端当前用轮询」；`teeth_viewer_web.html:2795 setInterval(tick, 900)`，全文件无 `EventSource` | §6.3 要求事件驱动；当前不是真推送，且前端未消费已有端点 | 3 / 6 | `KNOWN`（`known_issues.md:60`） |
| TD-14 | S2 | 前端是 **4478 行单文件**，Three.js 依赖 unpkg CDN | `src/ui/teeth_viewer_web.html` 4478 行；`:1764` `"three": "https://unpkg.com/three@0.160.0/..."`；`known_issues.md:50` 代理阻断时模块不执行 | §6.1 五区工作台改造困难；离线/内网不可用 | 6 | `KNOWN` |
| TD-15 | S2 | `api/`、`frontend/`、`configs/` 为**空目录**，物理分层缺失 | `ls -la` 三目录 0 文件；实际 API 在 `src/server/app.py`(1333行)、UI 在 `src/ui/`(单文件) | 计划书七层架构易被误读为已分层；阶段 6 拆分工作量大 | 1（登记） | `OPEN` |
| TD-16 | S1 | **双聊天管线且是两条可独立触发真实分割的链路**：`/agent/chat`（ChatAgent，规则/VLM 双模）与 `/agent/v3/chat`（AgentRouter + TaskService） | `app.py:249` vs `:421`；`app.py:179-233` 装配 `VLMRouter`；`chat/agent.py:46,136-148,448-450,845-852`（`_execute_action` 直连 `registry.call`，**不经过 TaskService**，无 task_id/事件/重启恢复/manifest 核验）；`router/router.py:92`；前端 `teeth_viewer_web.html:3027`（`requestMode === 'router'`）vs `:3078`；`project_tools.py:418-435` 两条链路共用同一个 `_run_segmentation → SegmentationBackend` | 同一句话走不同入口结果可能不同；直接删除旧入口会破坏 V4.3.1 可回归的分割路径与唯一的 LLM 结构化工具选择实现；V5 阶段 1 的 `ToolSpec`/`specs()` 改动会同时影响两条链路（见 TD-31） | 2 | `OPEN` |
| TD-17 | S2 | **格式白名单三处不一致**：上传 `.obj/.stl/.ply`，工具层同，后端多 `.off` | `context/upload.py:20`；`tools/project_tools.py:101`；`backends/segmentation.py:20` 含 `.off`；`features/registry.py:44` 注释却写「上传/校验/分割三处必须一致」 | 工具层会拒绝 backend 支持的格式，或能力回答与实际不符 | 1 | `OPEN` |
| TD-18 | S2 | 硬编码绝对路径 + **三套 venv** | `run.py:52` `D:\RE.0_vlm_spike\.venv\...`；`project_tools.py:122-125` `D:\RE.0_agent\.venv\...`；`README.md:32-38` 三套环境表；`assistant_identity.py:51-55` 模型目录 | 部署可移植性差；V5 若引入 worker 子进程会更复杂 | 1 | `OPEN` |

## 2. 语义、诚实性与文档一致性类

| ID | 严重度 | 技术债 | 代码/材料证据 | 对 V5 的影响 | 建议阶段 | 状态 |
|---|---|---|---|---|---|---|
| TD-19 | S2 | 文档与代码数字不一致 | `capabilities/registry.py:25` 注释「当前 13 个」，实际 `ToolSpec(` 14 次（`project_tools.py:136-202`）；`test_report.md:33` 写「四态 QC、14 工具」；`final_report.md:8,195` 把 `fafad56` 记为 HEAD，实际 HEAD 已是 `9eda6dc` | 能力回答/文档若被引用会误导；审计报告必须以代码为准 | 1 | `KNOWN` |
| TD-20 | **S1** | **`missing_teeth` 命名与临床缺牙混淆** | `qc.py:133-139` 检查的是「manifest `fdi_expected` vs 实际 `tooth_*.stl`」的**产物完整性**，不是临床缺牙识别 | §4.4 明确「不能把牙齿分割结果直接当成缺牙识别结果」；若阶段 4 复用该检查会产出伪临床结论 | 1（改名/文档）→4 | `OPEN` |
| TD-21 | S1 | 能力状态**静态推导**，非运行时健康探测 | `capabilities/registry.py:34-35` 把所有 `SAFE_ACTION` 一律标 `DEGRADED`；`:91-108` `_special()` 硬编码三条能力状态；`_local_tools()` 只查注册表存在性，不查权重/依赖/服务 | §2.2C「状态必须来自真实注册表和运行状态」；前端「不展示虚假的能力状态」无法保证 | 1→2 | `OPEN` |
| TD-22 | S2 | `capability_answer()` 硬编码 5 步流程文本 | `features/registry.py:72-80` 把流程写成固定文案，而真实计划由 `planner.py:155-210` 模板决定 | 用户被告知的流程与实际计划可能不一致（违反「不虚报」） | 2 | `OPEN` |
| TD-23 | **S0** | 审计前工作树已有 **1 个已跟踪修改 + 8 个未跟踪文件**（第二轮更正原「9 个未跟踪」） | `git status --short --untracked-files=all`：`M docs/notes/v43_flask.log`（`git diff --stat` = 94 insertions）、`?? docs/notes/v431_*.log`(**7** 个)、`?? .workbuddy/memory/2026-11-05.md`(1 个)；`wc -l` = 9 行（含 M 行）；`final_report.md:199` 也记录该 log 未提交。第二轮复核 20:46 复查状态未变 | 阶段 1 若直接开发，会混入 V4 遗留改动，无法给出干净的 commit hash（§13.3）。**禁止 `git clean`/覆盖/擅自提交**，只能由用户确认处置 | 1 前 | `OPEN` |
| TD-24 | S1 | 两套确认语义 | `scripts/agent_pipeline.py:56-68` `_confirm()` 在 `not sys.stdin.isatty()` 时**一律拒绝**；Web 路径靠 `defer_plan=True` + `TaskService.confirm()` 绕过 | 同一工具在 CLI / HTTP 下确认行为不同，权限模型不统一 | 2 | `OPEN` |
| TD-25 | S2 | 计划**双写**：文件 + 数据库 | `planner.py:395-401 save_plan()` 写 `output/agent/plans/<plan_id>.json`；`service.py:216,238` 同时写 `tasks.plan_json` | 阶段 3 引入 plan_version 后两份快照可能不一致 | 3 | `OPEN` |
| TD-26 | S2 | 两条直连推理路由**绕过工具层** | `app.py:758 /segment`、`:867 /segment-enhanced` 直接调 `predict_single*` | 绕过权限/审计/产物登记，违反 §4.2 统一生命周期 | 1 登记 / 3 收敛 | `OPEN` |
| TD-27 | S2 | 动态入口仅 3 个动作且 `qc` 恒不可用 | `features/registry.py:116-174`：segment / segment_and_check / check；`:171-174` `qc` 固定 `enabled=False` | §6.2 要求按「文件+任务状态+工具+权限+产物+工作区」动态生成，当前远未覆盖 | 6 | `OPEN` |

## 3. 验证与工程化类

| ID | 严重度 | 技术债 | 代码/材料证据 | 对 V5 的影响 | 建议阶段 | 状态 |
|---|---|---|---|---|---|---|
| TD-28 | S1 | e2e / 并发 / 重启 / 超时是**一次性脚本**，未纳入 CI | `evals/v431_stage_e2e/{http_e2e,concurrency_check,restart_recovery}.py`；`final_report.md:212` 明确建议「纳入常规 CI」 | §11 五层验收若靠手工跑，无法保证每阶段「不破坏旧功能」 | 1 起 | `KNOWN` |
| TD-29 | S2 | 缺牙/牙位/状态/修复工具**无独立测试集与评价指标** | 全仓无对应模块或数据集定义；`known_issues.md:64-65` 列入 V5 | §9 阶段 4/5 验收要求「独立测试集和评价指标」，需从零建立 | 4~5 | `BY_DESIGN` |
| TD-30 | **S3**（第二轮由 S2 下调：属范围说明，非代码缺陷，使 S3 图例落到实处） | 范围说明：阶段 0/复核轮均未运行任何测试或服务，也未打开 SQLite 库 | 阶段 0 只读约束，见 `v5_architecture_audit.md` §1、`phase0_review_report.md` §2 | 本报告的 `VERIFIED(运行)` 全部引用 V4.3.1 结项证据，不是本次实测；阶段 1 起必须真实复跑 | 1 | `BY_DESIGN` |
| TD-31 | **S1** | **阶段 1 回归保护遗漏：冻结契约清单未列全 `ToolRegistry` 的消费方**（第二轮复核新增） | `v5_migration_map.md` §3 原 `ToolResult` 行只列 `planner/router/pipeline`；实际还有 `chat/agent.py:450 ChatAgent._call()`、`chat/agent.py:444 registry.get().requires_confirmation`、`app.py:225 VLMRouter(client, registry.specs())` → `vlm/prompts.py:9 _compact_specs()`。两条链路共用同一 `ToolRegistry`（`project_tools.py:418-435`） | 阶段 1 扩 `ToolSpec`/`specs()` 时若只回归专业版主链路，会静默破坏 `/agent/chat` 的 `rule`/`vlm` 模式与 LLM 工具选择提示词；必须在阶段 1 同时冻结 `specs()` 字段并加入双链路回归 | **1** | `OPEN`（第二轮新增，已同步修正 `v5_migration_map.md` §3 与 A05/A23） |

---

## 4. V4 结项已登记的 B 类「已实现但未充分验证」项（原样继承）

来源：`research/agent_upgrade_v431/known_issues.md:39-52`。这些项**不能**在 V5 验收中被当作 `VERIFIED`。

| # | 项目 | 缺失证据 |
|---|---|---|
| B1 | 多会话并发压力 | 只做 1 分割 + 1 聊天 + 1 上传，未做 N 会话长时间压测 |
| B2 | 真实 900s 超时 / 迟到产物 | 未让真实分割跑到 900s；未核对真实 GPU 任务迟到产物 |
| B3 | 一个任务超时后其他任务继续 | 单 worker 需等超时返回，未做队列恢复测试 |
| B4 | 前端网络异常清理 loading | 未在浏览器注入断网/500 |
| B5 | 取消执行中的分割 | 只在步骤边界生效，分割内部不可中断 |
| B6 | 多进程部署 | 假设单进程，`worker_id` 会误判 |
| B7 | SQLite 瞬时 readonly 根因 | 只做写重试，未定位 Windows/WAL/文件锁根因 |
| B8 | CDN 离线兼容 | Three.js 走 unpkg，测试用 `--no-proxy-server` 绕过 |
| B9 | 有头浏览器/跨浏览器 | 仅系统 Chrome headless 1440×1000 |
| B10 | 报告导出 | `agent/reports/` 可选，缺失即 QC WARNING，未自动导出 |

> **重复登记检查（第二轮）**：§4/§5 是 V4.3.1 `known_issues.md` 的**原样继承索引**，不是新增 TD 条目，故不产生重复编号。交叉引用关系：B2↔TD-10、B5↔TD-12、B6↔TD-11、B8↔TD-14、C1↔TD-03、C3↔TD-13、C10↔TD-14、C12↔TD-28、C2↔TD-02。这些条目在 TD 表中给出代码证据与影响，在 §4/§5 中保留 V4 结项的原始措辞，属**有意的双视图引用**而非重复登记。唯一新增编号是 TD-31。

---

## 5. V4 结项留给 V5 的 C 类需求（与计划书章节对照）

来源：`known_issues.md:56-69`，已与计划书 §9 阶段 2~6 对齐。

| V4 C 类 | 计划书对应 | 阶段 | 本次审计确认的 V4 基础 |
|---|---|---|---|
| 动态任务重新规划 / 依赖重算 | §2.2D、§3.3、§9 阶段 3 | 3 | `PlanStep.depends_on` 已有（TD-03） |
| 暂停 / 恢复 / plan_version 递增 | §5.3、§5.4 | 3 | `resume` + `plan_version` 字段已有（TD-02） |
| SSE 前端消费 | §6.3 | 3 | 后端端点已有（TD-13） |
| 多轮任务指代 | §2.2B | 2 | 仅 `ChatMemory` 12 轮 + 会话最近文件，无任务/产物指代 |
| 界面认知地图 / 项目知识系统 | §8.3 | 2~6 | `docs/project_kb/` 7 篇 + RAG/MCP 已有 |
| 缺牙识别 / 牙齿状态分析 | §4.4、阶段 4 | 4 | **无**（注意 TD-20 命名陷阱） |
| 修复候选设计 / 修复结果 QC | §4.5、阶段 5 | 5 | **无** |
| 进程级取消 / 可中断执行器 | §12 风险表 | 3 | 单 worker 线程（TD-10/11/12） |
| 多进程租约与心跳 | §12、§5.5 | 3 | `worker_id` 单进程假设 |
| Three.js 本地化 | §6.1 | 6 | CDN 依赖（TD-14） |
| 自动报告导出 / QC 解释 | §6.1 区域四 | 4~6 | `export_report` 工具已有 |
| CI 化验收 | §11、§13.3 | 1 起 | 一次性脚本（TD-28） |

---

## 6. 阶段 1 准入门槛（建议，需确认）

以下 4 项建议在阶段 1 动工前闭环，否则会带着冲突事实源进入开发：

1. **TD-23（门槛 A）**：确认 `M docs/notes/v43_flask.log` 与 **8 个**未跟踪文件的处置（保留/提交/忽略），确保阶段 1 有干净起点；**不得由开发 Agent 自行清理**。
2. **TD-01**：确定 SQLite 为唯一任务事实源，明确 `taskstore.py` 的废弃时间点与历史 JSONL 的迁移策略。
3. **TD-19 / TD-17**：修正能力注册表注释数量与三处格式白名单，使「能力回答」与真实代码一致。
4. **TD-04 / A21 / 门槛 D**：现有 4B **已有**小规模真实模型证据（8 题路由 `router_json_rate=1.0`/`router_correct_rate=1.0`、20 题工具 `format_ok_rate=1.0`、50 题金标），但**不足以证明适合 V5 的结构化目标输出与多步规划**；应批准一次独立的 V5 规模评测方案（含 JSON 稳定性、意图分类、工具选择、参数生成、缺参澄清、非法调用、输出异常、澄清场景），本轮不启动推理、不训练、不微调、不改模型配置。
5. **TD-31（第二轮新增，门槛 B/C 的前置）**：阶段 1 冻结契约必须包含 `ChatAgent._call()` 与 `VLMRouter.specs()` 两个消费方，并把双链路回归纳入阶段 1 验收。

> 阶段 0 / 复核轮不执行以上任何一项，仅登记。门槛 A~D 的 PASS / BLOCKED / UNVERIFIED 判定见 `phase0_review_report.md` §5。

---

## 7. 严重度分布与分级说明（第二轮复核）

| 严重度 | 数量 | 条目 | 含义 |
|---|---|---|---|
| **S0**（阻断阶段 1 启动） | 2 | TD-01、TD-23 | 需在阶段 1 动工前由用户做出决策/确认；均为**决策类**，非本轮可自行修复的代码缺陷 |
| **S1**（阻断后续阶段 / 阶段 1 需给方案） | 17 | TD-02,03,04,05,06,07,08,09,10,11,12,16,20,21,24,28,31 | 阶段 2~3 的主要工作量；阶段 1 只需预留接口与回归 |
| **S2**（可延后至阶段 4~6） | 11 | TD-13,14,15,17,18,19,22,25,26,27,29 | 体验/工程化/文档一致性，不阻断 Agent 闭环 |
| **S3**（仅需记录） | 1 | TD-30 | 范围说明，非代码缺陷 |
| **合计** | **31** | 2 + 17 + 11 + 1 = 31 | — |

> 复核结论：**未把所有问题标记为高优先级**。S0 仅 2 项（6.5%），并已逐项说明为何阻断阶段 1；S1 中的 TD-04/TD-06 由第一轮的 S0 下调，理由是它们分别属于阶段 2/阶段 3 的阻断项，标 S0 会误导阶段 1 的资源分配。该调整**不改变问题本身，也未删除任何条目**。
