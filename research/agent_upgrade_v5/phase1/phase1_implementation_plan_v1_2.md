# RE.0 V5.0 Phase 1.x 实施方案 v1.2（定点修订版）

## 任务事实源治理、兼容准备与统一工具系统建设

| 项 | 内容 |
|---|---|
| 文档版本 | **v1.2**（基于 v1.1 定点修订 C1~C4） |
| 编制日期 | 2026-11-06 |
| 文档性质 | 架构实施方案修订版 |
| 当前状态 | **待审查，尚未获得代码实施授权** |
| 适用项目 | RE.0 V5.0 |
| 前置基线 | RE.0 V4.3.1 正式结项（`9eda6dc`）、V5.0 Phase 0 审计成果（5 份）、既有 Phase 1.0 基线冻结文档（3 份）及 Phase 1.1 任务源工作流 |
| 修订依据 | v1.1 复审报告（结论 PASS）的 C1~C4 四项残余澄清要求，用户已明确接受 |
| 修订报告 | 同目录 `v1_2_revision_report.md` |

> **v1.1 → v1.2 修订范围声明**：本次仅落实 C1~C4 四项修订，不重新设计 V5.0 架构，不扩大 Phase 1.x 范围。v1.1 的全部章节结构、R1~R8 约束、阶段定义与授权边界均保留。新增/修改的章节在正文中以 **【v1.2 修订】** 标注。

---

# 第一章：修订背景与决策依据

## 1.1 修订背景

原《RE.0 V5.0 Phase 1.0 统一工具系统与任务事实源实施方案》v1.0 经审查，整体方向正确，但存在八项需要修订或明确的内容（R1~R8），审查结论 **PASS WITH REQUIRED REVISIONS**。

v1.1 根据审查报告和用户明确决策完成八项修订，复审结论 **PASS**，同时提出 C1~C4 四项残余澄清要求。v1.2 即本次定点修订成果。

## 1.2 用户已确认的两项决策

### R4：推迟真实数据迁移

用户选择 A：

- 当前阶段只读盘点 SQLite 和 JSONL。
- 完成数据结构、状态、ID、重复记录和冲突分析。
- 制定迁移规则、兼容设计、备份方案和回滚方案。
- 不执行真实数据迁移。
- 不修改现有 SQLite 数据。
- 不修改现有 JSONL 文件。
- 不引入未经验证的双写机制。
- 未来真实迁移必须独立制定实施方案，并获得用户明确授权。

### R5：保留既有 Phase 1.x 阶段体系

用户选择 A：

- 保留原 Phase 1.0 基线冻结的定义。
- 保留原 Phase 1.1 任务源工作流的历史与语义。
- 不重新定义 Phase 1.0。
- 不擅自废弃既有分支（含 `feature/v5-phase1.1-task-source`）。
- 不擅自重命名、删除或覆盖已有阶段文档。
- 将统一工具系统安排到新的 Phase 1.2。

## 1.3 本次修订（v1.1→v1.2）的处理结果总表

**【v1.2 修订】** 在 v1.1 的 R1~R8 处理结果之上，追加 C1~C4：

| 编号 | 修订内容 | 版本 | 处理 |
|---|---|---|---|
| R1 | VLM/Rule 双链路回归 | v1.1 | 纳入 Phase 1.2 硬性门禁（第六章） |
| R2 | Registry/Executor 分离与兼容 | v1.1 | 保留 `ToolRegistry.call()` 兼容 facade（§4.4） |
| R3 | 三方状态映射 | v1.1→v1.2 | v1.1 纳入 Phase 1.1 交付物；**v1.2 按 C1 重构为三级状态模型**（§3.5） |
| R4 | 真实数据迁移时机 | v1.1 | 推迟，当前只读盘点与设计（第一、十章） |
| R5 | Phase 1.x 命名冲突 | v1.1 | 保留既有体系，新增 Phase 1.2（第二章） |
| R6 | TD-17/TD-19 | v1.1 | 纳入 Phase 1.2 设计核查（§4.7） |
| R7 | worktree 与运行时资产关系 | v1.1 | 纳入独立环境设计和启动门禁（第七章） |
| R8 | 工具映射真实入口 | v1.1 | 纳入 Phase 1.2 工具适配清单（§4.2、§9.2） |
| **C1** | **三方状态映射补齐** | **v1.2** | **三级状态模型（LegacyStatus/TaskStatus/StepStatus）+ 双向映射表 + UNVERIFIED 登记**（§3.5；详表见 `task_status_three_way_mapping.md`） |
| **C2** | **SQLite 安全快照方法** | **v1.2** | **明确为 Backup API 一致性快照 → 独立副本 → 只读分析**（§3.3；规程见 `sqlite_snapshot_safety_procedure.md`） |
| **C3** | **旧 Phase 1.x 决策承接** | **v1.2** | **新增《既有 Phase 1.x 决策项承接矩阵》**（§2.4；详表见 `phase1_decision_handoff_matrix.md`） |
| **C4** | **前端零改动约束** | **v1.2** | **写入授权边界（§12）、Git 保护（§8.3）、Phase 1.1 验收（§11.1）、Phase 1.2 验收（§11.2）四处**（§8.3） |

---

# 第二章：Phase 1.x 总体阶段定义

## 2.1 阶段关系

本方案不改变已有阶段历史。

新的阶段安排如下：

| 阶段 | 定位 | 核心目标 |
|---|---|---|
| Phase 1.0 | 既有基线冻结 | 冻结架构、代码和审计基线 |
| Phase 1.1 | 任务事实源治理与兼容准备 | 只读盘点、状态映射、冲突分析、迁移设计 |
| Phase 1.2 | 统一工具系统 | Tool Protocol、Registry、Executor、工具适配 |
| Phase 2 | Agent 核心 | Intent、Context、Planner、Executor、Evaluator |
| Phase 3 | 动态任务管理与事实源迁移 | 任务状态演进、真实数据迁移及统一管理 |
| Phase 4 | 牙齿智能分析 | 牙齿实例检测、牙位识别、缺牙分析等 |
| Phase 5 | 修复辅助 | 修复区域识别、候选设计与模型生成 |
| Phase 6 | 整体验收 | 完整工作站闭环、稳定性与性能验收 |

