# PRE-003 审查裁定登记（用户 2026-11-06 22:10）

**裁定结论**：**有条件通过，允许继续执行 003-A**
**授权范围**：仅 A003-01～A003-05 的 **R0/R1** 工作；A003-01 完成后按任务板依赖继续 A003-02～A003-05，全部完成后执行 003A-REVIEW、输出最终报告、停止等待用户审查
**本文件性质**：裁定原文落地 + 逐条处置追踪；**不修改批次 002 的任何历史原始文档**（`progress/`、`phase0_v2/`、`stage0_5/` 下既有文件全部保持原样）
**证据等级**：本裁定本身为用户指令（外部权威），记为 NOT_APPLICABLE；各条落地结果见下表

## 一、9 项修正逐条落地

| # | 用户裁定 | 落地动作 | 落点 | 状态 |
|---|---|---|---|---|
| 1 | `PRE-003` 由 `ACCEPTED` → `NEEDS_REVIEW`；证据等级 `VERIFIED` 保留但限定为「五项核查有对应执行证据」 | 已改总览表、§1 基本信息、§12 结论；新增「※ VERIFIED 的限定」段落，明确不等于用户验收/断言独立核验/门禁通过 | `reports/003_a_task_board.md` | **DONE** |
| 2 | F-01：在 A003-01 中修正权威台账「契约冻结」错误表述，**不修改历史原始文档** | v3 台账改写为「原始契约核对和差异分析已完成；修订版 API 契约与统一 Adapter 契约尚待用户裁定及冻结」；`progress/master_progress.md:10` 原文保留不动，仅在 v3 加差异说明 | `00_baseline/master_progress_v3.md`、`baseline_consistency_report.md` | 待 A003-01 |
| 3 | F-02：采用 `API-DEC-D05` / `TASK-D05` 区分两套编号，**保留历史编号及引用** | 建立编号消歧表；新文档一律加前缀；历史 `D-05` 引用（api 矩阵:78、four_line_task_board:75/147、sse 设计:44、decision_log:44 等 14 处）**一个都不重命名** | `00_baseline/baseline_consistency_report.md`、`baseline_evidence_index.md` | 待 A003-01 |
| 4 | F-03：接受现有 3 份独立配套文件，不人为补齐第 4 份 | 登记为「已接受的差异」，不创建 `stage0_5_failure_handling_log.md`；失败处理章节仍引用技术验证报告 §五 | `00_baseline/baseline_evidence_index.md`、`01_stage05_review/stage0_5_review_report.md` | 待 A003-01 |
| 5 | F-04：接受 `PARTIALLY_VERIFIED`，**不授权重跑前两轮失败测试**，不覆盖/不清理剩余失败证据 | 三轮失败证据等级定为 PARTIALLY_VERIFIED；只读分析 `driver.jsonl`（3 条 returncode=1）与套件 jsonl；**不执行任何测试代码**；隔离日志零改动 | `01_stage05_review/failed_rounds_reconciliation.md` | 待 A003-02 |
| 6 | F-05：`CF-008 CLEARED` 仅代表当前批次未发现冲突，不代表永久风险消除 | v3 所有权登记表把 CF-008 状态保持 `CLEARED` 并加限定注记「仅批次 002；后续批次需重新检查」 | `00_baseline/file_ownership_conflict_register_v3.md` | 待 A003-01 |
| 7 | F-06：v3 台账建立 S05-R01/R02 双向关联 | 主风险表 S05 条目加「详见 `stage0_5_environment_and_risks.md:48-49`」；S05 表条目加「主表 P1 编号 / A003-03 / A003-04」回指 | `00_baseline/risk_register_v3.md` | 待 A003-01 |
| 8 | F-07：`READY` 只是文档准备状态，**不属于项目正式十态** | v3 台账建立状态词映射表：`READY` → 文档态（非生产枚举）；`FAILED`/`NEEDS_REVIEW` 属项目正式十态；不修改任何生产状态枚举 | `00_baseline/master_progress_v3.md`、`baseline_consistency_report.md` | 待 A003-01 |
| 9 | F-08：保留实际日期与原始批次编号，记录命名日期差异，不修改历史事实 | 全部新文档统一标注「批次编号 `V5-BATCH-20261107-003`（指令给定）／实际执行日期 2026-11-06」，不改动 preflight 报告原文 | 全部 A003 新文档页眉 | 持续 |

## 二、执行授权的边界（原文要点）

| 任务 | 授权 | 明确限制 |
|---|---|---|
| A003-01 | R0/R1 | 台账统一，不改历史原始文档 |
| A003-02 | R0/R1 | **只做原始证据复核，不重跑历史失败轮次** |
| A003-03 | R1 | **只写四类异常注入测试设计文档，不编写/修改/运行测试代码** |
| A003-04 | R1 | 只写恢复责任矩阵，不实施架构变更 |
| A003-05 | R0/R1 | 只读检查真实接口并写适配设计，不修改工具层代码 |
| 003A-REVIEW | R1 | 交叉一致性审查 + 最终报告，然后停止 |

**严格禁止（8 条）**：① 不启动 003-B；② 不合并阶段 0.5 验证代码；③ 不安装生产环境 LangGraph/LangChain；④ 不改生产 SQLite/JSONL/plans；⑤ 不改 `predictor.py`/`teeth_viewer_web.html`；⑥ 不改主仓业务代码；⑦ 不执行 R2/R3/R4；⑧ 不把设计完成标为 `IMPLEMENTED`/`ACCEPTED`。

**所有新文档必须记录**：真实文件路径、来源文件及行号、证据等级、未决事项、任务状态。

**越权处理**：若发现需要超出 R0/R1 的操作，立即停止对应任务，提交单独权限申请，不自行扩大授权。

## 三、PRE-003 状态变更追溯

| 时间 | 状态 | 依据 |
|---|---|---|
| 2026-11-06 22:20 | `ACCEPTED`（原记） | 本批次 preflight 报告 §十二 判定（当时表述为已完成） |
| 2026-11-06 22:10（用户裁定，登记时间 22:1x） | **`NEEDS_REVIEW`** | 用户指出「执行已完成，但尚未获得用户验收」；证据等级 VERIFIED 保留并加限定 |

> 注：用户裁定时间早于 preflight 报告写入时间，属同一会话内的指令-记录时序；本表按**状态生效逻辑**排列，不改写任何原始时间戳。

## 四、未决事项（不因本裁定关闭）

1. P0-R1 / P0-R2 / P0-R3 / P0-R4 / P0-R2-SSE **全部保持原状态**，本裁定未关闭任何 P0
2. 五项 UNKNOWN（生产 pydantic 版本 / LangGraph 1.x API 差异 / UnifiedToolService 接口重合度 / 23 PID 精确归因 / SqliteSaver 高并发锁行为）保持 UNKNOWN
3. `API-DEC-D05`（SSE 方案）、7 项契约待决策、修订版 API 契约冻结、统一 Adapter 契约冻结 → 仍待用户裁定
4. G1 真实运行验收、G2 冻结、G7 SSE 阻断项 → 未授权、未通过
5. 003-B 保持 `BLOCKED`，**本裁定不构成 003-B 启动授权**
