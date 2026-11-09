# 阶段 0 报告与 G0 门禁

**批次**：`V5-BATCH-20261106-001`　**日期**：2026-11-06　**依据**：手册第三章 §3.9、第十七章第二/三步
**性质**：只读审计 + 文档交付；**不含代码实施**

---

## 一、阶段 0 验收逐条判定（§3.9）

| # | 验收条件 | 判定 | 证据 |
|---|---|---|---|
| 1 | Git 基线明确 | ✅ PASS | `phase0_git_baseline.md`：main @ `83c2897`、3 worktree、修改/未跟踪/保护/用户数据清单、哈希基线 |
| 2 | 功能清单完整 | ✅ PASS | `phase0_legacy_feature_inventory.md`：15 类逐项 UI/API/后端函数/数据/测试/缺陷/分类 |
| 3 | API 清单完整 | ✅ PASS | `phase0_api_inventory.md`：34 规则 / 33 端点全表 + 8 条真实调用链 + 生产写入映射 |
| 4 | 关键调用链可追踪 | ✅ PASS | 同上 §3；`phase0_frontend_interaction_inventory.md` §3 六条用户链路（含未实现环节显式标注） |
| 5 | 3D Viewer 结构清楚 | ✅ PASS | `phase0_3d_viewer_audit.md`：16 项能力表 + 8 模块提取方案 + 既有授权改动记录 |
| 6 | TaskService 实际接口清楚 | ✅ PASS | `phase0_task_data_audit.md`：18 方法 + 5 表 DDL + 状态/事件词表 + 6 项双状态判定 |
| 7 | 保护边界清楚 | ✅ PASS | 各报告 + 四主线任务板文件所有权表；★受保护文件清单与「旧缺陷需授权」登记 |
| 8 | 测试基线清楚 | ✅ PASS | `phase0_test_baseline.md`：36 文件 / 186 `def test_` / 299 `check()`、隔离证明、实跑 27/27+10/10+13 项、前后哈希不变 |
| 9 | 风险登记 / 未知项明确 | ✅ PASS | 本报告 §2/§3 + `progress/risk_register.md`；所有 UNKNOWN 均显式标注，未伪装成已完成 |

**审计动作完成度：9/9 PASS** —— 但「审计完成」≠「项目基线健康」，见下节。

---

## 二、关键发现（真实、高信号）

### P0 级（影响 G0 判定，需用户决策）

