# 风险登记 v3（BATCH 003 A003-01 权威版）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-01　**权限**：R0/R1　**状态**：ACCEPTED（文档产出）　**证据等级**：VERIFIED（状态来自文档实测 + 用户裁定）
**来源**：`progress/risk_register.md:10-20,46,62-87`、`stage0_5/stage0_5_environment_and_risks.md:44-75`（**原文保留不修改**）、`reports/pre003_review_decision.md`
**未决事项**：所有 P0 保持 OPEN；5 项 UNKNOWN 保持；MITIGATED ≠ CLOSED

## 1. P0（全部保留，任何一项不得因新增文档自动关闭）

| ID | 状态 | 关闭条件 | 原始证据 | 责任线 |
|---|---|---|---|---|
| P0-R1 生产 DB 变更 | **OPEN** | 关闭条件 + 原始证据 + 实际验证 + 交叉复核 + 用户确认 | `db_baseline_change_event_report.md:9-42`；旧基线 `247fc0a7…` 保留（`:17`） | 用户 + D |
| P0-R2 契约与实现差异 | **OPEN** | 同上 | `api_contract_implementation_matrix.md` §一 | 用户 + 集成 |
| ├ **P0-R2-a API 契约一致性** | **OPEN** | 修订版 API 契约 v2.1 用户冻结 | 20 URL 五态矩阵（`:36-60`） | 用户 |
| └ **P0-R2-b SSE 协议冲突** | **OPEN / BLOCKING** | `API-DEC-D05` 裁定 + T1~T11 验收通过 | `sse_protocol_remediation_design.md` §一/§四 | 用户 + A/B/D |
| P0-R3 阶段顺序与门禁 | **OPEN** | G1 真实运行验收 + 门禁纪律生效 | `gate_g0_g8_definition.md` | 用户 |
| P0-R4 阶段 0.5 授权 | **IN_PROGRESS** | 用户审查通过技术验证报告 | `stage0_5_technical_validation_report.md`（验证已完成、审查未进行） | 用户 |
| P0-R2-SSE（阻断项别名） | **OPEN / BLOCKING** | 同 P0-R2-b | `risk_register.md:71` | 用户 |

> 用户 §10.1 要求：关闭必须具备①关闭条件②原始证据③实际验证④交叉复核⑤用户确认。本批次**未关闭任何 P0**。

## 2. P1（保留原始状态历史）

| ID | 状态 | 来源 |
|---|---|---|
| P1-R4 两套错误 envelope / 状态词 / 映射表 | OPEN | `risk_register.md:17` |
| P1-R5 无 pytest、6 个测试写生产路径、V5 蓝图零 HTTP 测试 | OPEN | `:18` |
| **P1-R6 旧 UI 静态确证缺陷 5 项** | **BLOCKED**（受保护文件需单独授权） | `:20` —— **不能因新 UI 设计完成而自动关闭**（指令 A003-01 第 10 条） |
| P1-R7 3D dispose 不彻底 / CDN | OPEN | `:21` |
| P1-R8 既有文档过时 | OPEN | `:22` |
| P1-R9 `/api/files/list` 无效调用、7 个 API 方法前端 0 调用 | OPEN | `:23` |
| P1-R10 服务未运行 / os.execv 后台退出 | OPEN | `:24` |

## 3. S05 阶段 0.5 风险（全部保留，MITIGATED ≠ CLOSED）

**F-06 双向关联（本文件落地）**：

