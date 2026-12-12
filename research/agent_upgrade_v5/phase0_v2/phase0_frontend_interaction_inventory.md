# 操作 0-4｜前端功能盘点

**批次**：`V5-BATCH-20261106-001`　**性质**：只读，`teeth_viewer_web.html` 零改动
**缩写**：`TVW`=`src/ui/teeth_viewer_web.html`(4503 行)；`APP`=`src/server/app.py`；`V5`=`src/server/v5_agent_api.py`；`WB`=`src/ui/v5/pages/workbench.html`；`APIJS`=`src/ui/v5/js/api_client.js`

## 一、旧页面控件与事件

静态 HTML 控件 **54 个**（`TVW:1348-1779`），运行时模板生成控件 **14 个**（`TVW:2253-2945,3391-3465,4459`），合计 **68 个**。分类：

| 类别 | 数量 | 代表控件（行号） |
|---|---|---|
| 导航/入口 | 4 | `✦ 使用新版本`(`TVW:1348`，用户授权新增)、`旧版 ↗`(`TVW:1704`，**死链 `/simple`**)、侧栏/折叠 |
| 模式与聊天 | 12 | 手动/自动(`1393-1394`)、规则/模型/专业版(`1404-1406`)、📎(`1417`)、`chatInput`(`1420`)、发送(`1422`) |
| 分割参数与执行 | 8 | `jawType`(`1440`)、`dropZone`(`1464`)、`assumeCrown`(`1477`)、⚙ 进行牙齿分割(`1482`) |
| 本地/预处理 | 6 | 本地查看(`1457`)、快速查看 3D(`1495`)、查看预处理(`1509`)、切割预览(`1517`)、`localDropZone`(`1527`) |
| 结果与导出 | 4 | 👁 显示全部(`1544`)、💾 下载 STL(`1547`)、📦 全部下载(`1550`)、✨ 数据增强(`1555`) |
| 折叠区/查询 | 9 | 历史记录/QC/历史任务/MCP/模型信息/高级设置 + QC 查询(`1583`)、任务刷新(`1605`)、MCP 刷新(`1621`) |
| 视图控制 | 6 | ⟳ 重置(`1667`)、▦ 线框(`1668`)、↻ 旋转(`1669`)、📸 截图(`1670`) + 顶栏 3 图标 + 键盘 R/W/A/P/S(`2042-2053`) |
| 弹窗/遮罩 | 3 | `loadingOverlay` 四步进度(`1751-1771`)、`toothModal`(`1775-1783`) |
| 动态生成 | 14 | 聊天确认/取消(`2286-2293`)、计划确认(`2539-2542`)、文件卡操作(`2593-2599`)、任务卡确认/取消/QC(`2709-2731`)、牙齿列表(`3459`)、切割下载(`4459`) |

模块作用域可见性：所有 inline `onclick` 依赖函数均显式挂 `window`（`TVW:2176-2185,2871-2874,3166-3170,3231-3235,4071-4072,4304`）。**例外**：`loadServerTooth()`（`TVW:3468`）既未挂 window 也从未被调用 → 死代码（见缺陷 D-1）。

## 二、事件 → 网络链路追踪（关键 12 条）