说明：

1. Phase 1.0 是已有基线，不因本方案改变。
2. Phase 1.1 不等于真实迁移完成。
3. Phase 1.2 不依赖真实数据迁移完成才能开始，但必须使用经过确认的兼容接口。
4. Phase 3 承担真实数据迁移的实施职责。
5. Phase 3 迁移仍需单独的用户授权，不能因本方案而自动获得执行权限。

## 2.2 阶段依赖关系

```text
Phase 1.0
基线冻结
   |
   v
Phase 1.1
任务事实源只读盘点
状态映射与兼容设计
   |
   +----------------------+
   |                      |
   v                      v
Phase 1.2              Phase 2
统一工具系统           Agent 核心
   |                      |
   +----------+-----------+
              |
              v
           Phase 3
     动态任务管理与真实迁移
              |
       +------+------+
       |             |
       v             v
    Phase 4       Phase 5
   牙齿智能分析    修复辅助
       |             |
       +------+------+
              |
              v
           Phase 6
          整体验收
```

## 2.3 当前阶段原则

Phase 1.x 采用分阶段授权机制。

任何一个阶段的完成，都不自动意味着下一阶段获得实施授权。

每个子阶段必须经过：

1. 方案审查。
2. 明确授权。
3. 执行。
4. 证据交付。
5. 验收。
6. 下一阶段授权。

## 2.4 既有 Phase 1.x 决策项承接矩阵 【v1.2 修订 / C3】

> 详细矩阵（含每项的原始编号、原始语义、代码/文档依据、承接原则）见同目录 **`phase1_decision_handoff_matrix.md`**。本节为摘要。

| 旧决策项 | 原始出处 | 原始含义 | 新阶段承接 | 处理原则 |
|---|---|---|---|---|
| Phase 1.0 | `phase1_baseline.md` | 基线冻结与现状保护 | Phase 1.0 | 保留历史定义与三份文档 |
| Phase 1.1（旧门禁） | `phase1_regression_checklist.md` §7 | 任务事实源统一方案 | 新 Phase 1.1 | 细化为只读盘点与兼容准备；`feature/v5-phase1.1-task-source` 分支保留不动 |
| Phase 1.2（旧门禁） | `phase1_regression_checklist.md` §7 | 工具系统统一方案 | 新 Phase 1.2 | 由方案门禁升级为实施阶段 |
| Phase 1.3（旧门禁） | `phase1_regression_checklist.md` §7 | Artifact 实施与真实闭环 | Phase 3 | 来源链建设和任务产物关系 |
| Phase 1.4（旧门禁） | `phase1_regression_checklist.md` §7 | 聊天入口兼容 + 4B 评测 | Phase 2（拆分承接） | 入口收敛=门槛 C；评测=Phase 2 前置 |
| 门槛 A | `phase0_review_report.md` §5 | 工作区保护 | Phase 1.x 全程约束 | 持续有效 |
| 门槛 B | `phase0_review_report.md` §5 | 统一任务事实源（BLOCKED） | Phase 1.1 / Phase 3 | 只读盘点解 BLOCKED；真实迁移归 Phase 3 |
| 门槛 C | `phase0_review_report.md` §5 | 统一聊天入口（BLOCKED） | Phase 2 | 不在 Phase 1.x 擅自扩大范围 |
| 门槛 D | `phase0_review_report.md` §5 | 4B 模型验证（UNVERIFIED） | Phase 2 前置评估 | 不作为 Phase 1.x 阻断条件 |
| 旧 Q1 | `phase1_baseline.md` §8 | 隔离工作区方案 | Phase 1.2-C 环境设计 | 见第七章 |
| 旧 Q2 | `phase1_baseline.md` §8 | 既有 8000/8010 服务保护 | §7.4 端口隔离 | 持续有效 |
| 旧 Q3 | `phase1_baseline.md` §8 | 数据库备份方案 | **Phase 1.1-A 快照规程** | **v1.2 明确为 Backup API 方法（§3.3）** |
| 旧 Q4 | `phase1_baseline.md` §8 | JSONL 冲突解决规则 | Phase 1.1-B/D | 持续有效 |
| 旧 Q5 | `phase1_baseline.md` §8 | 真实分割方案 | Phase 1.2 硬门禁 / Phase 6 | 区分兼容回归与整体验收 |
| 旧 Q6 | `phase1_baseline.md` §8 | 4B 评测资源预算 | Phase 2 前置评估 | 不作为 Phase 1.x 阻断条件 |
| 旧 Q7 | `phase1_baseline.md` §8 | 子阶段门禁 | Phase 1.x 全程机制 | §2.3 持续有效 |
| 旧 Q8 | `phase1_baseline.md` §8 | 前端零改动 | **Phase 1.x 全程硬约束** | **v1.2 升级为 C4（§8.3）** |

> 本承接矩阵仅为归属登记，**不宣称任何旧决策项已经完成**。旧决策项的原始语义以仓库真实文档为准。

---

# 第三章：Phase 1.1 任务事实源治理与兼容准备

## 3.1 阶段目标

Phase 1.1 的目标不是立即消灭 SQLite 和 JSONL 的双轨历史，而是先建立可靠的事实基础。

必须回答：

- SQLite 当前保存了什么？
- JSONL 当前保存了什么？
- 两者分别由哪些代码读写？
- 两者是否存在重复任务？
- 两者是否存在相同 ID、不同内容的冲突？
- 两者的状态字段是否一致？
- 前端展示层如何理解旧状态？
- 当前在线任务接口究竟采用什么数据源？
- 如何在未来安全地迁移到统一事实源？

本阶段不允许通过猜测得出真实记录数量或数据一致性结论。

## 3.2 当前真实架构基线

根据 Phase 0 审计，当前系统存在：

