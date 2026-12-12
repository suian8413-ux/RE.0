# A1U3 联合核对报告（A1U3_preflight_report.md）

**日期**：2026-11-06 · **性质**：A1+U3 阶段 0（第一道门：联合核对）交付物
**核对范围**：U2 最终设计稿（v1.1 九页面）+ A0 接口蓝图（v1.0 五文档）+ worktree 真实代码（HEAD cfdd114）+ 生产数据边界
**结论**：**PASS WITH GAPS —— 差异 6 项（D1~D6），全部为 A1 实施项或契约修正项，无阻塞性矛盾。**

---

## 1. U2 最终确认（计划书 §3.1 六项重点检查）

| # | 检查项 | 结论 | 证据 |
|---|---|---|---|
| 1 | 3D 视口是否仍为工作站核心 | ✅ 是。01 页主视口约 55% 宽（视觉重心），02 页独立三维工作区 | 本轮截图目检 + comparison.html |
| 2 | Agent 是否承担任务组织职责 | ✅ 是。AI 列含计划卡片（Plan v3·5 步）、确认/拒绝按钮、chips 操作 | 01 页源码 |
| 3 | Plan/Step 可解释可追踪 | ✅ 是。stepper 带 Plan v3 标注，任务信息含"Plan v3 · 5 步"，03 页 Plan 与 Task 不混列 | 一致性报告 §3 |
| 4 | 智能工作台与快速分割共享病例与视口 | ✅ 是。同一病例 00OMSZGW 贯穿 01/02/04/05；快速分割为 AI 列内入口 | 一致性报告 §3 |
| 5 | 九页视觉体系统一 | ✅ 是。导航/状态色/语义/数据四维核对通过 | U2_cross_page_consistency_report.md |
| 6 | 业务状态符合真实后端能力 | ✅ 基本符合；FDI 11–47 依据 qc.py:143 no_wisdom 契约；QC 三态分离 | 修订报告 §一 Q5/Q6 |

**参考图对照**：参考图（1120×720）已存档；本轮以 `screenshots/01_main_workbench_v1_1_running.png` 与原参考图并排目检，九大区域（顶部三段导航/左侧浮动菜单/影像三联缩略/深青 3D 视口/AI 助手列/底部三面板）结构与比例一致，差异均为修订报告已声明的有意语义替换。**判定：主工作台整体不偏离用户参考图，无需再修订，可直接作为 U3 实施基准。**

**遗留设计修订事项（转入 U3 实施登记，不阻塞）**：见 §4 P2 项。

## 2. A0 与当前代码核对——一致项

| A0 声明 | 代码事实 | 一致 |
|---|---|---|
| app.py 24 条既有路由零改动 | `grep -c route` = 24 | ✅ |
| V5Agent 从 `src/agent/v5/agent_core.py` 实例化 | class V5Agent :30；`handle(text, context, confirm_step, should_cancel)` :53 | ✅ |
| planner_v5.replan（版本递增、succeeded 保留） | `replan(previous, new_goal)` :110 | ✅ |
| 步骤级确认 confirm_step | executor `execute(..., confirm_step=...)`；agent_core `confirm_and_continue` :136 | ✅ |
| capability_report 八工具四态 | `ToolRegistry.capability_report()` registry.py:106 | ✅ |
| 复用 TaskService/SQLite 四表 | files/conversations/tasks/task_events @ context/store.py:22-75 | ✅ |
| `/api/tasks*` 既有端点复用 | :505/:514/:525/:534/:631 全部在位 | ✅ |
| 旧状态展示映射 app.py:648-660 | 在位（V5 展示词映射段） | ✅ |
| pause/resume 需新增执行器状态位 | executor_v5 无 pause/resume（A0 §四如实声明为实施项） | ✅（声明一致） |
| 测试端口 8021、worktree 隔离、双哈希制度 | 与 A0_integration_test_plan 一致，制度就绪 | ✅ |

## 3. A0 与当前代码核对——差异清单（D1~D6）

