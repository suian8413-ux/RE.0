# 四主线任务板（A/B/C/D）

**批次**：`V5-BATCH-20261106-001`　**依据**：手册 §1.2、§2.2、第十三章、第十七章第四步
**状态词**：严格使用手册 §1.3 的 10 态；`IMPLEMENTED` 不得直接标 `ACCEPTED`

## 文件所有权表（§13.1，以真实目录为准）

| 文件区域 | 主责 | 共享/冲突处理 |
|---|---|---|
| `src/agent/v5/`、`src/agent/tools/`、`src/agent/runtime/service.py` | A 线 | 与 D 线测试共享；改 `service.py` 需通知 C 线 |
| `src/server/v5_agent_api.py`、`src/server/app.py` | A 线（蓝图）/ C 线（旧路由） | **`app.py` 为共享文件**：蓝图注册在 `:113-115`，任何修改需按 §13.2 暂停一方并提交变更申请 |
| `src/ui/v5/` | B 线 | `api_client.js` 为 A/B 共享契约面 |
| `src/ui/teeth_viewer_web.html`（★受保护） | 无（禁止修改） | 只读提取；修改需单独授权 |
| `src/inference/predictor.py`（★受保护） | 无（禁止修改） | 只读调用 |
| `src/agent/context/store.py` | A 线 | 与 C 线迁移共享，DDL 变更需契约更新 |
| `tests/`、`evals/`、`research/agent_upgrade_v5/progress/` | D 线 | 台账由 D 线维护 |
| `research/agent_upgrade_v5/*_contracts.md` | 集成负责人 | 冻结后修改需走契约变更流程 |

## A 线｜Agent 架构（LangGraph / LangChain / 工作流 / 恢复）

| 任务 ID | 名称 | 前置 | 输入 | 允许修改 | 禁止修改 | 状态 | 验收证据 |
|---|---|---|---|---|---|---|---|
| A-00 | 阶段 0.5 环境隔离（独立 worktree + 独立 venv + 独立测试配置 + 依赖锁定） | G0 通过 + **用户单独授权** | `phase0_test_baseline.md`、requirements.txt | 新 worktree 内 | 主环境 `.venv`、生产数据 | **BLOCKED**（授权未给） | 环境说明、Python/依赖版本、清理规则 |
| A-01 | LangChain 模型接入 8 项验证 | A-00 | 模型服务地址（不写 Key） | 新 worktree | 生产数据 | NOT_STARTED | 8 项记录 + 延迟 + 失败情况 |
| A-02 | LangGraph 最小 StateGraph（START→understand→plan→execute→evaluate→END） | A-00 | — | 新 worktree | 真实业务工具 | NOT_STARTED | 节点/State/条件边/错误处理测试 |
| A-03 | Tool Registry 适配（只读模拟工具 → 模拟分割，禁绕过 Registry） | A-02 | `tools/protocol.py`,`registry.py` | 新 worktree | 底层业务函数直调 | NOT_STARTED | Schema/发现/参数/权限/异常转换测试 |
| A-04 | 人工确认 Interrupt/Resume（含刷新后仍显示等待确认） | A-02 | — | 新 worktree | — | NOT_STARTED | 6 项验证（中断不执行、错误确认不恢复…） |
| A-05 | Checkpoint 真实进程重启恢复（同 thread_id，不重复调工具） | A-02 | — | 隔离 Checkpointer | 生产 DB | NOT_STARTED | 9 项测试 + **一次真实进程重启日志** |
| A-06 | TaskService 同步映射（conversation_id/task_id/graph_thread_id/plan_id/step_id/operation_id） | A-02 | `phase0_task_data_audit.md` | 新 worktree | 生产 DB | NOT_STARTED | 9 场景节点写入矩阵 |
| A-07 | 幂等（稳定 operation_id，进程终止恢复不重跑） | A-05 | — | 新 worktree | — | NOT_STARTED | 5 步模拟测试 |
| A-08 | 动态重规划（3 步 Plan，Step2 失败，保留成功步骤、Plan 版本+1） | A-02 | `planner.py`,`agent_core.py` | 新 worktree | — | NOT_STARTED | 7 项预期验证 |
| A-09 | G0.5 门禁（依赖锁定/最小工作流/适配/Checkpoint/测试/日志/风险） | A-01~A-08 | 全部 | 文档 | 业务代码 | NOT_STARTED | 门禁报告 |
| A-10 | 修契约偏差：`plan_snapshots` 缺失、5 个未实现端点、SSE/前端协议冲突、双状态映射 | G0 通过 | `phase0_api_inventory.md` §5、`phase0_task_data_audit.md` §7 | 契约文档 + A 线代码 | `app.py` 旧 24 路由行为 | NOT_STARTED | 契约一致性矩阵 + 回归 |

