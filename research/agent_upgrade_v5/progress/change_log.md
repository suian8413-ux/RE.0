# 变更日志（change_log）

**最后更新**：2026-11-06 21:10　**批次**：`V5-BATCH-20261106-001`

## 本批次变更（严格收敛为文档）

| 类别 | 数量 | 说明 |
|---|---:|---|
| 新增 Markdown | 19 | `phase0_v2/` 11 份 + `progress/` 8 份 |
| 修改既有文件 | **0** | 未改任何业务代码、契约、HTML、CSS、JS |
| 删除文件 | 0 | — |
| 生产数据写入 | **0** | 只读 `immutable=1` 查询；测试前后哈希一致 |
| 受保护文件改动 | **0** | `teeth_viewer_web.html`、`predictor.py` 零改动 |
| 依赖安装 | 0 | — |
| 服务启动 | 0 | 8000/8021 本批次保持无监听 |
| Git 提交 | 0 | 本批次未提交，新增文件为未跟踪状态，交由用户审查 |

### 新增文件清单

`research/agent_upgrade_v5/phase0_v2/`
1. `V5-BATCH-20261106-001.md`（批次记录）
2. `phase0_git_baseline.md`（操作 0-1）
3. `phase0_repository_map.md`（操作 0-2）
4. `phase0_api_inventory.md`（操作 0-3）
5. `phase0_frontend_interaction_inventory.md`（操作 0-4）
6. `phase0_legacy_feature_inventory.md`（操作 0-5）
7. `phase0_3d_viewer_audit.md`（操作 0-6）
8. `phase0_task_data_audit.md`（操作 0-7）
9. `phase0_test_baseline.md`（操作 0-8）
10. `phase0_g0_gate_report.md`（阶段 0 报告 + G0）
11. `four_line_task_board.md`（四主线任务板）

`research/agent_upgrade_v5/progress/`
12. `master_progress.md`
13. `task_board.md`
14. `daily_log.md`
15. `risk_register.md`
16. `decision_log.md`
17. `test_evidence_index.md`
18. `migration_progress.md`
19. `change_log.md`

### 修改后标准操作核对（手册 §2.4）

| # | 操作 | 结果 |
|---|---|---|
| 1 | 查看完整 Git diff | 仅新增未跟踪 Markdown；无既有文件修改 |
| 2 | 检查意外文件修改 | 无（`git status --short` 前后一致） |
| 3 | 检查是否删除原有功能 | 无删除 |
| 4 | 检查是否改变 API | 无代码改动 |
| 5 | 检查是否改变数据格式 | 无 |
| 6 | 运行语法检查 | 不适用（无代码）；19 份 Markdown 已逐份写入校验 |
| 7 | 运行相关单元测试 | `TE-001/002/003`（27/27、10/10、13 项）全通过 |
| 8 | 运行相关集成测试 | 未运行（隔离无法证明 / 需 HTTP 服务，按 §3.8 不执行） |
| 9 | 检查运行日志 | 测试输出已记录于 `test_evidence_index.md` |
| 10 | 检查真实输出 | 8 份审计报告内容来自真实文件/行号/调用链 |
| 11 | 更新任务状态 | `task_board.md` 11 个任务状态已更新 |
| 12 | 更新进度记录 | `master_progress.md`、`daily_log.md` 已更新 |

## 前序会话同日变更（供追溯，非本批次）

| 时间 | 变更 | Git |
|---|---|---|
| 17:47 | 将 `feature/v5-phase3-implementation` fast-forward 合并入 `main` | `9eda6dc` → `83c2897` |
| 17:47 | stash 备份 main 上冗余的 `run.py` venv-switch 改动 | `stash@{0}` |
| 17:50 | `teeth_viewer_web.html` 按钮改动随合并进入 main（**用户授权的既有改动**，非本批次） | — |
| 17:52 | 重启服务验证：`/viewer` 含按钮、`/v5/...` 200、`/api/v5/health` ok（14 tools） | — |
| 17:52 | ⚠ 服务启动触发生产 `agent_context.db` schema 写入 → P0-R1 | — |

## 当前工作区状态

