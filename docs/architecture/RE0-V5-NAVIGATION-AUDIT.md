# RE.0 V5 全站导航与信息架构审计

**任务编号**：RE0-V5-IA-SIMPLIFICATION-001
**阶段**：第一阶段（Audit）　**日期**：2026-11-12
**基线**：`feature/v5-ui-morphicons-001 @ ae9e22e`
**方法**：只读代码取证（git / grep / 文件读取 / 测试基线），未修改任何生产代码
**声明**：本报告只描述**当前 main 工作区真实存在的代码**，不把其他分支的功能算入主仓能力

---

## 1. Git 与协作边界

### 1.1 当前状态

| 项 | 值 |
|---|---|
| 分支 | `feature/v5-ui-morphicons-001`（**不是 main**） |
| HEAD | `ae9e22e fix(agent): 修复授权确认超时并压缩转场时长` |
| 工作区 | 12 个已修改文件 + 若干未跟踪文件 |
| 静态伺服 | `/v5/<path:filename>` → `src/ui/v5/`（`v5_agent_api.py:584`） |

### 1.2 未提交改动归属（实施时必须保护的边界）

| 文件 | 改动 | 归属判断 |
|---|---|---|
| `src/ui/v5/js/shell.js` | 40 行：`LiquidNav` → `NavPillController`、移除液态桥引用 | 前序 UI 任务（移除黏连），**用户已确认效果** |
| `src/ui/v5/js/liquid_nav.js` | 221 行：重写为仅驱动选中胶囊 | 同上 |
| `src/ui/v5/css/liquid.css` | 143 行：分离式面板、固定对话框布局 | 同上 |
| `tests/test_ui_credential_flow.mjs` | 6 行：C16 行为夹具补 stub | 前序热修 |
| `src/ui/v5/js/charts.js` | +1 行「零值不画柱」 | **其他 AI**，不得覆盖 |
| `research/ui_morphicons/playground/stress.html` | 6 行 | **其他 AI** |
| `docs/frontend_rebuild/*`（文档 + 3 张 PNG）、`docs/notes/v43_flask.log` | 文档/截图/日志 | **其他 AI** |
| `.zcode/`、`meshsegnet_LICENSE.txt`、`modelzoo*`、`.screenshots/`、`docs/architecture/` | 未跟踪 | 用户/其他 AI/本任务文档 |

**结论**：本次改动范围为 `shell.js` 的导航数据结构与其渲染逻辑、必要的样式与页面壳、以及测试同步。`liquid_nav.js`、`liquid.css`、`charts.js`、`agent_console.js`、任何后端文件均**不作为本次改写对象**。

### 1.3 全部工作树（19 个）

主仓 + `RE.0_b005_security` / `char002` / `char002_1` / `character_migration` / `fusion` / `governance` / `imaging_migration` / `m4a_baseline` / **`missing`** / `p3_channel` / `ui_v2` / `v5_impl` / `v5_integration` / `v5_phase1_1` / `v5_phase1_2` / `v5_stage05_langgraph` / `visual001`。

与本次任务强相关的两个：

| worktree | 分支 | 关键差异 | 边界 |
|---|---|---|---|
| `D:/RE.0_missing` | `feature/v5-missing-tooth-001` | 有 `missing.html`；`shell.js` 在「质量与交付」组加了 `id:'missing'` 项；后端 `/api/missing/analyze`、`/api/missing/tasks/` | **主仓没有该页面与接口**。主仓导航不得添加 `missing.html` 链接（会死链）；合并后需补入口。改 `NAV_GROUPS` 时须记录潜在冲突 |
| `D:/RE.0_fusion` | `feature/v5-agent-character-fusion-001` | 12 页同主仓，Character 与 Agent 融合成果 | 不得重做 Character Adapter / Runtime / 事件机制；不得新建第二套任务状态机 |

### 1.4 测试基线（实施前，2026-11-12 实测）

| 测试 | PASS | FAIL | 说明 |
|---|---|---|---|
| `test_ui_credential_flow.mjs` | 16 | 0 | 全绿 |
| `test_ui_finalization.mjs` | 15 | 0 | 全绿 |
| `test_v5_motion.mjs` | 21 | 0 | 全绿 |
| `test_v5_liquid_fusion.mjs` | 14 | **6** | **实施前既有失败**：断言已移除的 `.fusion-weld` / `.main::before` / 液态桥等旧样式 |

> 这 6 个失败不是本次改动引入，验收时必须与实施后对比，不得冒充"本次修复"，也不得删除或放宽断言来伪装通过。