- SQLite 任务相关存储。
- JSONL 历史任务记录。
- `/api/tasks` 的 SQLite/JSONL 回退行为。
- 现有任务服务与任务存储模块。
- 前端旧状态展示映射。
- 任务创建、执行、恢复和历史查询链路。

已知风险 TD-01：

SQLite 与 JSONL 并存可能导致历史任务被隐藏。

特别是 SQLite 已有映射记录时，部分 JSONL 历史记录可能不会被 `/api/tasks` 返回。

本阶段必须验证该风险的真实范围，不得将审计阶段的估计值当作真实统计结果。

## 3.3 Phase 1.1-A：SQLite 只读盘点 【v1.2 修订 / C2】

### 3.3.1 盘点方法（强制）

SQLite 盘点方法明确为：

**SQLite Backup API 一致性快照 → 独立盘点副本 → 只读分析。**

完整操作规程见同目录 **`sqlite_snapshot_safety_procedure.md`**。核心要求：

1. 快照前记录原库路径、大小、mtime、SHA-256、WAL/SHM 存在性、服务运行状态、journal_mode、持有进程。
2. 优先使用 SQLite 官方 Backup API（`sqlite3.Connection.backup()`）创建独立快照；**不得将直接复制正在运行中的主数据库文件作为默认一致性备份方案**。
3. 不得为获得快照而停止用户服务、强制关闭连接、删除 WAL/SHM、修改 journal_mode、执行 checkpoint/VACUUM。
4. 快照验证在**副本**上执行：大小、SHA-256、`PRAGMA quick_check`、schema 读取、表/索引计数。原库 Hash 与副本 Hash 不必相等（Backup API 产生的是一致性快照，不是字节级复制）。
5. 操作前后核对原库 hash/大小/mtime/WAL 状态；发现无法解释的变化立即停止并报告。
6. 若 Backup API 在当前运行条件下无法安全执行（例如库被服务持锁导致备份失败），**停止并报告，不得自行寻找可能影响生产数据库的替代写法**。

### 3.3.2 核查内容

1. SQLite 数据库实际路径。
2. 数据库文件大小、修改时间。
3. 数据库表结构。
4. 索引及约束。
5. 主键与任务 ID 设计。
6. 任务记录字段。
7. 状态字段及实际取值。
8. 创建时间、更新时间字段。
9. 任务与其他记录的关联。
10. 数据库连接和事务管理方式。
11. WAL、SHM 等伴随文件情况。
12. 任务创建、更新、读取、恢复的实际入口。
13. `/api/tasks` 查询逻辑。
14. 数据库异常和回退行为。

### 3.3.3 限制

- 只允许对**快照副本**进行只读分析；原库除 Backup API 读取外不做任何访问。
- 不执行 INSERT、UPDATE、DELETE、ALTER、DROP。
- 不执行 VACUUM、REINDEX 或其他可能写入数据库的操作。
- 不清理 WAL、SHM。
- 不修改数据库配置。
- 不以只读盘点为名创建新的业务数据库。
- 不停止既有 8000/8010 服务。

交付物：`phase1_1/sqlite_readonly_inventory.md`（+ 快照规程执行记录）。

## 3.4 Phase 1.1-B：JSONL 只读盘点 【v1.2 增补层级区分】

核查内容：

1. JSONL 实际文件路径。
2. 文件数量和大小。
3. 每行 JSON 格式有效性。
4. 任务 ID 字段。
5. 时间字段。
6. **状态字段——必须区分任务级 `status` 与步骤级 `steps[].status` 两个字段分别统计，不得混计**（v1.2 修订）。
7. 任务输入、输出和错误信息。
8. JSONL 读取入口。
9. JSONL 写入入口。
10. 当前回退逻辑。
11. 重复记录。
12. 无效记录。
13. 与 SQLite 的 ID 重合情况。

**【v1.2 修订】状态词表的代码事实（已核验，供盘点对照）**：

- **步骤级**（`PlanStep.status`，`planner.py:34` 注释）：`pending / running / succeeded / failed / skipped / needs_confirmation` 六词。**`skipped` 是步骤级状态**：`planner.py:283-329` 在失败即停时把后续步骤标记为 `skipped`。
- **任务级**（`TaskPlan.status`，`planner.py:60` 注释）：`pending / needs_input / running / needs_confirmation / succeeded / failed / cancelled`。
- **JSONL 落盘映射**（`taskstore.py:22-23 _STATUS_MAP`）：`completed→succeeded`、`failed→failed`、`needs_confirmation→needs_review`、`pending→pending`。因此 JSONL **任务级** status 词表预期为 `{succeeded, failed, needs_review, pending}`；`needs_confirmation` 与 `skipped` 出现在 `steps[].status` 中。
- 以上为**代码级结论**；JSONL 文件中的真实分布统计属 Phase 1.1-B，本方案不做任何真实数据统计。

真实数据统计必须附带：

- 统计脚本或执行方法。
- 输入文件清单。
- 统计时间。
- 有效记录数。
- 无效记录数。
- 重复记录数。
- ID 冲突数。
- 不能确定归属的记录数。

交付物：`phase1_1/jsonl_readonly_inventory.md`。

## 3.5 Phase 1.1-C：三级状态模型与映射表 【v1.2 重构 / C1】

> 本节替代 v1.1 §3.5。完整映射表（含语义解释、代码依据、核验状态、UNVERIFIED 登记）为硬性交付物：**`task_status_three_way_mapping.md`**。

### 3.5.1 三个不同层级（强制区分）

| 层级 | 定义 | 代码位置 | 已知词表 |
|---|---|---|---|
| **LegacyStatus** | 历史 JSONL 中的原始状态值（落盘前经 `_STATUS_MAP` 转换） | `taskstore.py:22-23` | 任务级：`succeeded/failed/needs_review/pending`；步骤级另见下 |
| **TaskStatus** | 任务（计划）级状态 | V4 八态：`service.py:20-29 _PLAN_TO_TASK`；计划级词表：`planner.py:60` | `READY/WAITING_FOR_INPUT/RUNNING/WAITING_FOR_CONFIRMATION/COMPLETED/FAILED/CANCELLED/INTERRUPTED` |
| **StepStatus** | 步骤级状态 | `planner.py:34` | `pending/running/succeeded/failed/skipped/needs_confirmation` |

