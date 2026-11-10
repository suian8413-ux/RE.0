# RE0-SLIM-REPORT-001 项目瘦身报告（§3 交付物）

> 执行日期：2026-11-11；执行分支：feature/re0-governance-001（基于 ae9e22e）；回归基线：2026-11-10 全量测试 44/46 PASS。
> 审计输入：RE0-AUDIT-BACKEND-DEPS-001 + 前端资产审计 + docs/research 审计 + Agent Workspace 审计（四份，全文见同目录与本文附录要点）。

## 1. 瘦身原则执行声明

按计划书 §3.2：先审计后删除（四份审计先行）；依赖关系确认后才动（每个删除对象都做了全仓引用复核，含删除当天复核）；不以行数为指标（本轮以"零引用 + 运行时副产物 + 断链"为删除标准）；保留恢复依据（全部对象在 git 历史与本报告登记）。

## 2. 已执行删除清单（本分支，可随时恢复）

| # | 对象 | 类型 | 证据 | 恢复方式 |
|---|---|---|---|---|
| 1 | scripts/ 15 个孤立脚本：_bench_distfilter、_gen_report_docx、_patch_stage、_prof_cloud_slow、check_upper_trim、compare_label_rules、compare_tooth_holes、diagnose_domain_gap、make_floor_voxel、measure_vertex_density、probe_miss_stages、probe_new_model_domain、probe_phantom_class、probe_propagation_modes、smoke_fill_check | 一次性实验探针 | 全仓 grep（src/tests/evals/docs/project_kb/companion/run.py）零引用（含删除日复核） | git 历史 / 本报告名单 |
| 2 | scripts/dstage_calib_report.txt、label_rules_ab_report.txt | 报告产物混入代码目录 | 零引用 | git 历史 |
| 3 | research/ui_morphicons/vendor/morphicons-upstream/（gitlink + 物理目录 ~5MB） | 断链 gitlink（无 .gitmodules，克隆者永远拿不到）+ 零引用的上游浅克隆 | git ls-tree mode 160000；grep 零引用；构建产物已在 src/ui/v5/js/vendor/morphicons/ | UPSTREAM_NOTICE.md（含 origin URL + commit 8c3e3c7）；历史提交 |
| 4 | research/agent_upgrade_v5/phase1_1/snapshots/*.db-shm、*.db-wal | SQLite 运行时副产物误入库 | SQLite 运行机制；违背"运行库不入库"自我约束 | git 历史 |
| 5 | requirements.txt: torchvision | 声明的依赖 | 全仓零 import | 本报告 + git 历史 |
| 6 | .gitignore 补充：.workbuddy/、.zcode/、.screenshots/、根目录 3 个个人汇报文档、docs/notes/*.log（新日志） | 边界缺失 | 未跟踪工具目录反复出现在 git status | — |
| 7 | 物理清理（未跟踪本地残骸）：tempCodeRunnerFile.py×3、空目录 api/ configs/ frontend/ outputs/、空壳 .venv-1/ | Code Runner 残骸/空目录/空 venv | 零引用、零内容 | 无需恢复（重建即得） |

**明确不做**：git 历史重写（filter-repo）——多 Agent 仓库历史重写属破坏性操作，禁止；已推送 GitHub 的历史保持原样。

## 3. 保留清单（强依赖证据）

| 对象 | 依赖证据 |
|---|---|
| docs/project_kb/（36KB） | src/agent/chat/agent.py:767、skills/debugging.py:14、skills/dental_domain.py:11,25、tests/test_agent_chat.py:56、evals/baseline 金标 |
| docs/agent/project_map/ | evals/v3_stage2 gold_paths + rag/ingest.py:114-117 RAG 豁免（V3.0 权威知识地图） |
| docs/companion/character_migration/ | src/character/manager.py:25、adapters/pet_channel.py:6 契约级注释引用 |
| docs/ui、frontend_rebuild、ui_ux 的 md 报告与证据图 | 已完结任务（PASS_WITH_WARNINGS 终裁）的验收链；已推送 GitHub 分支保存。**本轮不删**（删除会断 md 内相对链接）；后续如需 checkout 瘦身可整体归档压缩，属可选跟进项 |
| research/agent_upgrade_v5/（379 文件） | 活跃主线；src 三处 docstring 指向 batch006 文档 |
| research/ui_morphicons/{icons-lucide, playground/tools} | src/ui/v5/js/icons.js:5 注明由 gen-icons.mjs 生成 |
| models/finetuned/*.pth、models/agent/*.pth | 用户 2026-10-17 明确决策入库 |
| snapshots/…db 本体 | phase1_1 审计证据（保留 db，只删 shm/wal 运行副产物） |

## 4. 待确认清单（需用户/产品决策，本轮不动）

| # | 事项 | 影响 | 建议 |
|---|---|---|---|
| 1 | **V4 前端退役**（teeth_viewer_web.html 4,503 行 + app.py V4 专用路由 + ui_switch 回退） | V4 是 4 项手动能力的唯一 UI：直传 /segment、cut-preview、preprocess-view、download-to-desktop；V5 走 agent 会话通道不可直传 | 若确认 agent 通道可替代手动流 → 连带清理约 -1,600 行；否则保留（166KB 回退保险成本低）。**此项影响 §4/§6 工作量，建议尽早裁定** |
| 2 | 三代聊天 API（V1 /agent/chat、V3 /agent/v3/chat）随 V4 决策一并定去留 | 与 V4 同生命周期 | 同上 |
| 3 | docs 证据媒体归档（~50MB PNG/WEBM） | 影响的是 checkout 体积，不影响正确性；已推送分支是天然归档 | 可选：移出工作区打 zip 存档，md 报告留库 |
| 4 | 主 .venv 的 transformers 5.20.2（与"刻意隔离"注释矛盾） | 影响 VLM 依赖语义 | 承认现状写入 requirements 或卸载恢复隔离 |
| 5 | 未跟踪的 docs/architecture/（WorkBuddy Agent 11-10 新作） | 未跟踪=有丢失风险，但归属他人不代提交 | 由该 Agent 自行提交 |
| 6 | scripts/dev_server.py、src/agent/cli.py、mcp_server stdio | 零代码引用但可能有手动使用 | 保留（体积小），登记在案 |
| 7 | 8030 双 Python 进程（.venv 与系统 Py311 各一） | 端口抢答风险 | 回归测试用独立端口；两个进程属用户环境，不擅杀 |

## 5. 架构问题清单（瘦身不可解决、需后续工程）

1. sys.path 补丁焊死模块边界（app.py:26-31、run.py:22-24、utils/paths.py:81-82）——建议引入 pyproject.toml + 包安装。
2. server 反向依赖 scripts/（app.py:91）——agent_pipeline 应迁入 src/。
3. 三代聊天/三 router/三 executor/三 registry/双 store/双 index——随第 4 项决策收敛。
4. 状态映射四处重复 + WAITING_CONFIRMATION 拼写漂移——融合设计 RE0-FUSION-DESIGN-001 §2.1 已给单源化方案。
5. 依赖无版本锁定（trimesh 5.1 破坏既成案例）——建议 constraints 锁定。

## 6. 瘦身后回归

| 套件 | 结果 | 与基线对比 |
|---|---|---|
| Python 测试（治理 worktree） | 41 PASS / 5 FAIL | 基线 44/46 PASS（主 worktree） |
| JS 守卫（治理 worktree） | 2 PASS / 2 FAIL | 基线：主 worktree 4/4（含未提交 stub 修复） |

**失败归因（全部非删除引起，零删除回归）**：

1. **5 个 Python 失败**（task_store/task_planner/intent_routing/router_safety/qc_module）：均为"真实端到端"测试，依赖 gitignored 运行时数据（output/ 样本、data/processed RAG 索引）。治理 worktree 天然没有这些目录。**对照实验**：同 5 个测试在主 worktree（有运行时数据）当日复跑全 PASS——代码本身无回归。
2. **2 个 mjs 失败**（ui_credential_flow、v5_liquid_fusion）：WorkBuddy Agent 2026-11-10 日志记载的已知 stub 滞后问题，其修复（test_ui_credential_flow.mjs C16 stub 补齐）**仅存在于主 worktree 未提交副本**，治理 worktree 是修复前的已提交版本。

**结论：瘦身删除未引入任何回归；治理 worktree 的 7 个失败均有环境/未提交修复的独立解释。**

## 7. 体积对账

| 维度 | 瘦身前 | 瘦身后 | 说明 |
|---|---|---|---|
| 工作树净减 | — | ~5.6MB + 17 文件 | vendor 上游 5MB + 孤立脚本/报告 + WAL 副产物 |
| git status 噪音 | 6 个工具目录/文档反复出现 | 归零 | .gitignore 边界补齐 |
| 克隆正确性 | morphicons-upstream 断链 | 修复 | 克隆后不再有幽灵目录 |
| 仓库 pack | 53.91 MiB | 不变 | 历史保持完整（不重写） |
