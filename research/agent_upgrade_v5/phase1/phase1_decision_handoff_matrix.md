# RE.0 V5.0 既有 Phase 1.x 决策项承接矩阵（C3 交付物 / v1.2）

| 项 | 内容 |
|---|---|
| 文档性质 | v1.2 §2.4 的详细交付物 |
| 版本 | v1.2 配套（2026-11-06） |
| 编号核实来源 | `phase0_review_report.md` §5（门槛 A~D）、`phase1_baseline.md` §8（Q1~Q8）、`phase1_regression_checklist.md` §7（旧 Phase 1.0~1.4 门禁表） |
| 声明 | **本矩阵仅为归属登记，不宣称任何旧决策项已经完成**；旧决策项语义以仓库真实文档为准 |

---

## 1. 阶段体系类

| 旧编号 | 原始出处 | 原始语义 | 新阶段承接 | 处理原则 |
|---|---|---|---|---|
| Phase 1.0 | `phase1_baseline.md` / `phase1_workspace_inventory.md` / `phase1_regression_checklist.md` | 启动前保护与现状冻结（状态 `PHASE1_0_COMPLETED_WAITING_FOR_USER_REVIEW`） | **Phase 1.0（保留）** | 三份文档与其状态保留；不重定义 |
| Phase 1.1（旧门禁） | `phase1_regression_checklist.md` §7 | 任务事实源统一方案（含 Q4 冲突规则、Q3 备份前置） | **新 Phase 1.1（细化）** | v1.2 §3 拆为 1.1-A~E 只读盘点与兼容准备；真实迁移归 Phase 3。关联分支 `feature/v5-phase1.1-task-source` 属另一工作流，**保留不动、不混用** |
| Phase 1.2（旧门禁） | `phase1_regression_checklist.md` §7 | 工具系统统一方案（消费者兼容矩阵、specs 快照） | **新 Phase 1.2（实施）** | 旧门禁内容全部吸收进 v1.2 §4/§9（消费者清单=§4.5；TD-31 双链路=第六章） |
| Phase 1.3（旧门禁） | `phase1_regression_checklist.md` §7 | Artifact 实施方案 + 真实闭环测试 | **Phase 3** | 来源链（A11）与产物关系归 Phase 3；其"真实分割独立测试目录"要求并入新 Phase 1.2-F 硬门禁（§5.4） |
| Phase 1.4（旧门禁） | `phase1_regression_checklist.md` §7 | 聊天入口兼容 + 4B 模型评测 | **Phase 2（拆分承接）** | 入口收敛 = 门槛 C → Phase 2；4B 评测 = 门槛 D → Phase 2 前置评估 |
| 阶段 1 总体验收（旧门禁） | `phase1_regression_checklist.md` §7 | 五子阶段全部验收后由用户决定进入阶段 2 | **Phase 1.2-F + 用户批准** | 门禁机制保留（v1.2 §2.3） |

## 2. 阶段 0 门槛类

| 旧编号 | 原始出处 | 原始判定 | 新阶段承接 | 处理原则 |
|---|---|---|---|---|
| 门槛 A：工作区保护 | `phase0_review_report.md` §5 | **PASS** | Phase 1.x 全程约束 | TD-23 登记的 1 个 `M` + 8 个未跟踪文件持续原样保留；v1.2 §8.1 重申 |
| 门槛 B：统一任务事实源 | `phase0_review_report.md` §5 | **BLOCKED** | **Phase 1.1（解 BLOCKED）/ Phase 3（实施）** | 1.1 只读盘点给出事实基础后，BLOCKED 状态可复核；真实迁移仍需 Phase 3 独立授权（v1.2 §10.3） |
| 门槛 C：统一聊天入口 | `phase0_review_report.md` §5 | **BLOCKED** | **Phase 2** | 不在 Phase 1.x 擅自扩大范围；Phase 2 方案必须承接"以 `/agent/v3/chat` 为正式入口 + 兼容窗口"的推荐方案并重新报批 |
| 门槛 D：验证 4B 模型能力 | `phase0_review_report.md` §5 | **UNVERIFIED** | **Phase 2 前置评估** | 不作为 Phase 1.x 阻断条件（沿用 v1.0 Q6 决策）；独立评测方案须单独批准 |

## 3. 既有 Q1~Q8 决策类

| 旧编号 | 原始出处 | 原始语义 | 新阶段承接 | 处理原则 |
|---|---|---|---|---|
| Q1 | `phase1_baseline.md` §8.1 | 隔离工作区方案（分支/worktree/tag 选择） | **Phase 1.2-C 环境设计** | v1.2 第七章；推荐方案 A（独立测试运行时） |
| Q2 | `phase1_baseline.md` §8.2 | 既有 8000/8010 服务保护 | **§7.4 端口隔离** | 不停止既有服务；测试用独立端口 |
| Q3 | `phase1_baseline.md` §8.3 | SQLite Backup API 一致性备份 | **Phase 1.1-A 快照规程** | v1.2 §3.3 + `sqlite_snapshot_safety_procedure.md` |
| Q4 | `phase1_baseline.md` §8.4 | JSONL 有效任务数/ID 冲突/幂等迁移键 | **Phase 1.1-B/D** | 状态分列统计（任务级/步骤级）为 v1.2 新增要求 |
| Q5 | `phase1_baseline.md` §8.5 | 真实分割方案（独立目录、不覆盖历史产物） | **Phase 1.2 硬门禁 / Phase 6** | 兼容回归（§5.4 八项）与最终整体验收区分承接 |
| Q6 | `phase1_baseline.md` §8.6 | 4B 评测资源预算与样本方案 | **Phase 2 前置评估** | 不作为 Phase 1.x 阻断条件 |
| Q7 | `phase1_baseline.md` §8.7 | 子阶段单独批准门禁 | **Phase 1.x 全程机制** | v1.2 §2.3、§12.3 |
| Q8 | `phase1_baseline.md` §8.8 | Phase 1 前端零改动 | **Phase 1.x 全程硬约束** | v1.2 升级为 C4（§8.3），写入四处门禁 |

## 4. 明确不做的事

1. 不因本矩阵宣称门槛 B/C/D 状态变更（仍为 BLOCKED/UNVERIFIED，直至对应阶段完成验收）。
2. 不重命名、不修改、不废弃既有三份 Phase 1.0 文档与 phase0 五份文档。
3. 不合并或删除 `feature/v5-phase1.1-task-source` 分支。
4. 不把旧 Phase 1.2/1.3/1.4 的历史语义改写为本方案的 Phase 1.2/3/2——编号重用仅在承接表中显式说明。