---

## 2. 当前完整导航树

来源：`src/ui/v5/js/shell.js` 的 `NAV_GROUPS`（4 组，12 项，**全部平铺、无二级层级**）。分组标签只是视觉分隔，不是可折叠的层级。

```
临床工作 (mint)
├─ overview    工作台总览      /v5/pages/overview.html
├─ workbench   工作台          /v5/pages/workbench.html
├─ cases       病例管理        /v5/pages/cases.html
└─ viewer      三维工作站      /v5/pages/viewer.html
智能协作 (violet)
├─ agent       Agent 工作区    /v5/pages/agent.html
└─ segment     分割工作区      /v5/pages/segment.html
质量与交付 (pink)
├─ tasks       任务中心        /v5/pages/tasks.html
├─ qc          QC 质控        /v5/pages/qc.html
└─ artifacts   文件与产物      /v5/pages/artifacts.html
系统 (slate)
├─ knowledge   知识库          /v5/pages/knowledge.html
├─ settings    系统设置        /v5/pages/settings.html
└─ character   Character      /v5/pages/character.html
```

一级导航数量（实测）：**4 个分组 / 12 个可点击项**（当前实现没有真正的"一级入口"概念，12 项同级）。
二级导航数量：**0**。
独立页面数量：**12**。

另有非导航入口：`/` 重定向到 `/v5/pages/overview.html`；`/viewer`、`/v4` 为 V4 兼容页；`char-widget` 浮层链到 character.html。

---

## 3. 当前完整路由表

### 3.1 前端页面路由（静态伺服，无前端路由框架）

| 路由 | 文件 | 备注 |
|---|---|---|
| `/v5/pages/*.html` | 12 个页面 | `v5_agent_api.py:584` 统一 `send_from_directory` |
| `/v5/` `/v5` | `index.html` | 门户页 |
| `/` | → `/v5/pages/overview.html` | `app.py:904`，`RE0_DEFAULT_UI=v4` 时回退 |
| `/viewer` `/v4` | V4 3D 查看器 | `app.py:930/936`，**保留兼容** |
| `/segment` `/segment-enhanced` `/preprocess-view` `/cut-preview` | 后端 POST | 旧业务接口，非页面 |

### 3.2 后端 API（35 条，全部保留，本次不动）

V5 蓝图（8 条数据接口）：`/api/v5/chat`、`/api/v5/files`、`/api/v5/sessions`、`/api/v5/sessions/<id>/messages`、`/api/v5/plans/<id>`、`/api/v5/capabilities`、`/api/v5/health`、`/api/v5/stats`。

其他（`app.py`）：`/api/v5/character`、`/api/v5/character/test`、`/agent/chat`、`/agent/v3/chat`、`/api/identity`、`/api/files`、`/api/files/<id>`、`/api/tasks`、`/api/tasks/<id>`、`/api/tasks/<id>/confirm`、`/api/tasks/<id>/cancel`、`/api/tasks/<id>/events`(SSE)、`/api/qc/<sample>`、`/api/mcp/status`、`/agent/vlm/status`、`/api/samples`、`/api/teeth/<name>`、`/output/<path>`、`/api/download-to-desktop`、`/api/download-all-to-desktop`、`/health` 等。

---

## 4. 页面资产清单

### 4.1 职责与数据（12 页）

