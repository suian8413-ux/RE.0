# RE.0 V5.0 总进度（master_progress）

**最后更新**：2026-11-06 21:55 (GMT+8)　**批次**：`V5-BATCH-20261106-002`
**依据**：《阶段 0 G0 审查决策与后续执行指令》§八第 10 项

## 当前阶段

**G0 = `PASS WITH CONDITIONS`（用户裁定 2026-11-06 21:08，不升级无条件 PASS）；阶段 0.5 LangGraph 隔离验证已真实执行完成，提交用户审查；本批次完成后停止，不启动业务代码实施。**

- 已完成：R0 / U0 / U1 / U2(v1.1) / A0 / A1U3 联合核对 / 契约冻结 / 阶段 1 首屏（历史成果） / 批次 001 阶段 0 全量重审 / **批次 002 十项交付**
- 用户裁定：① G0 保持条件通过；② 允许有明确隔离边界的后续工作；③ 不自动启动全部业务代码实施；④ 所有 P0 保留在问题登记表直到验收条件真正满足
- 等待用户审查：本批次审查报告 + 阶段 0.5 技术验证报告
- 未授权：生产数据库迁移/写入、删除旧前端、修改受保护文件、核心算法/牙位/产物/QC 语义变更、未验证 Agent 接入生产服务

## G0–G8 门禁状态（按用户新定义，见 `phase0_v2/gate_g0_g8_definition.md`）

| 门禁 | 名称 | 状态 | 证据 |
|---|---|---|---|
| G0 | 现状审计与基线确认 | **PASS WITH CONDITIONS** | `phase0_g0_gate_report.md`、`db_baseline_change_event_report.md` |
| G1 | 新 UI 主工作台真实可运行 | **NOT_STARTED（重新验收）** | 历史首屏已追认但不认定通过 U3；服务当前未运行，需重跑真实启动+浏览器证据 |
| G2 | 旧功能迁移矩阵与统一适配契约冻结 | **IN_PROGRESS** | `v431_migration_matrix.md`（20 项 feature × 20 字段已交付）；契约冻结待用户 |
| G3 | Agent 真实任务闭环 | NOT_STARTED | — |
| G4 | 核心医学影像功能迁移 | NOT_STARTED | — |
| G5 | 九页面完整实现 | NOT_STARTED（缺 4 页，3 个占位） | `phase0_frontend_interaction_inventory.md` §5 |
| G6 | 新旧功能一致性验收 | NOT_STARTED | — |
| G7 | 动态工作流与异常恢复验收 | **IN_PROGRESS**（阶段 0.5 前置验证已完成） | `stage0_5/`；SSE 阻断项未关闭 |
| G8 | 整体 I0 集成验收 | NOT_STARTED | — |

> 阶段 0.5 不是独立门禁，是 G7 的前置技术验证（用户裁定）。

## P0 问题登记表状态（**全部保持 OPEN/IN_PROGRESS，不得移除**）

| ID | 状态 | 关闭条件 | 本批次进展 |
|---|---|---|---|
| P0-R1 生产 DB 变更 | **OPEN** | 用户确认「生产 DB 写入需重新授权」控制生效 | 补充报告已交付：双基线并列、变更时间/代码路径/触发条件、`chat_messages` 创建与用途、`_recover_stale()` 零记录写入实证、隔离纪律 |
| P0-R2 契约与实现差异 | **OPEN** | 用户冻结修订契约 + SSE 阻断项通过验收 | 20 URL 五态矩阵、SSE 修复设计、`/api/v5/files` 归属、`plan_snapshots` 方案、四方交叉核对已交付 |
| P0-R3 阶段顺序与门禁 | **OPEN** | G0-G8 发布 + 占位清单生效 + G1 真实运行验收 | 门禁定义已发布；占位/静态按钮禁令已写入；G1 待重验 |
| P0-R4 阶段 0.5 授权 | **IN_PROGRESS**（验证完成，待用户审查） | 用户审查通过技术验证报告 | 124/124 断言通过，5 类交付齐备 |

