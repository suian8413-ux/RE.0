# RE.0 前端审计

> 代码位置：`src/ui/v5/**`（Flask 静态服务 `/v5`）+ 遗留 `src/ui/teeth_viewer_web.html`（`/viewer`）。
> `frontend/` 目录为空；无 package.json、无构建链、无框架。

## 1. 技术栈真实情况

| 项 | 事实 |
|---|---|
| 框架 | 无。原生 HTML + CSS 变量 + ES Module（`<script type="module">`） |
| 构建 | 无。文件由 Flask 直接静态返回（`v5_agent_api.py:342-349`） |
| 依赖 | 无 npm 依赖；Three.js **只在旧查看器**通过 unpkg CDN importmap 引入（`teeth_viewer_web.html:1785-1797`） |
| 页面 | index / workbench / tasks / viewer / settings / character 六页，另有旧 viewer |
| 公共层 | `js/api_client.js`（78 行）、`js/store.js`（77 行）、`js/states.js`（62 行）、`css/tokens.css`（35 行）、`css/components.css`（55 行） |
| 组件化 | 仅 CSS 类约定；无组件库、无模板函数抽象 |

## 2. 页面逐一审计

### 2.1 `/v5/` 入口（`index.html`，~60 行）
- 真实跳转卡片 5 张（工作台/快速分割/三维影像/任务中心/Character），底部保留 `/viewer`。
- 每张卡片带开发状态徽章（阶段 1/2/3 接入），其中任务中心标注“阶段 2 逐步可用”，实际 tasks.html 仍是占位。
- 无数据加载、无 API 调用。

### 2.2 智能工作台（`workbench.html`，555 行）——唯一真实链路页
已真实接入：
- 会话消息恢复：`GET /api/v5/sessions/<sid>/messages`（L321）。
- 六层健康：`GET /api/v5/health`（L330）。
- 上传：拖拽/选择 → `POST /api/v5/files`（L375）。
- 对话：`POST /api/v5/chat`（L402）。
- 计划确认：`action:"confirm"` + `confirmationToken`（L490）；拒绝 `action:"reject"`（L498）。
- 任务轮询：`GET /api/tasks/<id>`（L506）。

未实现/占位：
- 3D 视口：纯占位 + devtag（L235）。
- 牙位图谱：**写死示意**，所有牙位一律 `t-detected`（L525-527），无 QC/样本数据来源，属于“假数据冒充”风险点，必须替换为真实 QC/FDI 结果。
- 侧栏导航：`AI 助手`、`QC 质控`、`导出管理` 是死 `<span>`（L206-210）；`任务中心` 与 `系统设置` 在顶部 tab 与侧栏重复出现（L189-191 / L208-214）。
- 参与者/病例上下文、病例列表、产物下载均无入口。
- 线程错误处理仅有 toast；无空态设计、无离线态。

### 2.3 任务中心（`tasks.html`，12 行）
- **纯占位**。未调用 `/api/tasks`，无任务列表、详情、事件时间线、确认/取消。
- 后端能力（列表/详情/事件/确认/取消）已完整，可直接接入。

### 2.4 三维工作区（`viewer.html`，11 行）
- **纯占位**，无 Three.js、无加载器、无样本列表、无牙位隔离、无 QC/产物面板。

### 2.5 系统设置（`settings.html`，28 行）
- 仅显示 `/api/v5/health` 六层状态。
- 未展示 `/api/v5/capabilities`（14 工具）、`/api/mcp/status`、`/agent/vlm/status`、`/api/identity`。

### 2.6 Character（`character.html` 184 行 + `character_page.js` 202 行）
- 已接 `/api/v5/character`，含快照、适配器、事件流、隔离测试（`/api/v5/character/test`）。
- 视觉与主站 token 部分共用；全局组件 `character_widget.js`（48 行）挂在各页右下角，真实读取 snapshot。
- 结论：功能可用，与其他页面视觉一致性需统一。

