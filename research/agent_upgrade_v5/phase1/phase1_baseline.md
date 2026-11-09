# RE.0 V5.0 Phase 1.0 — 基线报告

| 项 | 内容 |
|---|---|
| 子阶段 | Phase 1.0：启动前保护与现状冻结 |
| 授权时间 | 2026-11-05 21:23 GMT+8 |
| 核查时间 | 2026-11-05 21:23 ~ 21:26 GMT+8 |
| 授权范围 | **只读基线核查 + 三份基线报告** |
| 工作区 | `D:\RE.0`（未创建分支、未创建 worktree） |
| **状态** | **`PHASE1_0_COMPLETED_WAITING_FOR_USER_REVIEW`** |
| 下一步 | **暂停，等待用户检查。未进入 Phase 1.1** |

## 0. 四类信息标记（本文件及另两份报告统一使用）

| 标记 | 含义 |
|---|---|
| `[本轮实测]` | 本次 Phase 1.0 只读命令的实际输出（文件读取、Git 只读、stat/枚举、netstat、ps） |
| `[V4.3.1 历史记录]` | 来自 V4.3.1 结项材料或阶段 0/复核轮报告，**不是本轮复测或重新执行** |
| `[未检查 / 无法确认]` | 受本次授权边界限制，本轮**未检查**，不猜测 |
| `[后续阶段待核实]` | 需在 Phase 1.1~1.4 各自的独立方案中核实 |

> 严格禁止把历史记录冒充本轮实测。凡涉及「测试通过」「分割成功」「服务可用」的表述，一律标注为历史记录或未检查。

---

## 1. 授权边界与本轮遵守情况

### 1.1 本次授权允许（逐条核对）

| # | 允许项 | 本轮执行 | 结论 |
|---|---|---|---|
| 1 | Git HEAD、分支和工作区状态检查 | `rev-parse` / `branch` / `status` / `log` / `diff` / `stash list` / `tag -l` / `remote -v` / `ls-files` | ✅ |
| 2 | 已修改文件、未跟踪文件登记 | 逐文件 stat + sha256（文本文件），见 `phase1_workspace_inventory.md` | ✅ |
| 3 | 服务端口和进程只读检查 | `netstat -ano` + `ps -W`，未做 HTTP 探活（见 §4.3） | ✅ |
| 4 | 数据库、JSONL、output 目录位置及文件元信息 | 只读 `ls -la` / `find` 枚举；**未打开数据库、未读 JSONL 内容、未创建备份** | ✅ |
| 5 | V4 回归保护清单整理 | 见 `phase1_regression_checklist.md` | ✅ |
| 6 | 生成三份 Phase 1.0 基线报告 | 本文件 + 另两份，均新建于 `research/agent_upgrade_v5/phase1/` | ✅ |

### 1.2 本次明确不授权（逐条核对，全部未发生）

| # | 禁止项 | 本轮 |
|---|---|---|
| 1 | 修改任何代码 | ❌ 未发生 |
| 2 | 修改现有配置 | ❌ 未发生 |
| 3 | 安装或更新依赖 | ❌ 未发生 |
| 4 | 创建、迁移或修改数据库 | ❌ 未发生（含 WAL/SHM 未产生） |
| 5 | 执行真实分割 | ❌ 未发生 |
| 6 | 启动、停止或重启任何服务 | ❌ 未发生 |
| 7 | 修改现有文件 | ❌ 未发生（含 `docs/notes/v43_flask.log`、8 个既有未跟踪文件、phase0 五份报告） |
| 8 | 清理日志、缓存或未跟踪文件 | ❌ 未发生 |
| 9 | 创建 Git 分支或 worktree | ❌ 未发生；当前仍为 `main` |
| 10 | stash / commit / reset / checkout / clean | ❌ 未发生 |

**唯一写操作**：新建目录 `research/agent_upgrade_v5/phase1/` 及其中三份报告文件（授权第 6 项的必要前提）。未修改任何既有文件。

---

## 2. `[本轮实测]` Git 基线

