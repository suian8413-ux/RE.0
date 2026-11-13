# RE.0 V5 导航瘦身验收报告

**任务编号**：RE0-V5-IA-SIMPLIFICATION-001
**阶段**：第六阶段（Verify）　**日期**：2026-11-12
**分支**：`feature/v5-ia-simplification-001` @ `D:/RE.0_ia_simplify`
**判定依据**：真实浏览器渲染 + 真实 Flask 服务 + 静态守卫 + 后端回归，不使用截图代替功能验收

---

## 1. 验收环境

| 项 | 值 |
|---|---|
| 前端静态服务 | `127.0.0.1:8766`（仅静态，用于 DOM 探针） |
| 主仓对照静态服务 | `127.0.0.1:8767`（验证既有现象） |
| **真实 Flask 服务** | `127.0.0.1:8768`（隔离工作树，`/health` 200） |
| 浏览器 | 无头 Chrome（headless=new），1440×900 与 900×700 |
| 测试方式 | 项目自执行脚本 + `.mjs` 守卫（该环境**未安装 pytest**） |

## 2. 导航验收（§8.1）

### 2.1 真实服务下 12 页 DOM 实测

| 页面 | 一级 | 二级 | 展开组 | 选中 active | 结果 |
|---|---|---|---|---|---|
| overview | 7 | 12 | 1 | overview | OK |
| workbench | 7 | 12 | 1 | workbench | OK |
| cases | 7 | 12 | 1 | cases | OK |
| artifacts | 7 | 12 | 1 | artifacts | OK |
| viewer | 7 | 12 | 1 | viewer | OK |
| segment | 7 | 12 | 1 | segment | OK |
| tasks | 7 | 12 | 1 | tasks | OK |
| qc | 7 | 12 | 1 | qc | OK |
| agent | 7 | 12 | 1 | agent | OK |
| character | 7 | 12 | 1 | character | OK |
| knowledge | 7 | 12 | 1 | knowledge | OK |
| settings | 7 | 12 | 1 | settings | OK |

**12/12 通过**：一级入口可打开、当前组高亮正确、二级项全部在 DOM 中、无死链。

### 2.2 交互探针（真实浏览器 JS 点击）

| 检查 | 结果 |
|---|---|
| 初始展开组数 | 1（当前组） |
| 点击非当前组 toggle | 2（展开生效） |
| 点击当前组 toggle | 仍为 2（**当前组锁定展开**，选中项与胶囊不会消失） |
| `sessionStorage` 持久化 | `{"workspace":true}` 写入成功 |
| 一级项数 / 二级项数 | 7 / 12 |

### 2.3 路由与旧链接（§8.1）

**27/27 全部可达**（200 / 302）：12 个旧页面 URL、`/`、`/viewer`、`/v4`、`/v5/`、8 个关键 API、4 条带参数深链（`?sample=` / `?task=` / `?case=`）。所有旧 URL 保持不变，无需重定向规则。

### 2.4 视觉验收（截图）

- `ia_workbench.png`（1440×900）：7 个一级入口清晰、当前组展开两个二级项、选中胶囊位置正确、**导航与内容区分离、无任何黏连图形**；三维视口 / 统计条 / 三面板 / 右侧对话框全部正常。
- `ia_settings.png`：系统管理组展开、高亮正确、六层健康检查等面板正常。
- `ia_narrow.png`（900×700）：图标模式无文字溢出、7 个一级图标可辨、无布局破坏。

> 截图存于独立工作树 `.screenshots/`（未提交，属临时验收证据）。

## 3. 业务验收（§8.2，逐项如实标注）