### D1（P1·A1 实施项）：会话消息持久化不存在
A0 端点 `/api/v5/sessions/<sid>/messages` 及"刷新恢复按 seq 重建对话流"依赖**会话消息存储（session_id → messages seq）**；当前 WorkspaceContext 为内存 dataclass，V5Agent 无任何消息落库。**A1 必须新增**。处置（写入纪律边界内）：在现有 SQLite（agent_context.db）新增 `chat_messages` 表（conversation_id 复用 files/conversations 既有命名空间），不创建第三事实源、不触碰 tasks.jsonl；schema 变更走迁移脚本 + 备份 + 回滚（计划书 A1.3 纪律）。

### D2（P1·契约修正）：事件类型词风格不一致
A0 文档事件词为大写（`STEP_STARTED|…`），生产 task_events 真实词为小写下划线（`step_started` 等 12 种，共 357 条）。**以生产真实词为权威**：A0 大写词仅为文档表述；A1 新增事件词延续小写风格（如 `task_paused`、`task_resumed`、`plan_revised`）。已修订进 `A1U3_event_contract.md`，避免引入平行词表（计划书禁止事项 15 精神）。

### D3（P1·契约修正）：任务状态词三套并存，需统一映射
真实并存三套：① SQLite tasks.status 实际出现词（COMPLETED/FAILED/INTERRUPTED/WAITING_FOR_CONFIRMATION 四种已落库；代码可产生 V4 八态 READY/WAITING_FOR_INPUT/RUNNING/WAITING_FOR_CONFIRMATION/COMPLETED/FAILED/CANCELLED/INTERRUPTED）；② V5 plan/step 内部词（pending/running/needs_confirmation/completed/failed/cancelled/interrupted，小写）；③ 计划书 §4.3 的 12 个 V5 状态词（大写，含后端尚不存在的 PLANNING/WAITING_USER/QUEUED/PAUSED/NEEDS_REVIEW）。处置：`A1U3_state_contract.md` 建立双向映射表；**V5 HTTP API 输出计划书 12 态词**，其中 6 个新词（CREATED/PLANNING/WAITING_USER/QUEUED/PAUSED/NEEDS_REVIEW）仅在 A1 写入端实现后才允许出现；`/api/tasks` 旧映射（app.py:648-660）不动。

### D4（P2·契约如实声明）：tasks 表无独立 steps 表
Step 状态嵌于 plan_json（tasks.plan_version + plan_json），A0 "Plan 详情含版本历史" 依赖 WorkspaceContext 留存的版本历史——当前仅内存。处置：契约如实声明 Plan 版本历史读取来源；A1 实施时按 A0 §五"二选一"纪律决定 plan 快照落 SQLite（建议随 TaskService plan_json，不建第三存储）。

### D5（P1·A1 实施项）：V5Agent 任务尚未落库
V5Agent.handle 目前只返回 dict，未写 TaskStore。A0 §五"V5Agent 产生的任务一律写 TaskService/SQLite（task_*）"尚未成立。处置：A1.2/A1.3 实施（任务创建即写 tasks 表 + task_created 事件，全部在测试库验证）。

### D6（P2·待用户决策）：U3 前端技术栈未定
U2 设计稿为纯 HTML/CSS/SVG；现有前端为服务端渲染 + 原生 JS + 900ms 轮询；三维能力在 teeth_viewer_web.html（Three.js，受保护）。U3 实施建议**延续原生 HTML/JS 形态**（新增独立页面 + 共享 CSS 设计令牌 + Three.js 视口复用），不引入构建链（Vite/React），以最小化对受保护文件与 V4 入口的冲击。**此建议需用户在授权实施时确认**。

## 4. 风险与遗留（详见 A1U3_risk_register.md）

- 继承 P2×2：牙位六态枚举后端未实现（U3 落地需 A1 配套）；GPU 检测无真实接口（/api/health 类端点需 A1 新增或如实降级）。
- 继承 UNVERIFIED：GPU 真实分割端到端（平台权限限制，I0 单列场景）。
- GAP-D1 延续登记：历史 JSONL 证据补齐问题不因后续工作视作已解决。

## 5. 门禁判定

第一道门（联合核对）：**通过**。
第二道门（契约冻结）：API/状态/事件契约三文档已随本报告产出，待用户确认后冻结。
正式代码实施（A1/U3）**未开始**，等待用户明确授权（计划书第十四章）。
