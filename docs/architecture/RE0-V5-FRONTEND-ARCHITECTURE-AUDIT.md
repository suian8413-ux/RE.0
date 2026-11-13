# RE0-V5-FRONTEND-ARCHITECTURE-AUDIT

> 任务编号：RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 · 阶段三交付物
> 审计对象：worktree `D:/RE.0_perf` @ `feature/v5-frontend-performance-001`（基线 596851e）
> 审计方式：全量源码走读（12 页面 + 20 JS 模块 + 服务端路由）+ 真实浏览器行为验证 + 三个并行专项审计
> 配套文档：性能数据见 `docs/performance/RE0-V5-FRONTEND-PERFORMANCE-BASELINE.md`

---

## 1. 总体架构判定

**当前是纯 MPA（多页应用），无任何客户端路由，无构建步骤，无框架。**

- 每个业务页面是完整 HTML 文档（`src/ui/v5/pages/*.html`，12 个），由 Flask 蓝图直接静态伺服（`v5_agent_api.py:579-586`）。
- 导航点击被 `shell.js:364` 的 document 级监听器拦截 → 播放 300ms 液体圆幕离场 → `location.href` 整页跳转 → 新文档 `boot-transition.js` 预铺圆幕 → 外壳重建 → 420ms 圆幕收缩（`page_transition.js:18-19`）。
- 无打包器（无 package.json）、无构建产物；JS 为浏览器原生 ES Module；Three.js 经 importmap 引本地 vendor（1.21MB）。
- 页面脚本模式高度统一：`mountShell({active,title,parent,showWidget})` + 页面级 IIFE。这种一致性是架构升级最有利的条件。

## 2. 页面与路由

### 2.1 页面清单与导航结构（现状）

7 个一级组、11 个二级项（67a4d8d 导航瘦身成果）：

| 一级组 | href（一级直达） | 二级项 |
|---|---|---|
| 智能工作台 workspace | workbench.html | 工作台总览 overview.html · 工作台 workbench.html |
| 病例中心 case-center | cases.html | 病例管理 cases.html · 文件与产物 artifacts.html |
| 影像分析 imaging | viewer.html | 三维工作站 viewer.html · 分割工作区 segment.html |
| 任务与质控 quality | tasks.html | 任务中心 tasks.html · QC 质控 qc.html |
| 智能助手 assistant | agent.html | Agent 工作区 agent.html · Character character.html |
| 资源中心 resources | knowledge.html | 知识库 knowledge.html |
| 系统管理 system | settings.html | 系统设置 settings.html |

**与任务书目标结构（7.1 节）的差距**：
1. `智能助手` 以 agent.html 为一级直达、Character 为二级 → 目标：**Character 为唯一入口**（产品决策 1.1）。
2. artifacts（文件与产物）挂在病例中心下 → 目标：并入**质量与交付**（产品决策 1.2）。
3. knowledge（知识库）挂在资源中心下 → 目标：并入**系统设置**（产品决策 1.3）。
4. Character 不在当前组时需 2 跳才能到达（先点一级 agent.html，再点二级 Character）。
5. 目标结构中的「缺牙分析」为预留项（页面和服务正式集成后接入），本期不做占位导航。

### 2.2 深链参数（必须在 SPA 化后保留）

| 页面 | 参数 | 行为 |
|---|---|---|
| workbench / cases / viewer / qc / artifacts / agent | `?sample=` | 命中下拉候选则加载，未命中回退 pickPreferred |
| tasks | `?task=` | 打开任务详情，history.replaceState 回写 |
| qc / artifacts / viewer | `?sample=` | history.replaceState 回写 |
| overview / segment / character / knowledge / settings | 无 | — |

## 3. 公共资源

- **每页固定成本**：5 个 CSS + 12–20 个 JS 模块 + shell/morphicons/健康轮询初始化。基线实测每次导航 15–32 个请求（即使全部缓存命中也重新发起条件请求）。
- **服务端零缓存策略**：Flask 默认 `SEND_FILE_MAX_AGE_DEFAULT=None`，无 Cache-Control/immutable/版本指纹；1.21MB three.module.js 每次导航都走 ETag 304 验证。
- **Three.js**：单副本本地 vendor（r0.160.0），仅 `viewport.js:3-5` 消费（THREE + STLLoader + TrackballControls）；GLTFLoader/OBJLoader 在 V5 中零引用。importmap 只在 workbench/viewer 两页定义。workbench/viewer 冷加载各 1.3MB JS。
- **Morphicons**：120KB vendor 动态 import 单飞（morphicon.js:14-41），失败降级静态 SVG，不阻断主流程；每页导航 hydrate 导航图标。
- **charts.js**：手写 SVG 零依赖图表库（298 行），纯函数，无状态，复用良好。

