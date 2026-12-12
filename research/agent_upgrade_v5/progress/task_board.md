# 任务板（task_board）

**最后更新**：2026-11-06 21:10　**批次**：`V5-BATCH-20261106-001`
**完整四主线任务板（含标准模板字段）**：`../phase0_v2/four_line_task_board.md`
**状态词**：手册 §1.3 十态；禁止 `IMPLEMENTED` → `ACCEPTED` 直跳

## 本批次任务

| 任务 ID | 名称 | 主线 | 状态 | 验收证据 | Git |
|---|---|---|---|---|---|
| `AUD-0-01` | Git 基线检查 | D | **ACCEPTED** | `phase0_v2/phase0_git_baseline.md` | main@`83c2897`，零代码改动 |
| `AUD-0-02` | 目录结构检查 | D | **ACCEPTED** | `phase0_v2/phase0_repository_map.md` | 同上 |
| `AUD-0-03` | Flask API 全量盘点 | D | **ACCEPTED** | `phase0_v2/phase0_api_inventory.md`（34 规则 + 8 调用链） | 同上 |
| `AUD-0-04` | 前端功能盘点 | D | **ACCEPTED** | `phase0_v2/phase0_frontend_interaction_inventory.md`（68 控件/6 链路） | 同上 |
| `AUD-0-05` | 既有功能全量盘点 | C/D | **ACCEPTED** | `phase0_v2/phase0_legacy_feature_inventory.md`（15 类） | 同上 |
| `AUD-0-06` | 3D Viewer 专项只读检查 | B/D | **ACCEPTED** | `phase0_v2/phase0_3d_viewer_audit.md`（16 项 + 8 模块方案） | 保护文件零改动 |
| `AUD-0-07` | TaskService 与数据检查 | A/D | **ACCEPTED** | `phase0_v2/phase0_task_data_audit.md`（18 方法/5 表） | 仅 immutable 只读查询 |
| `AUD-0-08` | 测试基线 | D | **ACCEPTED** | `phase0_v2/phase0_test_baseline.md`（27/27+10/10+13 项，前后哈希不变） | 测试不写生产 |
| `AUD-0-09` | 阶段 0 报告 + G0 门禁 | D | **NEEDS_REVIEW** | `phase0_v2/phase0_g0_gate_report.md` | 停在用户审查门禁 |
| `BRD-0-01` | 四主线任务板与依赖图 | D | **ACCEPTED** | `phase0_v2/four_line_task_board.md` | — |
| `PRG-0-01` | progress/ 八台账 | D | **ACCEPTED** | 本目录 8 文件 | — |

## 阶段 0 验收证据样例（手册 §14 格式）

```text
任务：AUD-0-03
状态：ACCEPTED

代码：
  变更文件列表：无（只读审计）
  新增报告：phase0_v2/phase0_api_inventory.md

测试：
  测试命令：grep 路由/装饰器全量枚举 + 逐行读取 app.py(1338)/v5_agent_api.py(343)/run.py(214)
  测试报告：phase0_api_inventory.md
  通过数：34 条 URL 规则 / 33 端点 / 8 条调用链全部可追踪
  失败数：0（发现 11 项文档-实现差异，登记为风险而非测试失败）

真实验证：
  输入：当前 main@83c2897 源码
  关键调用链：APP:763 → predictor.py:1679；V5:94 → agent_core.py:56 → executor_v5.py:51 → tools/executor.py:46
  生产数据写入映射：6 类路径 / 逐路由标注

UI：
  本任务不含 UI 变更，未启动浏览器（如实登记）

Git：
  分支 main  HEAD 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3
  diff：仅新增 Markdown 文档
```

## 待用户决策（阻塞后续任务）

