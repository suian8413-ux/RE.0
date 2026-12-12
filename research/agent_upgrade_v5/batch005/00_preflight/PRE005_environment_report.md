# PRE-005 环境报告

**批次**：`V5-BATCH-20261107-005`｜**任务**：PRE-005 启动核查（1/4）
**执行时间**：2026-11-07 12:10–12:20（GMT+8）
**权限**：R0 只读｜**状态**：`VERIFIED`（有实际执行证据，不等于用户验收）
**改动**：本报告为新增文档；主仓代码、生产数据、受保护文件**零改动**

---

## 1. 主仓与 Git 基线

| 项目 | 实测值 | 与批次 004 比对 |
|---|---|---|
| 实际路径 | `D:\RE.0` | 一致 |
| 分支 | `main` | 一致 |
| HEAD | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`（短 `83c2897`） | 一致 |
| 工作区修改 | `M docs/notes/v43_flask.log`（1 项，日志文件） | 一致（批次 003 preflight 已登记） |
| 未跟踪 | 27 项（`.workbuddy/memory/*.md` 3 + `docs/notes/*.log` 8 + `research/agent_upgrade_v5/*` 16） | 一致 + 新增 batch005 目录 |
| 最近 3 次提交 | `83c2897` → `6dbaf14` → `c889202` | 一致 |

**未跟踪文件完整清单（27 项）**

```
.workbuddy/memory/2026-11-05.md
.workbuddy/memory/2026-11-06.md
.workbuddy/memory/2026-11-07.md
docs/notes/v431_final_server.log
docs/notes/v431_final_server2.log
docs/notes/v431_final_test_run.log
docs/notes/v431_final_test_run2.log
docs/notes/v431_restart_server.log
docs/notes/v431_server.log
docs/notes/v431_server_8021.log
docs/notes/v5_main_server.log
research/agent_upgrade_v5/{a0,a1u3,a1u3_contracts,autonomous_execution_status.md,
  batch003,batch004,phase0,phase0_v2,phase1,phase1_1,phase1_1_2_summary_report.md,
  progress,r0,stage0_5,u0,u1,u2}
```

> 「M docs/notes/v43_flask.log」为运行日志追加，非代码、非数据、非用户资料；**未清理、未暂存、未提交**。

## 2. Worktree 清单

| 路径 | 分支 | HEAD | 用途 |
|---|---|---|---|
| `D:/RE.0` | `main` | `83c2897` | 主仓 |
| `D:/RE.0_v5_phase1_1` | `feature/v5-phase1.1-task-source` | `dbfd555` | 阶段 1.1 历史工作树 |
| `D:/RE.0_v5_phase1_2` | `feature/v5-phase3-implementation` | `83c2897` | 阶段 1/3 工作树 |
| `D:/RE.0_v5_stage05_langgraph` | `feature/v5-stage0.5-langgraph` | `83c2897` | 阶段 0.5 隔离验证 |

4 个 worktree **全部保留**，未执行 `worktree remove`、未 reset、未 clean、未切换分支。

## 3. 服务状态

```
netstat -ano | grep -E ":8000|:8021" | grep LISTENING
→ no RE.0 service listening
```

**无 RE.0 服务运行**。本批次未为核查而启动任何服务（符合指令「不得为了检查而启动服务」）。

## 4. 隔离环境完整性

| 对象 | 实测 | 状态 |
|---|---|---|
| `D:/RE.0_v5_stage05_langgraph` | 存在，分支 `feature/v5-stage0.5-langgraph`，HEAD `83c2897` | 完整 |
| `.venv_stage05` | Python **3.11.3** | 完整 |
| `stage0_5/evidence/` | **13** 个文件 | 完整 |
| `stage0_5/_isolated/logs/` | **16** 个 jsonl | 完整 |
| `requirements-stage05.lock` | 29 包（批次 003 已核） | 完整 |

**未执行**：`git worktree remove`、删除 venv、删除日志、删除 SQLite、清空证据、reset 隔离数据。

## 5. 用户未提交资料核查

- 主仓 `M docs/notes/v43_flask.log`：日志追加，非用户创作资料
- 27 项未跟踪文件**全部为历史对话/工程产出**，无用户手工创作文件被覆盖风险
- **未删除、未覆盖、未移动任何未跟踪文件**

## 6. 结论

| 检查项 | 结果 |
|---|---|
| Git 基线明确 | ✅ `main@83c2897` |
| 工作区状态清楚 | ✅ 1 项日志修改 + 27 项未跟踪，均已登记 |
| 服务状态清楚 | ✅ 无监听 |
| Worktree 清楚 | ✅ 4 个，全部保留 |
| 隔离环境完整 | ✅ venv/evidence/logs 齐全 |
| 未授权写入 | ✅ 无 |
| 保护文件 | ✅ 见 `PRE005_protection_check.md` |

**PRE-005-01 环境门禁：`PASS`**。可继续 PRE-005 后续核查。
