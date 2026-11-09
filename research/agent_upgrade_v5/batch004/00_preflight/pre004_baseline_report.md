# PRE-004-03 生产边界与基线检查

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07 11:10
**任务**：PRE-004-03｜权限 R0｜状态 **VERIFIED**｜证据等级 **VERIFIED**
**目标**：重新检查生产基线实际值（不假定未变）；禁止构造 `ChatStore`/`TaskService`、禁止运行可能写 JSONL 的测试、禁止启动 Flask、禁止恢复/迁移
**执行内容**：Python 只读 `hashlib.sha256(read_bytes())` + `os.path.getmtime` + `os.listdir('output/agent/plans')`；**未连接 SQLite、未导入任何 agent 模块、未启动服务**
**测试命令**：无
**证据路径**：本报告；`batch003/00_baseline/batch003_baseline.md` §1；`batch003/01_stage05_review/production_integrity_evidence_review.md`

## 1. 五项基线实测 vs 登记值

| 对象 | Batch 003 登记值 | **本次实测** | size | mtime | 判定 |
|---|---|---|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | `38ea250927a5` | 48167 B | 2026-11-06 10:20:07 | ✅ 一致 |
| `output/agent/agent_context.db` | `46805f36c421` | `46805f36c421` | 503808 B | 2026-11-06 17:52:17 | ✅ 一致 |
| `src/ui/teeth_viewer_web.html` | `c223d521f649` | `c223d521f649` | 170454 B | 2026-11-06 17:50:17 | ✅ 一致 |
| `src/inference/predictor.py` | `f8d6fd2997c1` | `f8d6fd2997c1` | 97803 B | 2026-10-17 18:25:44 | ✅ 一致 |
| `output/agent/plans/` | 198 个 `.json` | **198** | — | — | ✅ 一致 |

**结论**：**无基线变化**，不触发指令第十四章第 1/2/3 条停止条件。P0-R1 的**历史变更**（11-06 17:52:17，`247fc0a7…`→`46805f36c421`）仍保留在风险登记，未被本批次掩盖或回写。

## 2. PRE-004-02 交付物核查（指令 8 项）

| # | 检查项 | 实测 | 判定 |
|---|---|---|---|
| 1 | 003-A 最终报告 | `batch003/06_integration_review/batch003_final_report.md` 存在 | ✅ |
| 2 | 七份 v3 台账 | `batch003/00_baseline/` = **7** 文件 | ✅ |
| 3 | 六份阶段 0.5 复核 | `batch003/01_stage05_review/` = **6** 文件 | ✅ |
| 4 | 五份 Agent 线设计 | `batch003/02_agent_line/` = **5** 文件 | ✅ |
| 5 | 四份交叉审查 | `batch003/06_integration_review/` = **4** 文件 | ✅ |
| 6 | `pre003_review_decision.md` | `batch003/reports/` 存在 | ✅ |
| 7 | 任务板与风险登记表一致 | `reports/003_a_task_board.md` PRE-003 = NEEDS_REVIEW；`00_baseline/risk_register_v3.md` P0 全 OPEN；`batch003_final_report.md:5` 声明 003-A ACCEPTED / 003-B BLOCKED | ✅ 一致 |
| 8 | 003-B 仍 BLOCKED | `03_ui_line/`=0、`04_migration_line/`=0、`05_quality_line/`=0 文件；最终报告 `:5-6` 明确 BLOCKED | ✅ |

**Batch 003 交付物总计 25 份**：`reports/` 3 + `00_baseline/` 7 + `01_stage05_review/` 6 + `02_agent_line/` 5 + `06_integration_review/` 4；`evidence/` 0（本批次无新增机器证据，属预期）。

## 3. 阶段 0.5 技术结论保留（指令 §2.2 A，本批次必须沿用）

| # | 事实 | 证据 |
|---|---|---|
| 1 | `run_all.py:259` 恒真断言 `c.check(True, ...)` | `batch003/01_stage05_review/assertion_evidence_matrix.md` §4 |
| 2 | T10 门槛 `>=90` | `run_all.py:452`、`T10_gate.json:9` |
| 3 | T06 PID 统计读三轮累积日志 | `run_all.py:292-300` |
| 4 | 23 个 PID 是三轮累计，不是 23 条恢复链 | `batch003/01_stage05_review/process_recovery_evidence_review.md` §2 |
| 5 | 末轮 `start→crash→recover` 真实链为 **3 个 PID**（36056/49748/8168） | 同上 |
| 6 | 前两轮 console/T*.json 已被覆盖 | `failed_rounds_reconciliation.md` §3 |
| 7 | 三轮中间代码 git 未跟踪（`?? stage0_5/`） | 同上 §2 |
| 8 | 隔离 logs 未归档到主仓 | `baseline_evidence_index.md` §3 |

**总体证据等级 `PARTIALLY_VERIFIED`**。本批次**禁止**使用「124 项全部有效通过」「23 个独立 PID 完成恢复」等表述；**不补造历史证据**。

## 4. 实际结果 / 权限 / 风险 / 未完成

- **结果**：生产基线零变化、交付物齐全、003-B 仍 BLOCKED → G004-0 的生产与交付条件满足
- **权限**：R0 只读；未构造 `ChatStore`/`TaskService`（避免 `store.py:402-406` executescript 与 `service.py:44` `_recover_stale()` 的启动副作用）；未启动 Flask；未运行测试
- **风险**：P0-R1 历史变更保持 OPEN；「全程零改动」仍只是两点快照级证据（见 `production_integrity_evidence_review.md`）
- **未完成**：生产数据保护的运行时验证属 D004-01 设计范畴，本任务不实施
- **生产数据前后核对**：本文件 §1 即为前后核对（执行前实测；批次结束前将再次复核）
- **下一步**：PRE-004-04 风险核对
