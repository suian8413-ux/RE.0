# A1U3 前端技术路线契约（A1U3_frontend_technology_contract.md）· v1.0

**日期**：2026-11-06 · **对应差异项**：D6 · **前置**：用户在 A1U3 联合核对确认环节对"原生 HTML/JS"路线的认可（preflight D6 建议）。

## 1. 技术栈（冻结）

| 层 | 选型 | 依据 |
|---|---|---|
| 页面 | 原生 HTML（服务端静态伺服） | 现有前端即服务端渲染 + 原生 JS（U0 实测）；U2 九页面即 HTML/CSS/SVG |
| 样式 | 原生 CSS + 设计令牌（CSS 变量） | U2 v1.1 视觉体系（薄荷绿/青/白/浅灰、圆角 14px、柔和阴影） |
| 脚本 | 原生 JavaScript（ES Modules） | teeth_viewer_web.html 已用 ES modules（importmap + `import * as THREE`，:1764-1771） |
| 三维 | Three.js r160（复用现有链路，见 3d_viewer_integration_contract） | :1764 |
| 构建 | **无构建链**（不引入 React/Vite/打包器） | 计划书 §8.1；目标完成工作站而非重建技术栈 |
| 实时性 | 轮询（不引入 SSE/WebSocket） | A0 决策；EventSource=0 现状 |

## 2. 项目结构核查（先查后定，不照搬）

现状：`src/ui/` 仅含 `teeth_viewer_web.html` 一个文件（4478 行单文件，聊天/上传/三维/下载全部内联）。

**教训采纳**：计划书 §8.2 明确"不允许退化为单文件架构"——新前端按职责拆分。目录建立在**现有真实结构之上**：

```text
src/ui/v5/                      # U3 新前端（全部新建，零改动既有文件）
├── pages/                      # 九页面（U2 设计稿一一对应）
│   ├── workbench.html          # 主工作台（U3.1，参考图基准）
│   ├── 3d_workspace.html       # 三维影像工作区（U3.2）
│   ├── tasks.html              # 任务中心（U3.3）
│   ├── cases.html              # 病例文件（U3.4）
│   ├── artifacts_qc.html       # 产物与 QC（U3.5）
│   ├── tools.html              # 工具能力中心（U3.6）
│   ├── settings.html           # 设置（U3.7）
│   └── index.html              # 入口/导航（00_index）
├── css/
│   ├── tokens.css              # 设计令牌（颜色/字体/间距/圆角/阴影——从 U2 提取）
│   ├── components.css          # 共享组件（卡片/按钮/弹窗/徽标/加载/错误）
│   └── pages/…                 # 页面级样式
├── js/
│   ├── api_client.js           # 唯一 API 出口（§4）
│   ├── store.js                # 状态管理（§5）
│   ├── poller.js               # 统一轮询（差异化周期，见 api_contract_final §6）
│   ├── modules/
│   │   ├── chat.js             # Agent 对话模块
│   │   ├── plan.js             # Plan/Step 卡片与确认门禁
│   │   ├── timeline.js         # Event 时间线
│   │   ├── files.js            # 文件与产物
│   │   ├── qc.js               # QC 三态分离展示
│   │   └── states.js           # 状态→展示词映射（state_contract 层3）
│   └── viewport/
│       └── viewport_core.js    # Three.js 视口适配（复用方案见 3d 契约）
└── assets/                     # 本地静态资产（含 vendor 化 three.module.js，见 3d 契约离线风险）
```

**伺服方式（A1 实施项）**：经 V5 蓝图（v5_agent_api.py 同文件或独立静态蓝图）以 `send_from_directory` 提供 `/v5/<page>`；app.py 改动仍限于蓝图注册（维持"唯一改动点"纪律）。

## 3. 页面路由与共享（冻结）