| 项目 | 本轮实测值 |
|---|---|
| `git rev-parse HEAD` | `9eda6dc56bc031f99a80a33514e5631cd969228f` |
| 当前分支 | `main`（`git branch --show-current`） |
| 本地分支 | 仅 `main`；远程跟踪 `remotes/origin/main` |
| `git log -1` | `2026-11-05 13:39:05 +0800` / `suian445` / `docs: V4.3.1 正式结项报告` |
| 最近 6 次提交 | `9eda6dc` → `fafad56` → `5def934` → `b652b8b` → `b0e629b` → `a027b99` |
| `git stash list` | **空** |
| `git tag -l` | **空**（尚无 `v4.3.1-baseline` 之类 tag） |
| `git remote -v` | `origin https://github.com/suian445/RE.0.git`（fetch / push） |
| `git ls-files` 计数 | 310 个受版本控制文件 |
| `git diff --stat` | `docs/notes/v43_flask.log`：1 file changed, 94 insertions(+) |
| `git diff --name-status` | `M docs/notes/v43_flask.log`（唯一已修改的受控文件） |
| `git status --short --untracked-files=all` 行数 | **14 行** = 1 个 `M` + 13 个 `??` |

**结论**：HEAD 与 V4 稳定基线 `9eda6dc...` 完全一致，未产生新提交；工作区既有的 1 个修改与 13 个未跟踪文件全部原样保留。分支/Tag/Stash 均未变动。

> `[V4.3.1 历史记录]` `research/agent_upgrade_v431/final_report.md:26` 宣告「V4 正式结项」，`:220` 声明「后续开发以 V5.0 Agent-first 总体架构方案为准」。`[阶段 0 历史记录]` `research/agent_upgrade_v5/phase0/phase0_review_report.md` 最终结论为 `PHASE0_ACCEPTED_WITH_WARNINGS`。

---

## 3. `[本轮实测]` 工作区状态分解

| 类别 | 数量 | 说明 |
|---|---:|---|
| 已修改的受控文件 | **1** | `docs/notes/v43_flask.log`（94 行新增，内容为 Flask 启动日志；19504 字节，mtime `2026-11-05 08:19:49`） |
| Q1/Q2 要求「原样保留」的既有未跟踪文件 | **8** | 7 个 `docs/notes/v431_*.log` + 1 个 `.workbuddy/memory/2026-11-05.md` |
| 阶段 0 产出的未跟踪报告 | **5** | `research/agent_upgrade_v5/phase0/*.md`（4 份审计 + 1 份复核报告） |
| 本轮 Phase 1.0 新增（报告生成后） | **3** | `research/agent_upgrade_v5/phase1/*.md` |
| **合计未跟踪（核查时 / 报告生成后）** | **13 / 16** | 核查时为 13；三份报告写入后为 16 |

**与前两轮记录对比**（时间线，`[阶段 0 历史记录]`）：

| 时点 | status 行数 | 构成 |
|---|---:|---|
| 第一轮审计开始 20:28 | 9 | 1 `M` + 8 个既有未跟踪 |
| 复核轮收尾 21:11 | 14 | 1 `M` + 8 个既有未跟踪 + 5 份 phase0 报告 |
| **本轮核查 21:23** | **14** | 与复核轮收尾**完全一致** |
| 本轮收尾（三份报告写入后） | 17 | + 3 份 phase1 报告 |

本轮核查时与复核轮收尾**无任何差异**；`M` 与 8 个遗留文件的数量、路径、大小、mtime、sha256 全部一致（收尾二次校验 14 个文件 `changed = 0`），**无新增代码修改、无文件丢失、无清理行为**。逐文件清单（含大小、mtime、sha256）见 `phase1_workspace_inventory.md`。

> `[未检查 / 无法确认]` `docs/notes/v43_flask.log` 的 94 行是否仍被 8000 端口服务追加写入 —— 本轮只做 `git diff` 与 stat，未做持续观测；文件 mtime 为 08:19:49，早于 8000 端口进程启动时间（20:54），但本轮不做因果判断。

