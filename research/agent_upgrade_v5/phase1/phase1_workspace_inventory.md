# RE.0 V5.0 Phase 1.0 — 工作区清单（Workspace Inventory）

| 项 | 内容 |
|---|---|
| 子阶段 | Phase 1.0：启动前保护与现状冻结 |
| 核查时间 | 2026-11-05 21:23 ~ 21:26 GMT+8 |
| 方法 | 只读：`git status/diff/ls-files`、`stat`、文本文件 `sha256`、`ls -la`、`find` 枚举、`netstat -ano`、`ps -W` |
| 状态 | `PHASE1_0_COMPLETED_WAITING_FOR_USER_REVIEW` |

**四类信息标记**（与另两份报告一致）：`[本轮实测]` / `[V4.3.1 历史记录]` / `[未检查 / 无法确认]` / `[后续阶段待核实]`。本文件所有表格数据除明确标注外均为 `[本轮实测]`。

---

## 1. 逐文件登记（核查时 `git status --short --untracked-files=all` = 14 行）

### 1.1 已修改的受版本控制文件（1 个）

| 路径 | 状态 | 字节 | mtime | sha256 | 处置约束 |
|---|---|---:|---|---|---|
| `docs/notes/v43_flask.log` | `M`（94 行新增） | 19504 | 2026-11-05 08:19:49 | `616b2401718d14a26aced1fe1b9d1db8d5b1c901447fe9b21e01b9665ce771f3` | **原样保留**（Q1/Q2）。禁止提交、忽略、删除、移动、stash、checkout |

`[本轮实测]` `git diff --name-status` 仅此一项；`git diff --stat` = 94 insertions；`git diff` 头部显示内容为 Flask 服务启动日志（「牙齿分割服务器 / 项目根目录 d:\RE.0 / 查看器地址 http://localhost:8000/viewer」）。`wc -l` = 94 行，与 diff 一致。

> `[V4.3.1 历史记录]` `research/agent_upgrade_v431/final_report.md:199` 明确记录「用户原有 `docs/notes/v43_flask.log` 未被提交或覆盖」。本轮核实该状态仍保持。

### 1.2 Q1/Q2 明确要求原样保留的既有未跟踪文件（8 个）

| # | 路径 | 字节 | mtime | sha256 | 来源判断 |
|---:|---|---:|---|---|---|
| 1 | `.workbuddy/memory/2026-11-05.md` | 4009 | 2026-11-05 13:39:32 | `4e78861c4ec541dea59fce5b2ce8a783ea6ec7701b10a53bfa4c361fd43792ee` | 工作区记忆文件 |
| 2 | `docs/notes/v431_final_server.log` | 390657 | 2026-11-05 13:26:37 | `a2168fa1c64a2de5a1564083c6c188d2e6ecf6b225bdfedc8da35c2ad9110489` | V4.3.1 服务日志 |
| 3 | `docs/notes/v431_final_server2.log` | 39422 | 2026-11-05 13:35:04 | `0591e304956f4048cefbc2db32b9f3af086c6bf9883801eb3cdb23e037e0e449` | V4.3.1 服务日志 |
| 4 | `docs/notes/v431_final_test_run.log` | 900 | 2026-11-05 13:06:47 | `7ac68187cfbf6bd4bfbfd8986de68524c8baaef6ab87bd81ab91d206f173c724` | V4.3.1 测试日志 |
| 5 | `docs/notes/v431_final_test_run2.log` | 900 | 2026-11-05 13:30:58 | `58a85a81a2a6b53e05319e91579615077ed1e6517387cc1258ae20e9004cf885` | V4.3.1 测试日志 |
| 6 | `docs/notes/v431_restart_server.log` | 18745 | 2026-11-05 13:05:53 | `f3cf874e2d77d181cd73228ba6b550b370584feefc07c05475622fcfd65107e5` | V4.3.1 重启恢复日志 |
| 7 | `docs/notes/v431_server.log` | 19103 | 2026-11-05 12:30:09 | `eacd3f7c5dc0fce68ef3dc1863b803e601a3eab477ffe9605dd80c1207102c95` | V4.3.1 服务日志 |
| 8 | `docs/notes/v431_server_8021.log` | 122861 | 2026-11-05 12:40:10 | `21123be1fafb4643af2818535379b0c66e2a5bbdc6fee09523556bc5deb65643` | V4.3.1 服务日志（8021 端口，本轮 8021 无监听） |

