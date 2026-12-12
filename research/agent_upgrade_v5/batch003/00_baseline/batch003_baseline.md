# BATCH 003 · 统一基线（A003-01 主文件）

**批次编号**：`V5-BATCH-20261107-003`（指令给定）　**实际执行日期**：2026-11-06（F-08 命名日期差异如实保留）
**任务 ID**：A003-01　**主责**：D 线　**权限**：R0/R1　**状态**：**ACCEPTED（文档产出）**
**证据等级**：VERIFIED（文件系统实测 + Git 命令 + 只读哈希）
**来源**：`reports/batch003_initial_preflight_report.md` §一~§七、`reports/pre003_review_decision.md`、`progress/master_progress.md`、`phase0_v2/*`
**未决事项**：所有 P0 保持 OPEN；`API-DEC-D05`（SSE 方案）、修订契约冻结、统一 Adapter 契约冻结待用户裁定

## 1. 环境与 Git 基线（实测）

| 项 | 值 |
|---|---|
| 主仓 | `D:\RE.0`，分支 `main`，HEAD `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| worktree | 4 个：`D:/RE.0`[main]、`D:/RE.0_v5_phase1_1`[dbfd555]、`D:/RE.0_v5_phase1_2`[83c2897]、`D:/RE.0_v5_stage05_langgraph`[83c2897, `feature/v5-stage0.5-langgraph`] |
| 服务 | 8000/8021 无 LISTENING；未启动 Flask |
| 未提交修改 | `M docs/notes/v43_flask.log`（唯一已跟踪修改，未清理） |
| 未跟踪 | `.workbuddy/memory/*`、`docs/notes/*log`、`research/agent_upgrade_v5/` 下 15 个历史目录/文件 + 本批次 `batch003/` |
| 生产文件 | `tasks.jsonl 38ea250927a5`、`agent_context.db 46805f36c421`、`plans/ 198`、TVW `c223d521f649`、`predictor.py f8d6fd2997c1` —— 与批次 002 结束完全一致 |
| 隔离环境 | venv Python 3.11.3、lock 29 包、evidence 13 文件、`_isolated/` 16 jsonl 481 行，均未清理 |

## 2. 文档清单（12 项必需材料，文件系统实测）

| # | 材料 | 真实路径（相对 `research/agent_upgrade_v5/`） | 批次 | 性质 | 权威 | 历史版本 | 原始证据 |
|---|---|---|---|---|---|---|---|
| 1 | master_progress | `progress/master_progress.md` | 002 | 台账 | 批次 002 版 | 有（批次 001 版被覆写） | `batch002_review_report.md` |
| 2 | risk_register | `progress/risk_register.md` | 001+002 | 台账 | 是（叠加） | 有 | 各报告 |
| 3 | four_line_task_board | `phase0_v2/four_line_task_board.md` | 001+002 | 任务板 | **批次 002 章节** | 有 | 各任务证据列 |
| 4 | file_ownership_conflict_register | `phase0_v2/file_ownership_conflict_register.md` | 002 | 登记表 | 是 | 无 | `git worktree list` |
| 5 | gate_g0_g8_definition | `phase0_v2/gate_g0_g8_definition.md` | 002 | 门禁定义 | 是（用户新定义） | 有（手册第十五章原定义，已取代） | 用户裁定 |
| 6 | 阶段 0.5 环境与风险 | `stage0_5/stage0_5_environment_and_risks.md` | 002 | 报告 | 是 | 无 | `test_results.json` |
| 7 | g0_condition_closure_plan | `phase0_v2/g0_condition_closure_plan.md` | 002 | 计划 | 是 | 无 | 4 条 P0 关闭条件 |
| 8 | api_contract_implementation_matrix | `phase0_v2/api_contract_implementation_matrix.md` | 002 | 差异矩阵 | 是（**待冻草案**） | 有（`A1U3_api_contract_final.md` v2.0） | 4 方交叉核对 |
| 9 | sse_protocol_remediation_design | `phase0_v2/sse_protocol_remediation_design.md` | 002 | 设计 | 是（**方案待裁定**） | 无 | `app.py:539-569`、`api_client.js:67` |
| 10 | v431_migration_matrix | `phase0_v2/v431_migration_matrix.md` | 002 | 迁移矩阵 | 是（G2 草案） | 有（批次 001 15 类清单） | 20 feature × 20 字段 |
| 11 | stage0_5_technical_validation_report | `stage0_5/stage0_5_technical_validation_report.md` | 002 | 验证报告 | 是（**NEEDS_REVIEW**） | 无 | `evidence/T01~T10.json` |
| 12 | 阶段 0.5 其他配套 | `stage0_5/stage0_5_architecture_adaptation.md`、`stage0_5_environment_and_risks.md`、`code_manifest.md` | 002 | 配套 | 是 | 无 | 3 份独立文件（F-03 用户已接受） |

> **F-03 裁定落地**：用户接受现有 **3 份独立配套文件**，不人为补齐第 4 份；「失败处理」章节见技术验证报告 §五（`stage0_5_technical_validation_report.md:83-91`），不另建文件。

## 3. 权威状态快照（以实际证据 + 用户最后一次裁定为准）

| 类别 | 状态 |
|---|---|
| G0 | **PASS WITH CONDITIONS**（用户 21:08 裁定，不升级） |
| G1 | NOT_STARTED（重新验收；历史首屏已追认但不认定通过 U3） |
| G2 | IN_PROGRESS（迁移矩阵已交付；修订契约/Adapter 契约待冻结） |
| G3/G4/G5/G6/G8 | NOT_STARTED |
| G7 | IN_PROGRESS（阶段 0.5 前置验证完成；SSE 阻断项未关闭） |
| P0-R1 / R2 / R3 / P0-R2-SSE | **OPEN** |
| P0-R4 | **IN_PROGRESS**（验证执行完成，等待用户审查） |
| 阶段 0.5 | 124/124 断言（**A003-02 复核后证据等级见 `01_stage05_review/`**），**≠ G7 通过** |
| 契约 | **原始契约核对和差异分析已完成；修订版 API 契约与统一 Adapter 契约尚待用户裁定及冻结**（F-01 修正） |
| PRE-003 | **NEEDS_REVIEW**（用户裁定；VERIFIED 仅指五项核查有执行证据） |
| 003-B | **BLOCKED**（003-A 用户审查通过前不得启动） |

## 4. 权限与保护边界

- 本批次授权：A003-01~A003-05 + 003A-REVIEW 的 **R0/R1**
- 禁止：R2/R3/R4、003-B、合并阶段 0.5 代码、安装生产依赖、改生产 SQLite/JSONL/plans、改 `predictor.py`/`teeth_viewer_web.html`、改主仓业务代码、把设计完成标 IMPLEMENTED/ACCEPTED
- 越权处理：立即停止对应任务，提交单独权限申请

## 5. 未决事项

1. P0-R1/R2/R3/R4/P0-R2-SSE 全部保持，关闭需关闭条件 + 原始证据 + 实际验证 + 交叉复核 + 用户确认
2. S05-R01~R11 全部保留；MITIGATED ≠ CLOSED；5 项 UNKNOWN 保持
3. `API-DEC-D05`（SSE 方案 B/A/C/D）、7 项契约待决策、修订契约冻结、Adapter 契约冻结待用户
4. G1 真实运行验收需单独授权（启动服务 + 浏览器证据）
5. F-04 前两轮失败控制台证据缺失，用户已接受 PARTIALLY_VERIFIED，不重跑、不清理

## 6. 任务状态

**A003-01：ACCEPTED（本文件及同目录 6 份 v3 文件产出完成）**；未修改任何批次 002 历史原始文档。
