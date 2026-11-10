# PHASE 0 — Git 现场与工作区保护记录

> 任务：RE0-V5-UI-FINALIZATION-002
> 时间：2026-11-10（本轮开始时刻现场快照）
> 原则：先保护、后审计、再修改；无法确认归属的文件只读。

---

## 1. 分支与提交核实

| 项 | 现场值 | 核实方式 |
|---|---|---|
| 当前分支 | `feature/v5-ui-morphicons-001` | `git branch --show-current` |
| HEAD | `8a37d9cf5443ce17dda0d5343fa2cca37bb433ff` | `git log -1` |
| HEAD 提交时间 | 2026-11-10 01:16:30 +0800 | `git log --format=%ci` |
| HEAD 标题 | `feat(ui): Morphicons 动态图标生产集成与全站验证（RE0-V5-UI-MORPHICONS-AUTONOMOUS-001）` | `git log -1 --format=%s` |
| `474b780` | 存在，`474b78034bc256517793da6c32facbfbc68b9116`，2026-11-10 00:24:19 | `git show --stat 474b780` |
| `474b780` 内容 | 491 文件现场快照（并行 Agent 未提交工作基线） | 提交说明 + `--stat` |
| `8a37d9c` 内容 | Morphicons vendor（9 文件）+ `morphicon.js` + `icons.js` + viewer/segment/agent_console/workbench 接线 + `.mico` 样式 + 00-09 报告与 13 张 evidence 截图 | `git show --stat 8a37d9c` |
| main | `ccbb13e`，未合并本分支 | `git branch -v` |

提交均真实存在，内容与上一轮报告描述一致。

## 2. Worktree 现场（15 个）

```
D:/RE.0                      8a37d9c [feature/v5-ui-morphicons-001]  ← 本任务工作区
D:/RE.0_b005_security        8f93292 [feature/b005-r02-security]
D:/RE.0_char002              7a6e7b7 [feature/char-auto-002]
D:/RE.0_char002_1            d84c90d [feature/char-auto-002-1]
D:/RE.0_character_migration  cdaf9ae [feature/character-system-migration]
D:/RE.0_imaging_migration    08f30b5 [feature/v5-imaging-migration]
D:/RE.0_m4a_baseline         8f9320c (detached HEAD)
D:/RE.0_p3_channel           17b11dd [feature/p3-pet-jsonl]
D:/RE.0_ui_v2                755c84e [feature/ui-glass-v2]
D:/RE.0_v5_impl              6732625 [feature/v5-r3-impl]
D:/RE.0_v5_integration       5d4fa76 [feature/v5-integration]
D:/RE.0_v5_phase1_1          dbfd555 [feature/v5-phase1.1-task-source]
D:/RE.0_v5_phase1_2          83c2897 [feature/v5-phase3-implementation]
D:/RE.0_v5_stage05_langgraph 83c2897 [feature/v5-stage0.5-langgraph]
D:/RE.0_visual001            f292b4d [feature/visual-001]
```

本任务只操作 `D:/RE.0`，不进入其他 worktree。

## 3. 未提交文件清单与归属判定

### 3.1 已跟踪修改（20 项）

| 文件 | 归属判定 | 依据 |
|---|---|---|
| `src/ui/v5/css/app.css` | **并行 Agent（高彩批次）** | 仅新增 overview/ov-agent/btn-summary 样式；与 `overview.html` 同批 |
| `src/ui/v5/js/charts.js` | **并行 Agent** | 仅新增零值不画柱一行；与高彩批次同批 |
| `src/server/v5_agent_api.py` | **并行 Agent** | 仅 stats.daily.failed 聚合；不改既有端点 |
| `run.py` | **并行 Agent** | 默认入口切 overview；含一处尾随空格 |
| `docs/frontend_rebuild/ui_design_spec.md` | **并行 Agent** | 高彩模式规范补充 |
| `docs/frontend_rebuild/page_completion.md` | **并行 Agent** | §5 高彩批次记录 |
| `docs/frontend_rebuild/screenshots/*.png`（3 修改） | **并行 Agent** | 高彩版截图 |
| `research/ui_morphicons/playground/stress.html` | **Morphicons 研究线** | 3 行 import 路径修复，非生产 |
| `docs/notes/v43_flask.log` | **历史日志** | 非 UI，只读 |
| `src/ui/v5/index.html` | **上一轮 UI 收尾（本单位）** | 高彩入口重做 |
| `src/ui/v5/js/agent_console.js` | **上一轮 UI 收尾（本单位）** | 附件移除按钮 SVG 化 |
| `src/ui/v5/js/shell.js` | **上一轮 UI 收尾（本单位）** | 浮层关闭 SVG + 面包屑根链接 |
| `src/ui/v5/pages/artifacts.html` | **上一轮 UI 收尾（本单位）** | 真实统计卡 |
| `src/ui/v5/pages/settings.html` | **上一轮 UI 收尾（本单位）** | 真实统计卡 + 入口行 |
| `src/ui/v5/pages/cases.html` | **上一轮 UI 收尾（本单位）** | 死选择器清理 |
| `src/ui/v5/pages/segment.html` | **上一轮 UI 收尾（本单位）** | 移除按钮 SVG |
| `src/ui/v5/pages/tasks.html` | **上一轮 UI 收尾（本单位）** | 步骤图标 SVG |
| `src/ui/v5/pages/workbench.html` | **上一轮 UI 收尾（本单位）** | 步骤图标 SVG |