### 2.7 旧查看器（`src/ui/teeth_viewer_web.html`，约 4300+ 行）
- Three.js 0.160.0（unpkg importmap）+ TrackballControls + GLTFLoader + STLLoader。
- 真实使用 `/segment`、`/segment-enhanced`、`/preprocess-view`、`/cut-preview`、`/api/samples`、`/api/teeth/<sample>`、`/api/qc/<sample>`、`/api/download*`、`/agent/chat`、`/api/tasks` 等。
- 是可复用的 3D/分割交互参考实现，但直连遗留同步分割端点，且视觉为旧版深色。
- **结论**：新工作站的 3D 能力应从中移植“加载 GLB / 牙位着色 / 隔离 / 视角”逻辑，但业务入口必须走 V5 任务与确认机制。

## 3. 共享层能力与缺口

`api_client.js` 现有方法：chat / sessions / messages / plan / capabilities / health / character / characterTest / tasks / task / taskEvents / cancelTask / files（404 兜底）。

**缺失（后端已存在）**：upload 之外的样本列表、牙齿列表、manifest、QC、identity、mcp status、vlm status、逐牙产物下载 URL、取消/确认（V4 端点）、`/output` 访问。
`store.js`：仅保存 session_id 与最近 task_id（localStorage）；无全局数据缓存/订阅。
`states.js`：任务状态中文映射 + 事件映射；`PAUSED` 语义未接入后端（后端无 PAUSED 状态），显示映射仅为前端兜底。

## 4. 视觉基线（需改造）

- `tokens.css`：页面底色为 `linear-gradient(135deg, #aee3c9 0%, #eaf6f1 45%, #f9d9b8 100%)` —— 大面积渐变，正是用户明确否定的方向。
- 字体栈含 `Georgia` 衬线标题（工作台标题），与医学专业软件气质不一致。
- 玻璃效果散落在工作台内联样式（`rgba(255,255,255,.55)` + `backdrop-filter`），无统一 token。
- 圆角偏大（卡片 28px、按钮 999px），阴影偏软；状态色（teal/cyan/amber）语义未与 QC 四态对齐。
- 响应式仅 1180px / 960px 两档；移动端导航退化为横排，功能可用性未验证。
- 可访问性：`<span>` 伪导航不可聚焦；状态仅靠颜色区分；对比度在玻璃层上偏低（尤其 `--ink-3`）。

## 5. API 覆盖差距（前端已调用 vs 可用）

| 领域 | 后端可用 | 前端现状 | 差距 |
|---|---|---|---|
| Agent 对话/计划/确认 | 5 端点 | 已用 | 需展示计划步骤/工具/授权详情 |
| 文件上传 | 1 端点 | 已用 | 需文件清单、类型校验提示、上传进度 |
| 任务中心 | 4 端点 | **未用** | 全新页面 |
| 样本/病例 | `/api/samples`、`/api/teeth`、`/output/<s>/manifest.json` | **未用** | 全新页面 |
| 三维模型 | GLB 产物 + `/output` | **未用** | 全新 Three.js 工作区 |
| QC | `/api/qc/<sample>` | **未用**（图谱为假） | 真实 QC 面板 + 图谱 |
| 分割参数/直连 | `/segment`、`/segment-enhanced` | 未用 | 作为快速分割兜底（需标注遗留） |
| 产物下载 | `/output/*` | 未用 | 逐牙/整例下载 |
| 能力/身份/MCP/VLM | 4 端点 | **未用** | 设置/能力页 |
| Character | 2 端点 | 已用 | 视觉统一 |

## 6. 测试资产

- `tests/ui_ux/`、`tests/test_ui_credential_flow.mjs`：前端确认凭据流的 Node 断言（依赖真实服务）。
- 无前端单元测试框架；E2E 依赖浏览器人工/自动化脚本。

## 7. 设计约束（来自既有契约文档，必须保留）

- 前端不拼 `/output` 绝对路径以外的后端路径；产物统一由后端给 URL 或 `manifest.json` 表达。
- 确认必须使用服务端 token，前端不得自行“确认步骤号”。
- 视觉为 Light Liquid Glass，但医学影像区域允许深色专业背景；旧版深色整站不得复用。
- 不引入构建链时可维护性要求：模块化 JS + 显式 import，避免全局脚本。
