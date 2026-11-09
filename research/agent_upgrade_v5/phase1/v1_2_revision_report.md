# RE.0 V5.0 Phase 1.x 实施方案 v1.2 修订报告

| 项 | 内容 |
|---|---|
| 报告性质 | v1.1 → v1.2 定点修订留痕 |
| 修订日期 | 2026-11-06 09:37 ~ 09:55 GMT+8 |
| 修订依据 | v1.1 复审（PASS）的 C1~C4 残余澄清要求，用户已明确接受 |
| 基线 | Git `main` @ `9eda6dc56bc031f99a80a33514e5631cd969228f`（修订前后未变） |
| **最终结论** | **`REVISION_COMPLETE_WITH_GAPS`**（见 §8） |

---

## 1. 执行前检查结果（§三 逐项）

| # | 检查项 | 结果 |
|---|---|---|
| 1 | 工作区路径 | `D:/RE.0`（git toplevel 确认） |
| 2 | 分支 | `main` |
| 3 | HEAD | `9eda6dc56bc031f99a80a33514e5631cd969228f`（V4.3.1 结项提交，未变） |
| 4 | 已修改文件 | 仅既有 `M docs/notes/v43_flask.log`（审计前遗留，未触碰） |
| 5 | 未跟踪文件 | 既有 8 个遗留文件 + `research/agent_upgrade_v5/`（本轮在该目录内新增文件，未触碰既有文件） |
| 6 | v1.1 文档真实路径 | **仓库中不存在 v1.0/v1.1 文件**——两版方案仅存在于会话记录。因此 v1.2 按任务目标文件名**新建**，未覆盖任何文件 |
| 7 | 既有阶段文档路径 | `phase0/`（5 份）、`phase1/`（phase1_baseline / phase1_workspace_inventory / phase1_regression_checklist） |
| 8 | 状态定义代码位置 | `service.py:20-29 _PLAN_TO_TASK`（V4 八态）、`planner.py:34`（StepStatus 六词）、`planner.py:60`（计划级词表）、`taskstore.py:22-23 _STATUS_MAP`（JSONL 落盘映射）、`context/store.py:224 TERMINAL`、`app.py:648-660`（展示层映射） |
| 9 | 前端文件路径 | `src/ui/teeth_viewer_web.html`（未触碰，mtime 未变） |

**命名规范说明**：phase1 目录既有文件统一使用 `phase1_*` 前缀，故主文档采用任务建议名 `phase1_implementation_plan_v1_2.md`，五份交付物均置于 `research/agent_upgrade_v5/phase1/`。v1.1 中为 Phase 1.1 执行产出预留的 `phase1_1/` 子目录约定保留不变（1.1-A~E 执行时使用）。

## 2. C1~C4 修订落点

| 编号 | 修改章节 | 内容摘要 |
|---|---|---|
| **C1** | v1.2 §3.5 整节重构；交付 `task_status_three_way_mapping.md` | 三级状态模型（LegacyStatus/TaskStatus/StepStatus）强制区分；四张映射表（JSONL→V4、V4→V5、V5→展示词、StepStatus 独立）；`READY→QUEUED`、`WAITING_FOR_INPUT→WAITING_USER`、`WAITING_FOR_CONFIRMATION→WAITING_CONFIRMATION`、`needs_confirmation` 语义、`skipped` 步骤级归属均经**真实代码核验**（`service.py:21-24`、`planner.py:34,227-240,283-329,370-374`、`taskstore.py:22-23`）；不可核实项显式标 `UNVERIFIED` 并列入 1.1-C 待核实清单（7 项） |
| **C2** | v1.2 §3.3 重构；交付 `sqlite_snapshot_safety_procedure.md` | 盘点方法固定为"Backup API 一致性快照 → 独立副本 → 只读分析"；快照前 9 项记录、6 项禁止、副本验证 5 项、原库前后 hash 核对、停止条件（Backup API 失败即停，不得改用文件复制等替代写法） |
| **C3** | v1.2 新增 §2.4；交付 `phase1_decision_handoff_matrix.md` | 承接矩阵核实了真实编号：门槛 A~D（`phase0_review_report.md` §5）、旧 Q1~Q8（`phase1_baseline.md` §8）、旧 Phase 1.0~1.4 门禁（`phase1_regression_checklist.md` §7）。与任务书示例的差异：任务书未列**旧 Phase 1.2/1.4 门禁**，矩阵按真实文档补全（旧 1.2→新 1.2；旧 1.4→Phase 2 拆分承接）；并显式声明不宣称旧决策项已完成 |
| **C4** | v1.2 新增 §8.3；写入 §11.1/§11.2 验收、§11.3 阻断条件、§12.2 授权边界、§8.1 Git 保护 | 前端 `teeth_viewer_web.html` Phase 1.x 全阶段零改动；发现必须改动时的五步停止流程；展示层兼容只能经后端映射层实现 |

## 3. R1~R8 保留情况（§八 逐项核对）