---

## 4. `[本轮实测]` 服务端口与进程

### 4.1 关注端口

| 端口 | 绑定地址 | 状态 | PID | 处置 |
|---|---|---|---|---|
| **8000** | `0.0.0.0:8000` | LISTENING | **12256** | 只检查，未停止/未重启/未修改 |
| **8010** | `127.0.0.1:8010` | LISTENING | **32072** | 只检查，未停止/未重启/未修改 |
| 8020 / 8021 / 8022 | — | 无监听 | — | 8021 曾出现在 V4.3.1 历史日志名中，本轮无监听 |

### 4.2 关联 Python 进程（`ps -W` 摘录）

| WINPID | STIME | 进程路径 | 备注 |
|---|---|---|---|
| 12256 | 20:54:23 | `C:\Users\岁安\AppData\Local\Programs\Python\Python311\python.exe` | 对应 8000 监听 |
| 32072 | 20:54:29 | `C:\Users\岁安\AppData\Local\Programs\Python\Python311\python.exe` | 对应 8010 监听 |
| 21256 | 20:54:23 | `D:\RE.0\.venv\Scripts\python.exe` | 关联 venv 进程 |
| 10616 | 20:54:29 | `D:\RE.0_vlm_spike\.venv\Scripts\python.exe` | 关联 VLM venv 进程 |

以上进程**均在本轮授权时间（21:23）之前启动**，属既有状态；本轮未启动、未连接、未交互、未停止任何进程。其余监听端口（135/445/5040/7897/11434 等）为系统或 IDE/工具链进程，与 RE.0 无关，仅登记不处置。

### 4.3 有意未执行的检查

| 未执行项 | 原因 |
|---|---|
| 对 `http://localhost:8000` / `8010` 做 HTTP 探活 | 会触发既有服务处理请求，可能向 `docs/notes/v43_flask.log` 或其他日志追加写入，与「不修改现有文件 / 不重启服务」冲突。端口与进程层面已足以完成登记 |
| 打开 `output/agent/agent_context.db`（即使 `mode=ro`） | 授权明确「不打开数据库、不执行 SQL、不修改 WAL/SHM」；且 8000 服务可能持有该库。仅做元信息登记 |
| 读取 `output/agent/tasks.jsonl` 内容 / 统计有效任务数 | 授权限定为「路径、文件大小、修改时间等元信息」；内容核查属 Phase 1.1 |
| 创建备份（`research/agent_upgrade_v5/phase1/backups/`） | 明确不授权；且 Q3 要求 Phase 1.1 用 SQLite Backup API 生成 WAL 一致性快照 |

---

## 5. `[本轮实测]` 数据库、JSONL 与 output 目录元信息

### 5.1 关键运行时文件

| 路径 | 大小（字节） | mtime | 本轮动作 |
|---|---:|---|---|
| `output/agent/agent_context.db` | 483328 | 2026-11-05 13:35 | 仅 stat；**未打开、未 SQL、未备份** |
| `output/agent/tasks.jsonl` | 48167 | 2026-11-05 13:35 | 仅 stat；**未读内容** |
| `output/_agent/audit.jsonl` | 213578 | 2026-11-05 13:35 | 仅 stat；**未读内容** |
| `output/agent/plans/` | 198 个文件 | 目录 mtime 13:35 | 只读枚举 |

- `output/agent/agent_context.db-wal`：**不存在**
- `output/agent/agent_context.db-shm`：**不存在**
- `[未检查 / 无法确认]` 数据库内表结构、行数、任务状态分布、与 JSONL 的 ID/状态冲突 —— 本轮全部未检查，列入 Phase 1.1。

### 5.2 output 目录统计（只读枚举，未打开任何文件）

| 项 | 数值 |
|---|---:|
| 顶层子目录数 | 68 |
| 文件总数 | 2994 |
| `*.png` | 1300 |
| `*.stl` | 678 |
| `*.glb` | 677 |
| `*.json` | 312 |
| `*.zip` | 20 |
| `*.db` | 1 |
| `*.jsonl` | 2 |