**处置约束（Q1/Q2）**：逐一登记、原样保留；不得 stash / commit / reset / checkout / clean；不得为了让工作区变干净而提交、忽略、删除或移动。sha256 供用户检查时核对「原样保留」是否成立。

### 1.3 阶段 0 产出的未跟踪报告（5 个）

| # | 路径 | 字节 | mtime | sha256 |
|---:|---|---:|---|---|
| 1 | `research/agent_upgrade_v5/phase0/phase0_review_report.md` | 46343 | 2026-11-05 21:11:36 | `a3db51b688073317773ed12e0120452c725c6e130db95883aee2b1e09c0e27a3` |
| 2 | `research/agent_upgrade_v5/phase0/v4_module_inventory.md` | 26077 | 2026-11-05 21:00:17 | `3041640b860e2382247f52a9ad155ab08908065532a1e3456c997c266d92cce5` |
| 3 | `research/agent_upgrade_v5/phase0/v5_architecture_audit.md` | 24857 | 2026-11-05 20:58:59 | `0c50251dacdd5082f5cbb5a65bc111cb91b47960c38dec930357de9d1b4bd5b8` |
| 4 | `research/agent_upgrade_v5/phase0/v5_migration_map.md` | 21377 | 2026-11-05 21:02:45 | `eaf98383f3379a5d35ad36a64c78a1cf704b3ace596f68e4766cf141aed1eef0` |
| 5 | `research/agent_upgrade_v5/phase0/v5_technical_debt.md` | 20962 | 2026-11-05 21:05:21 | `f34e985299c6c616a4c895f6d693c4fd8bac60e7c8f97e0ea2b37f84af430295` |

`[V4.3.1 历史记录 → 阶段 0]` 这五份是阶段 0 审计与二次复核的交付物，最终结论 `PHASE0_ACCEPTED_WITH_WARNINGS`（`phase0_review_report.md:366`）。本轮**未修改**其中任何一份。

### 1.4 本轮 Phase 1.0 新增（3 个）

| # | 路径 | 说明 |
|---:|---|---|
| 1 | `research/agent_upgrade_v5/phase1/phase1_baseline.md` | 本文件集主报告 |
| 2 | `research/agent_upgrade_v5/phase1/phase1_workspace_inventory.md` | 本文件 |
| 3 | `research/agent_upgrade_v5/phase1/phase1_regression_checklist.md` | 回归保护清单 |

目录 `research/agent_upgrade_v5/phase1/` 在核查时**不存在**，为生成授权的三份报告而新建。**未创建** `backups/` 目录（Q3：备份属 Phase 1.1，本轮不授权）。

> **报告生成后的工作区预期**：`git status --short --untracked-files=all` 将由 14 行变为 **17 行** = 1 个 `M` + 13 个既有/阶段 0 未跟踪 + 3 个 phase1 报告。收尾复核结果见 `phase1_baseline.md` §2 与本文件 §8。

---

## 2. 运行时资产清单（元信息，未打开内容）

| 类别 | 路径 | 大小/数量 | mtime | 本轮动作 |
|---|---|---:|---|---|
| 任务数据库 | `output/agent/agent_context.db` | 483328 B | 2026-11-05 13:35 | 仅 stat，**未打开/未 SQL/未备份** |
| WAL | `output/agent/agent_context.db-wal` | **不存在** | — | 只读存在性检查 |
| SHM | `output/agent/agent_context.db-shm` | **不存在** | — | 只读存在性检查 |
| JSONL 历史任务 | `output/agent/tasks.jsonl` | 48167 B | 2026-11-05 13:35 | 仅 stat，**未读内容** |
| 工具调用审计 | `output/_agent/audit.jsonl` | 213578 B | 2026-11-05 13:35 | 仅 stat，**未读内容** |
| 计划快照 | `output/agent/plans/` | 198 个文件 | 目录 13:35 | 只读枚举 |
| 产物根目录 | `output/` | 2994 文件 / 68 顶层子目录 | — | 只读枚举 |
| 产物类型 | `*.png / *.stl / *.glb / *.json / *.zip` | 1300 / 678 / 677 / 312 / 20 | — | 只读枚举 |
| 历史样本（保护证据） | `output/00OMSZGW/manifest.json` | 3004 B | **2026-10-23 20:21** | 仅 stat，确认未被覆盖 |
| 唯一输出目录样本 | `output/*_v431_<timestamp>/` | 20+ 个 | 2026-11-05 00:39~13:29 | 只读枚举 |