## 四主线进度

| 线 | 本批次完成 | 当前阻塞 | 下一 READY 任务 |
|---|---|---|---|
| A Agent 架构 | **阶段 0.5 十项隔离验证真实执行（124/124）**；技术报告/依赖锁定/架构适配建议/遗留风险 | 用户审查；G2 契约冻结；异常注入补测 | A-10 契约偏差修复设计（待授权） |
| B 新 UI | 九页面审计、占位清单、SSE 前端修复设计（方案 B） | SSE 方案 D-05 待用户裁定；服务未运行 | B-01 U2 设计基线核对（只读） |
| C 功能迁移 | **V4.3.1 完整迁移矩阵（20 feature × 20 字段）+ 五类分类** | G2 统一 Adapter 契约冻结 | C-02 新旧映射与 Adapter 契约定稿（文档） |
| D 质量保障 | 八台账更新、冲突登记表、门禁定义、隔离纪律、测试证据索引 | 无 pytest/收集器；V5 HTTP 层零测试 | D-04 测试体系设计（文档） |

**并行边界**：B/C 线允许并行（用户裁定），前提是先明确文件所有权、共享接口先冻结契约、不得同时修改同一关键文件 → `file_ownership_conflict_register.md`。本批次**无并发写冲突**。

## 生产数据基线（本批次只读核验，前后一致）

| 文件 | SHA-256 前缀 | 状态 |
|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | ✅ 未变（66 行 / 48167 B） |
| `output/agent/agent_context.db` | `46805f36c421` | ✅ 本批次未变；历史变更见 P0-R1（旧基线 `247fc0a7…` 保留） |
| `src/ui/teeth_viewer_web.html` | `c223d521f649` | ✅ 零改动 |
| `src/inference/predictor.py` | `f8d6fd2997c1` | ✅ 零改动 |
| `output/agent/plans/` | 198 个 | ✅ 未变 |

## 本批次交付清单（指令 §八 10 项）

| # | 交付 | 文件 |
|---|---|---|
| 1 | G0 条件关闭计划 | `phase0_v2/g0_condition_closure_plan.md` |
| 2 | 数据库基线与变更事件补充报告 | `phase0_v2/db_baseline_change_event_report.md` |
| 3 | API 契约与实现差异矩阵 | `phase0_v2/api_contract_implementation_matrix.md` |
| 4 | SSE 协议修复设计 | `phase0_v2/sse_protocol_remediation_design.md` |
| 5 | G0-G8 门禁更新文件 | `phase0_v2/gate_g0_g8_definition.md` |
| 6 | V4.3.1 功能迁移矩阵 | `phase0_v2/v431_migration_matrix.md` |
| 7 | 四主线任务板 | `phase0_v2/four_line_task_board.md` + `progress/task_board.md` |
| 8 | LangGraph 隔离验证报告 | `stage0_5/stage0_5_technical_validation_report.md` + 4 配套文档 |
| 9 | 文件所有权与冲突登记 | `phase0_v2/file_ownership_conflict_register.md` |
| 10 | 更新后的主进度台账 | 本文件 + `progress/` 其余 7 份 |

附加：`phase0_v2/V5-BATCH-20261106-002.md`（批次记录）、`stage0_5/evidence/`（13 个证据文件）、`stage0_5/requirements-stage05.lock`。

## 纪律声明

- 每个任务关联具体证据；`IMPLEMENTED` 不直接标 `ACCEPTED`
- 失败保留现场、定位根因、修复实现、回归证据（阶段 0.5 三轮失败处理已完整记录）
- 未满足门禁的任务不标 `ACCEPTED`；P0 未关闭不移除
- 通过门禁后自动推进；被阻塞则记录原因并继续无依赖任务
- **本批次完成后停止，提交审查报告**