### 5.3 历史产物保护现状

- `[本轮实测]` `output/00OMSZGW/manifest.json` 存在，3004 字节，mtime `2026-10-23 20:21`，**未被覆盖**。
- `[本轮实测]` `output/` 下存在 20+ 个 `<base>_v431_<timestamp>` 唯一输出目录（如 `00OMSZGW_v431_20261105_132922`），与 V4.3.1「唯一输出目录、不覆盖既有结果」的设计一致。
- `[V4.3.1 历史记录]` `final_report.md:100-104` 记录 `output/00OMSZGW` manifest mtime 仍为 2026-10-23、新结果全部写入唯一目录、未出现 18/28/38/48。

### 5.4 `.gitignore` 影响（本轮只读查看）

`output/` 与 `outputs/` 被忽略；`data/raw/`、`data/annotations/`、`data/processed/` 被忽略；`models/finetuned/*.pth` 与 `models/agent/*.pth` 显式放行。

> **风险**：**全部运行时资产（数据库、JSONL、audit、2994 个产物文件）均不受 Git 版本控制保护**。它们不会出现在 `git status` 中，也不会随分支/tag 回滚。因此 Phase 1.0 的逐文件元信息登记与 Phase 1.1 的一致性备份是唯一保护手段，必须在动工前落实。

### 5.5 模型与数据资产（本轮只读 stat）

| 路径 | 大小 | mtime | 用途（历史） |
|---|---:|---|---|
| `models/finetuned/lower_unet_best.pth` | 22656223 | 2026-10-07 17:22 | 下颌分割权重 |
| `models/finetuned/upper_unet_best.pth` | 22656223 | 2026-10-17 18:18 | 上颌分割权重 |
| `models/agent/jaw_classifier_latest.pth` | 1162167 | 2026-10-23 19:01 | 判颌权重 |
| `models/agent/jaw_classifier_metrics.json` | 372 | 2026-10-23 19:05 | 判颌指标 |
| `data/` | 3819 个文件 | — | 训练/标注/预处理数据（多为忽略项） |

`[未检查 / 无法确认]` 权重文件完整性、可加载性、与 manifest 中记录的 sha256 是否一致 —— 本轮未打开权重、未做校验和。

---

## 6. 四类信息区分总表

| 类别 | 本轮覆盖内容 |
|---|---|
| **`[本轮实测]`** | HEAD/分支/tag/stash/remote/diff/status；14 个 status 条目逐文件大小+mtime+sha256；8000/8010 端口与 4 个 Python 进程；db/jsonl/audit/plans 元信息与 WAL/SHM 缺失；output 2994 文件统计；历史样本 manifest mtime；`.gitignore`；模型权重与 data 规模；空目录与 phase1 目录状态；关键源文件 mtime |
| **`[V4.3.1 历史记录]`** | 312/312 单测、HTTP 14/14、浏览器 10 步、重启恢复 PASS、并发专项 PASS；「V4 正式结项」声明；`output/00OMSZGW` 未被覆盖的结项结论；阶段 0 复核 `PHASE0_ACCEPTED_WITH_WARNINGS`；66 行 JSONL、24 路由、14 工具、25 模块、31 技术债等审计计数 |
| **`[未检查 / 无法确认]`** | 数据库内部结构与数据；JSONL 有效任务数/ID/状态冲突；WAL 一致性备份；服务 HTTP 可用性；权重文件可加载性；既有服务是否仍在写日志；`docs/notes/v43_flask.log` 后续是否变化 |
| **`[后续阶段待核实]`** | Phase 1.1：字段映射、历史差异报告、66 行有效性、幂等迁移、冲突规则（Q4）；Phase 1.2：全部 ToolRegistry 消费者兼容矩阵；Phase 1.3：真实分割样本/脱敏/独立目录/来源链（Q5）；Phase 1.4：4B 评测资源预算与样本方案（Q6）；隔离工作区创建方式（Q1） |