## 4. 状态管理现状

| 状态 | 位置 | 生命周期 | 评估 |
|---|---|---|---|
| Application State（健康、能力） | shell.js health polling 30s + api | 每页文档重建 | ✅ 语义清晰 |
| Case Context | store.currentCase（localStorage `v5_current_case`） | 跨页持久 | ✅ |
| Agent Session | sessionStorage `v5_session_re0`（agent/segment/workbench 三页共享） | 标签页级 | ✅ 已统一（67a4d8d 成果） |
| Knowledge 检索会话 | sessionStorage `v5_session_knowledge` | 独立 | ⚠️ 合理（隔离意图），但走 chat 管道 |
| Character State | 无前端会话；CharacterRuntime 只读镜像 | — | ✅ 无第二真相 |
| Task State | 各页面自取（TaskService 为后端唯一事实源） | 每页 | ✅ 后端权威 |
| 数据缓存 | data/cases.js（manifest/qc Map 无 TTL + 负缓存 bug；samples 20s TTL）、data/stats.js（60s TTL + inflight 去重） | 每页文档（MPA 下每次导航作废） | ⚠️ SPA 化后自动变跨页共享 |
| 统一轮询层 | store.js startPolling/pollTask | **死代码，零使用** | ❌ 4 套裸轮询并存 |

**已确认的状态类缺陷**：
1. `store.js:63-64` 轮询恢复 bug：`schedule(p._key || p)` 传入对象而非 key，页面隐藏一次后所有轮询**永久停止**。
2. `cases.js:25-28` manifest 负缓存：失败结果永久缓存 null，刷新页面前无法恢复。
3. `artifacts.html:192` 会话文件面板读取从未写入的 key（`v5_session_agent/workbench/segment`），功能实际失效。
4. `overview.html:296` Agent 洞察 5s 轮询无 visibility 处理、无停止条件。
5. `character_client.js:56-60` 隐藏分支语义反转：隐藏时 1500ms 间隔**比可见态 2000ms 更频繁**，且忽略错误退避。

## 5. Agent 与 Character 真实机制

### 5.1 Agent Console（agent_console.js，774 行，组件化良好）
- 工厂 `createAgentConsole({root, sessionKey, onTask, onResult, ...})`，返回 send/submit/attachFiles/dispose 等完整实例 API（:743-773）。
- 使用方 3 页：agent.html:68、segment.html:120、workbench.html:409，**sessionKey 全部为 `v5_session_re0`**。
- 轮询：`startPolling(taskId)` 裸 setTimeout（首拍 900ms → 2200ms → 异常退避 5s，终态自停）。
- **授权流（B005-R02 一次性凭据，安全机制完整）**：后端 `ConfirmationLedger.issue()` 签发 `token_urlsafe(16)` 绑定 `(conversation_id, plan_id, plan_version, step_id)`，TTL 600s；前端 `authorize()` 走 `action:'confirm'` + `confirmation_token`，CONFIRM_TIMEOUT 25min 与后端 900s 工具预算对齐；拒绝/重规划走 `action:'reject'/'replan'` 后端作废凭据；`state.authorizing` 防双击；`lastResultKey` 去重结果卡。
- 刷新恢复：sessionStorage 读回 sessionId → `GET /api/v5/sessions/<sid>/messages` 全量重放 200 条（**未用 after_seq 增量**）；**凭据 token 不恢复**（符合安全设计：一次性凭据必须重新生成计划重新授权）。
- `agent.dispose()` 已定义但全库零调用（MPA 下导航即销毁；**SPA 化后必须接 cleanup 注册**）。