**A 线三条不可破坏边界**（前序 v2.0 计划书）：LangGraph 不取代 TaskService；Checkpoint 不取代 Plan Snapshot；模型不绕过 Tool Registry。

## B 线｜新 UI（九页面 / 工作台 / 交互 / 3D 集成）

| 任务 ID | 名称 | 前置 | 状态 | 验收证据 |
|---|---|---|---|---|
| B-01 | 核对 U2 设计基线（9 份真实设计文件逐页 + 参考图） | — | NOT_STARTED | `ui_u2_design_mapping.md`；参考图缺失必须报告，不得声称已比对 |
| B-02 | 建立前端目录骨架（app/pages/components/styles/api/state/agent/tasks/viewer/files/artifacts/capabilities/settings） | B-01 | NOT_STARTED | 每目录职责说明；禁止全部逻辑写进单 HTML |
| B-03 | 设计令牌统一（颜色/字体/间距/圆角/阴影/状态色/组件高度/面板宽度/最大宽度） | B-01 | NOT_STARTED | `tokens.css` 单一来源；各页不得自定变量 |
| B-04 | 九页面基础路由（标题/导航/主体/加载/错误/空态/返回路径 + 刷新恢复） | B-02,B-03 | NOT_STARTED | 9 页浏览器刷新测试 |
| B-05 | 主工作台（12 步，3D 视口为核心，不得为对话压缩视口） | B-02 | **IN_PROGRESS**（现有 `workbench.html` 502 行，布局骨架已有，3D/牙位/产物为占位） | 对照 U2 逐项比例 + 浏览器截图比较 |
| B-06 | 前端 API 层（Base URL/超时/JSON/上传/下载/错误/取消/加载态/认证） | B-02 | **IMPLEMENTED**（`api_client.js` 78 行，12 方法；但 `api.files()` 指向不存在路由） | Mock 与真实 API 明确区分；每方法数据结构 |
| B-07 | 状态管理（Conversation/Task/Plan/Viewer/Case/Artifact/QC 分离） | B-02 | **IMPLEMENTED**（`store.js`+`states.js`；Case 切换清理未验证） | 病例切换清理、任务切换不串数据 |
| B-08 | 补齐缺失 4 页（`04_case_files`/`05_artifacts_qc`/`06_tool_capability`/`08_states_gallery`） | B-04 | NOT_STARTED | 4 页真实 HTML + 截图 |
| B-09 | 3D 视口接入（共享模块提取，见 `phase0_3d_viewer_audit.md` §3） | B-05 + 行为测试 | NOT_STARTED | 13 项必测（首次/多次加载、切换、缩放旋转平移、选择、resize、离开重进、失败、不存在） |
| B-10 | 真实首屏验收 B-8（启动 Flask → 浏览器 → 10 项检查 → 截图） | B-05 | **ACCEPTED**（前序阶段 1 交付：`a1u3_impl/A1U3_phase1_delivery_report.md` + 5 张截图；但服务当前未运行，需重新验证） | 启动命令/地址/截图/API 记录/Git diff |

## C 线｜功能迁移（V4.3.1 盘点 / 适配 / 迁移）

