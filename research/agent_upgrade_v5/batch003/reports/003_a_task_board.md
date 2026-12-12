# 003-A 任务板（BATCH 003 第一阶段）

**批次**：`V5-BATCH-20261107-003`　**建立时间**：2026-11-06 22:20　**依据**：指令 §8.2 任务模板、§12.1 严格顺序、第十五章第一轮范围
**状态词**：沿用项目十态（NOT_STARTED / IN_PROGRESS / IMPLEMENTED / TESTING / FAILED / BLOCKED / NEEDS_REVIEW / ACCEPTED / DEFERRED / REJECTED）；指令新增 `READY` 仅作**文档态**，见 preflight F-07 映射待办
**证据等级**：VERIFIED / PARTIALLY_VERIFIED / UNVERIFIED / UNKNOWN / NOT_APPLICABLE
**权限**：R0 只读 / R1 文档台账 / R2 隔离测试代码（需先申请）/ R3 主仓业务代码（未授权）/ R4 生产数据（未授权）

> **※ VERIFIED 的限定（用户 PRE-003 裁定第 1 条）**：`PRE-003` 的 VERIFIED **仅表示五项核查动作各自有对应的执行证据**（Git 命令输出、文件系统清单、只读哈希查询、日志统计），**不表示用户已验收本批次、不表示 124/124 断言已独立核验、不表示任何门禁通过**。用户验收状态以 `NEEDS_REVIEW` 为准。阶段 0.5 断言级证据等级见 A003-02 结论。
>
> **本次裁定登记**：见 `reports/pre003_review_decision.md`（9 项裁定逐条落地）。`PRE-003` 由 `ACCEPTED` 改为 `NEEDS_REVIEW`，系状态修正而非重新执行。

## 总览

| 任务 ID | 名称 | 主责 | 前置 | 权限 | 状态 | 证据等级 |
|---|---|---|---|---|---|---|
| `PRE-003` | 本轮 preflight 5 项 + 报告 + 任务板 | D | — | R0/R1 | **NEEDS_REVIEW**（用户裁定 2026-11-06 22:10：执行已完成，尚未获用户验收） | VERIFIED※ |
| `A003-01` | 统一批次 002 权威台账（7 份 v3） | D | PRE-003 用户审查 | R0/R1 | NOT_STARTED | UNVERIFIED |
| `A003-02` | 阶段 0.5 原始证据复核（6 份） | A，D 协助 | PRE-003 用户审查 | R0/R1 | NOT_STARTED | UNVERIFIED |
| `A003-03` | 双持久化四类异常注入测试**设计** | A | A003-01 | R1（编写代码需 R2 申请） | NOT_STARTED | UNVERIFIED |
| `A003-04` | 恢复责任矩阵 | A | A003-03 故障场景 | R1 | NOT_STARTED | UNVERIFIED |
| `A003-05` | UnifiedToolService 适配设计 | A，C 提供需求 | A003-01 | R0/R1 | NOT_STARTED | UNVERIFIED |
| `003A-REVIEW` | 003-A 评审报告 + 停止提交审查 | 集成负责人 | A003-01~05 | R1 | NOT_STARTED | UNVERIFIED |
| `003-B` | 四线并行准备 | 全线 | **003-A 用户审查通过** | R1 | **BLOCKED** | NOT_APPLICABLE |

---

## PRE-003：初始 Preflight（本轮唯一执行任务）

### 1. 基本信息
主责 D｜协作 A/B/C｜优先级 最高（门禁）｜状态 **NEEDS_REVIEW**（原记 ACCEPTED，按用户裁定修正）｜授权 R0/R1

### 2. 目标
完成指令第十五章「第一轮只做」的 5 项，输出 preflight 报告，判定是否具备继续执行条件。

### 3. 前置条件
无（批次起点）。

### 4. 输入材料
主仓 Git 状态、批次 002 三组交付目录、12 项必需材料、隔离 worktree、生产数据哈希。

### 5. 实施步骤
① 工作区与 Git 基线核查 → ② 批次 002 文档清单 → ③ 台账交叉一致性核对 → ④ 阶段 0.5 证据文件盘点 → ⑤ 建立本任务板 → 输出 `batch003_initial_preflight_report.md`。

### 6. 预期产出
2 份文件：`reports/batch003_initial_preflight_report.md`、`reports/003_a_task_board.md`；`batch003/` 9 个子目录。

### 7. 验收标准
8 项报告要素齐备（实际路径/读取文件/Git 基线/状态冲突/缺失材料/生产保护/依赖关系/继续条件）；无越权操作。