### 3.2 未跟踪文件（与 UI 相关）

| 文件 | 归属判定 | 说明 |
|---|---|---|
| `src/ui/v5/pages/overview.html` | **并行 Agent 新建 + 上一轮增量修改** | 高彩总览页；上一轮加入骨架屏/SVG/失败兜底 |
| `docs/ui/V5_UI_FULL_ACCEPTANCE_REPORT.md` | **上一轮交付物** | 本轮审计对象 |
| `docs/ui/morphicons/FINAL_REPORT.md` 等 4 份 | **Morphicons 研究线** | 只读 |
| `docs/frontend_rebuild/screenshots/ui_overview_colorful.png` | **并行 Agent** | 只读 |
| `.workbuddy/memory/*.md`、`docs/notes/*.log`、`.zcode/` | **历史/工具产物** | 只读，不纳入本轮 |

## 4. 活跃 Agent 态势判断

- 并行 Agent 最后写入时间集中在 `2026-11-10 00:24–00:37`。
- `run.py`（08:27）与 `research/ui_morphicons/playground/stress.html`（08:35）在本轮开始前已存在，内容与上一轮 diff 一致，非新写入。
- 本轮开始时未观察到 09:40 之后的新写入；判断并行 Agent 当前**无活跃写入**，但仍按“可能恢复活动”处理：只做增量、小 diff、逐文件复核。

## 5. 保护规则（本轮强制）

1. 禁止 `git checkout .`、`git reset --hard`、`git clean`、`git restore .`、批量回滚。
2. 禁止覆盖 `app.css`、`charts.js`、`overview.html`、`run.py`、`v5_agent_api.py`、`ui_design_spec.md`、`page_completion.md`、截图、研究目录。
3. 混合文件（`overview.html`、`shell.js`、`settings.html`、`agent_console.js`）修改前必须先 `git diff`/哈希比对，修改后复核只增加本轮 hunk。
4. 删除文件需先完成全仓引用检索；无法确认依赖则保留。
5. 本轮修改仅限：普通前端 UI（`src/ui/v5/**`）、本轮新增文档（`docs/ui/finalization/**`、`V5_UI_FINALIZATION_REPORT.md`、checklist）、必要的 UI 测试。
6. 不修改：医学分割算法、QC 核心规则/阈值、授权内核、任务状态机、数据库迁移、历史数据。
7. 不 `git add` 其他 Agent 文件；不合并 main；不 push；不部署。

## 6. 基线哈希清单（本轮修改前）

用于任务结束时判定“哪些变化属于本轮”。SHA256：