`[未检查 / 无法确认]` 数据库表结构与行数、`tasks.jsonl` 有效任务数（阶段 0 复核记录为 **66 行**，属 `[V4.3.1 历史记录 / 阶段 0]`，本轮未复核）、`audit.jsonl` 记录内容、产物完整性、manifest 内部字段一致性。

> **重要（Q3/Q4 前置）**：用户要求「先核实已知的 66 条 JSONL 记录实际包含多少有效任务」——该核查需要读取 JSONL 内容与 SQLite 数据，属 **Phase 1.1 独立方案**，本轮授权明确不包含。本轮只提供文件元信息基线。

---

## 3. 模型权重与数据资产

| 路径 | 字节 | mtime | 版本控制状态 |
|---|---:|---|---|
| `models/finetuned/lower_unet_best.pth` | 22656223 | 2026-10-07 17:22 | 受控（`.gitignore` 显式放行） |
| `models/finetuned/upper_unet_best.pth` | 22656223 | 2026-10-17 18:18 | 受控 |
| `models/agent/jaw_classifier_latest.pth` | 1162167 | 2026-10-23 19:01 | 受控 |
| `models/agent/jaw_classifier_metrics.json` | 372 | 2026-10-23 19:05 | 未跟踪但未被忽略 |
| `data/` | 3819 文件 | — | 大部分被忽略（`data/raw/`、`annotations/`、`processed/`） |

`[未检查 / 无法确认]` 权重可加载性、文件完整性校验、与 `manifest.json` 中记录的模型 sha256 是否一致 —— 本轮未打开权重文件。

---

## 4. 服务与进程清单

| 端口 / PID | 绑定 | STIME | 进程路径 | 处置 |
|---|---|---|---|---|
| 8000 / 12256 | `0.0.0.0` | 20:54:23 | `C:\Users\岁安\AppData\Local\Programs\Python\Python311\python.exe` | 只检查，未停止/重启/修改 |
| 8010 / 32072 | `127.0.0.1` | 20:54:29 | 同上（系统 Python311） | 只检查，未停止/重启/修改 |
| — / 21256 | — | 20:54:23 | `D:\RE.0\.venv\Scripts\python.exe` | 关联 venv 进程，仅登记 |
| — / 10616 | — | 20:54:29 | `D:\RE.0_vlm_spike\.venv\Scripts\python.exe` | 关联 VLM venv 进程，仅登记 |
| 8021 / — | — | — | — | **本轮无监听**（仅存在同名历史日志） |

`[本轮实测]` 上述进程均早于授权时间 21:23 启动。`[未检查 / 无法确认]` 服务实际健康状态、响应内容、是否仍在写日志 —— 未做 HTTP 探活（避免触发既有服务写文件）。

---

## 5. 目录结构快照

| 路径 | 状态 | 说明 |
|---|---|---|
| `api/` | **空目录**（0 文件） | 阶段 0 审计结论：物理分层缺失，实际 API 在 `src/server/app.py` |
| `frontend/` | **空目录**（0 文件） | 实际前端在 `src/ui/teeth_viewer_web.html` |
| `configs/` | **空目录**（0 文件） | — |
| `src/server/app.py` | 55357 B / 1333 行 / mtime 13:02 | 24 个 `@app.route`（阶段 0 历史结论） |
| `src/ui/teeth_viewer_web.html` | 169243 B / 4478 行 / mtime 13:14 | **Q8：整个 Phase 1 零改动**；本轮 mtime 未变 |
| `src/agent/tools/registry.py` | 7056 B / mtime 08:40 | ToolRegistry（阶段 1.2 目标，本轮未动） |
| `src/agent/runtime/service.py` | 20486 B / mtime 13:28 | TaskService（本轮未动） |
| `src/agent/context/store.py` | 13618 B / mtime 13:27 | FileStore/TaskStore（本轮未动） |
| `src/agent/qc.py` | 10256 B / mtime 08:51 | QC（本轮未动） |
| `scripts/agent_pipeline.py` | 16714 B / mtime 08:43 | 专业版主链路（本轮未动） |
| `run.py` / `requirements.txt` | 6622 / 1108 B / mtime 08:47 | 启动与依赖清单（本轮未动） |
| `tests/test_*.py` | 34 个 | V4 回归基线用例（本轮**未运行**） |
| `evals/**/*.py` | 13 个 | 评测/专项脚本（本轮**未运行**） |
| `evals/v431_stage_e2e/` | `concurrency_check.py` / `http_e2e.py` / `restart_recovery.py` | V4.3.1 专项（本轮**未运行**） |
| `research/agent_upgrade_v5/phase0/` | 5 份报告 | 阶段 0 交付物，本轮未修改 |
| `research/agent_upgrade_v5/phase1/` | 本轮新建，3 份报告 | 授权范围内唯一新增 |