| ID | 发现 | 证据 | 影响 |
|---|---|---|---|
| **P0-R1** | **生产 `agent_context.db` 哈希已变更**：`247fc0a7…`/483328B/11-05 13:35 → `46805f36c421`/503808B/**11-06 17:52:17**。`immutable` 只读核验：`tasks` 仍 38 行（与 R0 分布完全一致）、`chat_messages` 为 **0 行新建空表**、plans 198、`tasks.jsonl` 哈希未变。最可能成因为前序会话重启服务触发 `ChatStore.__init__ executescript` + `TaskService._recover_stale` | `phase0_git_baseline.md`、`phase0_task_data_audit.md` §6 | 「生产 DB 零改动」既有声明不成立；**业务数据无丢失证据充分**，但完整页级 diff 需备份对比 → 登记 UNKNOWN，不掩盖、不回写 |
| **P0-R2** | **「契约冻结」与实现存在实质偏差**：契约列 20 URL 实现仅 15，缺 5 端点（steps-confirm / pause / resume / replan / samples-artifacts）；`plan_snapshots` 表代码中不存在；契约 §6「不引入 SSE」但列为「已有」的 `/api/tasks/<id>/events` 真实就是 SSE，而新前端 `api_client.js:67` 当普通 JSON 消费 → **前后端协议不兼容**；`/api/v5/files` 为契约外新增端点 | `phase0_api_inventory.md` §5、`phase0_task_data_audit.md` §7 | 若按现契约直接开 A1 集成会产生接口空实现/联调失败；需先修订契约或明确「以代码为权威」 |
| **P0-R3** | **阶段顺序倒置**：手册要求阶段 0 审计 → G0 → 阶段 0.5 → 阶段 1；实际项目已在阶段 0 之前完成了阶段 1 首屏（新工作台 5 个 HTML + V5 蓝图 9 handler + 生产库第 5 表），且**未经 G0 门禁**。九页面对照设计稿**缺 4 个完全未实现的页面**，已有 4 个中 3 个为占位 | `phase0_frontend_interaction_inventory.md` §5、`autonomous_execution_status.md` | 手册第十五章的阶段门禁此前未生效；需用户确认是否「追认已交付阶段 1」并重新建立门禁纪律 |

### P1 级（需纳入后续批次）

| ID | 发现 | 证据 |
|---|---|---|
| P1-R4 | 两套错误 envelope（旧 `{code,msg}` / 新 `{ok:false,...}`）、两套状态词（`WAITING_CONFIRMATION` vs `WAITING_FOR_CONFIRMATION`）、两套状态映射表（8 态 vs 7 态） | `phase0_api_inventory.md` §4-5；`phase0_task_data_audit.md` §4 |
| P1-R5 | **无 pytest、无测试配置、无收集器**；36 个测试为脚本式，其中 6 个在主工作区运行会写生产路径；**V5 蓝图 9 个 handler 零 HTTP 测试** | `phase0_test_baseline.md` §1/§5/§6 |
| P1-R6 | 旧 UI 静态确证缺陷：两个下载按钮恒 `disabled`（唯一启用点是死函数 `loadServerTooth`）、下载用相对路径、`/simple` 死链、增强模式 `glb_url:null` 使弹窗加载失败、多处 `innerHTML` 未转义 | `phase0_frontend_interaction_inventory.md` §6 |
| P1-R7 | 3D Viewer dispose 不彻底（Group 子 Mesh 未 traverse、弹窗 mesh 未 dispose、主 renderer/controls 无 dispose）、弹窗无 resize 监听、Three.js r160 仅靠 unpkg CDN | `phase0_3d_viewer_audit.md` §1/§3 |
| P1-R8 | 既有工程文档大面积过时：`A1U3_task_service_contract.md` 称 V5Agent 未接 TaskService（实际已接）、`A1U3_conversation_persistence_contract.md` 称全库仅四表（实际五表）、`U0_frontend_audit.md` 称前端无 Plan 渲染（实际有）、行号体系基于 4478/1333/428 行旧快照 | 各报告「文档差异」章节 |
| P1-R9 | 前端 `api_client.js:69` 调 `/api/files/list` 后端无路由，404 被 `.catch(()=>null)` 静默吞掉；`api.plan/capabilities/sessions/tasks/taskEvents/cancelTask/files` 前端 0 调用 | `phase0_api_inventory.md` §5；`phase0_frontend_interaction_inventory.md` §3 链路 6 |
| P1-R10 | 服务当前**未运行**（8000/8021 无 LISTENING）；以系统 `python run.py` 后台启动时 `os.execv` 切 venv 会静默退出，须用 `.venv/Scripts/python.exe` 直接启动 | `phase0_git_baseline.md`；前序会话实测 |

---

## 三、真实文件位置 / 函数名 / API / 调用链索引

| 类别 | 权威文档 | 关键事实 |
|---|---|---|
| Git / 目录 | `phase0_git_baseline.md`、`phase0_repository_map.md` | `run.py:74,200`、`app.py:49`、`v5_agent_api.py:91,342` |
| API | `phase0_api_inventory.md` | 34 规则；8 条调用链含 `APP:763→predictor.py:1679`、`V5:94→agent_core.py:56→executor_v5.py:51→tools/executor.py:46` |
| 前端 | `phase0_frontend_interaction_inventory.md` | 68 控件、17 条事件链、6 条用户链路、21 条 API 引用 |
| 旧功能 | `phase0_legacy_feature_inventory.md` | 15 类；A_KEEP 3 / B_ADAPT 13 / C_REFACTOR 2 / D_DEFER 1 / E 2 |
| 3D | `phase0_3d_viewer_audit.md` | 16 项能力 + 8 模块提取方案 |
| 数据 | `phase0_task_data_audit.md` | `service.py` 18 方法、`store.py` 5 表、6 项双状态判定 |
| 测试 | `phase0_test_baseline.md` | 36 文件 / 实跑 3 个 / 前后哈希不变 |

---

## 四、未知项汇总（**不得伪装成已完成**）

1. 生产 `agent_context.db` 变更的页级 diff 与确切写入者（需备份对比）→ UNKNOWN
2. `plan_snapshots` 是否在其他 worktree 实现 → UNKNOWN
3. 全部 36 个测试当前通过/失败全貌（本批次仅跑 3 个已证明隔离的）→ UNKNOWN
4. 旧 UI 4 个缺陷、3D dispose 缺口、弹窗 resize 均为**静态推断**，未浏览器实跑 → UNKNOWN
5. `plan_id` 字段语义、`tasks.list(limit=200)` 之外行为、`qc.py` 四子检测是否纯只读 → UNKNOWN
6. 设计稿 v1.0 与 v1.1 内容差异、TVW 函数总数、`output/` 真实产物数量 → UNKNOWN
7. GPU/权重依赖、`RE0_VLM_URL` 外部服务契约、evals 8020/8021 是否自起实例 → UNKNOWN
8. 3 个 worktree 中是否有其他 Agent 正在使用 → UNKNOWN

---

## 五、G0 门禁结论

> **`PASS WITH CONDITIONS`（审计动作完成，基线存在 3 项 P0 条件未闭环）**

**判定理由**：阶段 0 的 9 项审计动作全部完成并产出真实证据；但手册 §3.9 要求「保护边界清楚、测试基线清楚」，而 P0-R1（生产 DB 已变更）、P0-R2（契约与实现偏差）、P0-R3（阶段门禁此前未生效）属于**基线层面的未闭环条件**。按 §2.5 与「不能把未知项伪装成已完成」，**不宣布无条件通过，也不擅自推进阶段 0.5 / 阶段 1 的代码实施**。

**停在用户审查门禁**，需用户明确以下 4 项：

| # | 待决事项 | 建议 |
|---|---|---|
| 1 | 是否**追认 P0-R1**：生产 DB schema 变更（业务数据 38 tasks 无丢失、chat_messages 空表）为已知且可接受，并更新受保护基线哈希为 `46805f36c421` | 建议追认 + 建立「启动即写 schema」的隔离改进项；如需页级 diff 请提供备份或授权只读深查 |
| 2 | **P0-R2 契约处置**：以冻结契约为准补实现（5 端点 + plan_snapshots + SSE 适配），还是以现有代码为权威修订契约 | 建议**修订契约以代码为权威**，并把 SSE/前端协议冲突列为 A1 首要修复项，避免空实现 |
| 3 | 是否**追认已交付的阶段 1 首屏**，并从本批次起重新执行 G0~G8 门禁纪律 | 建议追认（用户已实际看到新 UI），同时把「九页面缺 4 个」登记为 B 线明确欠账 |
| 4 | 是否授权 **A 线阶段 0.5 LangGraph 隔离验证**（前序 v2.0 计划书明确此项需单独授权） | 若授权，将按手册 §4.1~4.10 在新 worktree + 独立 venv 执行 10 项验证，禁止真实生产工具与生产数据 |

**本批次严守的边界**：
- 未修改任何业务代码、未写生产 SQLite/JSONL/plans、未修改 `teeth_viewer_web.html` 与 `predictor.py`
- 未启动服务、未做浏览器操作、未安装依赖
- 唯一新增文件为 `research/agent_upgrade_v5/phase0_v2/`（11 份）与 `progress/`（8 份）Markdown
- 未运行任何隔离无法证明的测试

---

## 六、下一批次准备（**待授权后执行**，本批次不动）

按手册第十七章第五步，G0 通过后四线并行：A 线阶段 0.5 隔离验证（需单独授权）；B 线九页面补齐与 3D 接入；C 线迁移矩阵与兼容 Adapter；D 线测试体系与 HTTP 层测试。**不得因 A 线未完成而停止 B 线**，但同样不得越过 G0 门禁先行实施。
