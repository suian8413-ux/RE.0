# Batch 004 任务板

**批次**：`V5-BATCH-20261107-004`　**实际日期**：2026-11-07（本批次编号日期与实际一致）
**建立**：PRE-004 第一动作　**权限**：R0/R1　**状态**：IN_PROGRESS
**来源**：Batch 004 指令第十一章、`batch003/06_integration_review/batch003_final_report.md`
**未决事项**：全部 P0、S05、UNKNOWN、CF、GAP-D1 保持

| 顺序 | 任务 | 主责 | 权限 | 前置 | 状态 | 交付目录 |
|---|---|---|---|---|---|---|
| 0 | PRE-004 四项核查 + 本任务板 | D | R0/R1 | — | **IN_PROGRESS** | `00_preflight/` (4 报告 + 本板) |
| 1 | A004-01 RE0ToolAdapter 契约 | A | R0/R1 | PRE-004 | NOT_STARTED | `01_agent_adapter/` (7) |
| 2 | A004-02 四类异常注入 R2 申请 | A | R0/R1 | PRE-004 | NOT_STARTED | `02_recovery_testing/` (5) |
| 3 | B004-01 G1 真实验收准备 | B | R0/R1 | PRE-004 | NOT_STARTED | `03_ui_g1/` (6) |
| 4 | C004-01 旧功能迁移准备 | C | R0/R1 | PRE-004 | NOT_STARTED | `04_migration/` (6) |
| 5 | D004-01 测试体系准备 | D | R0/R1 | PRE-004 | NOT_STARTED | `05_quality/` (7) |
| 6 | 联合审查 | 集成 | R0/R1 | 1~5 全部 | NOT_STARTED | `06_integration_review/` (4) |

## 并行规则（指令第十一章）

A004-01/02、B004-01、C004-01、D004-01 可在**无共享文件冲突**前提下并行准备；本批次由单一 Agent 顺序产出，天然无并发写冲突。文件所有权沿用 `batch003/00_baseline/file_ownership_conflict_register_v3.md`：`src/agent/tools/` 与 `src/agent/v5/` = A（只读）、`src/ui/v5/` = B（只读）、`src/agent/planner.py|qc.py|backends/` = C（只读）、`tests/` = D（只读）、`src/server/app.py` = 共享（零改动）、`predictor.py`/`teeth_viewer_web.html`/`output/agent/` = 受保护。

## 门禁（指令第十二章）

| 门禁 | 判定口径 | 状态 |
|---|---|---|
| G004-0 环境 | 环境/基线/交付物/无未授权写入/worktree 清楚 | 待 PRE-004 |
| G004-1 Adapter | 真实接口/类型/错误/权限/operation_id 明确且无自相矛盾 → 只能是 `READY_FOR_REVIEW` | 待 A004-01 |
| G004-2 异常测试 | 四类设计 + 隔离目录 + DB 路径 + 命令 + 预期 + 回滚/证据 → 形成 R2 申请 | 待 A004-02 |
| G004-3 G1 准备 | U2 基线/九页面/真实与占位区分/真实数据/浏览器步骤 | 待 B004-01（**≠ G1 通过**） |
| G004-4 迁移准备 | 旧功能登记/快速分割保留/算法保护/Adapter 依赖/产物与 QC 语义 | 待 C004-01 |
| G004-5 质量体系 | 单元/HTTP/浏览器/真实闭环/SSE/异常恢复六范围 | 待 D004-01 |

## 状态词（指令第十三章）

`NOT_STARTED / IN_PROGRESS / IMPLEMENTED / VERIFIED / NEEDS_REVIEW / ACCEPTED / BLOCKED`；`READY_FOR_REVIEW` 是交付准备状态**不是**正式项目任务状态。**禁止**自行把 NEEDS_REVIEW 改 ACCEPTED、把文档设计完成说成代码实现、把模拟测试说成真实业务测试、把单元通过说成端到端通过。

## 每份报告的 12 项要素（统一页眉覆盖）

任务目标 / 实际执行内容 / 真实文件路径 / 关键代码位置 / 测试命令（无则写「本批次未运行」） / 实际结果 / 证据路径 / 风险 / 未完成事项 / 权限使用 / 生产数据前后核对 / 下一步建议。

## 生产数据前后核对（PRE-004 实测基线，本批次所有报告共用）

`tasks.jsonl 38ea250927a5`(48167 B) / `agent_context.db 46805f36c421`(503808 B) / TVW `c223d521f649`(170454 B) / `predictor.py f8d6fd2997c1`(97803 B) / `plans/` 198 个 → 与 Batch 003 登记值**完全一致，无变化**。批次结束前将再次复核。

## 停止条件（指令第十四章）

生产哈希变化 / JSONL 被改 / 保护文件被改 / 其他 Agent 改共享文件 / 代码契约严重冲突 / 测试可能写生产路径 / 隔离无法证明安全 / 需要 R2/R3/R4 / 历史证据与报告不一致 / 无法证明操作影响 → 立即停止相关任务、保留现场、登记风险、等待裁定。

## 未完成事项

003-B 仍 BLOCKED（**不因 Batch 004 启动而解除**）；P0 五项、S05-R01~R11、B003-OBS/U、CF-001~008、GAP-D1 全部保持；`API-DEC-D05` SSE 方案未裁定；G1/G2 未通过。