**不得把步骤状态直接映射成任务状态**；`skipped`、`needs_confirmation` 首先是 StepStatus 词汇，只有当 `needs_confirmation` 发生在计划级挂起时（`planner.py:373-374`）才经 `_PLAN_TO_TASK` 升为任务级 `WAITING_FOR_CONFIRMATION`。

### 3.5.2 双向映射表（四张，详见交付文档）

1. **JSONL LegacyStatus → V4 TaskStatus**（依据 `_STATUS_MAP` + `_PLAN_TO_TASK`）。
2. **V4 TaskStatus → V5 TaskStatus**（十二态目标集）。
3. **V5 TaskStatus → V4 兼容展示状态**（对应 `app.py:648-660` 展示层映射）。
4. **StepStatus 独立映射表**（不跨级）。

每个映射条目必须包含：原始状态、目标状态、语义解释、映射依据（代码位置）、是否已通过真实代码核验、是否需要保留原始值、未确定时的处理方式。

### 3.5.3 映射方向核定结果（v1.2 代码核验）

| 核定项 | v1.2 结论 | 依据 | 核验状态 |
|---|---|---|---|
| `READY` → `QUEUED` 还是 `CREATED` | **建议 `QUEUED`**：READY 由计划 `pending`（已生成、非缺输入）映射而来，语义为"已生成待执行"，与 QUEUED（排队待执行）一致而非 CREATED（刚创建） | `service.py:21`、`planner.py:227,240` | 代码语义已核验；V5 QUEUED 精确语义在 Phase 3 状态机中最终定义前标 `UNVERIFIED(终态)` |
| `WAITING_FOR_INPUT` → `WAITING_USER` | **是**：等待用户提供输入，语义一致 | `service.py:22`、`planner.py:227` | 代码语义已核验 |
| `WAITING_FOR_CONFIRMATION` → `WAITING_CONFIRMATION` | **是**：仅命名差异（去 FOR），语义完全相同 | `service.py:24` | 代码语义已核验 |
| `needs_confirmation` 的实际含义 | **步骤级/计划级"等待用户确认"**：步骤需确认时挂起（`planner.py:370-374`）；任务级映射为 `WAITING_FOR_CONFIRMATION`；JSONL 落盘转 `needs_review` | `planner.py:370-374`、`service.py:24`、`taskstore.py:23` | 代码语义已核验 |
| `skipped` 是否步骤级 | **是**：`PlanStep.status` 六词之一；失败即停时后续步骤标记 `skipped`；**禁止映射为任务级 COMPLETED** | `planner.py:34,283-329` | 代码已核验 |
| 未知状态 | **隔离**：保留原始值 + 标记 `UNMAPPED`，进入冲突/隔离清单，不允许静默丢弃 | — | 原则已确定 |

### 3.5.4 状态兼容原则（强制）

- 保留历史原始状态（LegacyStatus 原值不覆盖、不改写）。
- 不静默丢弃未知状态。
- 不把 `skipped` 直接映射为任务 `COMPLETED`。
- 不把 `needs_review` 映射为 `COMPLETED`。
- 不将状态名称相似当作语义一致。
- 不在本阶段修改真实任务状态。

### 3.5.5 UNVERIFIED 登记（转入 Phase 1.1-C 待核实清单）

以下项在本方案内**不得虚构**，标记 `UNVERIFIED`，列为 Phase 1.1-C 待核实事项：

1. V5 新增四态（`PLANNING/WAITING_USER/QUEUED/PAUSED/NEEDS_REVIEW`）中除上述已核定两条外的精确进入/退出条件（属 Phase 3 状态机设计输入）。
2. V5 新态在 `app.py:648-660` 展示层的兼容展示词（现有展示词表为 `succeeded/failed/cancelled/interrupted/needs_review/running/pending/needs_input`，V5 新态无对应词）。**受 C4 前端零改动约束，任何展示差异只能经后端映射层解决，不得修改 HTML。**
3. JSONL 中 `needs_confirmation`/`skipped` 在任务级与步骤级的真实分布（属 1.1-B 统计）。
4. SQLite `tasks.status` 的真实取值分布（属 1.1-A 盘点）。

交付物：`phase1_1/task_status_three_way_mapping.md`（以 `task_status_three_way_mapping.md` 为设计母版）。

## 3.6 Phase 1.1-D：ID 与冲突分析

必须识别以下情况：

- SQLite 有记录，JSONL 无记录。
- JSONL 有记录，SQLite 无记录。
- 两边均有相同 ID 且内容一致。
- 两边均有相同 ID 但内容不一致。
- 相同任务存在不同 ID。
- 任务状态不一致。
- 时间戳不一致。
- 任务结果路径不一致。
- 任务输出文件不存在。
- 记录缺失关键字段。
- 无法确定任务真实状态。

禁止：

- 自动选择一方覆盖另一方。
- 自动删除重复记录。
- 自动修正状态。
- 自动补全缺失字段。
- 将冲突记录直接标记为成功。

交付物：`phase1_1/task_source_conflict_report.md`。

## 3.7 Phase 1.1-E：兼容设计

本阶段允许制定兼容方案，但不允许执行真实迁移。

设计内容：

1. 当前 SQLite 在线查询方式。
2. JSONL 历史记录只读访问方式。
3. 未来统一查询接口。
4. 旧接口兼容策略。
5. 状态映射策略。
6. 冲突隔离策略。
7. 迁移幂等策略。
8. 迁移前备份方案。
9. 迁移后验证方案。
10. 回滚策略。

特别要求：

当前阶段不得擅自引入双写。

在没有正式迁移方案之前，应避免 SQLite 和 JSONL 同时成为新的任务写入目标。

如果现有代码已经存在双写行为，必须如实记录，不得为了方案表述而假设其不存在。

交付物：`phase1_1/task_source_compatibility_design.md`。