---

## 7. 本轮发现的风险

| ID | 风险 | 严重度 | 依据 | 建议归属 |
|---|---|---|---|---|
| R-01 | 运行时资产（db/JSONL/产物 2994 文件）不受 Git 保护，误改无法回滚 | **高** | `.gitignore` 忽略 `output/`；本轮实测 | Phase 1.1 前必须落实一致性备份 |
| R-02 | 8000/8010 既有服务在监听，后续测试若复用端口或数据库连接可能干扰既有状态 | 中 | 本轮 netstat/ps 实测 | Q2：优先独立端口；不停止既有服务 |
| R-03 | `M docs/notes/v43_flask.log` 与 13 个未跟踪文件使工作区不干净，阶段 1 的 commit hash 需显式说明 | 中 | `git status` / `diff --stat` | Q1/Q2：原样保留，隔离方案另行批准 |
| R-04 | 无 tag、无 stash，V4.3.1 基线目前仅靠 commit hash 定位 | 中 | `git tag -l` 为空 | 隔离工作区方案中考虑打 tag（需单独批准） |
| R-05 | 数据库内部状态、JSONL 有效任务数与冲突情况完全未核实，Phase 1.1 差异报告无基线数据 | 中 | 本轮按授权未打开 db | Phase 1.1 独立方案（Q3/Q4） |
| R-06 | 阶段 1 全部子阶段均需单独方案与批准，授权链较长，易出现误越界 | 中 | Q7 门禁决定 | 每个子阶段开工前显式确认授权 |
| R-07 | 三份 phase1 报告本身为未跟踪文件，同样不受 Git 保护 | 低 | 本轮 `git status` | 纳入后续提交/归档决策 |

---

## 8. 仍待用户决策 / 后续事项

1. **Q1 隔离工作区方案**：Phase 1.0 验收后单独提交（分支 / worktree / tag 的选择，以及 1 个 `M` + 13 个未跟踪文件的随迁方式），需用户批准后才执行。
2. **Q3 数据库备份方案**：Phase 1.1 用 SQLite Backup API 生成 WAL 一致性快照；备份路径建议 `research/agent_upgrade_v5/phase1/backups/`；需记录备份前后大小/时间/校验信息并验证可读取性。
3. **Q4 冲突解决规则**：66 行 JSONL 中有效任务数、与 SQLite 相同 ID 的状态冲突处理、无效记录隔离方式、幂等迁移键、统一查询接口 —— 必须写入 Phase 1.1 方案并经确认。
4. **Q5 真实分割方案**：测试样本与脱敏、权重与加载方式、执行命令、独立输出目录、DB 写入范围、预计产物、失败清理、Artifact 来源链验证 —— Phase 1.3 单独批准。
5. **Q6 4B 评测方案**：资源预算、独立评测进程、固定样本集、显存/时延/原始输出记录 —— Phase 1.4 单独批准。
6. **Q7 门禁**：每个子阶段开工前单独提交实施方案并等待明确批准；前一子阶段通过不自动授权下一子阶段。
7. **Q8 前端**：整个 Phase 1 对 `src/ui/teeth_viewer_web.html` 零改动（含 HTML/CSS/JS/deprecated 标记/布局/交互）。
8. **Q2 服务**：既有 8000/8010 服务保持运行、不停止；后续测试优先独立端口与独立测试目录。

---

## 9. 状态声明

```
PHASE1_0_COMPLETED_WAITING_FOR_USER_REVIEW
```

- 三份 Phase 1.0 报告已生成：`phase1_baseline.md`、`phase1_workspace_inventory.md`、`phase1_regression_checklist.md`。
- **未进入 Phase 1.1**：未做任务事实源统一、未做工具系统修改、未建 ArtifactStore、未做聊天入口兼容、未启动模型评测。
- **未运行任何测试**、未执行真实分割、未打开数据库、未创建备份、未启动/停止服务、未创建分支或 worktree、未修改任何既有文件。
- 完成即暂停，等待用户检查。
