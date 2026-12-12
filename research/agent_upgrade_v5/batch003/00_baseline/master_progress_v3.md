# 主进度台账 v3（BATCH 003 A003-01 权威版）

**批次**：`V5-BATCH-20261107-003`（指令给定） / 实际日期 2026-11-06（F-08 保留差异）
**任务**：A003-01　**权限**：R0/R1　**状态**：ACCEPTED（文档产出）　**证据等级**：VERIFIED
**来源**：`progress/master_progress.md:8,10,19-27,31-38`（**原文保留不修改**）、`reports/pre003_review_decision.md`、`phase0_v2/gate_g0_g8_definition.md:9-21`
**未决事项**：P0 全保留、SSE 方案待裁定、G1/G2 未通过

> **本文件是 v3 权威视图，不覆盖 `progress/master_progress.md`**。F-01/F-07/F-08 的修正在本文件生效；历史原始行仍在原文件中，差异说明见 `baseline_consistency_report.md`。

## 1. F-01 修正（契约表述）

| 版本 | 表述 | 位置 |
|---|---|---|
| 历史（保留） | 「已完成：… **契约冻结** …」 | `progress/master_progress.md:10` |
| **v3 权威** | **「原始契约核对和差异分析已经完成；修订版 API 契约与统一 Adapter 契约尚待用户裁定及冻结」** | 本文件 §3 |

依据：`progress/master_progress.md:21` G2=IN_PROGRESS「契约冻结待用户」、`:36` P0-R2=OPEN、`phase0_v2/phase0_api_inventory.md:130`「『契约已冻结』与代码实际状态存在 P0 级偏差」、`phase0_v2/api_contract_implementation_matrix.md:169`「用户冻结确认后生效」。**不因矩阵/设计已交付而认为冻结生效**。

## 2. F-07 状态词映射（不修改生产枚举）

| 指令 §8.1 词 | 项目十态（手册 §1.3） | v3 处置 |
|---|---|---|
| NOT_STARTED / IN_PROGRESS / IMPLEMENTED / TESTING / ACCEPTED / REJECTED / DEFERRED / BLOCKED | 同名 8 态 | 一致，直接使用 |
| **READY** | **不含** | **仅文档准备状态**，不属于项目正式十态；文档中可写 `READY（文档态）`，不得写入生产状态枚举或 DB |
| — | 项目另有 `FAILED`、`NEEDS_REVIEW` | 属项目正式十态，继续沿用（指令表未列出不代表不存在） |

现有使用：`phase0_v2/four_line_task_board.md:81,117,146` 与 `progress/master_progress.md:42` 的 `READY` 共 4 处 → 全部按「文档态」解释，不改名、不重写历史引用。

## 3. 当前阶段与门禁（用户最后一次裁定为准）

**G0 = PASS WITH CONDITIONS（不升级无条件 PASS）；003-A 已获用户有条件通过授权执行；003-B 仍 BLOCKED。**

| 门禁 | 名称 | 状态 | 证据 |
|---|---|---|---|
| G0 | 现状审计与基线确认 | **PASS WITH CONDITIONS** | `phase0_v2/phase0_g0_gate_report.md`、`db_baseline_change_event_report.md` |
| G1 | 新 UI 主工作台真实可运行 | NOT_STARTED（重新验收） | 服务未运行；历史成果已追认但不认定通过 U3 |
| G2 | 迁移矩阵与统一适配契约冻结 | IN_PROGRESS | 矩阵已交付；**契约待冻结** |
| G3 | Agent 真实任务闭环 | NOT_STARTED | — |
| G4 | 核心医学影像功能迁移 | NOT_STARTED | — |
| G5 | 九页面完整实现 | NOT_STARTED（缺 4 页、3 占位） | `phase0_frontend_interaction_inventory.md` §5 |
| G6 | 新旧功能一致性验收 | NOT_STARTED | — |
| G7 | 动态工作流与异常恢复 | IN_PROGRESS（阶段 0.5 前置验证完成） | `stage0_5/`；SSE 阻断项未关闭 |
| G8 | 整体 I0 集成验收 | NOT_STARTED | — |

> **阶段 0.5 ≠ G7 通过**：0.5 只是 G7 的前置技术验证（用户 §1.1/§12.1 裁定）。

## 4. P0 登记表（全部保留）

| ID | 状态 | 关闭条件 | 证据 |
|---|---|---|---|
| P0-R1 生产 DB 变更 | **OPEN** | 用户确认「生产 DB 写入需重新授权」控制生效 | `db_baseline_change_event_report.md:9-42` |
| P0-R2 契约与实现差异 | **OPEN** | 修订契约用户冻结 + SSE 阻断项通过验收 | `api_contract_implementation_matrix.md` §一/§八 |
| P0-R2-a API 契约一致性（子项） | **OPEN** | 修订版 API 契约 v2.1 冻结 | 20 URL 五态矩阵 |
| P0-R2-b SSE 协议冲突（子项） | **OPEN / BLOCKING** | 方案裁定 + T1~T11 通过 | `sse_protocol_remediation_design.md` |
| P0-R3 阶段顺序与门禁 | **OPEN** | G1 真实运行验收 + 门禁纪律生效 | `gate_g0_g8_definition.md` |
| P0-R4 阶段 0.5 授权 | **IN_PROGRESS** | 用户审查通过技术验证报告 | `stage0_5_technical_validation_report.md` |
| P0-R2-SSE | **OPEN / BLOCKING** | 同 P0-R2-b | 依赖任务事件流的功能验收状态不得高于 TESTING |

## 5. 四主线进度

| 线 | 已完成 | 阻塞 | 下一 READY（文档态） |
|---|---|---|---|
| A | 阶段 0.5 十项隔离验证（124/124）、技术报告/锁定/适配建议/遗留风险 | 用户审查、G2 冻结、异常注入补测 | A003-03~05 设计文档（本批次 R1） |
| B | 九页面审计、占位清单、SSE 方案 B 设计 | `API-DEC-D05` 待裁定、服务未运行 | B003-01（**003-B，未授权**） |
| C | 20 feature × 20 字段迁移矩阵 + 五类分类 | 统一 Adapter 契约冻结 | C003-01（**003-B，未授权**） |
| D | 八台账、冲突登记、门禁定义、隔离纪律、证据索引 | 无 pytest/收集器、V5 HTTP 零测试 | D003-01（**003-B，未授权**） |

## 6. 生产数据基线

| 文件 | SHA-256(12) | 状态 |
|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | ✅ 未变（66 行 / 48167 B） |
| `output/agent/agent_context.db` | `46805f36c421` | ✅ 本批次未变；历史变更 P0-R1，旧基线 `247fc0a7…` 保留 |
| `src/ui/teeth_viewer_web.html` | `c223d521f649` | ✅ 零改动 |
| `src/inference/predictor.py` | `f8d6fd2997c1` | ✅ 零改动 |
| `output/agent/plans/` | 198 个 | ✅ 未变 |

## 7. F-08 命名日期差异

批次编号 `V5-BATCH-20261107-003` 为指令书给定；实际执行日期 2026-11-06 22:00~。**两者均保留，不修改历史事实、不擅自改编号**。

## 8. 未决事项 / 任务状态

- 未决：7 项契约待决策（含 `API-DEC-D05`）、修订契约冻结、Adapter 契约冻结、G1 验收授权、P0 全部关闭条件、5 项 UNKNOWN
- 任务状态：**A003-01 ACCEPTED（文档产出）**；PRE-003 = NEEDS_REVIEW（用户裁定）