```
M docs/frontend_rebuild/page_completion.md CC609487E0A0053B679A21A74F880DE5A0449275F01091EEA7680F40EC5D920B 10019 2026-11-10T00:32:22
M docs/frontend_rebuild/screenshots/ui_cases_colorful.png 1BE6B39C21F4A10514C0F2A40789A676951497C666FABDEE62B7E5000F3ADD9E 677025 2026-11-10T00:31:57
M docs/frontend_rebuild/screenshots/ui_tasks_colorful.png 9419756842F834B015CF6CFCC1A13E6683395B8FB897795267613A6A5B5E36EE 644271 2026-11-10T00:31:40
M docs/frontend_rebuild/screenshots/ui_workbench_colorful.png 42D2BDDDFEA632E09A06C403091C9C3F3C339748687C665FD312C017D1414FB5 794018 2026-11-10T00:31:17
M docs/frontend_rebuild/ui_design_spec.md 0B3848127DF6BF1E270E84C5567700A9B36050E2CEB060FB776230D486103E51 11575 2026-11-10T00:28:16
M docs/notes/v43_flask.log 616B2401718D14A26ACED1FE1B9D1DB8D5B1C901447FE9B21E01B9665CE771F3 19504 2026-11-05T08:19:49
M research/ui_morphicons/playground/stress.html 9CD3143EDB46B7FD4326148A7E0583891037CF48EC9DC81723482C7FB30807DE 6565 2026-11-10T08:35:16
M run.py 1C99AC7CAC081A80D39AF3FE44BFF9D16C5635C3F239661D1C1CF6698DC039A0 7902 2026-11-10T08:27:15
M src/server/v5_agent_api.py F5790832954605F0A4DE8523BA7A9650FBB06DC120D20DC65E096484BB538BED 26606 2026-11-10T00:26:04
M src/ui/v5/css/app.css FFB92FF79AFBA98A31ED8FF511BAFC1501B243320F1979B817C38FC29D40A825 54886 2026-11-10T00:24:18
M src/ui/v5/index.html 45ADDD5530E1033643C099751695AE7C420D5170B77BA0D18E84B3DEAF70A95A 7433 2026-11-10T09:15:36
M src/ui/v5/js/agent_console.js 3293AD2D7EBD7628A892697C7DE5AA48F30CA45EE5B9889AEDC5C12922ABE806 33324 2026-11-10T09:16:56
M src/ui/v5/js/charts.js 1E4A8EB2875F623896C122B239C5AD8D3A1DE9F9C1209704B5EABB8841FE8775 14172 2026-11-10T00:29:40
M src/ui/v5/js/shell.js AD666264F692882DFE7FEF30923B30428FC904D37B8E61B0E178559570C53079 7624 2026-11-10T09:39:16
M src/ui/v5/pages/artifacts.html CF036829980A21FCA06D01A4725A8DCCF6E9D167D72977274BAF548196163C08 12374 2026-11-10T09:16:06
M src/ui/v5/pages/cases.html D041277DAB70413BD8F48221AAF0B03575F806C3A92CDBAF1713C57A44762C9F 15599 2026-11-10T09:17:46
M src/ui/v5/pages/segment.html 93473AB3773A8CB2E9D7D9A343226AF3A9A47942935CA2FB7F9A3092020AB220 9639 2026-11-10T09:16:55
M src/ui/v5/pages/settings.html 550561FA15D7A80ED55E87B2E29B9B4874F9AF763F62401FD87D279C42EF32FA 14284 2026-11-10T09:39:20
M src/ui/v5/pages/tasks.html 686BAB6F71FD1E2F0C022772A2A185298DFAE7266E149D1909EC78A2894F3CF3 17693 2026-11-10T09:16:58
M src/ui/v5/pages/workbench.html EF5C22B846CAE2995506C5C6BC5EA51A9487060003D9C6093AA5BF6F94159060 22339 2026-11-10T09:16:57
?? src/ui/v5/pages/overview.html 0021030111970B9DC40B552A312A4BAB9DF81BF2C55108794F8701F9312F0940 14202 2026-11-10T09:18:04
?? docs/ui/V5_UI_FULL_ACCEPTANCE_REPORT.md EEA7EC345D4D307F58AA418F7FFBC1C8983A0C39E2B18D80FC867CDED888AAE5 12173 2026-11-10T09:40:03
```

## 7. 本轮允许的写入清单（初始）

| 路径 | 用途 | 备注 |
|---|---|---|
| `docs/ui/finalization/PHASE0_WORKTREE_PROTECTION.md` | 本文件 | 新增 |
| `docs/ui/finalization/PHASE1_DELIVERY_AUDIT.md` | 交付审计 | 新增 |
| `docs/ui/finalization/PHASE2_QC_ROOT_CAUSE_REPORT.md` | QC 根因 | 新增 |
| `docs/ui/finalization/QC_WARNING_CLASSIFICATION.csv` | 分类明细 | 新增 |
| `docs/ui/finalization/PHASE3_BROWSER_RESPONSIVE_REPORT.md` | 兼容性 | 新增 |
| `docs/ui/finalization/PHASE4_UI_CLEANUP_REPORT.md` | 遗留收敛 | 新增 |
| `docs/ui/finalization/PHASE5_REGRESSION_REPORT.md` | 回归 | 新增 |
| `docs/ui/V5_UI_FINALIZATION_REPORT.md` | 最终裁定 | 新增 |
| `docs/ui/V5_UI_FINAL_ACCEPTANCE_CHECKLIST.md` | 验收清单 | 新增 |
| `src/ui/v5/**` 中明确缺陷 | 仅小 diff UI 修复 | 修改前后复核哈希/差异 |
| `tests/**` | 新增守卫或修复本轮失败 | 不降低既有断言 |

## 8. 结束时的保护校验

任务结束前必须重新计算第 6 节全部哈希：
- 未修改文件哈希必须与本文件一致；
- 本轮修改文件必须记录在最终报告；
- 任何“其他 Agent 文件”若哈希变化且非本轮所为，立即停止并对齐。