### 8. 测试证据
Git 命令输出、文件系统清单、`immutable=1` 只读查询、哈希实测、lock 29 包核对、`test_results.json` 摘要、日志行数统计；全部记录于报告 §一~§七。

### 9. 文件修改清单
**仅新增** `batch003/` 下 2 份 Markdown + 9 个目录；主仓既有文件零修改。

### 10. 风险与回滚
风险：F-01~F-08 共 8 项差异（详见报告 §四），均已登记未擅自修正。回滚：删除新增 `batch003/` 即可，不影响任何既有文件。

### 11. 阻塞项
无关键阻塞；F-03/F-04 为非关键材料/证据缺口，登记为 BLOCKED/PARTIALLY_VERIFIED。

### 12. 最终结论
**NEEDS_REVIEW**（用户 2026-11-06 22:10 裁定「有条件通过」）：preflight 执行已完成且有执行证据（VERIFIED※），但**尚未获得用户验收**；用户已授权继续 A003-01～A003-05 的 R0/R1 工作。不得据此把 PRE-003 标为 ACCEPTED，也不得把「有条件通过」解释为门禁通过或 003-B 授权。

---

## A003-01：统一批次 002 权威台账

### 1. 基本信息
主责 D｜协作 A/B/C｜优先级 高｜状态 NOT_STARTED｜授权 R0/R1

### 2. 目标
把分散的状态/风险/任务/门禁/所有权信息统一为 v3 台账，不丢失状态历史。

### 3. 前置条件
`PRE-003` 报告经用户审查（至少确认 F-01/F-02 处置方向）。

### 4. 输入材料
12 项必需材料（真实路径见 preflight §二）、F-01~F-08 差异清单、用户 A003-01 的 10 项状态修正要求。

### 5. 实施步骤
① 文档清单（版本/mtime/批次/性质/权威/历史/证据）→ ② 提取 G0-G8、P0/P1/P2、S05-R01~R11、CF-001~008、A/B/C/D 任务、20 项迁移分类、API/Adapter 状态 → ③ 按 7 个核对项建交叉一致性矩阵 → ④ 执行 10 项状态修正 → ⑤ 产出 7 份 v3 文件。

### 6. 预期产出
`00_baseline/` 下：`batch003_baseline.md`、`master_progress_v3.md`、`risk_register_v3.md`、`four_line_task_board_v3.md`、`file_ownership_conflict_register_v3.md`、`baseline_consistency_report.md`、`baseline_evidence_index.md`。

### 7. 验收标准
关键事项唯一 ID；风险保留原始状态历史；门禁状态可追溯证据；无未说明状态冲突；不把设计完成等同实现、不把实现等同验收、不把阶段 0.5 等同 G7 通过。

### 8. 测试证据
每条状态附来源文件+行号；差异项保留原始行并加说明；交叉矩阵逐格标注。

### 9. 文件修改清单
仅新增 `batch003/00_baseline/` 7 份 md；**不修改** `progress/` 与 `phase0_v2/` 既有文件。

### 10. 风险与回滚
风险：擅自改乐观状态（禁止）；D-05 重命名导致历史引用失效（禁止）。回滚：删除新增 v3 文件。

### 11. 阻塞项
F-01/F-02 处置方向需用户确认；SSE 裁定（API-DEC-D05）未定不影响台账"待决策"状态登记。

### 12. 最终结论
NOT_STARTED。

---

## A003-02：阶段 0.5 原始证据复核

### 1. 基本信息
主责 A｜协作 D（证据管理）｜优先级 高｜状态 NOT_STARTED｜授权 R0/R1

### 2. 目标
独立核验 124/124 是否有充分可追溯原始证据；**不是重跑验证**。

### 3. 前置条件
`PRE-003` 用户审查；隔离环境保持不被清理（指令 §11.3）。

### 4. 输入材料
`requirements-stage05.lock`、`T01~T10.json`、`test_results.json`、`run_all_console.log`、`_isolated/logs/*.jsonl`（16 文件 481 行）、8 个 `.py`、生产哈希原始记录。

### 5. 实施步骤
① 确认隔离环境（只读）→ ② 核对依赖（仅在隔离 venv 查已装版本）→ ③ 逐项核对 124 断言（是否执行/跳过/禁用/异常被吞/预期被放宽/改测试掩盖错误）→ ④ 三轮失败修复时间线（保留失败证据）→ ⑤ 跨进程恢复证据（PID/thread_id/checkpoint/operation_id/调用次数；23 PID 尝试区分成功/失败/重试/恢复/已退出）→ ⑥ 生产数据保护证据 → ⑦ 结论分级。

