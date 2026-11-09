# BATCH 003 (003-A) 风险审查

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：003A-REVIEW　**权限**：R0/R1　**状态**：ACCEPTED　**证据等级**：VERIFIED
**来源**：`00_baseline/risk_register_v3.md`、`01_stage05_review/stage0_5_remaining_unknowns.md`、`reports/pre003_review_decision.md`
**未决事项**：所有 P0 保持；新增观察项待用户处置；003-B 未启动

## 1. P0 全部保留（指令 §10.1）

| ID | 批次 002 状态 | **本批次状态** | 是否关闭 | 理由 |
|---|---|---|---|---|
| P0-R1 生产 DB 变更 | OPEN | **OPEN** | ❌ | 无关闭条件达成；用户未确认「生产 DB 写入需重新授权」控制生效 |
| P0-R2 契约与实现差异 | OPEN | **OPEN**（已拆 P0-R2-a / P0-R2-b） | ❌ | 修订契约未冻结、SSE 未验收 |
| P0-R2-SSE | OPEN / BLOCKING | **OPEN / BLOCKING** | ❌ | `API-DEC-D05` 未裁定，T1~T11 未运行 |
| P0-R3 阶段顺序与门禁 | OPEN | **OPEN** | ❌ | G1 真实运行验收未做 |
| P0-R4 阶段 0.5 授权 | IN_PROGRESS | **IN_PROGRESS** | ❌ | 验证执行完成，用户审查尚未进行；A003-02 复核结论为 PARTIALLY_VERIFIED |

**任何一项均未因新增文档或证据复核而自动关闭。**

## 2. S05 全部保留（指令 §10.2）

| 类别 | 数量 | 状态 |
|---|---|---|
| P1 风险 | R01/R02/R03/R04/R11 = 5 | 全部 OPEN |
| P2 风险 | R05/R06/R07/R08 = 4 | 全部 OPEN |
| MITIGATED（**非 CLOSED**） | R09（默认源超时）、R10（safe-delete） | 保持 MITIGATED |
| 五项 UNKNOWN | 生产 pydantic / LangGraph 1.x / UnifiedToolService 重合度 / 23 PID 精确归因 / SqliteSaver 高并发 | **全部保持 UNKNOWN** |

## 3. 本批次新增风险与观察项（指令 §10.3 要求 8 要素）

| ID | 触发条件 | 证据 | 影响 | 缓解 | 回滚 | 责任线 | 阻塞？ |
|---|---|---|---|---|---|---|---|
| `B003-OBS-01` P2 | A003-02 逐项核对断言 | `run_all.py:259,452,300`、`T05_interrupt.json:25` | 「124 项断言全部有效通过」证据强度下降 | 登记等级 PARTIALLY_VERIFIED；勿据此关闭 P0-R4 | 删除本观察项即可（无代码改动） | D | 否 |
| `B003-OBS-02` P1 | A003-05 只读接口盘点 | `tool_interface_mapping_matrix.md` §4 | LangGraph 不能直调 `UnifiedToolService`，需 Adapter | A003-05 给出候选设计 | 同上 | A | 否（但阻塞正式集成设计定稿） |
| `B003-OBS-03` P2 | A003-02 跨进程恢复复核 | `process_recovery_evidence_review.md` §3 | 技术报告「23 个独立 PID」易误读 | 本批次只登记，不改历史文档 | 同上 | A/D | 否 |
| `B003-OBS-04` P2 | A003-02 证据盘点 | 主仓 `stage0_5/` 无 `_isolated/logs/` | 隔离 worktree 若被清理则失败证据丢失 | 禁止清理（用户 §11.3）；归档需 R2/授权 | 同上 | D | 否 |
| `B003-U01~U10` | 证据复核 | `stage0_5_remaining_unknowns.md` §2 | 若干结论不可复核 | 显式登记 UNKNOWN / PARTIALLY_VERIFIED | 同上 | A/D | 否 |

**未为保持风险数量稳定而删除任何旧风险。**

## 4. 保护边界复核（用户严格禁止 8 条逐条）

| # | 禁止项 | 本批次 | 证据 |
|---|---|---|---|
| 1 | 不启动 003-B | ✅ 未启动 | `03/04/05_*_line/` 为空目录 |
| 2 | 不合并阶段 0.5 验证代码 | ✅ 未合并 | 主仓 `src/` 零改动；worktree 未提交/未合并 |
| 3 | 不安装生产环境 LangGraph/LangChain | ✅ 未安装 | 主仓 `.venv` 未动；未执行任何 pip |
| 4 | 不改生产 SQLite/JSONL/plans | ✅ 零写入 | 哈希 `38ea250927a5` / `46805f36c421` / plans 198 前后一致 |
| 5 | 不改 `predictor.py`/`teeth_viewer_web.html` | ✅ 零改动 | `f8d6fd2997c1` / `c223d521f649` |
| 6 | 不改主仓业务代码 | ✅ 零改动 | `git status` 仅新增 `batch003/` 文档 |
| 7 | 不执行 R2/R3/R4 | ✅ 未执行 | 全程只读 + 文档；未编写/运行测试代码 |
| 8 | 不把设计完成标 IMPLEMENTED/ACCEPTED | ✅ 未标 | 5 份 A 线文档均标「被设计对象 NOT_STARTED / 设计阶段」 |

## 5. 共享文件冲突

| ID | 状态 |
|---|---|
| CF-001 SSE 前后端 | BLOCKING（`API-DEC-D05` 未裁定） |
| CF-002~CF-007 | OPEN / MONITORED |
| CF-008 | CLEARED（**仅批次 002**；本批次已重新检查 4 个 worktree，无新冲突） |

## 6. 未决事项 / 任务状态

- 未决：P0 关闭条件、S05 全项、5 项 UNKNOWN、4 个观察项、`API-DEC-D05`、003-B 授权
- 任务状态：**003A-REVIEW 风险审查 ACCEPTED（文档产出）**