| 业务项 | 验证方式 | 结论 |
|---|---|---|
| 病例查看 / 历史 | `cases.html` 200、`/api/samples` 200、真实服务渲染 | 可达（**未执行新建病例写入**） |
| 原始影像 / 病例维度 | `viewer.html` 200、`?sample=` 深链 200 | 可达 |
| 三维模型加载与交互 | `viewer.html` + `ToothViewport` 组件挂载、页面渲染 OK | 页面级通过；**未执行真实 STL 逐牙点击 E2E** |
| 牙齿分割原有流程 | `segment.html` 200、`test_v5_agent_core 16/16`、`test_tool_executor_v5 27/27` | 后端链路通过；**未跑真实分割写产物**（本任务不触碰业务写入） |
| **缺牙分析独立入口** | 审计确认主仓无 `missing.html`、无 `/api/missing/*` | **NOT_APPLICABLE**（仅在 `RE.0_missing` 分支），已在 MIGRATION 记录补入口预案；未造死链 |
| 任务状态 / 历史 / 异常恢复 | `tasks.html` 200、`/api/tasks` 200、`test_v5_agent_core 16/16` | 可达 + 单测通过；**未执行崩溃恢复浏览器 E2E** |
| QC 查看与复核 | `qc.html` 200、`/api/qc/<sample>` 存在 | 页面可达；**未对具体样本跑 QC 报告** |
| Agent 对话 / 规划 / 授权 | `test_b005_r02_confirmation 45/45`、`test_v5_agent_core 16/16`、三页对话框渲染 | 单测通过；**未跑浏览器授权 E2E** |
| Character 状态与 Agent 联动 | `character.html` 200、`/api/v5/character/test` 存在、settings 面板正常 | 页面可达；**联动行为未做端到端** |
| 文件与产物访问 / 下载 | `artifacts.html` 200、`/output/<path>` 路由存在 | 路由可达 |
| 知识库访问 | `knowledge.html` 200、`/api/v5/chat` 200 | 页面可达；**未执行实际检索**（索引首次会自动重建） |
| 工具能力访问 | `settings.html` 200、`/api/v5/capabilities` 200 | 通过（agent 页已去除重复展示） |
| 系统设置 / 运行状态 | `settings.html` 200、`/api/v5/health` 200 | 通过 |

> 按任务书 §8.2 要求，未运行或本身不具备条件的项目**明确标注**，未计入「本次瘦身成功」，也未伪造通过。

## 4. 自动化测试（§8.3）

### 4.1 新增 IA 守卫

`tests/test_v5_ia_navigation.mjs`：**18 PASS / 0 FAIL**（层级 7×12、旧 URL 不丢、当前组展开与锁定、持久化、面包屑、会话统一、重复消除、缺牙死链防护、无 gooey 回归）。

### 4.2 既有 UI 守卫（实施前 → 实施后对比）

| 测试 | 实施前 | 实施后 | 变化 |
|---|---|---|---|
| `test_ui_credential_flow.mjs` | 16 / 0 | 16 / 0 | 无 |
| `test_ui_finalization.mjs` | 15 / 0 | 15 / 0 | 无 |
| `test_v5_motion.mjs` | 21 / 0 | 21 / 0 | 无 |
| `test_v5_liquid_fusion.mjs` | 14 / **6** | 14 / **6** | 无（**实施前既有失败**：断言已移除的液态桥样式） |
| `test_v5_ia_navigation.mjs`（新增） | — | 18 / 0 | 新增 |

**未删除任何测试、未放宽任何断言**。既有 `test_v5_liquid_fusion.mjs` 的 6 个失败保持原样并如实记录。

### 4.3 后端回归（主仓完整运行时基线）

后端代码与工作树逐文件 hash 一致（`router.py` / `prompts.py` / `agent.py` / `assistant_identity.py` 等均 SAME），本次**零后端改动**。

| 测试 | 结果 |
|---|---|
| `test_v5_agent_core.py` | 16/16 |
| `test_b005_r02_confirmation.py` | 45/45 |
| `test_tool_executor_v5.py` | 27/27 |
| `test_agent_tools.py` | 2/2 |
| `test_intent_routing.py` | 17 项全过 |
| `test_mcp_server.py` | 29 项全过 |
| `test_project_retrieval.py` | 7/7 |
| `test_router_safety.py` | 14 项全过 |

**8/8 通过**。

> 独立工作树内 `test_intent_routing.py` / `test_router_safety.py` 曾出现失败，根因为该树缺少主仓 gitignored 运行时数据（`output/_agent/` 等），检索索引内容不同；后端源码 hash 完全一致，故以主仓完整基线结果为准，未做任何代码"修复"来掩盖环境差异。

### 4.4 语法检查