| 触发 | 事件函数 | 参数收集 | HTTP | Flask | 响应处理 | 错误处理 | 加载态 | 数据刷新 | 跳转 |
|---|---|---|---|---|---|---|---|---|---|
| 连接(`1691`) | `connectServer:2118` | `serverIP`→`getServerUrl:2106` | `GET /` (5s) | `APP:744` | 置 `serverBase`、解禁 `btnLoadList` | 红点/Toast `2150-2157` | `btnConnect.disabled` | 自动 `loadSamples()` | 无 |
| 专业版欢迎(`1406`) | `addChatWelcome:2303` | 无 | `GET /api/identity` | `APP:333` | 身份/能力概况 | `.catch` 降级文案 | 异步填充 | 无 | 无 |
| 📎(`1417`) | `uploadChatFile:2633` | `file`+`conversation_id` | `POST /api/files` (FormData) | `APP:386` | 文件卡+`lastFileIds` | error 气泡 | typing+`chatBusy` | 无 | 无 |
| 发送(专业版) | `sendChatText:3011` | `{message,session_id,confirm,file_id,action}` | `POST /agent/v3/chat` (180s) | `APP:426` | `appendRouterReply`/计划卡 | `data.msg`→error；180s 专门文案 | typing+禁用 | tool_calls→`loadSamples()` | 无 |
| 发送(rule/vlm) | `sendChatText:3011` | `{message,session_id,agent_mode}` 或 FormData | `POST /agent/chat` | `APP:254` | `appendChatMessage` | `agent_warning` 降级 | typing+禁用 | `sample_name`→3D | 无 |
| ⚙ 分割(`1482`) | `uploadAndSegment:3279` | `file/jaw_type/assume_crown` | `POST /segment` | `APP:763` | `renderServerTeethList` | `code!==0`+Toast | 四步遮罩 | `loadSamples()`+`loadAllTeeth()` | 无 |
| ✨ 增强(`1555`) | `uploadAndSegmentEnhanced:3679` | 同上 | `POST /segment-enhanced` | `APP:872` | `renderEnhancedMesh` | `catch` | 四步遮罩 | **无 `loadSamples()`** | 无 |
| 历史条目(`3391`) | `loadSampleTeeth:3405` | `sampleName` | `GET /api/teeth/{s}` | `APP:996` | 列表+`loadAllTeeth` | `catch` | spinner | GLB 加载 | 无 |
| 牙齿条目(`3459`) | `openToothModal:3901` | index | `GLTFLoader.load(serverBase+glb_url)` | `APP:1233` | 独立 Three 场景 | Toast 加载失败 | 无 | 无 | 同页浮层 |
| QC 查询(`1583`) | `loadQcReport:2876` | `qcSampleInput.value` | `GET /api/qc/{sid}` | `APP:572` | 四态色+reports | 红字 | ⏳ 正在质检 | 无 | 无 |
| 任务刷新(`1605`) | `loadTaskHistory:2909` | `tasksStatusFilter` | `GET /api/tasks?limit=20` | `APP:636` | 行+详情+QC 按钮 | 红字 | ⏳ 加载中 | 无 | 无 |
| 确认/取消 | `confirmTask:2824`/`cancelTask:2839` | `taskId` | `POST /api/tasks/{id}/confirm\|cancel` | `APP:519/530` | `upsertTaskCard`+Toast | Toast | 无 | `startTaskPolling()` | 无 |
| 任务轮询 | `startTaskPolling:2793` | `taskId` | `GET /api/tasks/{id}` (900ms) | `APP:510` | `upsertTaskCard`，终态停 | 卡片内「进度查询中断」 | 无 | COMPLETED→`loadSamples()` | 无 |
| MCP 刷新 | `loadMcpStatus:2967` | 无 | `GET /api/mcp/status` | `APP:583` | 工具清单/最近调用 | 红字 | ⏳ 加载中 | 无 | 无 |
| 下载 STL | `downloadServerSTL:4018` | `sample_name/tooth_name` | `POST /api/download-to-desktop`（**相对路径**） | `APP:1253` | Toast | Toast | 无 | 无 | 无 |
| 预处理/切割 | `runPreprocAction:4314` | `file/jaw_type` | `POST /preprocess-view\|/cut-preview` | `APP:1045/1148` | `renderPreprocView/renderCutView` | Toast | 四步遮罩 | 无 | 下载链接 `target=_blank` |
| 本地查看 | `loadLocalMesh:4172` | 本地 File | **无 HTTP**（FileReader+Three 解析） | — | 场景+统计 | Toast | 四步遮罩 | 无 | 无 |

## 三、完整用户操作链路（6 条）

### 链路 1｜手动分割（直连推理旁路，最完整）
`点击 ⚙ 进行牙齿分割`(TVW:1482) → `uploadAndSegment()`(:3279) → 自动 `connectServer()` → 收集 `jaw_type`(:3295)/`assume_crown`(:3319)/`file` → `POST {serverBase}/segment`(:3327) → `segment()`(APP:763) → `get_model()`(APP:134) + `predict_single()`(predictor.py:1679，调用点 APP:807-815) → ⚠ **未经** ToolRegistry 权限/确认/审计/产物登记，也**不经 TaskService 落库** → `OUTPUT_DIR/<sample>/`（STL+GLB+manifest）→ 响应 `{code:0,teeth:[{name,glb_url}]}` → `renderServerTeethList()`(:3439) → `loadSamples()`(:3369) → `loadAllTeeth()`(:3569) → `GLTFLoader` 逐颗 `GET /output/...` → 16 色 `TOOTH_COLORS` 着色 → `resetView()` → 统计/图例更新。
**未实现环节**：任务落库、QC、`task_events`、SSE、权限/审计/产物登记。

