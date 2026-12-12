# PRE-004-04 前置风险核对

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07 11:10
**任务**：PRE-004-04｜权限 R0｜状态 **VERIFIED**｜证据等级 **VERIFIED**（状态来自 v3 台账实测）
**目标**：重新逐项核对风险状态，**不因登记表存在就认为已解决**
**来源**：`batch003/00_baseline/risk_register_v3.md`、`stage0_5/stage0_5_environment_and_risks.md:44-75`、`batch003/01_stage05_review/stage0_5_remaining_unknowns.md`、`batch003/00_baseline/file_ownership_conflict_register_v3.md`、`progress/risk_register.md`、`r0/R0_data_integrity_report.md`
**测试命令**：无｜**证据路径**：本报告 + 上述文件

## 1. P0（5 项，全部保留）

| ID | 状态 | 关闭条件 | 本批次动作 |
|---|---|---|---|
| P0-R1 生产 DB 变更 | **OPEN** | 关闭条件+原始证据+实际验证+交叉复核+用户确认 | 不关闭；基线实测无新变化 |
| P0-R2 契约与实现差异 | **OPEN**（拆 a API 一致性 / b SSE） | 修订契约冻结 + SSE 验收 | 不关闭 |
| P0-R3 阶段顺序与门禁 | **OPEN** | G1 真实运行验收 + 门禁纪律 | 不关闭 |
| P0-R4 阶段 0.5 授权 | **IN_PROGRESS** | 用户审查通过技术验证报告 | 不关闭；证据等级 PARTIALLY_VERIFIED |
| P0-R2-SSE | **OPEN / BLOCKING** | `API-DEC-D05` 裁定 + T1~T11 | 不关闭；依赖事件流的功能验收状态不得高于 TESTING |

## 2. S05-R01～R11（全部保留）

| ID | 级别/状态 | ID | 级别/状态 |
|---|---|---|---|
| R01 双持久化无事务 | P1 OPEN | R07 `finish_task` 重复事件 | P2 OPEN |
| R02 `_recover_stale()` 启动副作用 | P1 OPEN | R08 operation_id 派生 | P2 OPEN |
| R03 `plan_snapshots` 不存在 | P1 OPEN | R09 默认源超时 | **MITIGATED（≠CLOSED）** |
| R04 全模拟工具 | P1 OPEN | R10 safe-delete | **MITIGATED（≠CLOSED）** |
| R05 pydantic 兼容 | P2 OPEN | R11 主仓未装 langgraph | P1 OPEN |
| R06 LangGraph 1.x API | P2 OPEN | | |

R01/R02 已按 F-06 建立双向关联（`risk_register_v3.md` §3 ↔ `stage0_5_environment_and_risks.md:48-49`）。

## 3. 观察项与 UNKNOWN

| 类别 | 明细 | 状态 |
|---|---|---|
| `B003-OBS-01` | 恒真断言 + 宽松门禁阈值 | P2 OPEN |
| `B003-OBS-02` | 主仓/隔离侧同名类型不同构 | P1 OPEN |
| `B003-OBS-03` | 「23 个独立 PID」易误导表述 | P2 OPEN |
| `B003-OBS-04` | `_isolated/logs/` 未归档主仓 | P2 OPEN |
| `B003-U01~U10` | 中间版本代码、前两轮输出/after 哈希、PID 退出状态、Checkpoint ID、恒真断言声称内容、lock 与实际安装、工具数量口径、诊断事件写入者、「未变」差分等 | **全部 UNKNOWN / UNVERIFIED** |
| 原五项 UNKNOWN | 生产 pydantic 版本 / LangGraph 1.x API / UnifiedToolService 重合度 / 23 PID 精确归因 / SqliteSaver 高并发锁 | **全部 UNKNOWN**（第 3 项经 A003-05 收窄但保持） |

## 4. CF-001～CF-008 与 GAP-D1

| ID | 状态 | 备注 |
|---|---|---|
| CF-001 SSE 前后端 | **BLOCKING** | 待 `API-DEC-D05` |
| CF-002 `/api/files/list` + `/api/v5/files` 归属 | OPEN | — |
| CF-003 两套错误 envelope | OPEN | — |
| CF-004 两套状态词 | OPEN | — |
| CF-005 `ChatStore.__init__` 启动即写 | OPEN / 与 P0-R1 关联 | 本批次不构造该对象 |
| CF-006 `v5_agent_api.py:35` 生产兜底 | OPEN | 本批次不导入 |
| CF-007 双入口 | MONITORED | 旧前端退出需单独授权 |
| CF-008 worktree 共用对象库 | **CLEARED（仅批次 002）** | 本批次已重新检查 4 worktree、src/ 零修改、无新冲突；不延伸到后续批次 |
| GAP-D1 | **ACCEPTED（不可追溯弥补）** | `r0/R0_data_integrity_report.md:19-35`：`tasks.jsonl` 恢复前 SHA-256 未登记，完整性仅 HIGH CONFIDENCE；保留风险结论 |

## 5. 编号消歧（本批次遵守）

`API-DEC-D05` = API/SSE 决策编号；`TASK-D05` = D 线 HTTP 测试任务编号。历史 `D-05` 原始编号与 14 处引用**全部保留、不重命名**（`batch003/00_baseline/four_line_task_board_v3.md` §1）。

## 6. 实际结果 / 权限 / 风险 / 未完成

- **结果**：全部风险逐项复核，无一项因「登记表存在」被误判已解决；无停止条件触发
- **权限**：R0 只读文档核对
- **风险**：SSE 仍阻断 G7；P0 全部阻塞业务代码实施；GAP-D1 不可弥补
- **未完成**：所有关闭条件待用户/后续批次；本批次不关闭任何 P0
- **生产数据前后核对**：见 `pre004_baseline_report.md` §1（零变化）
- **下一步**：PRE-004 四项全部完成 → G004-0 判定 → 启动 A004-01～D004-01