| 任务 ID | 名称 | 前置 | 状态 | 验收证据 |
|---|---|---|---|---|
| C-01 | 建立功能 ID（`LEG-FILE-001` 等 15 类） | — | **ACCEPTED**（`phase0_legacy_feature_inventory.md` 15 类表） | 每 ID 对应旧入口/函数/API/新页/组件/接口/测试/状态 |
| C-02 | 新旧功能映射 + 兼容 Adapter 设计 | C-01 | NOT_STARTED | 旧链路 → 新链路对照；优先复用既有业务函数 |
| C-03 | 迁移前对照测试（记录旧版输入/参数/输出/错误/产物/反馈） | C-01 | NOT_STARTED | 每项旧行为基线；旧缺陷单独登记 |
| C-04 | 文件上传迁移 15 步 + 8 类异常 | C-02,C-03 | **IMPLEMENTED**（V5 `/api/v5/files` 已实现白名单/sha256/归属校验；缺进度展示、刷新后重查、8 类异常测试） | 不得仅凭 HTTP 200 判成功 |
| C-05 | 病例加载迁移（切换病例清理 6 项） | C-02 | NOT_STARTED | A 病例产物不得显示在 B 病例 |
| C-06 | 分割链路核对（UI → `predict_single` 真实入口，禁按函数名推断） | C-01 | **ACCEPTED**（`phase0_api_inventory.md` 链 1、`phase0_frontend_interaction_inventory.md` 链路 1） | 输入/颌位/参数/输出/权重/GPU/超时/状态/格式/错误类型 |
| C-07 | 快速分割入口 12 步 + 结果 9 项检查 | C-06 | NOT_STARTED | 输出目录/文件存在/大小/格式/牙数/牙位/可加载/QC/可展示 |
| C-08 | Three.js 共享模块提取 12 步 | 行为测试先行 | NOT_STARTED | **保护文件零改动** |
| C-09 | Artifact / QC / 导出迁移 | C-02 | NOT_STARTED | QC 区分算法结果/QC 结果/人工复核/验收结果 |
| C-10 | 修 4 个旧前端缺陷（D-1/D-2/D-3/D-8 等） | **用户单独授权**（受保护文件） | **BLOCKED** | 证据+影响+方案+回滚，见 `phase0_legacy_feature_inventory.md` §旧缺陷 |

## D 线｜质量保障（测试 / 审查 / 回归 / 验收）

| 任务 ID | 名称 | 前置 | 状态 | 验收证据 |
|---|---|---|---|---|
| D-01 | 建立 progress/ 八台账 + 批次记录 | — | **ACCEPTED**（本批次） | 8 文件 + `V5-BATCH-20261106-001.md` |
| D-02 | 阶段 0 全量只读审计（0-1~0-8） | — | **ACCEPTED**（本批次 8 报告） | 真实路径/函数名/API/调用链/未知项/风险 |
| D-03 | 测试基线 + 隔离证明 + 实跑 3 个隔离测试 | — | **ACCEPTED**（27/27、10/10、13 项，前后哈希不变） | `phase0_test_baseline.md` |
| D-04 | 补齐测试体系（pytest 或统一收集器、conftest 强制 root 隔离） | G0 通过 | NOT_STARTED | 一条命令全量回归；生产哈希前后校验 |
| D-05 | V5 HTTP 层测试（9 个 handler × 10 类 API 测试） | D-04 | NOT_STARTED | 正常/缺参/错参/无权限/不存在/依赖失败/超时/重复/幂等/错误结构 |
| D-06 | 浏览器测试（首屏/导航/切换/输入/确认/拒绝/上传/任务查询/3D 加载/结果/错误/刷新） | B-09 | NOT_STARTED | 截图 + 操作记录 |
| D-07 | 端到端真实业务用例（**I0 不得用 Mock 冒充**） | C-07,B-09,A 线 | NOT_STARTED | 输入/操作/预期/实际/产物路径/日志/截图/时间/代码版本 |
| D-08 | 每批次 diff 审查 + 保护边界 + 生产哈希 + 契约一致性 | 长期 | **IN_PROGRESS** | 12 项修改后标准操作（§2.4） |
| D-09 | 生产 DB 变更 P0-R1 复核（备份对比、写入者确证） | 用户提供授权/备份 | **BLOCKED** | 页级 diff + 无数据丢失证明 |