## 3.8 Phase 1.1 完成门禁

必须全部满足：

- SQLite 只读盘点完成（经 Backup API 快照规程）。
- JSONL 只读盘点完成（任务级/步骤级状态分列统计）。
- 真实读写入口明确。
- `/api/tasks` 数据来源和回退逻辑明确。
- **三级状态映射表完成（含 UNVERIFIED 项显式登记）**。
- ID 冲突分析完成。
- 前端旧状态映射影响完成分析。
- 兼容方案完成。
- 所有未知项明确登记。
- 未发生任何业务数据写入。
- **`src/ui/teeth_viewer_web.html` 零改动（C4）**。

阶段结论只允许：

- PASS
- PASS WITH GAPS
- BLOCKED

不得将 PASS WITH GAPS 写成完全通过。

---

# 第四章：Phase 1.2 统一工具系统

## 4.1 阶段目标

Phase 1.2 建立统一工具调用体系。

核心目标：

- 统一工具定义。
- 统一工具注册。
- 统一工具执行入口。
- 统一参数验证。
- 统一权限控制。
- 统一超时和异常处理。
- 统一工具调用审计。
- 兼容现有调用方。
- 保留真实业务能力。

本阶段不负责真实 SQLite/JSONL 数据迁移。

## 4.2 第一批工具

第一批工具目标：

1. `capability.list`
2. `model.inspect`
3. `jaw.classify`
4. `segmentation.run`
5. `segmentation.qc`
6. `model.export`
7. `artifact.inspect`
8. `project.search`

必须逐项核对真实代码中的工具入口。

初步映射建议：

| V5 Tool ID | 现有工具候选 | 核查要求 |
|---|---|---|
| capability.list | 能力注册与查询入口 | 核对能力状态来源 |
| model.inspect | check_mesh / get_sample_info | 核实功能边界及输出 |
| jaw.classify | detect_jaw | 核对输入、输出和置信度 |
| segmentation.run | 现有分割工具入口 | 核对真实执行链路 |
| segmentation.qc | run_quality_control | 核对 QC 结果和错误处理 |
| model.export | export_report 或其他导出入口 | 核对是否真正执行模型导出 |
| artifact.inspect | 产物检查相关入口 | 核对是否具备独立工具能力 |
| project.search | search_docs | 核实真实实现，不得错误登记为 NOT_IMPLEMENTED |

注意：

表中候选关系不代表接口已经完成适配。

必须通过代码定位和实际调用核验后才能确认。

尤其不能因为某个工具名称相似，就认定其输入、输出和业务语义一致。

## 4.3 ToolSpec 统一契约

建议统一字段：

```python
ToolSpec(
    tool_id: str,
    name: str,
    description: str,
    version: str,
    status: ToolStatus,
    input_schema: dict,
    output_schema: dict,
    permissions: list,
    timeout_s: int,
    side_effects: list,
    dependencies: list,
)
```

能力状态：

```text
AVAILABLE
DEGRADED
UNAVAILABLE
NOT_IMPLEMENTED
```

要求：

- 状态必须来自真实检测或明确配置。
- 不允许仅根据工具是否注册就认定 AVAILABLE。
- 不允许通过静态推导掩盖依赖缺失。
- NOT_IMPLEMENTED 不得伪装成成功工具。
- DEGRADED 必须有明确原因。

## 4.4 Registry 与 Executor 分离

现有 `tools/registry.py` 中的 `ToolRegistry` 同时承担：

- 注册。
- 查询。
- Schema 暴露。
- 参数校验。
- 工具执行。
- 超时控制。
- 审计。

因此 Phase 1.2 可以进行职责分离，但必须保证现有调用方兼容。

目标结构建议：

```text
ToolRegistry
    |
    +-- register()
    +-- get()
    +-- specs()
    +-- call() 兼容 facade
             |
             v
       ToolExecutor
             |
             +-- 参数校验
             +-- 权限检查
             +-- 超时控制
             +-- 工具执行
             +-- 异常转换
             +-- 审计记录
```

### 4.4.1 兼容要求

现有：

```python
ToolRegistry.call(...)
```

必须保留兼容 facade。

在所有消费者迁移并通过回归之前：

- 不得删除 `call()`。
- 不得改变其参数签名。
- 不得改变原有调用语义。
- 不得改变 `ToolResult` envelope。
- 不得改变异常处理行为。
- 不得让现有调用方必须同步修改。

### 4.4.2 现有 ToolResult 契约

当前结构：

```python
ToolResult(
    ok,
    tool,
    data,
    warnings,
    error,
    audit_id,
)
```

Phase 1.2 必须明确新旧结构的映射。

如果新增 `ToolCallResult`，必须明确：

| 新结构 | 现有 ToolResult | 说明 |
|---|---|---|
| success | ok | 成功状态 |
| tool_id | tool | 工具标识 |
| output | data | 业务输出 |
| warnings | warnings | 警告 |
| error | error | 错误 |
| audit_id | audit_id | 审计标识 |

其他新增字段必须明确默认值、兼容方式和序列化规则。

不得让新结构破坏已有结果消费者。

## 4.5 七类消费者兼容清单

必须核查并记录以下调用方：

1. `planner.execute_plan`
2. `TaskService`
3. `AgentRouter._route_sample`
4. `ChatAgent._call`
5. `VLMRouter`
6. 其他直接访问 `ToolRegistry.call()` 的模块
7. 测试代码和外部接口封装

必须生成：

`phase1_2/tool_registry_consumer_inventory.md`

每个消费者记录：

- 文件路径。
- 调用函数。
- 调用方式。
- 输入结构。
- 输出结构。
- 是否直接依赖 ToolResult。
- 是否依赖 `specs()`。
- 是否依赖旧工具名称。
- 是否需要适配。
- 回归测试。

## 4.6 `specs()` 冻结契约

这是 R1 的核心要求。

`ToolRegistry.specs()` 可能被多个模块消费，不能只按照新 Registry 内部需求随意改变字段。

必须核查：

