# PRE-005 交付物清单核查

**批次**：`V5-BATCH-20261107-005`｜**任务**：PRE-005 启动核查（3/4）
**权限**：R0 只读｜**状态**：`VERIFIED`｜**方式**：`find` 实际遍历计数，不依赖历史报告声明

---

## 1. Batch 004 交付物完整性（应为 40 份）

| 目录 | 实计数 | 应有 | 判定 |
|---|---|---|---|
| `00_preflight/` | **5** | 4 + 任务板 | ✅ |
| `01_agent_adapter/` | **7** | 7 | ✅ |
| `02_recovery_testing/` | **5** | 5 | ✅ |
| `03_ui_g1/` | **6** | 6 | ✅ |
| `04_migration/` | **6** | 6 | ✅ |
| `05_quality/` | **7** | 7 | ✅ |
| `06_integration_review/` | **4** | 4 | ✅ |
| **合计** | **40** | **40** | ✅ **一致** |

> 批次 004 曾修正一处计数笔误（39→40），本批次实测确认 **40 为正确值**。

## 2. Batch 003 交付物完整性（应为 25 份）

| 目录 | 实计数 | 说明 |
|---|---|---|
| `00_baseline/` | **7** | 7 份 v3 台账 |
| `01_stage05_review/` | **6** | 6 份证据复核 |
| `02_agent_line/` | **5** | 5 份设计 |
| `03_ui_line/` | **0** | 003-B 未启动，空目录（**非缺失，是纪律**） |
| `04_migration_line/` | **0** | 同上 |
| `05_quality_line/` | **0** | 同上 |
| `06_integration_review/` | **4** | 4 份评审 |
| `evidence/` | **0** | 预留 |
| `reports/` | **3** | preflight 报告 + 003-A 任务板 + PRE-003 裁定记录 |
| **合计** | **25** | ✅ **与批次 003 声明一致** |

## 3. 关键文件存在性与审查状态

| 文件 | 存在 | 审查状态 |
|---|---|---|
| `batch003/06_integration_review/batch003_final_report.md` | ✅ | 003-A **ACCEPTED**（用户裁定） |
| `batch003/reports/pre003_review_decision.md` | ✅ | 9 项裁定已落地 |
| `batch003/00_baseline/master_progress_v3.md` | ✅ | 权威台账 v3 |
| `batch003/00_baseline/risk_register_v3.md` | ✅ | P0/S05 权威 |
| `batch003/00_baseline/four_line_task_board_v3.md` | ✅ | 四线任务板 v3 |
| `batch004/06_integration_review/batch004_final_review_report.md` | ✅ | **NEEDS_REVIEW**（等待用户） |
| `batch004/06_integration_review/batch004_issue_register.md` | ✅ | `B004-I01~I10` 齐备 |
| `batch004/01_agent_adapter/re0_tool_adapter_contract_v1.md` | ✅ | **`READY_FOR_REVIEW`** |
| `batch004/02_recovery_testing/r2_authorization_request.md` | ✅ | **`NEEDS_REVIEW`** |

## 4. Batch 004 联合审查意见核对（`B004-I01~I10`）

| ID | 事项 | 阻塞后续？ | 本批次处置 |
|---|---|---|---|
| `B004-I01` | 主仓运行期无 `PermissionLevel` 分级放行 | **是** | A005-02 权限矩阵 + A005-04 承认缺口，不改代码 |
| `B004-I02` | `executor_v5.py:108` 硬编码 `confirm=True`、`task_id` 承载 plan_id | **是** | A005-01 类型映射中登记，需 R3 整改 |
| `B004-I03` | A 线错误码映射与 C 线 Adapter 契约可能重复定义 | 否（待 G2） | A005-01 声明以 A 线为唯一源，C 线引用 |
| `B004-I04` | 状态词三处定义（8/7/12 态）+ `needs_review` 语义陷阱 | 否（待 G2） | B005-01 SSE 契约中给出单一映射表 |
| `B004-I05` | U2 视觉令牌冲突（浅色视口 vs 深青实现） | 否 | B005-05 U2 对照矩阵中标注 **待用户裁定** |
| `B004-I06` | 无 CBCT/DICOM 体数据 | 否 | B005-07 数据清单如实标注 |
| `B004-I07` | 无运行时截图 | **是**（G1 证据） | B005-04 明确「补拍需 G1 实跑授权」 |
| `B004-I08` | 工具数量口径 11/13/14 不一致 | 否 | A005-01 定权威口径 |
| `B004-I09` | 隔离日志未归档主仓、前两轮 console 被覆盖 | 否 | D005-02 纳入隔离记录规则 |
| `B004-I10` | 运行时生产数据防护未实现，仅制度 | **是**（Q7） | D005-02 设计 + 承认未实现 |

**10 项全部保留在册，无一项因新文档而关闭。**

## 5. 三条工作线任务板状态核对

| 线 | 批次 003/004 末状态 | 证据 |
|---|---|---|
| A（Agent） | A004-01 `READY_FOR_REVIEW`、A004-02 `NEEDS_REVIEW` | `batch004/00_preflight/batch004_task_board.md` |
| B（UI/G1） | B004-01 设计齐备、G1 `NOT_STARTED` | `batch004/03_ui_g1/` |
| C（迁移） | C004-01 设计齐备、G2 未冻结 | `batch004/04_migration/` |
| D（质量） | D004-01 设计齐备、体系未运行、Q1~Q10 无一通过 | `batch004/05_quality/` |

**无一条线被标记为 ACCEPTED**（003-A 除外，已有用户裁定）。

## 6. 缺失材料

**无关键材料缺失。** 唯一数量差异为批次 003 的三个空目录（`03_ui_line`/`04_migration_line`/`05_quality_line`），属 003-B 未启动的纪律性空目录，**非交付缺失**，按 PRE-003 裁定 F-03 处置（接受，不人为补齐）。

## 7. 结论

**PRE-005-02 交付物门禁：`PASS`**（40 + 25 = 65 份齐备，关键文件全部存在，10 项联合审查意见全部保留）。
