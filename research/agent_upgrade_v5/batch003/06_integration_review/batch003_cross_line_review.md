# 003-A 四线交叉一致性审查（003A-REVIEW）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：003A-REVIEW　**权限**：R0/R1　**状态**：ACCEPTED（文档产出）　**证据等级**：VERIFIED（文档实测）
**来源**：`batch003/00_baseline/`(7)、`01_stage05_review/`(6)、`02_agent_line/`(5)、`reports/`(3) 全部文件
**未决事项**：003-B 未启动，B/C/D 线本阶段无产出，相关交叉项只能做「接口一致性预检」

> **范围声明**：本次交叉审查覆盖 **A 线（A003-02~05 交付）+ D 线（A003-01 台账）+ 既有 B/C 线文档的引用一致性**。因 003-B 未授权，`03_ui_line/`、`04_migration_line/`、`05_quality_line/` **均为空目录、零文件**；对 B/C/D 线「本阶段产出」的审查为 NOT_APPLICABLE，不得伪称已完成。

## 1. 指令 §9.1 六项评审

| 项 | 审查内容 | 结论 |
|---|---|---|
| 一、基线一致性 | `master_progress_v3` / `risk_register_v3` / `four_line_task_board_v3` / `file_ownership_conflict_register_v3` / `gate_g0_g8_definition` | ✅ 一致：G0 PASS WITH CONDITIONS、G1 NOT_STARTED、G2 IN_PROGRESS、G7 IN_PROGRESS；P0 全 OPEN/IN_PROGRESS；F-01~F-08 逐条落地；无未说明状态冲突 |
| 二、阶段 0.5 | 原始证据/124 断言/失败修复/跨进程恢复/生产完整性/未知项 | ✅ 6 份复核文件齐备；**总体 PARTIALLY_VERIFIED**；登记 `B003-OBS-01/03/04` 与 10 项 `B003-U*`；5 项 UNKNOWN 保持 |
| 三、A 线 | 恢复责任矩阵/异常注入方案/UnifiedToolService 适配/集成边界 | ✅ 5 份交付齐备；三条边界保持；**全部为设计，未实现** |
| 四、B 线 | U2 v1.1 对照/主工作台/G1 方案/Mock 清单/SSE 方案 | ⚠ **本阶段无产出（003-B BLOCKED）**；仅沿用批次 002 的 `sse_protocol_remediation_design.md` 与 `phase0_frontend_interaction_inventory.md` 作为预检依据 |
| 五、C 线 | 20 项迁移矩阵/Adapter 候选/快速分割/业务语义 | ⚠ **本阶段无产出**；沿用 `v431_migration_matrix.md`（已由 A003-01 复核）作为 A 线适配设计的业务约束输入 |
| 六、D 线 | 测试体系/数据隔离/生产保护/HTTP/SSE/3D/回归 | ⚠ **本阶段无产出**；A003-01 仅完成台账统一，未设计测试体系 |

## 2. 指令 §9.2 交叉检查逐项