- `ChatAgent._call()`，`chat/agent.py:450`。
- `app.py:225` 的 `VLMRouter(client, registry.specs())`。
- `vlm/prompts.py` 对 specs 的消费。
- 其他直接调用 `specs()` 的代码。

Phase 1.2 必须冻结 `specs()` 的字段契约。

若确实需要增加字段：

- 只能采用向后兼容方式。
- 必须验证旧消费者仍然正常工作。
- 不得直接删除旧字段。
- 不得改变提示词生成语义。

## 4.7 TD-17 与 TD-19

Phase 1.2-B 必须处理或明确登记：

### TD-17：格式白名单不一致

已知 `segmentation.py:20` 存在 backend 与其他模块格式支持不一致的情况（backend 多 `.off`）。

必须：

- 找到所有格式白名单。
- 建立统一格式定义。
- 区分读取格式、处理格式、导出格式。
- 检查 `.off` 等格式的支持边界。
- 防止仅在某个入口支持而其他入口拒绝。

### TD-19：能力注册表过期注释

已知 `capabilities/registry.py:25` 仍存在"当前 13 个"一类过期说明，而实际工具数量为 14。

必须核实：

- 实际注册数量。
- 注释与实现是否一致。
- 是否存在未注册能力。
- 是否存在重复注册。
- 是否存在已废弃能力仍然暴露。

不得仅修改注释而不核对实际注册情况。

## 4.8 project.search 特别要求

阶段 0 和 v1.0 曾提出 `project.search` 可能缺乏实现。

后续审查指出 `search_docs` 已存在，因此必须核实它是否能够满足 `project.search` 的语义。

如果能满足，应直接适配。

如果不能完全满足，应明确：

- 已有能力。
- 缺失能力。
- 输入输出差异。
- 需要扩展的内容。

只有确认不存在真实实现时，才能登记为 NOT_IMPLEMENTED。

---

# 第五章：分割能力保护契约

## 5.1 基本原则

分割是 RE.0 的核心业务能力。

统一工具系统不得破坏已经完成 V4.3.1 验收的真实分割链路。

## 5.2 必须保护的模块

- `predict_single`
- `SegmentationBackend`
- 现有分割服务调用链
- 原有输入输出结构
- 任务确认机制
- 产物目录规则
- Manifest 生成
- QC 流程
- 错误处理与状态反馈

## 5.3 禁止事项

- 不允许以 Mock 分割冒充真实分割。
- 不允许用假产物通过验收。
- 不允许静默修改牙齿标签。
- 不允许绕开现有分割后端。
- 不允许因为统一 Tool Protocol 而改变模型预测语义。
- 不允许删除现有真实分割入口。
- 不允许覆盖既有用户产物。

## 5.4 硬性回归

必须分别验证：

1. 原有 HTTP 分割入口。
2. 原有 Agent 分割入口。
3. Rule 模式聊天链路。
4. VLM 模式聊天链路。
5. 真实分割产物。
6. QC 结果。
7. Manifest。
8. 失败与异常情况。

如果无法完成真实分割回归，Phase 1.2 不得判定为完整通过。

---

# 第六章：VLM/Rule 双链路回归门禁

## 6.1 风险来源

现有工具协议不仅被 Registry 和 Executor 使用，还被 Agent 和 VLM 模块消费。

审查发现：

- `ChatAgent._call()` 会消费工具相关定义。
- `VLMRouter(client, registry.specs())` 会消费工具规格。
- `vlm/prompts.py` 会使用 specs 生成提示词。

如果只验证工具注册和执行，却不验证聊天链路，可能出现：

- VLM 工具选择失败。
- 工具提示词字段丢失。
- Rule 模式调用失败。
- Agent 聊天正常但分割工具不可用。
- 第二条分割链路发生静默退化。

## 6.2 必须执行的回归测试

至少包括：

```text
test_vlm_router
test_agent_chat
    - rule 模式
    - vlm 模式
test_agent_router
```

测试文件和具体测试名称必须在实施前重新定位，不允许假设测试名称或测试数量永远不变。

## 6.3 回归要求

- 修改前保存基线测试结果。
- 修改后执行相同测试。
- 记录失败差异。
- 不得通过跳过测试制造 PASS。
- 不得把只验证提示词生成当作真实工具调用成功。
- 对真实 VLM 工具选择能力，必须区分模型实际选择与程序强制指定。

交付物：

`phase1_2/dual_path_regression_report.md`

---

# 第七章：worktree 与运行时资产隔离

## 7.1 基本原则

Phase 1.2 可以采用独立 worktree 进行代码隔离。

但 worktree 不是完整运行环境。

当前 `output/` 中包含运行时资产，例如：

- `agent_context.db`
- `tasks.jsonl`
- 大量历史产物。

这些文件被 `.gitignore` 忽略，不会因为创建 worktree 就自动出现在新目录。

## 7.2 禁止的风险行为

不得在未确认运行时路径的情况下直接启动 worktree 服务。

否则可能出现：

```text
D:/RE.0/output/agent/agent_context.db
```

与

```text
D:/RE.0-worktree/output/agent/agent_context.db
```

两套数据库并存。

这可能形成第三个任务事实源。

## 7.3 运行环境设计

正式实施前必须选择并验证以下方案之一：

### 方案 A：独立测试运行时

- worktree 使用独立测试数据库。
- 使用独立测试 JSONL。
- 使用独立测试产物目录。
- 不连接生产运行时数据库。
- 不读取生产任务历史。
- 测试结束后可整体清理测试环境，但不得清理用户真实数据。

优点：隔离程度最高。

### 方案 B：明确指定原工作区运行时资产

- worktree 只包含代码。
- 通过明确配置指向原工作区运行时资产。
- 运行时数据库只读或通过专门测试副本使用。
- 产物写入独立目录。
- 必须有路径校验和启动前保护。

未经验证，不允许使用这种方案。

### 推荐选择

优先采用方案 A。

## 7.4 端口隔离

根据 Phase 1 基线，已有 8000/8010 等服务端口需要保护。

必须：

