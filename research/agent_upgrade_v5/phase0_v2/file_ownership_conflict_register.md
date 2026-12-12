# 文件所有权与并行开发冲突登记表

**批次**：`V5-BATCH-20261106-002`　**依据**：G0 审查决策 §六、手册第十三章
**原则**：先明确文件所有权 → 共享接口先冻结契约 → 不得让多个 Agent 同时修改同一关键文件。

---

## 一、文件所有权表（以阶段 0 真实目录盘点为准）

| 文件/目录 | 主责线 | 共享方 | 冲突风险 | 修改前置条件 |
|---|---|---|---|---|
| `src/agent/v5/`（`agent_core.py`/`planner_v5.py`/`executor_v5.py`/`intent.py`/`context.py`/`capability_resolver.py`） | **A** | D（测试） | 中 | 契约冻结 + 影响分析（调用链见 `phase0_api_inventory.md` 链 3） |
| `src/agent/tools/`（`protocol.py`/`registry.py`/`executor.py`/`unified.py`/`project_tools.py`） | **A** | C（工具复用） | 中 | C 线只能**调用**，不得改工具语义 |
| `src/agent/runtime/service.py`（TaskService 18 方法） | **A** | C、D | **高** | 唯一任务事实源；任何改动需通知 C/D 并跑双方测试 |
| `src/agent/context/store.py`（5 表 DDL） | **A** | C、D | **高** | DDL 变更需契约更新 + 迁移/回滚方案 + 生产 DB 写入授权 |
| `src/server/v5_agent_api.py`（9 handler） | **A** | B（`api_client.js` 消费） | 中 | 端点/字段变更必须同步 B 线与修订契约 |
| `src/server/app.py`（24 条旧路由 + 蓝图注册 `:113-115`） | **C**（旧路由）/ **A**（蓝图注册） | A、B、C、D | **最高** | **共享文件**：见 §二 |
| `src/ui/v5/js/api_client.js` | **B** | A（契约面）、D（测试） | 中 | URL/字段变更需与修订契约一致；`request()` 与 SSE 分离见 SSE 设计 |
| `src/ui/v5/js/store.js`、`states.js` | **B** | — | 低 | 状态分离（Conversation/Task/Plan/Viewer/Case/Artifact/QC） |
| `src/ui/v5/pages/*.html`、`css/*` | **B** | — | 低 | 禁止把全部逻辑写进单 HTML |
| `src/ui/teeth_viewer_web.html` | **无（★受保护）** | — | — | **禁止修改**；缺陷修复需用户单独授权（指令 §九） |
| `src/inference/predictor.py` | **无（★受保护）** | — | — | **禁止修改** |
| `src/agent/planner.py`、`qc.py`、`backends/segmentation.py` | **C** | A（调用） | 中 | 不得改变核心分割算法/牙位/产物/QC 语义 |
| `tests/`、`evals/` | **D** | A、B、C | 低 | ROOT 依赖测试仅 worktree 运行 |
| `research/agent_upgrade_v5/*_contracts.md` | **集成负责人** | 全线 | 高 | 冻结后修改走契约变更流程 |
| `research/agent_upgrade_v5/progress/`、`phase0_v2/`、`stage0_5/` | **D** | 全线 | 低 | 台账由 D 线维护，其他线提交证据 |
| `D:\RE.0_v5_stage05_langgraph\stage0_5\` | **A（阶段 0.5）** | D（证据） | 低 | 隔离 worktree，不并入主仓 `src/` |
| `output/agent/`（生产数据） | **无（★受保护）** | — | — | 只读；写入需明确授权（P0-R1） |

---

## 二、共享文件 `src/server/app.py` 的专项规则（§13.2）

该单文件同时承载：① 24 条既有路由（A0 §一:10 红线「不修改行为」）；② `:113-115` V5 蓝图注册；③ `_get_task_service()` `:101-111`；④ SSE 端点 `:539-569`。

| 规则 | 内容 |
|---|---|
| 暂停一方 | 任一时刻只允许一条主线持有 `app.py` 写权；另一方暂停该文件相关任务 |
| 变更申请 | 提交：原因、影响面（哪些路由/消费者）、兼容方案、测试计划、回滚方案 |
| 决策 | 由统一集成负责人决定修改顺序并登记 |
| 修改后 | 跑**双方**测试：旧路由 24 条回归 + V5 蓝图 9 handler HTTP 测试 |
| 更新契约 | 同步 `api_contract_implementation_matrix.md` 与修订版 API 契约 |
| 重新合并 | 合并前检查基线/冲突/共享契约/测试/受保护文件/用户资料/生产数据/Git diff |

**当前状态**：本批次 `app.py` **零改动**。SSE 修复设计方案 B 明确「后端零改动」（`sse_protocol_remediation_design.md` §四.1），因此不会触发该共享文件写权冲突；若用户改选方案 A/C（需改 `app.py:539-569`），必须先申请红线豁免。

---

## 三、当前冲突登记（本批次实证）

| ID | 冲突点 | 涉及线 | 证据 | 处置 | 状态 |
|---|---|---|---|---|---|
| `CF-001` | `api_client.js:67` 把 SSE 端点当 JSON 消费；后端为 SSE | A（后端事实）/ B（前端） | `sse_protocol_remediation_design.md` §一 | 共享接口先冻结：SSE 方案由用户裁定（D-05），裁定前双方均不得单方改动 | **BLOCKING** |
| `CF-002` | `api_client.js:69` 调不存在的 `/api/files/list`；`/api/v5/files` 为契约外新增 | A / B / 集成负责人 | `api_contract_implementation_matrix.md` §四 | 修订契约纳入 `/api/v5/files` 后，B 线改 `api.files()`；A 线不得删该端点 | OPEN |
| `CF-003` | 两套错误 envelope（旧 `{code,msg}` / 新 `{ok:false,...}`） | A / B / C | 契约 §5 vs `app.py` 24 路由 | 待决策 D-07；建议仅 V5 端点用新 envelope，旧路由零改动 | OPEN |
| `CF-004` | 两套状态词与两套映射表（`service.py:20-29` 8 态 / `agent_core.py:159-167` 7 态） | A / C | `phase0_task_data_audit.md` §4 | A 线统一映射层，C 线 Adapter 消费；改前通知 D 线补测试 | OPEN |
| `CF-005` | `ChatStore.__init__` 实例化即 `executescript` → 任何导入/构造都可能写库 | A / D | `store.py:402-406`；P0-R1 | D 线隔离纪律；A 线正式集成时改为显式 `ensure_schema()`（需授权） | OPEN |
| `CF-006` | `v5_agent_api.py:35` 兜底 `TaskService(PROJECT_ROOT)` 指向生产库 | A / D | `phase0_task_data_audit.md` §4 ⑥ | 阶段 0.5 验证代码**不导入**该模块；正式集成需消除兜底 | OPEN |
| `CF-007` | 主仓 `run.py` 默认入口已改新工作台，旧 UI 仅保留 `/viewer` | B / C | `run.py:75-79`；`teeth_viewer_web.html:1348` | 旧 UI 退出需单独授权；当前双入口并存，无冲突 | MONITORED |
| `CF-008` | 3 个既有 worktree + 1 个新隔离 worktree 共用同一 Git 对象库 | 全线 | `git worktree list` | 本批次只在 `feature/v5-stage0.5-langgraph` 写文件，主仓只加文档；**无并发写同一文件** | CLEARED |

**本批次结论**：**未发生任何多 Agent 同时修改同一关键文件的情况**。主仓新增全部为 `research/agent_upgrade_v5/` 下文档/台账；隔离 worktree 新增全部为 `stage0_5/` 下验证代码；两者路径不重叠。

---

## 四、合并前检查清单（§13.3，逐项）

| # | 检查 | 本批次结果 |
|---|---|---|
| 1 | 分支基线 | `main@83c2897`；新分支 `feature/v5-stage0.5-langgraph` 自该点切出 ✅ |
| 2 | 冲突 | 无（`git status` 主仓仅新增未跟踪文档目录） ✅ |
| 3 | 共享契约 | 契约差异矩阵已产出，**修订版待用户冻结** ⚠ |
| 4 | 测试 | 隔离 124/124 通过；主仓 3 个隔离测试前批次 27/27+10/10+13 项 ✅ |
| 5 | 受保护文件 | `teeth_viewer_web.html`/`predictor.py` 哈希未变 ✅ |
| 6 | 用户资料 | 未触碰（组会报告/桌面导出目录） ✅ |
| 7 | 生产数据 | 哈希前后一致（只读核对） ✅ |
| 8 | Git diff | 仅新增 Markdown/JSON/LOCK；零既有文件修改 ✅ |
| 9 | 合并后集成回归 | **本批次未执行任何合并**（隔离验证代码按指令不并入主仓） → N/A |

## 五、每小批次标准动作（§六第 4~7 条）

1. 每个小批次完成后立即测试 → 阶段 0.5 单套件即出断言结果，失败保留现场并 3 轮修复
2. 每次合并前检查 diff 与受保护文件 → 本批次无合并
3. 每次合并后运行集成回归 → 待后续批次
4. 失败必须记录根因、修复和回归证据 → 见 `stage0_5_technical_validation_report.md` §五

## 六、隔离纪律（与 P0-R1 联动）

- 后续测试**必须使用隔离数据库**（指令 §二第 6 条）：已在 `stage0_5_environment_and_risks.md` §二写成强制规则
- ROOT 依赖型测试一律在 worktree 运行（`a0/A0_integration_test_plan.md:9-12`），端口 8021 专用
- 任何生产数据库写入必须重新授权；`progress/risk_register.md` P0-R1 保持 OPEN