| 页面 | 路由 | 核心职责 | 主要操作 | 数据来源 | 主要组件 |
|---|---|---|---|---|---|
| overview | `/overview.html` | 病例/任务/质量总览 | 看图表、跳病例 | `api.taskList` `api.character` `data/cases` `data/stats` | charts、character_client |
| workbench | `/workbench.html` | **主工作面**：左三维结果 + 右 Agent 过程 | 选病例、视口操作、对话授权、看进度/牙位 | `api.teeth` `getManifest/getMetrics/getQc` `api.stats` | **ToothViewport + AgentConsole + archHTML + charts** |
| cases | `/cases.html` | 病例列表与详情 | 浏览病例、跳 5 个下游页 | `data/cases`（samples/manifest/qc） | archHTML、charts、fdi |
| viewer | `/viewer.html` | 三维逐牙查看与同屏证据 | 加载 STL、牙位聚焦、看 QC/产物/报告 | `api.samples` `api.teeth` `data/cases` | **ToothViewport + archHTML + charts** |
| agent | `/agent.html` | Agent 对话 + 身份/能力/任务历史 | 对话授权、看工具能力 | `api.capabilities` `api.identity` `api.taskList` | **AgentConsole + charts** |
| segment | `/segment.html` | 上传模型 → 计划 → 授权 → 执行 | 拖拽上传、对话授权、看最近任务 | `api.taskList` `api.uploadFiles`(经 console) | **AgentConsole + dropzone** |
| tasks | `/tasks.html` | 任务状态唯一事实源与事件时间线 | 列表/详情/取消/跳产物 | `api.taskList/task/taskEvents/cancelTask/eventSource` | charts、data/cases |
| qc | `/qc.html` | 四态质检与报告明细 | 看 manifest/网格指标、跳 viewer/cases | `api.samples` `data/cases` `api.qc` | archHTML、charts、fdi |
| artifacts | `/artifacts.html` | 逐牙产物、报告图像、上传件、下载 | 下载、跳 segment | `api.samples` `api.messages` `data/cases` | data/cases |
| knowledge | `/knowledge.html` | 项目文档 BM25 检索 | 检索、复制路径、最近检索 | `api.chat` → `search_docs` → `docs/project_kb/*.md` | 无共享业务组件 |
| settings | `/settings.html` | 六层健康检查 + 身份/能力/MCP/VLM/Character | 只读查看、入口跳转 | `api.health` `api.identity` `api.capabilities` `api.mcpStatus` `api.vlmStatus` `api.character` | 无共享业务组件 |
| character | `/character.html` | Character 工作台（7 个 Tab） | 总览/角色/Agent 监控/时间线/消息/桌宠/诊断 | `/api/v5/character`（2s 轮询） + `task_events` | character_page / character_client |

### 4.2 关联、重复与风险

| 页面 | 关联页面 | 重复情况 | 独立必要性 | 调整风险 |
|---|---|---|---|---|
| overview | cases、character | 任务统计与 tasks/workbench 重复 | 中：可作门户但非唯一入口 | 低 |
| workbench | segment、viewer | **与 agent/segment 重复 Agent 对话**；与 viewer 重复三维；与 qc/tasks 重复状态展示 | **高：主工作面** | 高：用户主流程 |
| cases | agent/artifacts/qc/segment/viewer | 病例信息与 artifacts/viewer 重复 | 高：病例是核心对象 | 中：5 条下游跳转依赖 |
| viewer | artifacts/cases/qc/segment | 三维视口与 workbench 重复；QC 结论与 qc 重复 | 高：专业三维空间 | 高：STL 加载与牙位交互 |
| agent | knowledge、tasks、viewer | **对话与 workbench/segment 重复**；工具能力/身份与 settings 重复 | 中：独立 Agent 空间有价值 | 中：sessionKey 独立 |
| segment | cases、tasks | **对话与 agent/workbench 重复**；上传是独有 | 高：唯一上传+分割入口 | 高：文件拖拽与授权链 |
| tasks | artifacts/qc/viewer/segment | 任务状态与 overview/agent/segment/workbench 重复 | **高：状态唯一事实源** | 高：事件时间线、取消、SSE |
| qc | cases/segment/viewer | 质检结论与 viewer/workbench 重复 | 高：专业 QC 空间 | 中：四态与检查项 |
| artifacts | segment | 病例/产物信息与 cases/viewer 重复 | 中：可下沉为病例中心子视图 | 低 |
| knowledge | agent | 无重复 | 中：独立检索，但无独立 API | 低 |
| settings | overview/workbench/character | 工具能力/身份与 agent 重复 | 高：系统诊断 | 低 |
| character | overview、settings | Character 状态 3 处展示 | 高：其他 AI 融合成果 | **最高：禁止重做状态机** |

---

## 5. 页面功能重叠矩阵

✅ = 该页明确提供此能力（依据实际代码，不依据页面标题）

| 能力 | overview | workbench | cases | viewer | agent | segment | tasks | qc | artifacts | settings | character |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Agent 对话 / 授权 | | ✅ | | | ✅ | ✅ | | | | | |
| 三维模型查看 | | ✅ | | ✅ | | | | | | | |
| FDI 牙位图谱 | | ✅ | ✅ | ✅ | | | | ✅ | | | |
| 任务状态 / 进度 | ✅ | ✅ | | | ✅ | ✅ | ✅ | | | | |
| 任务历史 / 事件 | | | | | ✅ | ✅ | ✅ | | | | ✅ |
| QC 结论 / 报告 | ✅ | ✅ | ✅ | ✅ | | | | ✅ | | | |
| 病例信息 | ✅ | ✅ | ✅ | ✅ | | | | ✅ | ✅ | | |
| 产物 / 下载 | | ✅ | | ✅ | | | ✅ | | ✅ | | |
| 工具能力展示 | | | | | ✅ | | | | | ✅ | |
| 助手身份 | | | | | ✅ | | | | | ✅ | |
| Character 状态 | ✅ | | | | | | | | | ✅ | ✅ |
| 文件上传 | | | | | | ✅ | | | ✅(展示) | | |
| 系统健康 / MCP / VLM | | | | | | | | | | ✅ | ✅(诊断) |