| # | 要求 | v1.2 状态 |
|---|---|---|
| 1 | R1~R8 无丢失 | ✅ 全部保留（§1.3 总表 + 对应章节原文） |
| 2 | R4 推迟真实迁移 | ✅ 第一章 §1.2、第十章 |
| 3 | R5 保留既有 Phase 1.x 体系 | ✅ 第二章、§8.2 |
| 4 | Phase 1.1 不写真实 SQLite/JSONL | ✅ §3.3.3/§3.4 限制 |
| 5 | Phase 1.2 不执行真实迁移 | ✅ §4.1、§10.1 |
| 6 | 真实迁移归 Phase 3 且独立授权 | ✅ §10.2/§10.3（五类行为不算授权） |
| 7 | `ToolRegistry.call()` 兼容 facade | ✅ §4.4.1（六条兼容要求） |
| 8 | ToolResult envelope 兼容 | ✅ §4.4.2 映射表 |
| 9 | `specs()` 冻结契约 | ✅ §4.6 |
| 10 | VLM/Rule 双链路回归 | ✅ 第六章 |
| 11 | worktree 运行时资产隔离 | ✅ 第七章（方案 A/B、第三事实源禁止、隔离报告） |
| 12 | 真实分割保护 | ✅ 第五章 |
| 13 | TD-17/TD-19 核查 | ✅ §4.7 |
| 14 | 前端零改动加入所有相关门禁 | ✅ C4 落点四处 + §9.6 |

## 4. 新发现的事实（本次代码核验）

1. **`skipped` 层级归属已由代码定案**：`planner.py:34` `PlanStep.status` 注释含 `skipped`；`planner.py:283-329` 失败即停时置后续步骤为 `skipped` 并发 `step_skipped` 事件——**步骤级状态，禁止映射为任务级 COMPLETED**。
2. **计划级词表比 v1.1 认知多两词**：`planner.py:60` 任务级词表为 `pending/needs_input/running/needs_confirmation/succeeded/failed/cancelled`（v1.1 §3.5 只列了部分）；`needs_input` 是计划级词，经 `service.py:22` 映射为 `WAITING_FOR_INPUT`。
3. **JSONL 任务级词表预期收窄为 4 词**：`taskstore.py:22-23 _STATUS_MAP` 只产生 `succeeded/failed/needs_review/pending`；`needs_confirmation`、`skipped` 属步骤级。真实分布统计属 1.1-B（本修订未读任何 JSONL 业务数据）。

## 5. 未解决的 UNVERIFIED 项（显式登记，共 7 项）

见 `task_status_three_way_mapping.md` §6：① `READY→QUEUED` 终态确认；② V5 新四态进入/退出条件；③ 四个 V5 新态的兼容展示词（受 C4 约束须经后端映射层）；④ `needs_confirmation` 任务级真实分布；⑤ `skipped` 层级分布；⑥ SQLite `tasks.status` 真实取值分布；⑦ 词表外异常状态值。全部转入 Phase 1.1-C/1.1-B/1.1-A 待核实清单。

## 6. 与既有文件的关系

- **未覆盖、未修改任何既有文件**：phase0 五份、phase1 三份、全部业务代码、日志、`.workbuddy/memory/` 均原样。
- v1.2 主文档为**新建文件**（仓库此前无 v1.0/v1.1 文件）；四份配套交付物同为新建。

## 7. 本次实际执行的操作清单

1. 只读 Git 检查（`rev-parse`/`branch`/`status`）。
2. 只读代码核验（`grep`/`sed` 定点读取 `service.py`、`planner.py`、`taskstore.py`，无修改）。
3. 新建 5 个文件（仅限 `research/agent_upgrade_v5/phase1/`）：主方案 + 3 份 C1/C2/C3 交付物 + 本修订报告。
4. **未执行**：SQLite 盘点/Backup API/任何数据库连接；**未读取真实 JSONL 业务记录**；未修改任何代码/HTML/数据；未启动或停止服务；未执行真实分割；未安装依赖；未创建分支；未执行任何 git 写操作（add/commit/checkout 等）；未清理工作区。

## 8. 最终结论

**`REVISION_COMPLETE_WITH_GAPS`**

- C1~C4 四项修订全部落实并留痕；R1~R8 全部保留；v1.1 架构决策（R4 迁移推迟、R5 阶段体系）未改变。
- GAPS 为 **7 项 UNVERIFIED 状态映射项**——这是任务书明确要求"不能确认的项必须标记 UNVERIFIED"的设计结果，已全部登记为 Phase 1.1-A/B/C 待核实事项，不阻断 Phase 1.1-A 授权。
- **v1.2 是方案修订成果，不是代码实施授权，也不是数据库盘点授权。**
- 等待用户审查 v1.2 后，再决定是否批准 Phase 1.1-A（SQLite 只读盘点，须按 `sqlite_snapshot_safety_procedure.md` 执行）。