### 6. 预期产出
`01_stage05_review/` 下 6 份：`stage0_5_review_report.md`、`assertion_evidence_matrix.md`、`failed_rounds_reconciliation.md`、`process_recovery_evidence_review.md`、`production_integrity_evidence_review.md`、`stage0_5_remaining_unknowns.md`。

### 7. 验收标准
每项验证有证据来源；分级标注 VERIFIED / PARTIALLY_VERIFIED / UNVERIFIED / UNKNOWN；报告自述不自动成为 VERIFIED。

### 8. 测试证据
F-04：前两轮控制台输出已覆盖 → 该项只能 PARTIALLY_VERIFIED；不得删除剩余日志、不得抹去失败轮次。

### 9. 文件修改清单
仅新增 `batch003/01_stage05_review/` 6 份 md；不改动隔离 worktree 任何文件。

### 10. 风险与回滚
风险：把 `124/124` 自述当 VERIFIED（禁止）；23 PID 误解释为并发（禁止）。回滚：删除新增文件。

### 11. 阻塞项
F-04 证据缺口需用户裁定是否补齐（补齐属 R2，需单独申请）；五项 UNKNOWN 保持。

### 12. 最终结论
NOT_STARTED；完成后提交阶段 0.5 审查结论等待用户审查。

---

## A003-03：双持久化异常注入测试设计

### 1. 基本信息
主责 A｜协作 D｜优先级 高｜状态 NOT_STARTED｜授权 **R1（仅设计）**；若需实际编写测试代码，须先按 §1.3 提交 R2 申请

### 2. 目标
针对 S05-R01/R02 设计 E1~E4 四类异常注入测试方案，不改主仓 TaskService。

### 3. 前置条件
A003-01 完成状态统一（S05 与主风险表双向关联）。

### 4. 输入材料
`stage0_5_architecture_adaptation.md` §三/§六、`workflow.py`、`task_adapter.py`、`service.py`（只读）、`phase0_task_data_audit.md`。

### 5. 实施步骤
E1 Checkpoint 成功/TaskService 失败；E2 TaskService 成功/Checkpoint 失败；E3 两持久化之间进程崩溃；E4 恢复中再次崩溃。每个写明前置数据/注入点/故障方式/预期 Task 状态/预期 Checkpoint 状态/预期事件/预期工具调用次数/恢复步骤/失败判定/证据保存。

### 6. 预期产出
`02_agent_line/four_fault_injection_test_plan.md`（+ `langgraph_taskservice_consistency_design.md` 若合并交付）。

### 7. 验收标准
四类异常全覆盖；隔离要求写明独立 worktree + 独立 SQLite、不连生产 `agent_context.db`、不导入可能构造生产 TaskService 的模块。

### 8. 测试证据
本任务为设计，不产生运行证据；引用阶段 0.5 T06/T08 作为可行性依据。

### 9. 文件修改清单
仅新增设计 md；不修改 `src/agent/runtime/service.py`。

### 10. 风险与回滚
风险：设计越界成实施（禁止）；注入点描述不可复现。回滚：删除新增文件。

### 11. 阻塞项
R2 尚未申请（若只做设计则不需要）。

### 12. 最终结论
NOT_STARTED。

---

## A003-04：恢复责任矩阵

### 1. 基本信息
主责 A｜协作 集成负责人｜优先级 高｜状态 NOT_STARTED｜授权 R1

### 2. 目标
解决 S05-R02，明确 7 项职责归属，对比「TaskService 主导恢复」与「独立恢复协调层主导恢复」两方案。

### 3. 前置条件
A003-03 故障场景定义。

### 4. 输入材料
`service.py:44,46-86`（`_recover_stale()`）、`store.py:402-406`、LangGraph Checkpointer 行为、`recovery` 相关证据。

### 5. 实施步骤
① 列 7 项职责 → ② 明确「发现中断/判断可恢复/业务状态修复/Plan 版本更新/防重复调用工具」责任方 → ③ 两方案优缺点/故障场景/重复执行风险/回滚复杂度对比 → ④ 声明候选设计非既成事实。

### 6. 预期产出
`02_agent_line/recovery_responsibility_matrix.md`。

### 7. 验收标准
两方案均分析；未把候选方案写成已实施；与 A003-03 故障场景一致。

### 8. 测试证据
引用 `service.py` 真实行号与 T06 恢复证据。

### 9. 文件修改清单
仅新增 md。

### 10. 风险与回滚
风险：与 C 线 Adapter 契约冲突（003-C 交叉检查项）。回滚：删除新增文件。

### 11. 阻塞项
A003-03。

### 12. 最终结论
NOT_STARTED。