- 检查端口占用。
- 使用专用测试端口。
- 不覆盖已有服务。
- 不随意终止用户服务。
- 测试结束后检查进程与端口。
- 记录服务启动和停止证据。

## 7.5 启动前检查

必须生成：

`phase1_2/worktree_runtime_isolation_report.md`

至少包含：

- worktree 路径。
- 分支名称。
- Git HEAD。
- 运行时数据库路径。
- JSONL 路径。
- 输出目录。
- 临时目录。
- 模型文件路径。
- 端口。
- 是否存在生产数据访问。
- 是否存在路径自动创建行为。

未通过隔离检查，不得启动服务。

---

# 第八章：工作区与 Git 保护

## 8.1 保护已有用户资料

当前工作区存在未跟踪文件和用户资料，包括：

- V4.3.1 日志。
- `.workbuddy/memory/` 相关内容。
- `research/agent_upgrade_v5/` 阶段审计与方案文档。
- 其他尚未确认归属的文件。

这些内容必须视为用户资料。

禁止：

- git clean。
- git reset --hard。
- 未经授权的 git checkout 覆盖。
- 自动删除未跟踪文件。
- 自动覆盖审计文档。
- 未经授权 git add。
- 未经授权 git commit。
- 未经授权合并分支。

## 8.2 分支与阶段命名

保留既有：

- Phase 1.0 基线冻结。
- `feature/v5-phase1.1-task-source` 等已有分支和文档。

新增工具系统工作分支建议：

`feature/v5-phase1.2-tool-system`

但该名称只是建议。

实际创建分支必须在确认现有分支状态、工作区状态和用户授权之后进行。

不得将新分支与既有 Phase 1.1 工作流混用。

## 8.3 前端零改动约束 【v1.2 新增 / C4】

**Phase 1.x 全阶段（Phase 1.0/1.1/1.2 全部子阶段）：**

`src/ui/teeth_viewer_web.html`

**零改动。**

该约束在以下四处强制生效：

1. **执行授权边界**（§12.2）：修改前端 HTML/CSS/JS 未列入任何子阶段授权。
2. **Git 保护规则**（本节）：该文件为受控文件，任何改动都会出现在 `git status`，阶段验收时必须核对为零改动。
3. **Phase 1.1 验收**（§11.1）：验收项之一。
4. **Phase 1.2 验收**（§11.2）：验收项之一。

即使后端 ToolResult、ToolSpec、任务状态发生变化，也不得通过修改该前端文件解决兼容问题。展示层兼容（含 §3.5.5 第 2 条的 V5 新态展示词问题）只能通过**后端映射层**（如 `_PLAN_TO_TASK`、`app.py:648-660` 展示映射的扩展）实现。

如果实施中发现前端必须调整：

1. 立即停止该项实现。
2. 记录具体原因。
3. 说明影响范围。
4. 单独提交前端变更方案。
5. 等待用户明确批准。

不得自动修改。

---

# 第九章：Phase 1.2 实施拆分

Phase 1.2 分为六个子阶段。

## 9.1 Phase 1.2-A：工具协议冻结

交付：

- ToolSpec。
- ToolStatus。
- ToolCallRequest。
- ToolCallResult。
- ToolResult 兼容映射。
- Schema 规范。
- 权限模型。
- 超时规范。
- 错误码规范。

必须完成：

- `specs()` 字段冻结。
- `ToolRegistry.call()` 兼容契约。
- 七类消费者清单。
- ToolResult envelope 兼容测试。

## 9.2 Phase 1.2-B：真实工具入口映射

逐个核实八个工具。

交付：

`tool_capability_mapping.md`

每个工具记录：

- Tool ID。
- 真实代码入口。
- 文件位置。
- 函数名称。
- 输入 Schema。
- 输出 Schema。
- 副作用。
- 权限等级。
- 超时。
- 依赖。
- 当前能力状态。
- 对应测试。

同时完成 TD-17、TD-19 核查。

## 9.3 Phase 1.2-C：最小 Registry/Executor

在隔离 worktree 内实现最小系统。

要求：

- 新旧接口兼容。
- Registry 与 Executor 职责分离。
- 保留 `ToolRegistry.call()` facade。
- 保留原有 ToolResult envelope。
- 参数验证一致。
- 权限检查明确。
- 超时控制可验证。
- 审计可追溯。

不在此阶段直接迁移全部工具。

## 9.4 Phase 1.2-D：工具适配

推荐顺序：

1. `capability.list`
2. `model.inspect`
3. `artifact.inspect`
4. `jaw.classify`
5. `segmentation.qc`
6. `segmentation.run`
7. `model.export`
8. `project.search`

分割工具虽然排在后面，但其保护契约是整个阶段的硬门禁。

每个工具完成后必须有独立测试。

## 9.5 Phase 1.2-E：调用链兼容

验证：

- Planner。
- TaskService。
- AgentRouter。
- ChatAgent。
- VLMRouter。
- Rule 模式。
- VLM 模式。

不得仅通过单元测试替代真实调用链验证。

## 9.6 Phase 1.2-F：整体验收

必须完成：

- 工具注册测试。
- 工具 Schema 测试。
- 执行器测试。
- 超时与错误处理测试。
- 权限测试。
- 七类消费者回归。
- VLM/Rule 双链路回归。
- 真实分割闭环。
- QC 与 Manifest 验证。
- worktree 隔离验证。
- 服务端口与进程清理验证。
- **前端零改动核对（C4）**。

---

# 第十章：真实数据迁移的后续安排

## 10.1 本方案不授权真实迁移

Phase 1.1 和 Phase 1.2 均不得执行 SQLite/JSONL 真实迁移。

本方案只建立迁移所需的技术依据。

## 10.2 后续迁移阶段

真实迁移原则上纳入 Phase 3 动态任务管理阶段。

但 Phase 3 必须另行提交：

《RE.0 V5.0 任务事实源统一与历史数据迁移实施方案》

必须包含：