- `shell.js` / `liquid_nav.js` / `charts.js`：模块语法 OK。
- 12 个页面内联 `<script type="module">`：**12/12 语法 OK**。
- 12 页真实服务渲染：12/12 无导航缺失。

### 4.5 一个既有现象的排查（非回归）

纯静态服务（无后端）下 `workbench.html` 的模块脚本不执行完、导航为空。用主仓旧版对照确认 **主仓同样为 0 / `rail` 空**；隔离探针（只加载 `shell.js`）得到 7/12/展开/高亮全对；真实 Flask 服务下 `workbench` 得到 **7/12/1/active=workbench/`ac-log`=1**。结论：静态服务的既有现象，非本次改动引入。

## 5. 瘦身效果统计（§8.4，实测）

| 指标 | 修改前 | 修改后 |
|---|---|---|
| 一级导航数量 | 12 个平铺可点项（4 个仅视觉分组） | **7 个一级入口** |
| 二级导航数量 | 0 | **12** |
| 独立页面数量 | 12 | **12（一个未删）** |
| 重复功能入口 | Agent 对话 3 处且会话互不相通；工具能力/身份 2 处 | 3 个对话入口共享**同一会话**；能力/身份 **1 处**权威展示 |
| 重复组件 | `createAgentConsole` 3 处、`ToothViewport` 2 处、`archHTML` 4 处 | 组件复用**未变**（入口整合，未重写业务，按任务书 §6.2 允许） |
| 页面跳转层级 | 1 级平铺 + 网状互跳 | **2 级层级** + 网状互跳（互跳 href 一个未改） |
| 原有功能保留率 | 基线 12 页 | **12/12（100%）**，旧 URL 27/27 可达 |
| 后端 API / 数据结构变化 | — | **0 / 0** |

> 数字来自 DOM 实测、源码计数与路由请求，未编造；「重复组件」按任务书允许保留底层独立运行，未强行重写，故如实记为未减少。

## 6. Git 状态与提交范围

| 项 | 值 |
|---|---|
| 工作树 | `D:/RE.0_ia_simplify`（新建） |
| 分支 | `feature/v5-ia-simplification-001` |
| **主提交 commit hash** | **`67a4d8d`**（23 个文件；本报告 hash 补记另见后续文档修订提交） |
| 主仓分支 | `feature/v5-ui-morphicons-001`（**未改变**） |
| 提交范围 | 前端 `shell.js` / `app.css` / 12 个页面 HTML、4 个基线同步文件、1 个新增 IA 守卫、5 份报告 |
| 未提交 | `.screenshots/` 临时截图、主仓其他 AI 的未提交改动 |
| merge / push | **均未执行** |

## 7. 未完成事项与剩余风险

| # | 事项 | 等级 | 说明 |
|---|---|---|---|
| 1 | 缺牙分析未进入主仓导航 | 中 | 主仓无页面/接口；合并 `RE.0_missing` 后按 MIGRATION §5 补入口，且需解决 `NAV_GROUPS` 冲突 |
| 2 | `test_v5_liquid_fusion.mjs` 6 个既有 FAIL | 中 | 实施前即存在，断言旧液态桥样式；未删除/放宽，建议后续单独整理该历史测试 |
| 3 | 多项业务未跑端到端 | 中 | 见 §3 表格标注；本任务不触碰业务写入，避免在验收中生成新产物 |
| 4 | 独立工作树缺运行时数据 | 低 | 2 个后端测试在该树内表现不同，已在主仓完整基线复验通过 |
| 5 | Character / Agent 联动未做 E2E | 低 | 页面与接口可达，融合成果未改动 |

## 8. 最终状态判定

**PASS_WITH_WARNINGS**

理由：全站审计、目标 IA、映射表、实施、真实浏览器验收、路由验收、静态守卫与后端回归均已完成，12 个页面与全部旧路由 100% 保留、零后端改动、未破坏其他 Agent 成果；但仍存在上述 5 项**明确、已记录、非阻断**的事项（缺牙分支待合并、历史测试 6 个既有失败、部分业务未跑 E2E），因此不判定为无条件 `ENGINEERING_PASS`。

> 未测试、未实现或仅有设计的内容均未被报告为完成。