| # | 检查项 | 结论 | 证据 |
|---|---|---|---|
| 1 | A 的接口设计 ↔ C 的 Adapter 契约一致？ | **部分一致，需 003-B 对齐** | A003-05 `tool_interface_mapping_matrix.md` §6 明确与 `v431_migration_matrix.md` 各节第 17 项共享「错误 envelope 统一」「状态词统一」议题；C003-02（未授权）冻结时必须引用本矩阵，不得各自定义冲突映射 |
| 2 | A 的工具调用设计满足 C 的真实业务需求？ | **是（设计层）** | `unified_toolservice_adapter_design.md` §4 逐项对齐 `LEG-SEG-001`（保留 `/segment`）、`LEG-QC-001`（保留 QC FAIL 门禁）、`LEG-FDI-001`（不碰牙位规则）、`LEG-EXPORT-001`（原样迁移）、共用同一工具层 |
| 3 | B 的 API 使用 ↔ A 的契约一致？ | **否，且为已知阻断项** | `api_client.js:67` JSON 消费 SSE / `app.py:539-569` SSE → `CF-001` BLOCKING；`API-DEC-D05` 未裁定，**不得自动判定一致** |
| 4 | B 的页面展示 ↔ C 的功能能力一致？ | **否，存在缺口** | `phase0_frontend_interaction_inventory.md` §5：9 设计页中 4 个完全缺失、3 个占位；`WB:455-469` 牙位图谱为硬编码示意网格；静态按钮不算已迁移。均登记为 B/C 线欠账 |
| 5 | D 的测试覆盖 A/B/C 的实际设计？ | **否（本阶段未设计）** | D003-01~04 属 003-B；`B003-OBS-01`（恒真断言）与四类异常注入 E1~E4 尚无测试体系承接 |
| 6 | 所有线遵守文件所有权？ | ✅ 是 | 本批次仅新增 `batch003/` 文档；主仓 `src/` 零改动；隔离 worktree 零写入；`file_ownership_conflict_register_v3.md` §5 九项检查通过 |
| 7 | 是否存在重复定义？ | ⚠ **1 处已消歧 + 1 处待对齐** | `D-05` 双义 → `API-DEC-D05`/`TASK-D05`（F-02 已解决）；A 线工具映射与 C 线 Adapter 契约的「错误码映射」可能重复定义 → 待 003-B 对齐 |
| 8 | 是否存在功能遗漏？ | ⚠ 有（登记，不擅自补） | 快速分割迁移方案（C003-03）、G1 验收方案（B003-02）、Mock 清单（B003-04）、测试/保护体系（D 线）均属 003-B，未产出 |
| 9 | 是否存在未说明的 Mock？ | ✅ 本阶段无新增 Mock | A003-03 的 E1~E4 是**测试设计**（故障注入用隔离替身），不是把模拟结果冒充真实功能；阶段 0.5 的 3 个 mock 工具已在 `stage0_5_environment_and_risks.md` / `unified_toolservice_adapter_design.md` 明确标注 |
| 10 | 是否存在把未知项伪装成已解决？ | ✅ 无 | 5 项原 UNKNOWN 全部保持；10 项新增 `B003-U*` 显式登记；A003-05 12 项 UNKNOWN；F-04 保持 PARTIALLY_VERIFIED |

## 3. A 线内部一致性（本次重点）

| 交叉点 | A003-03 | A003-04 | A003-05 / 一致性设计 | 一致性 |
|---|---|---|---|---|
| 恢复责任 | E1~E4 假设「恢复协调层」 | 方案二明确建议该层 | `langgraph_taskservice_consistency_design.md` §4 给出三方对账输入 | ✅ 一致 |
| operation_id | 要求稳定、不含 plan_version | 防重复调用工具归 Tool Registry/Executor | §2 维持 `graph_thread_id:step_id`，台账附 `task_id/step_id` | ✅ 一致 |
| 终态事件去重 | E4 要求「不重复生成终态事件」 | 指出 `finish_task` 无幂等（`S05-R07`） | §6 缺口表列第 3 项 | ✅ 一致（均标需 R3 整改） |
| `_recover_stale()` | E1/E3 涉及时序冲突 | `S05-R02` 主风险 | §1 隐患 1、§6 缺口 5 | ✅ 一致 |
| 隔离边界 | 独立 worktree + 独立 SQLite + 不导入生产兜底模块 | 未实施架构变更 | 只读检查真实接口、不改工具层 | ✅ 一致 |
| 状态词 | 两侧事件词表不统一（已登记） | 需映射表 | `tool_interface_mapping_matrix.md` §5 状态词行 | ⚠ 已登记为待对齐项 |

## 4. 未决事项 / 任务状态

- 未决：交叉项 1/3/4/5/7/8 均需 003-B 或用户裁定才能闭环；`API-DEC-D05`；G1/G2 冻结
- **003A-REVIEW 交叉审查：ACCEPTED（文档产出）**；**批次 003 整体未结束**（003-B/003-C 未启动）