- 分支 `main` @ `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
- 既有未清理项：`M docs/notes/v43_flask.log`、多个 `docs/notes/*.log`、`.workbuddy/memory/*`、多个 `research/agent_upgrade_v5/` 历史目录（**按 §3.1 不得擅自清理**）
- 本批次新增：`research/agent_upgrade_v5/phase0_v2/`、`progress/` 两个未跟踪目录
- 3 个 worktree 状态未变

## 下一批次变更预期（**待授权，尚未执行**）

- 若用户授权阶段 0.5：新增独立 worktree + 独立 venv，产出依赖锁定/最小工作流/工具适配/Checkpoint/测试代码/日志
- 若用户确认契约修订：更新 `a1u3_contracts/` 相关契约并补一致性矩阵
- 若用户追认阶段 1：更新门禁状态并启动 B 线九页面补齐

---

## 批次 `V5-BATCH-20261106-002` 变更（2026-11-06 21:08 ~ 21:55）

| 类别 | 数量 | 说明 |
|---|---:|---|
| 主仓新增文档 | **14** | `phase0_v2/` 7 份（批次记录、G0 关闭计划、DB 补充报告、API 矩阵、SSE 设计、门禁定义、迁移矩阵、冲突登记 — 共 8 份）、`stage0_5/` 5 份（技术验证报告、架构适配建议、环境说明/风险、代码清单、失败处理并入技术报告） |
| 主仓新增证据 | 14 | `stage0_5/evidence/` 13 个（T01~T10 JSON + test_results + session + console log）+ `requirements-stage05.lock` |
| 主仓修改既有文档 | **7** | `progress/` 七份台账追加批次 002 章节；`master_progress.md` 重写 |
| 隔离 worktree 新增 | 8 个 `.py` + 数据/日志/证据 | 仅存在于 `D:\RE.0_v5_stage05_langgraph\stage0_5\`，**未进入主仓 `src/`** |
| 业务代码改动 | **0** | 主仓 `src/` 零改动 |
| 生产数据写入 | **0** | 只读 SHA-256 核对 |
| 受保护文件改动 | **0** | 四文件哈希均未变 |
| Git 提交 | 0 | 新增为未跟踪，交用户审查 |
| 服务启动 | 0 | 8000/8021 全程无监听 |
| 依赖安装 | 隔离 venv 内 | 主仓 `.venv` 零改动 |
| 合并 | 0 | 未执行任何 git merge |

### 修改后标准操作核对（手册 §2.4）

| # | 操作 | 结果 |
|---|---|---|
| 1 | 查看完整 Git diff | 主仓仅新增未跟踪文档/证据；无既有代码修改 |
| 2 | 意外文件修改 | 无 |
| 3 | 删除原有功能 | 无 |
| 4 | 改变 API | 无代码改动 |
| 5 | 改变数据格式 | 无 |
| 6 | 语法检查 | `py_compile` 8 个验证脚本全通过 |
| 7 | 单元测试 | 阶段 0.5 十套件 124/124 通过 |
| 8 | 集成测试 | 跨进程重启链（23 PID）通过；主仓 HTTP 层测试未运行（隔离纪律） |
| 9 | 运行日志 | `stage0_5/evidence/run_all_console.log` + `_isolated/logs/*.jsonl` |
| 10 | 真实输出 | 10 份报告均以真实文件/行号/调用链/测试结果取证 |
| 11 | 更新任务状态 | `progress/task_board.md` 10 个任务状态已更新 |
| 12 | 更新进度记录 | `master_progress.md` 等 8 份台账已更新 |

### 新增 worktree / venv

| 项 | 值 |
|---|---|
| 新分支 | `feature/v5-stage0.5-langgraph` @ `83c2897` |
| 新 worktree | `D:\RE.0_v5_stage05_langgraph` |
| 新 venv | `D:\RE.0_v5_stage05_langgraph\.venv_stage05`（Python 3.11.3） |
| 清理 | **未清理**（保留供用户审查，规则见 `stage0_5_environment_and_risks.md` §三） |

### 失败变更记录（3 轮）

| 轮次 | 结果 | 变更 |
|---|---|---|
| 1 | 49/15 | 节点名 `plan`→`make_plan`；`reset_isolated()` 改为清空表不删文件 |
| 2 | 109/3 | `task_adapter` 字段 `action`→`tool` 兼容；失败日志补 `args/operation_id/tool`；`fresh=True` 独立 task_root |
| 3 | **124/0** | 无 |

### 下一批次变更预期（**待授权，尚未执行**）

- 用户冻结修订版契约后：更新 `a1u3_contracts/` 相关文档 + 一致性矩阵
- G1 重新验收：启动服务 + 浏览器证据（需授权）
- G2 冻结后：B/C 线页面与 Adapter 实施（需业务代码授权）