---

## A003-05：UnifiedToolService 适配设计

### 1. 基本信息
主责 A｜协作 C（业务需求）｜优先级 高｜状态 NOT_STARTED｜授权 R0/R1

### 2. 目标
解决 S05-R04/R08/R11 前置，判定 LangGraph 与真实工具层是否需要 Adapter。

### 3. 前置条件
A003-01。

### 4. 输入材料
`src/agent/tools/protocol.py`、`registry.py`、`executor.py`、`unified.py`、`src/agent/v5/executor_v5.py`、隔离 `tool_adapter.py`、LangGraph ToolNode 机制、`TaskService`、`operation_id`。

### 5. 实施步骤
10 步：找定义 → 读接口/类型 → Schema → 调用方 → 错误处理 → 权限位置 → 调用日志 → 超时 → 幂等 → 字段映射表。明确 7 个问题（能否直调 / 是否需 Adapter / 权限在哪 / operation_id 是否用 task_id / 结果如何回写 TaskService / 失败如何进入恢复 / QC 是普通工具还是独立验证阶段）。

### 6. 预期产出
`02_agent_line/unified_toolservice_adapter_design.md`、`tool_interface_mapping_matrix.md`。

### 7. 验收标准
不因接口名相似认定兼容；字段映射表可复核；与 C 线真实业务需求对齐。

### 8. 测试证据
每个结论带真实文件:行号。

### 9. 文件修改清单
仅新增 md；不修改 `src/agent/tools/*`。

### 10. 风险与回滚
风险：把 `IsolatedToolRegistry` 与真实 `UnifiedToolService` 混为一谈（S05-R04 UNKNOWN）。回滚：删除新增文件。

### 11. 阻塞项
S05-R11（主仓未装 langgraph，结论不代表生产可运行）保持 OPEN。

### 12. 最终结论
NOT_STARTED。

---

## 003A-REVIEW：003-A 评审与停止

### 1. 基本信息
主责 集成负责人｜协作 四线｜优先级 门禁｜状态 NOT_STARTED｜授权 R1

### 2. 目标
汇总 A003-01~05，更新主进度/风险/任务板/门禁/所有权/证据索引，生成 003-A 评审报告后**停止并提交用户审查**。

### 3. 前置条件
A003-01~A003-05 全部完成。

### 4. 输入材料
003-A 全部交付 + preflight F-01~F-08 处置结果。

### 5. 实施步骤
统一评审 → 交叉检查（A↔C、B↔A、D 覆盖）→ 输出评审报告 → 停止。

### 6. 预期产出
`06_integration_review/` 下评审报告（003-C 阶段的 5 份文件属 003-B/003-C，本阶段不产出）。

### 7. 验收标准
不宣布 G1/G2 通过、不关闭任何 P0、不启动 003-B。

### 8. 测试证据
各任务证据索引汇总。

### 9. 文件修改清单
仅新增 md。

### 10. 风险与回滚
风险：提前宣布批次完成（禁止）。回滚：删除新增文件。

### 11. 阻塞项
A003-01~05。

### 12. 最终结论
NOT_STARTED。

---

## 003-B：四线并行准备（**BLOCKED**）

### 1~12 摘要
主责 全线｜前置 **003-A 通过用户审查**｜授权 R1｜状态 **BLOCKED**｜目标为 B/C/D 线文档准备｜输入为 A003 结论｜产出在 `03_ui_line/`、`04_migration_line/`、`05_quality_line/`｜验收按 G003-01~08｜证据待生成｜文件仅新增 md｜风险为越权修改 `src/`｜阻塞原因为指令 §12.2「只有在 003-A 通过用户审查后，才启动」｜结论：**本轮未启动，任何 B/C/D 线交付文件均不得提前生成**。

---

## 每日更新格式（指令 §7.3，逐线填写，禁止只更新百分比）

```text
主线：A/B/C/D    日期：
已完成任务：
正在进行任务：
阻塞任务（原因/需谁解决）：
新发现风险（ID/证据/影响）：
文件修改记录（仅列真实路径）：
测试结果（命令/通过/失败/证据路径）：
证据路径：
下一任务：
```

## 文件所有权（沿用批次 002，本轮零生产代码写入）

`src/agent/v5/`、`src/agent/tools/`、`runtime/service.py`、`context/store.py`、`server/v5_agent_api.py` → A；`src/ui/v5/` 与 `js/api_client.js` → B（A/D 协调）；`src/server/app.py` → 共享，集成负责人管理；`predictor.py`、`teeth_viewer_web.html`、`output/agent/` → 受保护，禁止修改。
