# 文件所有权与并行开发冲突登记 v3

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-01　**权限**：R0/R1　**状态**：ACCEPTED（文档产出）　**证据等级**：VERIFIED
**来源**：`phase0_v2/file_ownership_conflict_register.md:9-80`（**原文保留不修改**）、`reports/pre003_review_decision.md` 第 6 条
**未决事项**：CF-001 待 `API-DEC-D05` 裁定；CF-005/006 需 R3 才能整改；后续批次需重新检查 worktree

## 1. 文件所有权表（沿用批次 002，本批次零生产代码写入）

| 文件/目录 | 主责 | 共享方 | 风险 | 修改前置 |
|---|---|---|---|---|
| `src/agent/v5/`、`src/agent/tools/`、`runtime/service.py`、`context/store.py`、`server/v5_agent_api.py` | A | C/D | 高 | 契约冻结 + 影响分析；**本批次不授权修改** |
| `src/ui/v5/`、`js/api_client.js` | B | A/D 协调 | 中 | 端点/字段变更需与修订契约一致 |
| `src/server/app.py` | **共享文件**，集成负责人 | A/B/C/D | **最高** | 24 条旧路由 + `:113-115` 蓝图注册 + `:539-569` SSE；需按 §13.2 提交 9 项变更申请 |
| `src/inference/predictor.py`、`src/ui/teeth_viewer_web.html` | **受保护** | — | — | **禁止修改**（用户 §11.2） |
| `output/agent/`（DB/JSONL/plans） | **生产数据受保护** | — | — | **禁止写入/删除/迁移**（用户 §11.1） |
| `src/agent/planner.py`、`qc.py`、`backends/segmentation.py` | C | A | 中 | 不得改变核心算法/牙位/产物/QC 语义 |
| `tests/`、`evals/`、`research/agent_upgrade_v5/progress/` | D | 全线 | 低 | ROOT 依赖测试仅 worktree |
| `research/agent_upgrade_v5/batch003/` | D（本批次） | 全线 | 低 | 仅 R1 文档 |
| `D:\RE.0_v5_stage05_langgraph\stage0_5\` | A（阶段 0.5） | D 证据 | 低 | **不得合并入主仓 `src/`**（用户严格禁止第 2 条） |

## 2. F-05 落地：CF-008 语义限定

| ID | 原状态 | **v3 权威解释** |
|---|---|---|
| **CF-008**「3 个既有 worktree + 1 个新隔离 worktree 共用同一 Git 对象库」 | `CLEARED`（`file_ownership_conflict_register.md:60`） | **`CLEARED` 仅代表批次 002 未发现并发写冲突；不代表以后永久不存在冲突风险**。每个新批次开始前必须重新执行 `git worktree list`、重新核对文件所有权、重新确认无并发写同一关键文件。本批次（003）已重新检查：4 个 worktree 存在、主仓仅新增 `batch003/` 文档、隔离 worktree 未被写入 → 本批次内**暂无新冲突**，但该结论不延伸到后续批次 |

## 3. 当前冲突登记（8 项，保留原始状态）

| ID | 冲突点 | 状态 | 本批次处置 |
|---|---|---|---|
| CF-001 | `api_client.js:67` JSON 消费 / 后端 SSE | **BLOCKING** | 待 `API-DEC-D05` 裁定；本批次不改 `app.py`、不改 `api_client.js` |
| CF-002 | `/api/files/list` 不存在 + `/api/v5/files` 契约外 | OPEN | 修订契约纳入 `/api/v5/files` 后由 B 线改（未授权） |
| CF-003 | 两套错误 envelope | OPEN | 待决策（原 `D-07`） |
| CF-004 | 两套状态词/映射表 | OPEN | A 线统一映射层（未授权） |
| CF-005 | `ChatStore.__init__` 实例化即 `executescript` | OPEN / 与 P0-R1 关联 | 本批次只做保护机制**设计**（若 003-B 授权 D 线）；不改代码 |
| CF-006 | `v5_agent_api.py:35` 兜底 `TaskService(PROJECT_ROOT)` | OPEN | 阶段 0.5 验证代码不导入该模块；正式集成需消除兜底（未授权） |
| CF-007 | `run.py` 默认入口新工作台 / 旧 UI 保留 `/viewer` | MONITORED | 旧 UI 退出需单独授权 |
| CF-008 | worktree 共用对象库 | **CLEARED（限批次 002，见 §2）** | 本批次已重新检查 |

## 4. 共享文件 `src/server/app.py` 专项规则

任一时刻只允许一条主线持有写权；变更申请需含原因/路径/当前基线/影响调用方/兼容方案/测试计划/回滚方案/责任人/授权依据；修改后跑旧 24 路回归 + V5 9 handler HTTP 测试；同步修订契约与一致性矩阵。
**SSE 方案 B 明确「后端零改动」**（`sse_protocol_remediation_design.md` §四.1），不触发该共享文件写权；若用户改选方案 A/C（需改 `app.py:539-569`），必须先申请红线豁免 + R3 授权。

## 5. 合并前检查清单（本批次状态）

| # | 检查 | 结果 |
|---|---|---|
| 1 | 分支基线 | `main@83c2897`；隔离分支 `feature/v5-stage0.5-langgraph` 同 HEAD | VERIFIED |
| 2 | 冲突 | 无（主仓仅新增 `batch003/` 文档） | VERIFIED |
| 3 | 共享契约 | 修订版待用户冻结 ⚠ | UNVERIFIED |
| 4 | 测试 | 本批次不运行任何测试（R0/R1 文档任务） | NOT_APPLICABLE |
| 5 | 受保护文件 | 四文件哈希未变 | VERIFIED |
| 6 | 用户资料 | 未触碰 | VERIFIED |
| 7 | 生产数据 | 哈希前后一致 | VERIFIED |
| 8 | Git diff | 仅新增未跟踪文档 | VERIFIED |
| 9 | 合并后集成回归 | **本批次未执行任何合并** | NOT_APPLICABLE |

## 6. 未决事项 / 任务状态

- 未决：CF-001~CF-007 全部保留；CF-005/006 整改需 R3；003-B 阶段需重新检查 worktree 与所有权；SSE 方案未裁定
- 任务状态：**A003-01 ACCEPTED**；未修改 `phase0_v2/file_ownership_conflict_register.md` 原文