### 链路 2｜专业版对话 → Plan → 确认 → 任务 → 3D/QC（经工具层）
`专业版`(:1406) → `GET /api/identity` → 📎 → `POST /api/files` → 文件卡 → 发送 → `POST /agent/v3/chat`(APP:426) → `AssistantPipeline.answer()`(scripts/agent_pipeline.py:105) → `AgentRouter.route(defer_plan=True)` → `TaskService.start()`(service.py:137) 写 SQLite → 响应带 `task_id/plan` → 计划卡 + `renderPlanSteps()`(:2442) → 「✅ 确认执行」→ `POST /api/tasks/{id}/confirm` → `TaskService.confirm()` → `TaskExecutor`(单 worker) → `ToolRegistry.call('run_segmentation')`(tools/project_tools.py:180/418) → `SegmentationBackend.run()`(backends/segmentation.py:76) → `predict_single()`(:179) → `OUTPUT_DIR/<sample>/` → 900ms 轮询 `GET /api/tasks/{id}` → COMPLETED → 「📂 在 3D 查看器加载」→ `GET /api/teeth/{sid}` → GLB → 3D；「🧪 查看 QC 报告」→ `GET /api/qc/{sid}` → `run_full_qc()`(qc.py:234) → 四态渲染。
**未实现**：SSE 消费（全文件 0 命中 `EventSource`）、轮询退避、`plan_version` 恒 1、取消仅步骤边界生效。

### 链路 3｜QC 四态
展开 QC → 输入病例 ID → `loadQcReport()` → `GET /api/qc/{sid}` → `run_full_qc()`（4 子检测）→ 四态色渲染。**QCReport 为内存 dataclass，无落库、不绑定 task/artifact**。

### 链路 4｜历史病例 + STL 导出（**链路断裂，静态确证**）
连接成功自动 `loadSamples()` → `GET /api/samples` → 点击条目 → `GET /api/teeth/{name}` → 3D 加载 → 期望「💾 下载 STL」→ `POST /api/download-to-desktop`。
⚠ `btnDownloadSTL`/`btnDownloadAll` 初始 `disabled`(`TVW:1547,1550`)，**唯一启用点** `loadServerTooth()`(:3474-3475) 从未被调用；`downloadServerSTL()` 首行 `if (currentServerToothIndex < 0) return`(:4019)，该变量初始 -1 且仅在死函数内赋值 → **标准链路中两个下载按钮恒不可用**。另两个 fetch 用相对路径、未拼 `serverBase`（远程服务器场景会打到页面 host）。

### 链路 5｜本地/预处理/切割（无 AI 或旁路）
本地 FileReader + 手写 OBJ 解析 / PLYLoader / STLLoader（无 HTTP）；预处理 `POST /preprocess-view`；切割 `POST /cut-preview` → 写 `output/cut_preview/*.obj` → 下载链接。

### 链路 6｜V5 新工作台（对比）
`/v5/pages/workbench.html` → `restoreSession()` `GET /api/v5/sessions/{sid}/messages` → `checkHealth()` → 拖拽或 📎 选文件 → `addFiles()`(WB:301) 仅入队 → 发送 → `uploadPending()` → `POST /api/v5/files`（FormData `files[]`）→ 按 `original_filename` 回填 `file_id` → `POST /api/v5/chat`(`file_ids`) → 归属校验 403 → `context.attach_file(path)` → `V5Agent.handle()` → 响应 plan → 渲染「✓ 确认执行 / ✕ 拒绝」→ `POST /api/v5/chat`(`action=confirm`) → 2s 轮询 `GET /api/tasks/{id}`。
**未实现**：3D 视口为占位容器、`api.plan/capabilities/sessions/tasks/taskEvents/cancelTask/files` **前端 0 调用**、`api.files()` 指向不存在的 `/api/files/list`。

## 四、旧页面引用的全部 API（21 条）

`/`(GET)、`/api/identity`、`/api/files`(POST)、`/api/tasks/{id}`、`.../confirm`、`.../cancel`、`/api/tasks?limit=20`、`/api/qc/{sid}`、`/api/mcp/status`、`/agent/v3/chat`、`/agent/chat`、`/segment`、`/segment-enhanced`、`/api/samples`、`/api/teeth/{s}`、`/preprocess-view`、`/cut-preview`、`/api/download-to-desktop`、`/api/download-all-to-desktop`、`/output/{path}`、`/v5/pages/workbench.html`。
额外：`/simple`（**后端无此路由，死链**）、`https://unpkg.com/three@0.160.0/...`（外部 CDN）。
后端存在但旧页未消费：`GET /api/files/{file_id}`、`GET /api/tasks/{id}/events`(SSE)、`GET /agent/vlm/status`、`GET /viewer`。

## 五、新 UI 现状与九页面差距

`src/ui/v5/` 共 11 文件：`index.html`(57)、`pages/workbench.html`(502)、`pages/tasks.html`(12,占位)、`pages/viewer.html`(11,占位)、`pages/settings.html`(28,仅健康六层)、`js/api_client.js`(78)、`js/store.js`(86)、`js/states.js`(51)、`css/tokens.css`(40)、`css/components.css`(46)。

对照 `research/agent_upgrade_v5/u2/U2_high_fidelity_design/` 的 9 个设计 HTML：