| 决策 | 阻塞任务 | 需要谁解决 |
|---|---|---|
| P0-R1 生产 DB 变更追认 + 基线哈希更新 | `D-09`、全部 A 线任务 | 用户 |
| P0-R2 契约处置（补实现 vs 修订契约） | `A-10`、`B-06`、`D-05` | 用户 + 集成负责人 |
| P0-R3 阶段 1 追认 + 门禁纪律重建 | 全部阶段 1~8 | 用户 |
| 阶段 0.5 LangGraph 隔离验证单独授权 | `A-00`~`A-09` | 用户 |
| 受保护文件缺陷修复授权（`teeth_viewer_web.html`） | `C-10` | 用户 |

## 无依赖可并行准备（等 G0 通过，本批次不执行）

- `B-01` U2 设计基线核对（只读）
- `C-02` 新旧功能映射与兼容 Adapter 设计（文档）
- `D-04` 测试体系设计（文档，不改代码）

---

## 批次 `V5-BATCH-20261106-002` 任务状态（2026-11-06 21:55）

| 任务 ID | 名称 | 主线 | 状态 | 验收证据 |
|---|---|---|---|---|
| `CLS-2-01` | G0 条件关闭计划 | D | **ACCEPTED** | `phase0_v2/g0_condition_closure_plan.md`（4 条 P0 关闭条件，均未擅自关闭） |
| `DB-2-02` | 数据库基线与变更事件补充报告 | D | **ACCEPTED** | `phase0_v2/db_baseline_change_event_report.md`（双基线并列、代码路径、零记录写入实证） |
| `API-2-03` | API 契约与实现差异矩阵 | A/D | **ACCEPTED** | `phase0_v2/api_contract_implementation_matrix.md`（20 URL 五态 + 19 条契约外 + 7 待决策） |
| `SSE-2-04` | SSE 协议修复设计 | A/B/D | **NEEDS_REVIEW** | `phase0_v2/sse_protocol_remediation_design.md`（方案对比 + T1~T11 + 5 条阻断规则） |
| `GATE-2-05` | G0-G8 门禁更新 | D | **ACCEPTED** | `phase0_v2/gate_g0_g8_definition.md`（用户新定义发布） |
| `MIG-2-06` | V4.3.1 功能迁移矩阵 | C | **ACCEPTED**（矩阵）/ 契约冻结 **NEEDS_REVIEW** | `phase0_v2/v431_migration_matrix.md`（20 feature × 20 字段 + 五类分类） |
| `BRD-2-07` | 四主线任务板更新 | D | **ACCEPTED** | 本文件 + `four_line_task_board.md` |
| `LG-2-08` | **阶段 0.5 LangGraph 隔离验证（真实执行）** | A | **NEEDS_REVIEW** | `stage0_5/stage0_5_technical_validation_report.md`；124/124 断言 / 0 失败 |
| `OWN-2-09` | 文件所有权与冲突登记 | D | **ACCEPTED** | `phase0_v2/file_ownership_conflict_register.md`（8 项冲突登记，无并发写冲突） |
| `PRG-2-10` | 主进度台账更新 | D | **ACCEPTED** | `master_progress.md` 等 8 份 |

**A 线阶段 0.5 子任务**（`A-00`~`A-09`）：全部 `ACCEPTED`（真实运行证据齐备），但 **P0-R4 整体保持 IN_PROGRESS 待用户审查**。
**B/C 线并行**：允许，前提见 `file_ownership_conflict_register.md`；本批次两边均只做文档/审计，无写冲突。

## 仍阻塞（不得标 ACCEPTED）

| 事项 | 阻塞任务 | 需谁解决 |
|---|---|---|
| 7 项契约待决策（D-01~D-07，尤其 SSE D-05） | `A-10`、B 线事件流、G2 冻结 | 用户 |
| 修订版 API 契约未冻结 | 全部 A1 集成 | 用户 |
| SSE 协议冲突（BLOCKING） | 任何依赖任务事件流的功能（状态不得高于 `TESTING`） | 用户裁定方案 |
| G1 真实运行验收 | `B-10` 重新验收 | 用户授权启动服务 + 浏览器验证 |
| 受保护文件缺陷修复 | `C-10` | 用户单独授权 |
| 生产 DB 写入 | 任何 | 用户重新授权 |
| 阶段 0.5 报告审查 | P0-R4 关闭 | 用户 |
