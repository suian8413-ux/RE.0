# RE0-GITHUB-ARCHIVAL-001 GitHub 安全归档报告

**任务来源：** RE0-REPOSITORY-CLEANUP-AGENT-FUSION-AND-MISSING-TOOTH-001 第一阶段（§2）
**执行分支：** feature/re0-governance-001（本报告所在线）
**归档日期：** 2026-11-10
**远端：** https://github.com/suian445/RE.0.git（origin）

---

## 1. 归档前状态审计（§2.1）

### 1.1 分支与 worktree 布局

本仓库采用**一分支一 worktree 的多 Agent 并行开发模式**，共 15 个 worktree、16 个本地分支：

| Worktree | 分支 | HEAD | 工作区状态 |
|---|---|---|---|
| D:/RE.0（主） | feature/v5-ui-morphicons-001 | ae9e22e | **12 文件未提交**（归属见 §1.2） |
| D:/RE.0_b005_security | feature/b005-r02-security | 8f93292 | 干净 |
| D:/RE.0_char002 | feature/char-auto-002 | 7a6e7b7 | 干净 |
| D:/RE.0_char002_1 | feature/char-auto-002-1 | d84c90d | 干净 |
| D:/RE.0_character_migration | feature/character-system-migration | cdaf9ae | 干净 |
| D:/RE.0_imaging_migration | feature/v5-imaging-migration | 08f30b5 | 干净 |
| D:/RE.0_m4a_baseline | （detached） | 8f9320c | 未扫描（detached 基线） |
| D:/RE.0_p3_channel | feature/p3-pet-jsonl | 17b11dd | 干净 |
| D:/RE.0_ui_v2 | feature/ui-glass-v2 | 755c84e | 干净 |
| D:/RE.0_v5_impl | feature/v5-r3-impl | 6732625 | 干净 |
| D:/RE.0_v5_integration | feature/v5-integration | 5d4fa76 | **9 处未提交**（其他 Agent） |
| D:/RE.0_v5_phase1_1 | feature/v5-phase1.1-task-source | dbfd555 | 干净 |
| D:/RE.0_v5_phase1_2 | feature/v5-phase3-implementation | 83c2897 | 干净 |
| D:/RE.0_v5_stage05_langgraph | feature/v5-stage0.5-langgraph | 83c2897 | **3 处未提交**（其他 Agent） |
| D:/RE.0_visual001 | feature/visual-001 | f292b4d | 干净 |
| **D:/RE.0_governance（本线）** | feature/re0-governance-001 | ae9e22e（新建） | — |

另有 1 个 stash：`stash@{0}: On main: backup: run.py venv-switch`（未动）。

### 1.2 未提交改动归属（主 worktree，D:/RE.0）

依据协作 Agent 工作日志（`.workbuddy/memory/2026-11-10.md`）交叉确认：

| 文件 | 归属 | 内容 |
|---|---|---|
| `src/ui/v5/js/liquid_nav.js`、`liquid.css`、`shell.js`、`research/ui_morphicons/playground/stress.html` | WorkBuddy Agent（11-10） | 液态导航按用户指令重做为"导航/内容分离"方案（NavPillController），刻意保持未提交 |
| `tests/test_ui_credential_flow.mjs` | WorkBuddy Agent（11-10） | C16 用例 stub 修复，16/16 绿 |
| `docs/architecture/V5_architecture_plain.md`（未跟踪） | WorkBuddy Agent（11-10 21:44，22:05 修订） | V5 架构大白话说明 |
| `src/ui/v5/js/charts.js` | **另一个** Agent（WorkBuddy 日志明确"其他 AI 的改动一行未动"） | 未查明具体内容 |
| `docs/frontend_rebuild/*`（截图/文档）、`docs/notes/*.log`（9 个未跟踪日志） | 并行 UI 线产物 | 高彩批次截图、服务器日志 |
| `.workbuddy/`、`.zcode/`、`.screenshots/`（未跟踪） | Agent 工具私有目录 | 不应入库，移交瘦身阶段补 .gitignore |

**处置：全部原样保留，不提交、不还原、不覆盖。** 归档基线 = 已提交状态；未提交工作由归属 Agent 自行提交。

### 1.3 运行时状态

| 端口 | 状态 | 说明 |
|---|---|---|
| 8030 | Flask 存活（/api/health 404，路由名待查） | **两个进程同时配置监听 8030**：PID 59264（.venv）与 PID 14464（系统 Python311），均为 `create_app().run(port=8030)`。存在旧进程抢答隐患（历史记忆已记录同类问题），移交回归阶段前必须先甄别清理 |
| 8765 | node serve.mjs（WorkBuddy 静态服务） | 正常，UI 验证用 |
| 8123 | 不可达 | 用户主服务未启动 |
| 8000/8124/8125/8126 | 未监听 | 历史记忆中的旧 Flask 已不在 |

## 2. 敏感信息检查报告（§2.2 推送前置）