| 项 | 决策 |
|---|---|
| 页面间导航 | 顶部+侧栏导航对应 U2 00_index 映射表；页面间 query 传参（?case=…&task=…），不引入 SPA 路由库 |
| 九页统一共享 | 导航/颜色/字体/状态语义/间距/按钮/卡片/弹窗/加载/错误全部来自 tokens.css + components.css（计划书 §8.3） |
| 主工作台 | **以用户参考图与 U2 v1.1 已确认设计稿为准，不得重新发挥布局** |
| 与现有前端兼容 | `/viewer`（teeth_viewer_web.html）原样保留可访问；V4 页面零改动；U3 不复用其 DOM/样式，仅复用三维核心（见 3d 契约） |

## 4. API Client 设计（冻结）

`api_client.js` 唯一出口，页面禁止自行 fetch/拼 URL：

| 能力 | 实现 |
|---|---|
| 统一请求入口 | `request(method, path, {body, params, signal})`；baseURL 相对路径（同源部署，延续现有形态） |
| 统一错误处理 | 解析错误 envelope（ok/error_code/error_message/detail）→ 归一化错误对象；HTTP 非 2xx 不吞 |
| 统一超时 | 默认 15s；chat 请求 30s（规划+执行启动）；轮询 5s |
| 统一响应解析 | envelope → data；type 分发（chat/clarify/plan/task_result） |
| 认证/权限 | **以当前系统实际能力为准**：本地回环部署无认证体系——不虚构 token 逻辑；预留拦截点 |
| 统一轮询 | poller.js 持有全部定时器（任务 2s / 会话 30s / 能力 30s；退避至 30s；终态停止；页面隐藏时暂停） |
| 请求取消与防重 | AbortController；用户消息 client_msg_id 生成（幂等，conversation 契约 §4）；重复提交拦截 |

## 5. 状态管理（冻结）

- 轻量单例 store（无框架）：`{session, messages[], activeTasks{}, capabilities, health}` + 订阅通知。
- **前端不推导任务状态**：一切状态来自响应（state_contract 层3 映射由 states.js 统一执行）；本地仅缓存 + 三元组变更检测（status/updated_at/plan_version，A0 §二）。
- Mock 边界：`mock_adapter.js`（独立文件，显式 `MOCK` 标记 + 顶部横幅提示）；仅布局开发期使用；不写生产数据；每页联调清单逐项替换；阶段 5 与 I0 禁用（改为真实验证记录）。

## 6. 组件复用（冻结）

| 组件 | 使用页面 |
|---|---|
| 状态徽标（12 态 + QC 三态 + FDI 六态语义） | 全部 |
| Plan 卡片（版本/步骤/确认按钮） | workbench / tasks |
| 执行条（stepper + 进度） | workbench / tasks |
| Event 时间线 | tasks / artifacts_qc |
| 文件卡片（白名单上传/类型识别） | cases / workbench |
| QC 结果卡（verdict/复核/验收三行分离） | artifacts_qc / cases / workbench |
| 确认弹窗（WRITE 工具二次确认/覆盖确认） | workbench / artifacts_qc |
| 三维视口容器 | workbench / 3d_workspace |

## 7. 构建与部署（冻结）

无构建步骤：静态文件直接伺服；部署=目录随源码分发；版本号在 settings 页展示（读 /api/v5/capabilities 或健康端点返回的版本字段）。缓存策略：`?v=<hash>` 查询参数版本化静态资源（A1 实现）。

## 8. 与现有前端兼容方案（冻结）

1. teeth_viewer_web.html 与全部 V4 路由零改动（受保护 + 回归门禁 B1-B8）。
2. U3 独立目录（src/ui/v5/），不共用其 CSS/JS（避免牵连）。
3. 双聊天入口并存：U3 主对话走 /api/v5/chat；/agent/chat 与 /agent/v3/chat 保留（旧页面继续服务）。
4. 浏览器兼容目标：Chrome/Edge 现代版（ES Modules + importmap 现状一致）。

**冻结确认**：经用户审查确认后冻结。