### 5.2 Character 侧（解耦的只读镜像，无第二真相）
- `character_client.js`：唯一数据源 `GET /api/v5/character`；`mapEventToMessage` 15 词协议映射；poller 2s。
- `character_page.js`：状态总览/Agent 监控/时间线/桌宠面板/隔离测试（`POST /api/v5/character/test`，测试事件走隔离 CharacterManager，与真实业务零耦合）。**全程无 sessionId、不调 chat**。
- 后端 `GET /api/v5/character` 的 events 直接取 `TaskService.tasks.recent_events(80)`——与 agent_console 轮询的 `/api/tasks/<id>` 同源。**不存在两套任务状态真相**。
- `character_widget.js`（全局挂件）：完整实现但**全部 6 个传参页面均 `showWidget:false`，处于休眠**。

### 5.3 Agent/Character 融合差距（对照产品决策 1.1 与任务书 7.3）
| 要求 | 现状 | 差距 |
|---|---|---|
| Character 唯一导航入口 | 智能助手组一级=agent.html | 需反转：一级=Character，Agent 能力内嵌 |
| Agent 能力全部进入 Character | agent.html 独立页面承载对话/历史/授权 | 需把 agent_console 工作区并入 character.html |
| 不能出现两个对话界面/两套历史 | 已是同一组件 + 同一 sessionKey | ✅ 结构上已满足，只需页面整合 |
| Character 异常不影响 Agent Core | 后端旁路设计已保证 | ✅ |
| 授权机制保持原样 | 完整 | ✅ 不动 |
| 刷新恢复不恢复旧凭据 | 已满足 | ✅ 不动 |

### 5.4 相关后端端点（前端消费面）
`POST /api/v5/chat`（action=confirm/reject/replan + 一次性 token）· `GET /api/v5/sessions[/sid/messages]` · `POST /api/v5/files` · `GET /api/v5/plans/<id>` · `GET /api/v5/character[/test]` · `GET /api/tasks[/id][/events(SSE)][/cancel]` · `GET /api/v5/health|stats|capabilities` · `/api/samples|teeth|qc/<sample>` · `/output/<path>` 静态产物。**后端 API 本期零修改**（缓存头除外）。

## 6. 质量与交付三页（tasks / qc / artifacts）

### 6.1 功能盘点
- **tasks.html（354 行）**：状态统计卡 + 分布/趋势图 + 7 态筛选 + 最近 50 条列表 + 详情侧栏（计划步骤/结果/核验/SSE 事件时间线 14 类事件 + 断流降级 2.5s 轮询）。跨页枢纽（详情区链到 viewer/qc/artifacts）。
- **qc.html（235 行）**：病例选择 + QC 四态 hero + FDI 检出图 + 检查项分布/横条图 + 分类型报告明细 + manifest/网格指标摘要。`GET /api/qc/<sample>` **服务端每次实时重跑 run_full_qc（无缓存，重）**；"重新质检"= force 绕前端缓存。
- **artifacts.html（279 行）**：产物统计卡 + 类型筛选/搜索/多选下载 + 报告图预览遮罩 + 会话附件只读（**因 key bug 实际失效**）。

### 6.2 三页数据重叠（整合时的去重依据）
| 数据 | tasks | qc | artifacts |
|---|---|---|---|
| api.samples 下拉引导 IIFE | — | ✅ | ✅（与 viewer.html 三连复制，最佳抽取候选） |
| manifest.json | 间接 | 摘要面板 | 产物列表源头 |
| metrics.json | 结果字段 | 网格摘要 | — |
| 任务状态 | 主体（独占 events） | — | — |
| replaceState 回写 | ✅ | ✅ | ✅ |

### 6.3 整合映射（对照产品决策 1.2 / 任务书 7.4）
| 目标区（质量与交付） | 承载内容 | 来源 |
|---|---|---|
| A 任务管理 | 当前任务/队列/进度/历史/详情/取消 | tasks.html 全量迁入 |
| B 质量控制 | QC 四态/检查项/复核入口 | qc.html 全量迁入 |
| C 文件与产物 | 产物浏览/预览/下载/会话附件 | artifacts.html 全量迁入（修 key bug） |
| D 异常与恢复 | 失败原因/事件时间线/重规划 | tasks 详情失败分支（已有）强化入口 |
| E 交付管理 | 多选下载/报告图打包 | artifacts 下载区（已有）扩展汇总视图 |
- 任务/QC/产物**保留独立数据模型与端点**；页面级整合为工作空间 Tab/子区，不合并数据。