| 设计文件 | 实现 | 判定 |
|---|---|---|
| `00_index.html` | `src/ui/v5/index.html` | ⚠ 简化替代（4 入口卡 ≠ 九页总索引） |
| `01_main_workbench.html` | `pages/workbench.html` | ⚠ 部分：布局骨架在，3D/工具/牙位/产物均占位 |
| `02_3d_workspace.html` | `pages/viewer.html` | ⚠ 占位，明确「阶段 3 接入」 |
| `03_task_center.html` | `pages/tasks.html` | ⚠ 占位，明确「阶段 2 接入」 |
| `04_case_files.html` | **无** | ❌ 完全缺失 |
| `05_artifacts_qc.html` | **无** | ❌ 完全缺失 |
| `06_tool_capability.html` | **无** | ❌ 完全缺失 |
| `07_settings.html` | `pages/settings.html` | ⚠ 部分：仅健康六层 |
| `08_states_gallery.html` | **无** | ❌ 完全缺失 |

**结论**：实际 5 个 HTML（4 pages + index），有对应的 4 个全为开发态/占位；**4 个设计页完全缺失**。九页面整合尚未启动（与 `a1u3_impl/A1U3_implementation_task_board.md:14` 「阶段 5 九页面整合 ⬜」一致）。注：`A1U3_phase1_delivery_report.md:15` 的「九大区域」指单页九个视觉区块，**不是九个页面**。

## 六、已知缺陷登记（静态确证，未运行验证）

| ID | 缺陷 | 证据 |
|---|---|---|
| D-1 | 两个下载按钮恒 `disabled` | `TVW:1547,1550,3474-3475,4019`；`loadServerTooth:3468` 无调用点 |
| D-2 | 下载/批量下载用相对路径，未拼 `serverBase` | `TVW:4027,4053` |
| D-3 | `/simple` 死链 | `TVW:1704`，34 条规则无此路由 |
| D-4 | SSE 端点存在但前端 0 消费；新前端当 JSON 调用 | `APP:539-569`；`api_client.js:67` |
| D-5 | `api.files()` → `/api/files/list` 后端无路由，被静默吞错 | `api_client.js:69`；`APP:416-420` |
| D-6 | 多处 `innerHTML` 直插后端 `msg` 未转义（潜在 XSS） | `TVW:3340,3360,3419,2901` |
| D-7 | `renderPlanSteps` 无效属性 `style2=` 与重复 `style` | `TVW:2493-2494,2928-2930` |
| D-8 | 增强模式 `glb_url:null` 使单牙弹窗加载非法 URL | `TVW:3886-3889,3951` |
| D-9 | `store.js:64` `schedule(p._key \|\| p)` 传对象作 key，页面隐藏恢复重调度存疑 | `src/ui/v5/js/store.js:64`（静态推断，UNKNOWN） |
| D-10 | 900ms 轮询无退避、无断网恢复验证 | `TVW:2820`；`v5_technical_debt.md:TD-13` |
| D-11 | 左浮动菜单 7 项中 4 项为 `<span>` 无 href 无事件 | `WB:164-173` |

## 七、文档差异（摘要）

- 历史文档基于 TVW 4478 行快照，当前 4503 行 → **所有 TVW 行号 +25**；`app.py` +5（历史 1333 → 1338）
- `u0/U0_frontend_audit.md:48` 称「前端无 Plan/Step 渲染」→ ❌ **重大不符**：`TVW:2442 renderPlanSteps()`、`TVW:2684 renderTaskCard()` 真实存在
- `u0/U0_frontend_audit.md:33` 把 UI 文案「已落盘 output/agent/plans/」误列为 API
- `u0/U0_backend_capability_map.md:35` 称「V5Agent 未接 HTTP」→ ❌ **已过时**：`APP:114-115` 已注册蓝图
- `a1u3_impl/A1U3_frontend_migration_matrix.md:34` REDESIGN 分类计数自相矛盾（列 10 个 ID 却写 9；5+2+9+1+0=17≠18）
- `a1u3_impl/A1U3_implementation_task_board.md:27` 列 `poller.js` → ❌ 文件不存在（实际轮询在 `store.js:32-76`）
- `A1U3_phase1_delivery_report.md:54` 漏列 `/api/v5/files`；`:65` 路由计数 33 为唯一端点口径，规则数为 34

## 八、未知项

1. 本批次未启动浏览器，D-1/D-3/D-8/D-9 均为**静态代码推断**，需浏览器实跑确证 → UNKNOWN
2. 设计稿 `U2_high_fidelity_design/v1_0/` 与根目录 9 个同名 HTML 的内容差异未逐行比对 → UNKNOWN
3. `phase0/phase0_review_report.md` 约 343 行具体断言未逐条回查 → UNKNOWN
4. TVW 函数总数（历史称 75）未点算 → UNKNOWN