## 依赖与 READY 判定（§14.1）

- 当前所有后续任务依赖 **G0 门禁通过**；G0 结论见 `phase0_g0_gate_report.md`
- A 线 A-00 另需**用户单独授权**（前序 v2.0 计划书明确阶段 0.5 需授权）
- C-10 另需**用户单独授权**（手册 §16 保护文件）
- 手册 §17 第五步要求「不得因 A 线验证未完成而停止 B 线首屏建设」→ **B-04/B-05/B-08 与 A 线可并行**，但本批次为阶段 0 只读审计，不启动任何实施，停在 G0 用户审查点

---

## 批次 `V5-BATCH-20261106-002` 状态更新（2026-11-06 21:55，本节为当前权威）

**门禁定义已重建**：见 `gate_g0_g8_definition.md`（G0~G8，阶段 0.5 为 G7 前置验证）。
**文件所有权与冲突规则**：见 `file_ownership_conflict_register.md`。

### A 线｜Agent 架构

| 任务 | 上批次状态 | **当前状态** | 证据 |
|---|---|---|---|
| `A-00` 隔离环境 | BLOCKED（未授权） | **ACCEPTED** | `stage0_5_environment_and_risks.md` §一：独立 worktree + venv + 隔离 DB |
| `A-01` LangChain 模型接入 | NOT_STARTED | **ACCEPTED** | T02，15/15 断言（8 项能力） |
| `A-02` 最小 StateGraph | NOT_STARTED | **ACCEPTED** | T03，18/18；`workflow.py` |
| `A-03` Tool Registry 适配 | NOT_STARTED | **ACCEPTED** | T04，14/14；3 个模拟工具，禁绕过 |
| `A-04` 人工确认 | NOT_STARTED | **ACCEPTED** | T05，20/20；跨进程 interrupt |
| `A-05` Checkpoint 重启 | NOT_STARTED | **ACCEPTED** | T06，13/13；23 个独立 PID，真实进程重启 |
| `A-06` TaskService 同步 | NOT_STARTED | **ACCEPTED** | T07，20/20；真实 TaskService 隔离落库 |
| `A-07` 幂等 | NOT_STARTED | **ACCEPTED** | T08，5/5；执行前置去重 |
| `A-08` 动态重规划 | NOT_STARTED | **ACCEPTED** | T09，9/9；version 1→2 |
| `A-09` 技术验证门禁 | NOT_STARTED | **NEEDS_REVIEW** | `stage0_5_technical_validation_report.md`；124/124，待用户审查 |
| `A-10` 契约偏差修复 | NOT_STARTED | **BLOCKED**（7 项待决策 + 修订契约冻结） | `api_contract_implementation_matrix.md` §三 |

新增 A 线任务（正式集成前置，需授权）：`A-11` 异常注入测试（checkpoint↔TaskService 双写不一致）、`A-12` `plan_snapshots` 方案实施（G7）、`A-13` 真实 UnifiedToolService 适配。

### B 线｜新 UI

| 任务 | 状态 | 说明 |
|---|---|---|
| `B-01` U2 设计基线核对 | READY（只读） | 九份设计文件已定位；对照报告待产出 |
| `B-02`~`B-04` 目录/令牌/九页面路由 | NOT_STARTED | — |
| `B-05` 主工作台 | IN_PROGRESS | 502 行骨架；3D/牙位/产物为占位，**不计入已实现** |
| `B-06` API 层 | IMPLEMENTED（部分） | `api.files()` 指向不存在路由；SSE 消费冲突 |
| `B-08` 补齐 4 个缺失页面 | NOT_STARTED | `04/05/06/08` 完全缺失 |
| `B-09` 3D 视口接入 | NOT_STARTED | 需先有行为测试（见 `phase0_3d_viewer_audit.md` §3） |
| `B-10` 真实首屏验收 | **NOT_STARTED（G1 重新验收）** | 历史成果已追认但不认定通过 U3；服务当前未运行 |
| `B-11` SSE 前端 EventSource 改造 | **BLOCKED**（D-05 待裁定） | `sse_protocol_remediation_design.md` 方案 B |

