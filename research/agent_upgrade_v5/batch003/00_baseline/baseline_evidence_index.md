# 基线证据索引（A003-01）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-01　**权限**：R0/R1　**状态**：ACCEPTED　**证据等级**：VERIFIED（文件系统实测）
**来源**：`batch003_initial_preflight_report.md` §二、`batch003_baseline.md` §2
**未决事项**：F-04 部分证据缺失（PARTIALLY_VERIFIED）；主仓未归档隔离 logs；5 项 UNKNOWN

## 1. 12 项必需材料 → 原始证据链

| # | 材料（真实路径） | 原始证据 | 证据等级 | 备注 |
|---|---|---|---|---|
| 1 | `progress/master_progress.md` | `batch002_review_report.md`、`gate_g0_g8_definition.md` | VERIFIED | F-01 原行保留，v3 修正 |
| 2 | `progress/risk_register.md` | `phase0_v2/phase0_g0_gate_report.md`、`db_baseline_change_event_report.md` | VERIFIED | P0 全部 OPEN |
| 3 | `phase0_v2/four_line_task_board.md` | 各任务证据列、`stage0_5/evidence/T01~T10.json` | VERIFIED | F-02 双义 |
| 4 | `phase0_v2/file_ownership_conflict_register.md` | `git worktree list`（4 个） | VERIFIED | F-05 CLEARED 限定 |
| 5 | `phase0_v2/gate_g0_g8_definition.md` | 用户 G0 审查决策 §四 | VERIFIED | 用户裁定为权威 |
| 6 | `stage0_5/stage0_5_environment_and_risks.md` | `test_results.json`、`requirements-stage05.lock` | PARTIALLY_VERIFIED | 5 项 UNKNOWN 仍开放；S05-R09/R10 MITIGATED ≠ CLOSED |
| 7 | `phase0_v2/g0_condition_closure_plan.md` | 4 条 P0 关闭条件 | VERIFIED | 本批次未关闭任何 P0 |
| 8 | `phase0_v2/api_contract_implementation_matrix.md` | `app.py`(1338 行)、`v5_agent_api.py`(343 行)、`api_client.js`(78 行)、2 份契约全文 | VERIFIED | **待冻草案** |
| 9 | `phase0_v2/sse_protocol_remediation_design.md` | `app.py:539-569`、`api_client.js:23,67`、契约 `:29` vs `:88` | VERIFIED | 方案待 `API-DEC-D05` 裁定 |
| 10 | `phase0_v2/v431_migration_matrix.md` | 20 feature 各节第 3~20 项真实行号 | VERIFIED | G2 草案 |
| 11 | `stage0_5/stage0_5_technical_validation_report.md` | `evidence/T01~T10.json`、`test_results.json`、`run_all_console.log` | **PARTIALLY_VERIFIED**（A003-02 复核后定级） | 报告自述不自动 VERIFIED |
| 12 | 3 份配套：`stage0_5_architecture_adaptation.md`、`stage0_5_environment_and_risks.md`、`code_manifest.md` | `code_manifest.md:9-16` 的 8 个 py SHA-256(12) | VERIFIED | **F-03 用户接受 3 份，不补齐第 4 份** |

## 2. F-03 落地记录（用户裁定第 4 条）

- **接受现有三份独立配套文件**，不人为补齐第四份
- 「失败处理」不是独立文件，位于 `stage0_5_technical_validation_report.md:83-91`（§五 三轮失败处理）
- `batch002_review_report.md` 中「+ 4 配套」的括号说明（第 4 项为「失败处理并入技术报告」）为**表述**，非文件；不修改历史原文

## 3. F-04 落地记录（用户裁定第 5 条）

| 证据 | 位置 | 等级 |
|---|---|---|
| 三轮失败文字记录 | `stage0_5_technical_validation_report.md:83-91` | VERIFIED |
| 3 条 `returncode:1` + stderr | `D:\RE.0_v5_stage05_langgraph\stage0_5\_isolated\logs\driver.jsonl:1-3` | VERIFIED |
| 18 条 `ok:false` check | 同目录 `T03/T05/T06/T07/T09/T10_*.jsonl` | VERIFIED |
| 第 3 轮控制台 | `stage0_5/evidence/run_all_console.log`（12 行 / 414 B） | VERIFIED |
| **前两轮控制台输出** | **已被覆盖，不可复核** | **UNVERIFIED** |
| **前两轮 `T*.json` / `test_results.json` / `session.json`** | **每轮 `write_text` 覆盖** | **UNVERIFIED** |
| **隔离 logs 主仓副本** | **主仓 `stage0_5/` 下无 `_isolated/logs/`** | **PARTIALLY_VERIFIED（证据仅存 W，若 W 清理即丢失）** |

**用户裁定**：接受 `PARTIALLY_VERIFIED`；**不授权重跑前两轮失败测试**；不覆盖、不清理剩余失败证据。本批次 A003-02 只读复核，零写入隔离环境。

## 4. 生产数据保护证据

| 证据 | 路径 | 时间范围 |
|---|---|---|
| 双基线 + 变更事件 | `phase0_v2/db_baseline_change_event_report.md:9-42` | 2026-11-05 13:35:29 → 11-06 17:52:17 |
| 批次 001 实测 | `phase0_v2/phase0_git_baseline.md:29-35` | 11-06 20:35 |
| 阶段 0.5 before/after | `stage0_5/evidence/test_results.json:8-16` | 11-06 21:36:32~21:36:50 |
| 本批次 PRE-003 复核 | `reports/batch003_initial_preflight_report.md` §六 | 11-06 22:00 |
| 本批次 A003 复核 | `01_stage05_review/production_integrity_evidence_review.md` | 11-06 22:1x |

## 5. 本批次新增文件索引

| 目录 | 文件 | 数量 |
|---|---|---|
| `batch003/00_baseline/` | `batch003_baseline.md`、`master_progress_v3.md`、`risk_register_v3.md`、`four_line_task_board_v3.md`、`file_ownership_conflict_register_v3.md`、`baseline_consistency_report.md`、`baseline_evidence_index.md` | 7 |
| `batch003/reports/` | `batch003_initial_preflight_report.md`、`003_a_task_board.md`、`pre003_review_decision.md` | 3 |

## 6. 未决事项 / 任务状态

- 未决：F-04 缺失证据不补齐（用户裁定）；主仓 logs 归档需 R2 或单独授权；C-04 工具数量口径
- 任务状态：**A003-01 ACCEPTED**；**未修改任何批次 002 历史原始文档**