## 7. 系统设置与知识库

### 7.1 settings.html（242 行，纯只读）
六层健康（含 model_loaded/gpu）· 助手身份 · 工具能力注册表 · VLM 服务状态 · MCP 生态 + 工具审计 · Character 运行时 · 入口与兼容清单。6 个独立 load 函数 + `Promise.allSettled` 刷新。
**注意：无任何可编辑的模型配置**——模型配置当前只有"运行状态展示"（VLM 面板 + model_loaded 层）。任务书 7.5-B 的"实际可编辑范围以现有权限为准"→ 本期如实保持只读展示，不伪造编辑能力。

### 7.2 knowledge.html（197 行，只有检索没有管理 UI）
检索走 `POST /api/v5/chat` 发 `文档检索：q`（独立会话 `v5_session_knowledge`）→ Agent 意图 → 统一工具 `project.search` → BM25（k1=1.5 b=0.75，语料 docs/project_kb/*.md）。索引重建仅工具层支持（`search_docs rebuild` / stale 自动重建），**页面无上传/删除/重建 UI**。
**对照任务书 7.5-C**："知识库不能因为归入设置就变成只能查看、不能管理" → 整合时需补管理入口（至少：重建索引按钮，走现有工具语义，不新增后端 API 的前提下由 Agent 管道触发；数据来源/索引状态如实展示）。Agent 调用关系（chat 管道）不动。

## 8. Three.js 生命周期

- **ToothViewport（viewport.js，239 行）**：构造即 `setAnimationLoop` 无条件每帧渲染（含无模型空转）；无 visibility/idle 处理；hover 每次 pointermove 全量 raycast 无节流；`preserveDrawingBuffer:true` 常驻。
- `clear()`（切病例自动调用，逐 mesh dispose geometry/material）与 `dispose()`（完整：停循环/断观察器/移除监听/renderer.dispose/canvas.remove，防重入）**实现完备但 dispose 全库零调用（死代码）**——MPA 下靠浏览器销毁文档回收。
- 模型缓存：仅当前病例，无跨病例缓存亦无无限缓存（每次切病例重新从 /output/ 串行加载逐牙 STL，靠 HTTP 缓存）。
- **SPA 化必须**：路由离场时调用 viewport.dispose()；渲染循环加可见性/交互感知暂停。

## 9. 旧路由兼容现状

- `/` → 302 `/v5/pages/overview.html`（RE0_DEFAULT_UI=v4 时回退 /v4）。
- `/v4`、`/viewer` → V4 遗留单文件（显式回退入口）。
- `/health` JSON；V4 时代 API 端点全部保留。
- **不存在** `/tasks`、`/cases` 等 V4 短路径页面路由；12 个 V5 HTML 深链是事实上的 URL 面。

## 10. 重复实现清单（整合时消除）

1. 病例下拉引导 IIFE 三连复制（qc/artifacts/viewer，近乎逐字）。
2. `history.replaceState('?sample=')` 三处相同。
3. segmented 筛选委托同构两处（tasks/artifacts）。
4. 任务状态词表三处映射（tasks.html 内联 / stats.js / states.js）。
5. 4 套裸轮询 vs 1 套死代码统一轮询层。
6. 页面过渡动画预算 720ms（LEAVE 300 + ENTER 420）叠加在每次切换的临界路径上。

## 11. 风险与注意

1. `tests/test_v5_liquid_fusion.mjs` 在基线上有 6 个预先失败（ia-slimming 重构导航后未同步的陈旧断言）；实施时按新架构更新断言（保留意图，不删除）。
2. `D:/RE.0` 主工作树存在未提交的并行导航实验（NavPillController 胶囊方案改动 liquid.css/liquid_nav.js/shell.js/cases.html 等 13 文件）——本任务基线取已提交的 596851e，未触碰该未提交修改，后续需对账。
3. v5-integration 分支（融合线）前端为旧 5 页结构，不含液态 UI；其成果在后端机制层，合并时前端以本线为准。
4. `/api/qc/<sample>` 服务端实时重跑 QC——前端优化可缓存，但不得伪造"已重检"。
5. WebGL 上下文上限（~16 个）：SPA 化后 viewer/workbench 反复进入必须可靠 dispose（PoC 已验证 create/dispose ×3 循环稳定）。