**重复最集中的三处**：
1. **Agent 对话**：workbench / agent / segment 三处 `createAgentConsole`，且 `sessionKey` 分别为 `v5_session_workbench` / `v5_session_agent` / `v5_session_segment` → 同一用户在不同页面是**三个互不相通的会话**。
2. **病例链路**：`cases.html` 单页链出 5 个下游入口（agent / artifacts / qc / segment / viewer），`tasks.html` 链出 4 个 → 用户完成一次分割要在 4~5 个页面间跳。
3. **工具能力 / 助手身份**：`agent.html` 与 `settings.html` 各展示一次，均调 `api.capabilities` / `api.identity`。

---

## 6. 重复组件清单

| 组件 | 使用页面 | 次数 | 判断 |
|---|---|---|---|
| `mountShell` | 全部 12 页 | 12 | **正常共享**，不是重复 |
| `mountCharts` | agent / cases / overview / qc / tasks / workbench | 6 | 同一套图表引擎，正常复用 |
| `archHTML`（牙位图） | cases / qc / viewer / workbench | 4 | 同一组件渲染 4 次，属数据重复展示 |
| `createAgentConsole` | agent / segment / workbench | **3** | **重复入口**，且会话隔离 |
| `ToothViewport` | viewer / workbench | 2 | 两套页面壳加载同一视口组件 |
| `createCharacterPoller` | character_page / character_widget / overview(经 client) | 3 | 同一 `/api/v5/character` 状态源，正常 |

---

## 7. 重复 API / 数据展示清单

| API | 展示位置 | 说明 |
|---|---|---|
| `api.taskList` | overview / agent / segment / tasks | 任务列表 4 处 |
| `api.samples` + `data/cases` | overview / cases / qc / viewer / artifacts / workbench | 病例清单 6 处 |
| `api.qc` / `getQc` | qc / viewer / workbench / cases | 质检结论 4 处 |
| `api.capabilities` | agent / settings | 工具能力 2 处 |
| `api.identity` | agent / settings | 助手身份 2 处 |
| `api.character` | overview / settings / character | Character 状态 3 处 |
| `api.teeth` | viewer / workbench | 逐牙 STL 2 处 |
| `api.manifest` / `metrics` | cases / qc / viewer / workbench / artifacts | 产物元数据 5 处 |

---

## 8. 页面跳转关系（实测 href）

```
overview ──→ cases, character
cases ─────→ agent?sample, artifacts?sample, qc?sample, segment, viewer?sample   (5 条)
viewer ────→ artifacts, cases, qc, segment                                      (4 条)
tasks ─────→ artifacts?sample, qc?sample, viewer?sample, segment                (4 条)
qc ────────→ cases?sample, segment, viewer?sample
segment ───→ cases, tasks, tasks?task
workbench ─→ segment, viewer, viewer?sample
agent ─────→ knowledge, tasks, tasks?task, viewer?sample
knowledge ─→ agent
artifacts ─→ segment
settings ──→ character, overview, workbench
character ─→ (无出链)
```

被引用次数（全站 href 统计）：viewer 12、qc 9、tasks 8、cases 8、segment 7、artifacts 6、overview 4、character 4、agent 4、workbench 3、knowledge 2、settings 1。

**结论**：跳转网以 `cases` / `tasks` 为枢纽高度交叉，页面之间不是线性流程，而是网状互跳。这是"操作割裂"的主要证据。

---

## 9. 其他 Agent 的修改边界

| 边界 | 内容 | 本次处理 |
|---|---|---|
| `charts.js` 未提交 +1 行 | 其他 AI | 不修改、不提交 |
| `docs/frontend_rebuild/*`、`research/ui_morphicons/*`、`docs/notes/*.log` | 其他 AI | 不修改、不提交 |
| `D:/RE.0_missing` 的 `missing.html` + `shell.js` 导航项 + `/api/missing/*` | 缺牙分析研发分支 | **主仓不引入链接**；报告记录合并冲突点 |
| `D:/RE.0_fusion` 的 Character/Agent 融合 | 其他 AI 成果 | 不重做 Adapter / Runtime / 事件机制 |
| `D:/RE.0_imaging_migration` 的 `src/imaging/`、`v5_artifacts_api.py` | 未合入 main | 报告不把其能力算入主仓 |
| `D:/RE.0_v5_stage05_langgraph` | 隔离验证 | 与本次前端 IA 无关 |