| 检查项 | 方法 | 结果 |
|---|---|---|
| 已知密钥格式（OpenAI sk-、GitHub ghp_/gho_、AWS AKIA、Slack xox） | `git grep -IinE` 全库正则 | **零命中** |
| .env / 凭据类文件 | `git ls-files` 过滤 | 无 .env 入库；命中 tokens.css 与 test_ui_credential_flow.mjs 为 CSS 变量名/测试文件，误报 |
| `.ssh/` 目录（仓库根存在） | `git ls-files` | **未跟踪**，且已在 .gitignore |
| 患者数据/医学影像（.dcm/.nii/raw） | `git ls-files` 过滤 | **零入库**；data/raw、data/annotations、data/processed、.runtime/ 均被 .gitignore 排除 |
| 患者标识 | data/splits 抽样 | 仅为匿名病例 ID（如 `4OPR2WF4`），无姓名/病历号 |
| 大文件 | 逐文件 du | 最大为有意入库的模型权重（upper/lower_unet_best.pth 各 ~22MB、jaw_classifier_latest.pth ~1.1MB，用户 2026-10-17 明确要求入库），远低于 GitHub 100MB 单文件限制 |
| UI 截图抽查 | 文件名+用途核对 | 均为 UI 证据截图（界面状态），无影像数据 |
| 会话报告 .docx（仓库根 2 份组会汇报） | 存在性核对 | 用户学术汇报，私有仓库可接受 |
| 仓库可见性 | 未认证 GitHub API → 404 | 判定为**私有仓库**（web 端直连受限，git 凭据可用），归档风险面可控 |

### .gitignore 边界评估

现有 .gitignore 已覆盖：数据目录（data/raw、annotations、processed、output/outputs、.runtime）、模型（仅放行 finetuned/agent 下 .pth）、Python 产物、IDE 目录。**缺口（移交瘦身阶段处理，不在归档提交中改动）：**
- `.workbuddy/`、`.zcode/`、`.screenshots/` 三个 Agent 工具目录未列入忽略规则（当前恰好未被跟踪）；
- `docs/notes/*.log` 服务器运行日志持续累积，9 个未跟踪日志待定性（证据留档 or 忽略）。

## 3. 归档执行记录（§2.2）

- 执行命令：`git push origin --all`（在 D:/RE.0，HEAD ae9e22e）
- 结果：`main` b0e629b → **ccbb13e**（+32 提交）；新建 15 个远端 feature 分支
- Tag：无（本地零 tag）
- 推送体积：仓库 pack 共 53.91 MiB，推送顺利完成

## 4. 本地与远端一致性验证报告（§2.2）

`git fetch` 后逐分支比对 `rev-parse` 本地 vs `origin/<branch>`：

```
feature/b005-r02-security      8f93292  OK
feature/char-auto-002          7a6e7b7  OK
feature/char-auto-002-1        d84c90d  OK
feature/character-system-migration cdaf9ae OK
feature/p3-pet-jsonl           17b11dd  OK
feature/ui-glass-v2            755c84e  OK
feature/v5-imaging-migration   08f30b5  OK
feature/v5-integration         5d4fa76  OK
feature/v5-phase1.1-task-source dbfd555 OK
feature/v5-phase1.2-tool-system cfdd114 OK
feature/v5-phase3-implementation 83c2897 OK
feature/v5-r3-impl             6732625  OK
feature/v5-stage0.5-langgraph  83c2897  OK
feature/v5-ui-morphicons-001   ae9e22e  OK
feature/visual-001             f292b4d  OK
main                           ccbb13e  OK
远端分支数 16 = 本地分支数 16，FAIL=0
```

**结论：16/16 分支哈希一致，目录结构随提交树完整上载，归档完整性通过。**

## 5. 归档文件清单（分支级）

| 分支 | 主题线 |
|---|---|
| main | V4.x 稳定线（浅色主题 + Character 页组件风格收尾） |
| feature/v5-ui-morphicons-001 | V5 UI 线（Morphicons 动态图标 → Liquid Fusion → 液态导航分离） |
| feature/v5-integration | V5 后端融合线（核心契约融合 + 后端独立审计） |
| feature/v5-imaging-migration | V5 影像迁移线（P0-P4 文档齐套） |
| feature/v5-r3-impl / phase1.1 / phase1.2 / phase3 / stage0.5-langgraph | V5 分阶段实现线 |
| feature/character-system-migration / char-auto-002 / char-auto-002-1 / p3-pet-jsonl | Character System 线（迁移、桌宠联动、可视化工作台、P3 JSONL 通道） |
| feature/ui-glass-v2 / visual-001 | UI 视觉升级线 |
| feature/b005-r02-security | 安全加固线 |
| （m4a_baseline 为 detached 本地基线，无分支引用，未推送） | |

## 6. 遗留与移交

1. **8030 双进程**：回归测试前必须甄别并只保留一个服务实例（移交 §3 瘦身回归）。
2. **vendor 内嵌 .git**：`research/ui_morphicons/vendor/morphicons-upstream/` 内嵌了上游 .git 对象（约 5MB 冗余入库）（移交 §3 瘦身审计）。
3. **tracked .db 快照**：`research/agent_upgrade_v5/phase1_1/snapshots/agent_context_snapshot_p11a_20261106_0952.db`（472KB）待定性。
4. **.gitignore 三目录缺口**（见 §2）。
5. **未提交工作**：仍由归属 Agent 持有，本计划全程遵守不覆盖约束。
