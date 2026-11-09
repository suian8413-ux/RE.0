# 四主线任务板 v3（BATCH 003 A003-01 权威版）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-01　**权限**：R0/R1　**状态**：ACCEPTED（文档产出）　**证据等级**：VERIFIED
**来源**：`phase0_v2/four_line_task_board.md:19-160`（**原文保留不修改**）、`reports/003_a_task_board.md`、`reports/pre003_review_decision.md`
**未决事项**：`API-DEC-D05`、契约冻结、G1 验收、003-B 启动授权

## 1. F-02 编号消歧（保留历史编号及引用，不重命名）

| 前缀 | 含义 | 原编号出处 | 历史引用（保留，不改名） |
|---|---|---|---|
| **`API-DEC-D05`** | 契约待决策项：C13 SSE 协议方案裁定 | `phase0_v2/api_contract_implementation_matrix.md:78` | `batch002_review_report.md:78`、`file_ownership_conflict_register.md:53`、`four_line_task_board.md:124`、`sse_protocol_remediation_design.md:44`、`decision_log.md:44,53`、`master_progress.md:45`、`task_board.md:57,92` |
| **`TASK-D05`** | D 线任务：V5 HTTP 层测试（9 handler × 10 类） | `phase0_v2/four_line_task_board.md:75`（批次 001 表）、`:147`（批次 002 表） | `migration_progress.md:47`、`risk_register.md:19`、`test_evidence_index.md:52`、`task_board.md:57`（其中 `D-05` 混用需按上下文判别） |

**规则**：
1. 本批次及以后所有新文档，引用时一律加前缀 `API-DEC-D05` / `TASK-D05`
2. **不重命名任何已有任务的 ID**，历史引用全部原样保留（用户裁定第 3 条）
3. `phase0/v5_technical_debt.md:22` 的 `TD-05` 前缀不同，无冲突
4. 遇无前缀的历史 `D-05`，按上下文判别并在 `baseline_consistency_report.md` 登记；不确定标 UNKNOWN

## 2. 状态词映射（F-07）

沿用项目正式十态（手册 §1.3）：`NOT_STARTED / IN_PROGRESS / IMPLEMENTED / TESTING / FAILED / BLOCKED / NEEDS_REVIEW / ACCEPTED / DEFERRED / REJECTED`。
**`READY` 仅作文档准备状态，不属于正式十态**，不写入生产状态枚举或 DB；现有 4 处 `READY` 按文档态解释。指令 §8.1 的九态表为「建议统一解释」，不覆盖项目枚举。

## 3. 四主线任务状态（当前权威）

### A 线 Agent 架构
| 任务 | 状态 | 证据 |
|---|---|---|
| A-00~A-09 阶段 0.5 十项验证 | ACCEPTED（各自有真实运行证据） | `stage0_5/evidence/T01~T10.json`；**但 P0-R4 整体仍 IN_PROGRESS** |
| A-09 技术验证门禁 | **NEEDS_REVIEW**（待用户审查报告） | `stage0_5_technical_validation_report.md` |
| A-10 契约偏差修复 | **BLOCKED**（7 项待决策 + 修订契约未冻结） | `api_contract_implementation_matrix.md` §三 |
| A-11 异常注入测试（实施） | BLOCKED（R2 未授权） | `02_agent_line/four_fault_injection_test_plan.md` 仅为设计 |
| A-12 plan_snapshots 实施 | NOT_STARTED（G7 目标行为） | 同上 §五 |
| A-13 真实 UnifiedToolService 适配实施 | NOT_STARTED（R3 未授权） | `02_agent_line/unified_toolservice_adapter_design.md` 仅为设计 |

### B 线 新 UI
| 任务 | 状态 | 说明 |
|---|---|---|
| B-01 U2 设计基线核对 | NOT_STARTED（**003-B，未授权**） | — |
| B-02~B-04 目录/令牌/路由 | NOT_STARTED | — |
| B-05 主工作台 | IN_PROGRESS | 502 行骨架；3D/牙位/产物为占位，**不计入已实现** |
| B-06 API 层 | IMPLEMENTED（部分） | `api.files()` 指向不存在路由；SSE 消费冲突 |
| B-08 补齐 4 个缺失页面 | NOT_STARTED | `04/05/06/08` 完全缺失 |
| B-09 3D 视口接入 | NOT_STARTED | 需行为测试先行 |
| B-10 真实首屏验收 | **NOT_STARTED（G1 重新验收）** | 服务未运行 |
| B-11 SSE 前端 EventSource 改造 | **BLOCKED**（`API-DEC-D05` 待裁定） | `sse_protocol_remediation_design.md` 方案 B |

### C 线 功能迁移
| 任务 | 状态 | 说明 |
|---|---|---|
| C-01 功能 ID + 20 字段矩阵 | ACCEPTED | `v431_migration_matrix.md` |
| C-02 新旧映射 + 统一 Adapter 契约 | **IN_PROGRESS**（冻结待用户） | 各节第 17 项为草案 |
| C-03 迁移前对照测试 | NOT_STARTED | — |
| C-04 文件上传迁移 | IMPLEMENTED（部分） | 缺进度/刷新重查/8 类异常测试 |
| C-06 分割链路核对 | ACCEPTED | `phase0_api_inventory.md` 链 1 |
| C-07/C-08/C-09 | NOT_STARTED | — |
| C-10 旧前端缺陷修复 | **BLOCKED**（受保护文件需单独授权） | 4 项缺陷登记 |

### D 线 质量保障
| 任务 | 状态 |
|---|---|
| D-01~D-03、D-08、D-10~D-12 | ACCEPTED |
| D-04 测试体系补齐 | NOT_STARTED（READY 文档态） |
| **TASK-D05** V5 HTTP 层测试 | NOT_STARTED（9 handler 零 HTTP 测试） |
| D-06 浏览器测试 / D-07 端到端 | NOT_STARTED |
| D-09 生产 DB 变更 P0-R1 复核 | IN_PROGRESS（页级 diff 需备份/授权） |

## 4. 003-A 与 003-B 边界

| 阶段 | 状态 |
|---|---|
| PRE-003 | **NEEDS_REVIEW**（用户裁定；VERIFIED 仅指五项核查有执行证据） |
| A003-01 | ACCEPTED（本文件） |
| A003-02~A003-05 | 见 `reports/003_a_task_board.md` |
| 003A-REVIEW | 待 A003-01~05 完成 |
| **003-B** | **BLOCKED —— 003-A 通过用户审查前不得启动，本批次不产出 `03_ui_line/`、`04_migration_line/`、`05_quality_line/` 任何文件** |

## 5. 并行约束（8 条，指令 §7）

文件所有权见 `file_ownership_conflict_register_v3.md`；共享接口先冻结；不同时改同一关键文件；小批次即测；合并前查 diff 与保护文件；合并后跑集成回归；失败记根因/修复/回归；未满足门禁不标 ACCEPTED。

## 6. 未决事项 / 任务状态

- 未决：`API-DEC-D05`、7 项契约决策、G1 验收授权、003-B 启动授权、A-11 R2 授权
- 任务状态：**A003-01 ACCEPTED**；未修改 `phase0_v2/four_line_task_board.md` 原文
