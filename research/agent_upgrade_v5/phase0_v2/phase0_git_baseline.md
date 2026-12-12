# 操作 0-1｜Git 基线检查

**批次**：`V5-BATCH-20261106-001`　**时间**：2026-11-06 20:35 (GMT+8)　**性质**：只读

| 项目 | 结果 |
|---|---|
| Repository | `D:\RE.0`（Git Bash `/d/RE.0`） |
| Branch | `main` |
| HEAD | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`（`feat(v5-phase3): 旧UI新版本入口 + 聊天文件拖拽/选择`） |
| 最近 5 提交 | `83c2897` → `6dbaf14` → `c889202` → `ea19e4b` → `cfdd114` |
| Worktree | ① `D:/RE.0` @ `83c2897` [main]；② `D:/RE.0_v5_phase1_1` @ `dbfd555` [feature/v5-phase1.1-task-source]；③ `D:/RE.0_v5_phase1_2` @ `83c2897` [feature/v5-phase3-implementation] |
| Modified files | `docs/notes/v43_flask.log`（唯一已跟踪修改，属历史运行日志，判定为历史实验，**未清理、未覆盖**） |
| Untracked files | `.workbuddy/memory/2026-11-05.md`、`2026-11-06.md`；`docs/notes/v431_*.log`(7)、`v5_main_server.log`；`research/agent_upgrade_v5/` 下 `a0/`、`a1u3/`、`a1u3_contracts/`、`phase0/`、`phase1/`、`phase1_1/`、`phase1_1_2_summary_report.md`、`r0/`、`u0/`、`u1/`、`u2/`、`autonomous_execution_status.md` |
| Stash | `stash@{0}` = 2026-11-06 17:4x 合并前备份的 `run.py` venv-switch 改动（已被分支版覆盖，保留可回滚） |
| Protected files | `src/ui/teeth_viewer_web.html`、`src/inference/predictor.py`、`output/agent/tasks.jsonl`、`output/agent/agent_context.db`、`output/agent/plans/`、`output/_agent/audit.jsonl` |
| User data | `output/`（1300+ PNG / 678 STL / 677 GLB，历史文档口径未复核）、`data/`（annotations/processed/raw/splits 等）、`分割进展汇报.doc`、`组会报告_牙齿分割进展_*.docx`(2)、`~/Desktop/牙齿分割结果/`（导出目标，本批次未触碰） |
| 服务端口 | 8000 / 8021 本批次开始时均无 LISTENING；VLM 独立服务默认 8010（`RE0_VLM_PORT`），未探测 |
| 其他工作进程 | 本批次开始时未发现 RE.0 Flask 进程；前序会话 17:52 启动的 8000 服务已退出 |

## 启动与运行基线

- `run.py:74` `PORT = 8000`；`:200` `app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)`
- `run.py:75-79` 默认入口 `http://localhost:8000/v5/pages/workbench.html`，可由 `RE0_ENTRY_URL` 覆盖为 `/viewer`
- `run.py:26-71` 启动前依赖自检，缺依赖时 `os.execv` 切 `.venv`；`:172-187` 预加载 `get_model("lower"/"upper")`
- ⚠ 已知：以系统 `python run.py` 在后台非交互环境启动时，`os.execv` 切换会导致进程静默退出；应以 `D:\RE.0\.venv\Scripts\python.exe run.py` 直接启动（前序会话实测，登记于 `progress/risk_register.md`）

## 生产数据只读核验（本批次实测）

| 文件 | size | SHA-256 (前 12) | mtime | 与 R0 基线对比 |
|---|---|---|---|---|
| `output/agent/tasks.jsonl` | 48167 B | `38ea250927a5` | 2026-11-06 10:20:07 | ✅ 一致（66 行，GAP-D1 仍存在） |
| `output/agent/agent_context.db` | **503808 B** | **`46805f36c421`** | **2026-11-06 17:52:17** | ❌ **已变更**（R0 登记 `247fc0a7…` / 483328 B / 11-05 13:35:29） |
| `output/agent/plans/` | 198 个 `.json` | — | — | ✅ 与 R0「恢复 198」一致 |
| `src/ui/teeth_viewer_web.html` | 170454 B | `c223d521f649` | 2026-11-06 17:50:17 | 含用户授权的 V5 按钮（+25 行，4503 行） |
| `src/inference/predictor.py` | 97803 B | `f8d6fd2997c1` | 2026-10-17 18:25:44 | ✅ 未变 |

### `agent_context.db` 变更性质（immutable 只读查询，不产生 WAL/SHM）

| 表 | 行数 |
|---|---|
| `chat_messages` | **0**（V5 Phase 3 新增空表） |
| `conversations` | 35 |
| `files` | 98 |
| `task_events` | 454 |
| `tasks` | **38** |
| `sqlite_sequence` | 1 |

**判定**：`tasks` = 38 与 `R0_data_integrity_report.md:15` 登记的「38 tasks（COMPLETED 20 / WAITING_FOR_CONFIRMATION 12 / INTERRUPTED 3 / FAILED 3）」**完全一致，业务数据无丢失、无新增任务**。文件增大 20480 B 与新建 `chat_messages` 表及 3 个索引的页分配吻合；mtime `17:52:17` 与前序会话重启服务时间精确对应。最可能成因：`TaskService.__init__` → `_recover_stale()`（`service.py:44`）与 `ChatStore.__init__` → `executescript(_CHAT_SCHEMA)`（`store.py:402-406`）在服务启动时执行 schema 初始化。

**结论**：属于**代码启动副作用导致的 schema 写入**，非数据删除/篡改；但「生产 DB 零改动」的既有声明已不成立，**如实登记为 P0-R1 风险**，不掩盖、不回写。写入者/内容需备份对比才能最终确证，标 UNKNOWN。

## 未知项

1. `agent_context.db` 变更的完整写入内容/写入者（只读 immutable 查询无法给出页级 diff）→ UNKNOWN
2. `docs/notes/v43_flask.log` 的修改内容归属（用户工作 / 历史实验）未逐行比对 → UNKNOWN
3. `D:\RE.0_v5_phase1_1` worktree 是否有其他 Agent 正在使用 → UNKNOWN
4. `git ls-files` 总数未在本次复跑（历史文档记 310 文件 / 162 py）→ UNKNOWN