| ID | 主表条目 | S05 源文档条目 | 双向指针 |
|---|---|---|---|
| **S05-R01** Checkpoint↔TaskService 双持久化无事务 | `progress/risk_register.md:72`（P1 / OPEN） | `stage0_5/stage0_5_environment_and_risks.md:48`（P1 / OPEN） | 主表 → S05 文档 §四 `:48`；S05 文档 → 主表 `risk_register.md:72` / **A003-03**（`02_agent_line/four_fault_injection_test_plan.md`）/ **A003-04**（`recovery_responsibility_matrix.md`） |
| **S05-R02** `_recover_stale()` 启动副作用 | `progress/risk_register.md:73`（P1 / OPEN） | `stage0_5/stage0_5_environment_and_risks.md:49`（P1 / OPEN） | 主表 → S05 文档 §四 `:49`；S05 文档 → 主表 `risk_register.md:73` / **A003-04** / `phase0_v2/phase0_task_data_audit.md` §四 |

其余 S05 条目同样保持状态：`S05-R03` plan_snapshots 不存在(P1/OPEN)、`R04` 全模拟工具(P1/OPEN)、`R05` pydantic 兼容(P2/OPEN)、`R06` LangGraph 1.x(P2/OPEN)、`R07` finish_task 重复事件(P2/OPEN)、`R08` operation_id 派生(P2/OPEN)、`R09` 默认源超时(**MITIGATED，非 CLOSED**)、`R10` safe-delete(**MITIGATED，非 CLOSED**)、`R11` 主仓未装 langgraph(P1/OPEN)。

## 4. CF 冲突登记（F-05 落地）

| ID | 状态 | 限定说明 |
|---|---|---|
| CF-001 SSE 前后端冲突 | **BLOCKING** | `API-DEC-D05` 裁定前双方不得单方改动 |
| CF-002~CF-007 | OPEN / MONITORED | 见 `file_ownership_conflict_register_v3.md` |
| **CF-008** 4 worktree 共用对象库 | **CLEARED** | **明确：仅代表批次 002 未发现并发写冲突，不代表以后永久不存在冲突风险**（用户裁定第 6 条）。后续每个批次仍需重新检查 `git worktree list` 与文件所有权 |

## 5. 五项 UNKNOWN（保持，不擅自改成已解决）

| # | 内容 | 状态 | 来源 |
|---|---|---|---|
| 1 | 生产 `.venv` 的 `pydantic` 版本 | **UNKNOWN** | `stage0_5_environment_and_risks.md:71` |
| 2 | LangGraph 1.x API 差异 | **UNKNOWN** | `:72` |
| 3 | 真实 `UnifiedToolService` 与 `IsolatedToolRegistry` 接口重合度 | **UNKNOWN** | `:73`；A003-05 只读盘点后可细化，但不得标 VERIFIED |
| 4 | 23 个 PID 的精确归因 | **UNKNOWN** | `:74`；A003-02 有新增可判定事实（见 `01_stage05_review/process_recovery_evidence_review.md`），但归因基于时间戳关联推断、退出码/存活状态仍不可考，**原 UNKNOWN 保持** |
| 5 | `SqliteSaver` 高并发 checkpoint 锁行为 | **UNKNOWN** | `:75` |

## 6. 本批次新增可判定事实（不关闭任何风险）

- F-04：前两轮失败控制台输出已覆盖 → 失败证据等级 **PARTIALLY_VERIFIED**（用户已接受，不重跑、不清理）
- A003-02 复核发现：`run_all.py:259` 恒真断言、`:452` 门禁阈值 90、`:300` PID 阈值被累积日志稀释 → **新增观察项 `B003-OBS-01`**（P2 / OPEN / 责任 D 线），影响「124 项断言全部有效通过」的证据等级，不修改历史代码
- A003-05 发现：主仓与隔离侧 `ToolCallRequest` / `ToolError` / `ToolCallResult` 同名不同构 → **新增观察项 `B003-OBS-02`**（P1 / OPEN / 责任 A 线），影响 LangGraph 直接接入可行性

## 7. 未决事项 / 任务状态

- 未决：P0 关闭、`API-DEC-D05`、G1 验收、5 项 UNKNOWN、两项新增观察项的处置方案
- 任务状态：**A003-01 ACCEPTED（文档产出）**；未修改 `progress/risk_register.md` 原文
