# A1U3 第二道门验收报告（A1U3_gate2_acceptance_report.md）

**日期**：2026-11-06 · **性质**：第二道门（契约冻结）自检与验收申请 · **本阶段代码改动：零**

## 1. 阶段执行摘要

按《第二道门计划书》第十七章十一分步执行：

| 步骤 | 结果 | 交付 |
|---|---|---|
| 1. D1-D6 代码证据重新核对 | ✅ 发现 4 处第一轮结论需修正（详见 §3） | 证据写入各契约 |
| 2. 会话消息持久化契约 | ✅ | conversation_persistence_contract v1.0 |
| 3. 事件命名与结构契约 | ✅（v2.0 修订） | event_contract v2.0 |
| 4. 三层状态映射+完整转换矩阵 | ✅（v2.0 修订） | state_contract v2.0（18 行转换矩阵+非法转换清单） |
| 5. Plan 版本快照契约 | ✅ | plan_version_contract v1.0 |
| 6. TaskService 读写契约 | ✅（真实方法清单如实登记） | task_service_contract v1.0 |
| 7. 前端技术路线确认 | ✅ | frontend_technology_contract v1.0 |
| 8. Three.js 只读核查+三方案比较 | ✅（推荐方案 B） | 3d_viewer_integration_contract v1.0 |
| 9. 统一 API 契约整合 | ✅ | api_contract_final v2.0 |
| 10. 全部文档一致性核对 | ✅（消除 5 处矛盾 C1-C5） | contract_consistency_matrix v1.0 |
| 11. 第二道门验收报告 | ✅（本文件） | gate2_acceptance_report v1.0 |

## 2. 生产与工作区完整性（本阶段零代码改动证明）

| 对象 | 基线 | 本阶段末核对 | 一致 |
|---|---|---|---|
| 生产 tasks.jsonl | 66 行 / 48167 B / sha256 `38ea2509…` | 未触碰（本轮仅只读查询 + 文档写入） | ✅ |
| 生产 agent_context.db | 483328 B / sha256 `247fc0a7…` | 仅 `mode=ro` 只读查询 | ✅ |
| plans/ | 198 | 未触碰 | ✅ |
| worktree | cfdd114 干净树 | git status 无代码变更（本阶段仅 research/ 文档） | ✅ |
| 受保护文件 predictor.py / teeth_viewer_web.html | 零改动 | 零改动（Three.js 仅只读检索） | ✅ |

## 3. 代码证据核对的重要修正（第一轮结论纠正）

| # | 第一轮（第一道门）说法 | 现场核实后修正 | 证据 |
|---|---|---|---|
| M1 | CREATED"未出现，现为 READY" | **CREATED 已实现**（start 创建即写）；READY/WAITING_FOR_INPUT 是 _PLAN_TO_TASK 映射词非落库主词 | service.py:146、:20-29 |
| M2 | task_cancelled 为"A1 新增事件词" | **代码已有**（cancel 写入），且另有 cancel_requested | service.py:176-185 |
| M3 | Step 状态词表不全 | 补全 succeeded/skipped/interrupted 并明确 Plan/Step 归属 | executor_v5.py:63-119、_recover_stale:74-77 |
| M4 | "Plan 历史只在内存"表述不完整 | 当前版持久化已满足（plan_json），缺失的仅是**历史版本追溯**；且 V4 已有 plans/ 完成态快照机制（save_plan，生产 198 文件） | service.py:243-245 |

## 4. 第二道门验收标准自检（计划书第十四章六组）

### 14.1 数据契约 ✅
- Conversation/Message 关系明确（conversation §6）；Message 与 Event 分离（§5）；Task↔Conversation（tasks.conversation_id）；Task↔Plan/Step（plan_json+plan_snapshots）；Artifact↔QCReport（三态分离，state §6）。

### 14.2 状态契约 ✅
- 三套状态定义分层（state §1）；三层映射（§2）；18 行转换矩阵含触发条件/事件/用户操作/实现情况（§3）；非法转换清单（§3 尾）；Pause/Resume 边界 NOT_IMPLEMENTED 声明（§7）；NEEDS_REVIEW 论证为派生态、T18 冻结禁止（§6）。

### 14.3 持久化契约 ✅
- 会话消息可恢复（conversation §7 六步流程）；Plan 历史可追溯（plan_version §2/§3）；TaskService 唯一事实入口（task_service §6 红线五条）；Event 与状态一致性策略（event §4）；三处数据库变更（chat_messages/plan_snapshots/无其他）均有迁移+备份+回滚（conversation §9、plan_version §6）。

### 14.4 前端契约 ✅
- 原生 HTML/CSS/JS 路线明确（frontend §1）；模块组织基于真实结构核查（§2）；API Client 统一（§4）；页面↔真实 API 关系（api_final 全文）；Mock 边界（frontend §5）。

### 14.5 三维视口契约 ✅
- 十三项只读核查完成（3d §1）；A/B/C 三方案比较（§2）；推荐方案 B 有依据（§3）；受保护文件零改动；数据访问协议冻结（§4）+ API 签名防漂移（§5）。

### 14.6 一致性 ✅
- 十文档交叉矩阵完成（consistency_matrix）；5 处矛盾已消除（C1-C5）；所有新增能力标注实现情况；所有 DB 变更有迁移方案；风险全部登记（继承 R-LEG1/R-LEG2/R-LEG3/GAP-D1 + 本阶段开放项 4 项 P2）；**无未解决 P0/P1 契约矛盾**。

## 5. 明确禁止事项遵守声明（计划书第十六章 18 条）

生产代码/SQLite/JSONL 零改动 ✅；无迁移 ✅；无删除 ✅；predictor.py 与 teeth_viewer_web.html 零改动 ✅；无新生产库（两新表均为现有库内设计，实施在 A1）✅；无第二 TaskStore/Registry/状态机 ✅；Pause/Resume 仅契约未实施 ✅；ArtifactStore 版本管理未提前实施 ✅；A0 八端点契约未擅改（api_final 与 A0 逐端点对齐）✅；技术栈未擅换（原生路线经联合核对 D6 建议+本轮确认）✅；无未实现能力标 AVAILABLE ✅；无模拟数据验收 ✅；A1/U3 代码实施未开始 ✅。

## 6. 门禁结论

**第二道门（契约冻结）：自检全部通过，申请用户审查确认。**

确认后生效项：
1. 十份契约冻结生效（以 api_contract_final v2.0 为接口最终裁决）。
2. A1 与 U3 进入**第三道门（并行实施）**——仍需用户明确授权后启动（计划书第十四章：即使第二道门通过，也不得自动开始 A1/U3 代码实施）。

待用户同时确认的开放决策（P2，均不阻塞冻结）：
- WAITING_USER 是否落库（推荐：不建 Task，对话级语义）
- PLANNING 是否落库（推荐：同步规划不写入，异步化再启用）
- GPU 健康层如实 not_monitored（推荐采纳）
- 牙位六态枚举 A1 配套实现范围

**本阶段到此停止，等待用户审查。**