---

## 10. 当前结构存在的问题（附证据）

| # | 问题 | 证据 |
|---|---|---|
| I-1 | 12 项平铺、无二级层级，分组只是视觉标签 | `shell.js` `NAV_GROUPS` 4 组 12 项，`nav-item` 同级渲染 |
| I-2 | Agent 对话三处重复且会话互不相通 | `createAgentConsole` 在 3 页；3 个不同 `sessionKey` |
| I-3 | 一次分割需跨 4~5 页跳转 | `cases.html` 5 条出链、`tasks.html` 4 条出链 |
| I-4 | 工具能力 / 助手身份重复展示 | `agent.html` + `settings.html` 均调 `capabilities` / `identity` |
| I-5 | QC 结论 4 处、病例信息 6 处重复 | 见 §7 清单 |
| I-6 | 三维查看两套页面壳 | `ToothViewport` 在 viewer / workbench 各配一套页面 |
| I-7 | 缺牙分析在独立分支，主仓无页面/接口 | `D:/RE.0_missing` 独有 `missing.html`；主仓无 `/api/missing/*` |
| I-8 | 旧测试与当前 UI 脱节 | `test_v5_liquid_fusion.mjs` 实施前 6 FAIL，断言已移除的液态桥样式 |
| I-9 | 导航项数量被测试硬编码 | `L6` 要求 `iconActive:` 恰好 12 次、`L20` 枚举 24 个图标名 |
| I-10 | 页面无"返回上游"的统一路径 | 12 页出链中无一致的上级归属表达 |

---

## 11. 保护对象（任务书 §2.3 对照）

| 保护对象 | 主仓现状 | 审计结论 |
|---|---|---|
| 原始 CBCT / 病例数据 | `/api/samples`、`/api/files`、`output/` | 只读，不触碰 |
| 牙齿分割 | `segment.html` + `run_segmentation` | 保留页面与流程 |
| **缺牙识别研发模块** | **仅在 `RE.0_missing` 分支** | 主仓无入口，不得造死链；不得依赖分割成功 |
| 三维查看与交互 | `viewer.html` + `ToothViewport` | 保留 |
| QC | `qc.html` + `/api/qc/<sample>` | 保留独立专业空间 |
| 任务执行/历史/异常恢复 | `tasks.html` + `/api/tasks*` | 保留状态唯一事实源 |
| Agent 对话/规划/授权 | `agent_console.js` + `/api/v5/chat` | 不重建、不改凭据机制 |
| Character 与 Agent 融合 | `character.html` + `/api/v5/character` | 不新建第二套状态机 |
| 文件/产物/历史 | `artifacts.html` + `/output/` | 保留 |
| 知识库 / 工具能力 | `knowledge.html` / `settings.html` | 保留 |
| 模型管理与运行状态 | `settings.html` + `/agent/vlm/status` | 保留 |

---

## 12. 审计结论

- 当前是 **4 组 / 12 项平铺导航、12 个独立页面、0 个二级入口**，跳转呈网状。
- 重复集中在 **Agent 对话（3 处）、病例信息（6 处）、QC 结论（4 处）、工具能力（2 处）**。
- 页面职责相似但**不完全等同**的组合：`workbench / agent / segment`（对话重复但各有主工作面、独立空间、上传入口）；`cases / artifacts`（病例维度 vs 产物维度）；`viewer / workbench`（专业三维 vs 结果速览）；`tasks / qc`（状态事实源 vs 专业质检）。
- 名称相似但职责不同：`agent`（对话）与 `character`（7 Tab 监控/诊断）**不是同一职责**；`settings`（系统诊断）与 `knowledge`（文档检索）**不是同一职责**。
- **不得**在主仓导航加入 `missing.html`（当前会 404 / 无后端接口）。
- 本次瘦身应优先解决 **I-1 / I-2 / I-3 / I-4**：建立真实二级层级、统一智能助手入口、把病例链路收拢、消除重复的能力展示；**不改变**任何后端 API、数据模型、授权机制与业务模块边界。

> 本报告不含新导航方案。方案见 `RE0-V5-NAVIGATION-TARGET.md`。