1. 迁移前真实数据快照。
2. SQLite Backup API 或经过验证的完整备份。
3. WAL 一致性处理。
4. JSONL 完整性检查。
5. 三方状态映射（以 v1.2 三级状态模型为输入）。
6. ID 冲突清单。
7. 重复任务处理规则。
8. 迁移幂等机制。
9. 迁移日志。
10. 迁移后数据核对。
11. 旧接口兼容。
12. 回滚步骤。
13. 回滚验证。
14. 用户数据保护措施。

## 10.3 迁移授权要求

真实迁移必须由用户单独明确授权。

以下行为不能被解释为迁移授权：

- 批准 Phase 1.1。
- 批准 Phase 1.2。
- 批准兼容设计。
- 批准迁移方案文档。
- 批准迁移测试设计。

只有明确授权真实数据写入和迁移，才能进入执行阶段。

---

# 第十一章：Phase 1.x 总体验收标准

## 11.1 Phase 1.1 验收

必须证明：

- SQLite 真实结构已核实（经 Backup API 快照规程）。
- JSONL 真实结构已核实（任务级/步骤级状态分列）。
- 所有关键读写入口已定位。
- **三级状态映射已完成，UNVERIFIED 项显式登记**。
- 冲突分析已完成。
- `/api/tasks` 行为已验证。
- 迁移规则已设计。
- 无真实数据写入。
- **前端零改动核对通过（C4）**。

## 11.2 Phase 1.2 验收

必须证明：

- 统一 ToolSpec 已建立。
- Registry/Executor 已分离。
- 旧 `ToolRegistry.call()` 兼容。
- `ToolResult` envelope 兼容。
- `specs()` 冻结契约满足。
- 八个工具入口映射真实。
- 七类消费者已核查。
- VLM/Rule 双链路回归通过。
- 真实分割闭环通过。
- 运行时资产隔离通过。
- 端口和进程清理通过。
- **前端零改动核对通过（C4）**。

## 11.3 结果等级

| 等级 | 含义 |
|---|---|
| PASS | 全部硬性验收通过 |
| PASS WITH GAPS | 主体通过，但存在已登记且不阻断的缺口 |
| BLOCKED | 存在关键缺陷或安全风险，不能进入下一阶段 |

任何真实分割失败、生产数据意外写入、旧接口不兼容、双链路退化、运行时资产混用，或**前端文件出现未经批准的改动**，都应阻断阶段验收。

---

# 第十二章：当前执行授权边界

本文件目前是方案修订版，不是实施授权。

## 12.1 当前允许

在用户明确批准相应子阶段后，可以开展：

- 只读代码核查。
- 只读 SQLite 结构盘点（经 Backup API 快照规程）。
- 只读 JSONL 盘点（任务级/步骤级分列，不做业务内容解释性使用）。
- 真实接口映射。
- 测试设计。
- 兼容性分析。
- 方案和文档编写。
- 隔离环境设计。

## 12.2 当前不允许

未获得独立授权前，禁止：

- 修改业务代码。
- 修改 SQLite。
- 修改 JSONL。
- 执行真实数据迁移。
- 创建或删除正式业务数据库。
- 改变生产服务配置。
- 安装或升级项目依赖。
- 创建、删除、合并正式开发分支。
- 覆盖未跟踪资料。
- 执行真实分割任务。
- 修改模型权重。
- 改变已有产物。
- **修改 `src/ui/teeth_viewer_web.html`（C4，Phase 1.x 全阶段）**。

## 12.3 阶段授权

建议后续按以下顺序授权：

1. Phase 1.1-A：SQLite 只读盘点（含快照规程执行）。
2. Phase 1.1-B：JSONL 只读盘点（任务级/步骤级分列）。
3. Phase 1.1-C/D：状态映射与冲突分析（含 UNVERIFIED 项核实）。
4. Phase 1.1-E：兼容设计。
5. Phase 1.1 验收。
6. Phase 1.2-A/B：协议设计和真实工具入口映射。
7. Phase 1.2-C：隔离环境内最小实现。
8. Phase 1.2-D/E：工具适配与调用链兼容。
9. Phase 1.2-F：整体验收。

每一项都必须遵守前置门禁。

---

# 第十三章：最终结论

v1.1 对原方案作出两项关键架构调整：

**第一，任务事实源统一不再与统一工具系统捆绑实施。**

先完成只读盘点、状态映射、冲突分析和兼容设计。真实迁移推迟到 Phase 3，并要求独立授权。

**第二，保留既有 Phase 1.x 体系。**

Phase 1.0 仍然是基线冻结，Phase 1.1 负责任务事实源治理与兼容准备，新增 Phase 1.2 负责统一工具系统。

**v1.2 在此基础上完成四项定点修订（不改变上述架构）：**

1. **C1**：状态体系重构为三级模型（LegacyStatus / TaskStatus / StepStatus），`skipped`、`needs_confirmation` 经代码核实为步骤级词汇，禁止跨级映射；四张双向映射表交付，`READY→QUEUED`、`WAITING_FOR_INPUT→WAITING_USER`、`WAITING_FOR_CONFIRMATION→WAITING_CONFIRMATION` 经代码核验，无法核实的项显式标记 UNVERIFIED 并转入 Phase 1.1-C。
2. **C2**：SQLite 盘点方法固定为 Backup API 一致性快照规程，含快照前记录、副本验证、原库保护与停止条件。
3. **C3**：新增《既有 Phase 1.x 决策项承接矩阵》，门槛 A~D 与旧 Q1~Q8、旧 Phase 1.1~1.4 门禁全部登记归属，不宣称已完成。
4. **C4**：前端 `teeth_viewer_web.html` 零改动升级为 Phase 1.x 全程硬约束，写入授权边界、Git 保护、两级验收与阻断条件。

本方案的最终目标不是单纯增加一个 ToolRegistry，而是建立一个不会破坏现有真实分割能力、不会丢失历史任务、不会制造第三套数据源，并能被 Agent、Planner、VLM 和任务系统共同安全使用的统一工具基础设施。

**当前结论：v1.2 待审查。**

未获得用户进一步授权前，不执行任何代码修改、数据库写入、JSONL 迁移或真实业务操作。
