# 迁移阻塞项登记（C004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：C004-01（子件 6/6）｜权限 R0/R1｜状态 **VERIFIED**（登记）｜证据等级 VERIFIED
**目标**：集中登记旧功能迁移的门禁/权限/技术阻塞，不自行选择版本覆盖
**执行内容**：汇总本目录 5 份 + `batch003` v3 台账 + `batch004/01_agent_adapter/adapter_open_issues.md`
**测试命令**：无｜**证据路径**：本目录、`batch003/00_baseline/risk_register_v3.md`
**风险**：见下表｜**未完成**：全部阻塞项｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户逐项裁定

## 1. 门禁类阻塞（未获授权/未冻结）

| ID | 阻塞 | 影响范围 | 需谁解决 |
|---|---|---|---|
| `MIG-B01` | **G2 统一 Adapter 契约未冻结** | 全部迁移项的接口基线 | 用户冻结 |
| `MIG-B02` | `A004-01` RE0ToolAdapter 契约仅 `READY_FOR_REVIEW` | 真实工具接入 | 用户冻结 |
| `MIG-B03` | `API-DEC-D05` SSE 方案未裁定 / `P0-R2-SSE` BLOCKING | `LEG-TASK-001/002`、任务进度/恢复状态 | 用户裁定 |
| `MIG-B04` | **R3 主仓业务代码修改未授权** | 全部真实迁移实施 | 用户单独授权 |
| `MIG-B05` | G1 真实运行验收未授权（服务/浏览器） | 迁移项的验收证据 | 用户单独授权 |
| `MIG-B06` | 真实分割实跑（GPU/权重、写 `output/`）未授权 | 端到端业务闭环 | 用户单独授权 |
| `MIG-B07` | 受保护文件 `teeth_viewer_web.html` / `predictor.py` 修改未授权 | 4 项旧 UI 缺陷、3D 提取 | 用户单独授权 |
| `MIG-B08` | 003-B 仍 BLOCKED | 不因 Batch 004 启动而解除 | 用户 |

## 2. 技术类阻塞

| ID | 阻塞 | 证据 | 建议 |
|---|---|---|---|
| `MIG-T01` | 3D 共享模块提取需**行为测试先行** | `phase0_v2/phase0_3d_viewer_audit.md` §3（8 模块 + 前置测试）；`P1-R7` dispose 缺口、CDN 离线 | 先补 golden 截图/资源计数测试（R2） |
| `MIG-T02` | 无独立 Artifact 数据模型/表 | `store.py` 5 表；V5 仅 `list[str]` 弱登记 | 以 `Manifest`(`schemas.py:33-45`) 为源定契约 |
| `MIG-T03` | 快速分割产物**无 manifest** → `/api/qc` 判 FAIL | `app.py:763-869` 不写；`qc.py:117-123` | 兼容策略 UNKNOWN，**不得改算法**，待用户裁定 |
| `MIG-T04` | 主仓无 `operation_id`、运行期无权限分级 | `A004-01` 审计；`executor.py:22,64,98-101` | Adapter 契约冻结后补 |
| `MIG-T05` | `plan_snapshots` 不存在（`S05-R03`） | `phase0_task_data_audit.md` §三 | G7 交付，Checkpoint 不替代 |
| `MIG-T06` | `finish_task` 终态事件无幂等（`S05-R07`） | `service.py:459-471` | R3 整改 + E4 验证 |
| `MIG-T07` | `_recover_stale()` 启动副作用（`S05-R02`） | `service.py:44,46-86` | 恢复责任矩阵方案二待裁定 |
| `MIG-T08` | 工具数量口径 11/13/14 不一致 | `project_tools.py:3` / `app.py:589` / 注册实测 14 | 核对后定权威（UNKNOWN） |
| `MIG-T09` | 状态词两套（8 态 vs 7 态）与 `needs_review` 语义陷阱 | `service.py:20-29`、`agent_core.py:159-167`、`taskstore.py:8`、`app.py:661` | 统一映射，区分「等待确认」与「人工复核」 |
| `MIG-T10` | V5 前端 7 个 API 方法 0 调用、`/api/files/list` 无效 | `api_client.js:50,61,62,65,67,68,69` | 前端接入（R3） |
| `MIG-T11` | 4 个 U2 设计页完全缺失、3 个占位 | `g1_page_feature_matrix.md` §1 | G5 九页面补齐 |
| `MIG-T12` | 视觉令牌冲突（U2 文档 vs 设计稿 vs 实现） | `g1_visual_review_checklist.md` §2 | 用户裁定视口底色权威 |

## 3. 冲突登记（不自行选版本覆盖）

| # | 冲突 | 处置 |
|---|---|---|
| C-01 | 「契约冻结」乐观表述 vs G2 待冻结 | 已在 `master_progress_v3.md` 修正表述，**历史原文保留** |
| C-02 | U2 文档浅色视口 vs 设计稿/实现深青视口 | 登记，待用户裁定 |
| C-03 | A 线工具映射 vs C 线 Adapter 契约的「错误码/状态词映射」可能重复定义 | `batch004/06_integration_review/` 交叉检查；G2 冻结时对齐 |
| C-04 | `/segment` 无 manifest vs QC 需要 manifest | `MIG-T03`，不改算法，待裁定 |

## 4. 与 P0/S05/UNKNOWN 的关系

P0-R1/R2/R3/R4/P0-R2-SSE 全部保持 OPEN/IN_PROGRESS；S05-R01~R11 全部保持；`B003-U01~U10`、`A004-U01~U18` 全部保持。本文件不关闭任何风险。

## 5. G004-4 自检

| 条件 | 结论 |
|---|---|
| 旧功能完整登记 | ✅ `legacy_feature_migration_status.md`（10 类 + 20 个 LEG-*） |
| 快速分割保留 | ✅ 专文，接口/产物/算法零改动原则 |
| 分割算法受保护 | ✅ 15 条保护语义清单 |
| Adapter 依赖明确 | ✅ `migration_dependency_matrix.md` |
| 真实产物与 QC 语义明确 | ✅ `artifact_qc_export_integration_plan.md` |
| **状态** | **IMPLEMENTED（文档）/ NEEDS_REVIEW**；未实施任何迁移，未标「已完成」 |

## 6. 权限与下一步

- 权限：R0/R1；未改主仓业务代码、未改保护文件、未写生产数据、未实跑真实分割
- 生产数据前后核对：零变化
- 下一步：用户对 `MIG-B01~B08` 授权/冻结后，按 `migration_dependency_matrix.md` §4 顺序实施；技术阻塞 `MIG-T01~T12` 逐项闭环