### C 线｜功能迁移

| 任务 | 状态 | 说明 |
|---|---|---|
| `C-01` 功能 ID | ACCEPTED | 批次 001：15 类 |
| `C-01b` **完整 20 字段迁移矩阵** | **ACCEPTED** | `v431_migration_matrix.md`：20 feature × 20 字段 + 五类分类 |
| `C-02` 新旧映射 + 统一 Adapter 契约 | **IN_PROGRESS**（冻结待用户） | 矩阵各节第 17 项给出逐项 Adapter 草案 |
| `C-03` 迁移前对照测试 | NOT_STARTED | — |
| `C-04` 文件上传迁移 | IMPLEMENTED（部分） | 缺进度展示/刷新重查/8 类异常测试 |
| `C-06` 分割链路核对 | ACCEPTED | `phase0_api_inventory.md` 链 1 |
| `C-07` 快速分割入口 | NOT_STARTED | 静态入口卡不计入已迁移 |
| `C-08` Three.js 共享模块 | NOT_STARTED | 受保护文件零改动 |
| `C-09` Artifact/QC/导出 | NOT_STARTED | — |
| `C-10` 旧前端缺陷修复 | **BLOCKED**（受保护文件需授权） | 4 项缺陷已登记 |

### D 线｜质量保障

| 任务 | 状态 | 说明 |
|---|---|---|
| `D-01`~`D-03` 台账/审计/测试基线 | ACCEPTED | 批次 001 |
| `D-04` 测试体系补齐 | NOT_STARTED（READY 设计） | 无 pytest/收集器 |
| `D-05` V5 HTTP 层测试 | NOT_STARTED | 9 handler 零 HTTP 测试 |
| `D-06` 浏览器测试 | NOT_STARTED | — |
| `D-07` 端到端真实业务 | NOT_STARTED | I0 禁 Mock |
| `D-08` 每批次 diff/边界/契约审查 | **ACCEPTED**（本批次） | `change_log.md` 12 项核对 |
| `D-09` 生产 DB 变更 P0-R1 复核 | **IN_PROGRESS** | 补充报告已交付；页级 diff 需备份/授权 |
| `D-10` 门禁定义与 P0 关闭计划 | **ACCEPTED** | `gate_g0_g8_definition.md`、`g0_condition_closure_plan.md` |
| `D-11` 文件所有权与冲突登记 | **ACCEPTED** | `file_ownership_conflict_register.md` |
| `D-12` 阶段 0.5 证据归档 | **ACCEPTED** | `stage0_5/evidence/` 13 文件 |

### 并行约束（指令 §六）

1. 先明确文件所有权 → `file_ownership_conflict_register.md` §一
2. 共享接口先冻结契约 → 修订版 API 契约待用户冻结
3. 不得让多个 Agent 同时修改同一关键文件 → `app.py` 专项规则 §二
4. 每个小批次完成后立即测试 → 阶段 0.5 单套件即出断言
5. 每次合并前检查 diff 与受保护文件 → 本批次无合并
6. 每次合并后运行集成回归 → 待后续批次
7. 失败记录根因/修复/回归证据 → 3 轮失败处理已记录
8. 未满足门禁的任务不得标 `ACCEPTED` → 本表所有 `ACCEPTED` 均有证据

**B/C 线并行已获用户批准**，但本批次两者均只做文档/审计，无写冲突。**本批次完成后停止，提交审查报告。**