---

## 6. `.gitignore` 影响分析（本轮只读查看）

```
output/            → 忽略
outputs/           → 忽略
data/raw/ etc.     → 忽略
models/*           → 忽略（!models/finetuned/*.pth、!models/agent/*.pth 放行）
__pycache__/ 等   → 忽略
```

**登记结论**：
1. `output/` 下全部运行时资产（数据库、JSONL、audit、2994 个产物）**不受 Git 保护**，不会出现在 `git status`，不能靠分支/tag 回滚；
2. `docs/notes/*.log` **未被忽略**，故 7 个 v431 日志显示为未跟踪；
3. `.workbuddy/` **未被忽略**，故 memory 文件显示为未跟踪；
4. 三份 phase1 报告为未跟踪文件，同样不受 Git 保护。

> **保护含义**：Phase 1.1 动工前必须按 Q3 生成 WAL 一致性备份并记录校验信息，否则任何数据库误操作都不可回滚。

---

## 7. 与阶段 0 / 复核轮记录的差异

对比基准为**复核轮收尾（21:11）**记录；复核轮开始（20:46）时为 9 行（1 `M` + 8 个既有未跟踪）。

| 项 | 复核轮收尾（21:11）记录 | 本轮（21:23）实测 | 差异判定 |
|---|---|---|---|
| HEAD | `9eda6dc...` | `9eda6dc...` | 无变化 |
| 分支 | `main`（未记录 tag/stash） | `main`，tag 空、stash 空 | 补充登记 |
| `M docs/notes/v43_flask.log` | 存在，94 insertions | 存在，94 insertions，sha256 已登记 | 无变化 |
| 既有未跟踪文件 | 8 个 | 8 个，路径/大小/mtime 逐一登记 | 无变化 |
| 阶段 0 报告 | 4 份 → 复核后 5 份 | 5 份 | 无变化 |
| 8000 / 8010 监听 | 已记录（PID 12256 / 32072） | 仍在，PID 一致 | 无变化；补充 STIME 20:54 |
| WAL/SHM | 未记录（当时未打开 db） | **明确不存在** | 补充登记（只读存在性检查） |
| `output/agent/plans/` | 未计数 | 198 个文件 | 补充登记 |
| `output/` 统计 | 1300 PNG / 678 STL / 677 GLB / 312 JSON | 一致 | 无变化 |
| `.gitignore` 中 output/ 被忽略 | 未记录 | 已登记 | 新增风险项 R-01 |

**结论**：工作区与复核轮记录一致，**无新增代码修改、无文件丢失、无清理行为**；本轮补充了 tag/stash、WAL/SHM、plans 计数、进程 STIME、`.gitignore` 影响等此前未登记的基线信息。

---

## 8. 本轮明确未执行的操作（零改动声明）

- 未修改、删除、移动、覆盖任何既有文件（含 1 个 `M`、8 个既有未跟踪、5 份 phase0 报告）；
- 未执行 `git add / commit / stash / reset / checkout / clean / branch / worktree / tag`；
- 未创建、迁移、修改数据库；未产生 WAL/SHM；未执行 SQL；未创建备份；
- 未读取 `tasks.jsonl` / `audit.jsonl` / `agent_context.db` 的内容；
- 未安装或更新依赖、未启动/停止/重启服务、未做 HTTP 探活；
- 未执行真实分割、未运行任何测试/评测、未启动模型推理；
- 未修改 `src/ui/teeth_viewer_web.html`（Q8）；
- 唯一写操作：新建 `research/agent_upgrade_v5/phase1/` 目录及其中三份报告。

`[后续阶段待核实]` 隔离工作区的创建方式（Q1）、数据库只读检查与一致性备份（Q3）、JSONL 有效任务与冲突核查（Q4）、真实分割样本与独立目录（Q5）、4B 评测资源预算（Q6）——均须在各自子阶段的独立方案中提交并获批。

**状态：`PHASE1_0_COMPLETED_WAITING_FOR_USER_REVIEW`。未进入 Phase 1.1。**
