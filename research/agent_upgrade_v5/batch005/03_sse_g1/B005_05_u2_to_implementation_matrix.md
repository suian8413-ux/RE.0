# B005-05 U2 设计稿 ↔ 当前实现对照矩阵

**批次**：`V5-BATCH-20260707-005`｜**任务**：B005-02 子项
**权限**：R0 只读｜**状态**：`VERIFIED`（逐文件实读行数 + 实读内容）
**基准**：U2 v1.1 高保真设计（9 个 HTML 全部存在，已核）
**判据**：**只按代码事实判定，不按「文件是否存在」判定已完成**

---

## 1. 九页面总表

| # | U2 设计稿 | 设计稿存在 | 当前实现 | 行数 | 判定 | 差距 |
|---|---|---|---|---|---|---|
| 1 | `00_index.html` | ✅ | `src/ui/v5/index.html` | 57 | **STATIC**（可导航） | 入口页存在，导航卡片可用；无数据 |
| 2 | `01_main_workbench.html` | ✅ | `pages/workbench.html` | **502** | **REAL_IMPLEMENTED（部分）** | 见 §2 逐区域 |
| 3 | `02_3d_workspace.html` | ✅ | `pages/viewer.html` | **11** | **PLACEHOLDER** | 纯静态渐变块 + 文字「视口容器已就绪」，**无 Three.js、无 loader、无 controls** |
| 4 | `03_task_center.html` | ✅ | `pages/tasks.html` | **12** | **PLACEHOLDER** | 纯静态「阶段 2 接入」，**无 fetch、无列表** |
| 5 | `04_case_files.html` | ✅ | **不存在** | — | **NOT_IMPLEMENTED** | 无页面 |
| 6 | `05_artifacts_qc.html` | ✅ | **不存在** | — | **NOT_IMPLEMENTED** | 无页面 |
| 7 | `06_tool_capability.html` | ✅ | **不存在** | — | **NOT_IMPLEMENTED** | 无页面（注意：`/api/v5/capabilities` 后端已存在） |
| 8 | `07_settings.html` | ✅ | `pages/settings.html` | 28 | **REAL_IMPLEMENTED** | **唯一完整真实页**：调 `api.health()` 渲染六层健康状态，含 `not_monitored` 如实降级 |
| 9 | `08_states_gallery.html` | ✅ | **不存在** | — | **NOT_IMPLEMENTED** | 无页面（状态集仅存在于 `states.js` 代码） |

**统计：9 页 → 真实 2（1 部分 + 1 完整）/ 占位 2 / 缺失 4 / 静态 1。**

## 2. 主工作台逐区域核查（`workbench.html`，502 行）

| 区域 | 行号 | 实现方式 | 判定 |
|---|---|---|---|
| 三栏布局（`wb-center` 等） | `:176-250` | CSS Grid/Flex | **REAL** |
| **3D 视口** | `:183` `id="viewport"`，`:194` 文案「视口：待接入」 | 静态容器 + 文字 | **PLACEHOLDER** |
| Agent 对话区 | `:203-219` | `chatBody`/`chatInput`/`chatSend`/`chatAttach` | **REAL** |
| 消息加载 | `:274` `api.messages()` | 真实端点 | **REAL** |
| 健康探测 | `:283` `api.health()` | 真实端点 | **REAL** |
| 文件拖拽 | `:299` `ALLOWED_EXT` + drop 事件 | 真实 | **REAL** |
| 文件上传 | `:328` `api.uploadFiles()` | `POST /api/v5/files` | **REAL** |
| 发送消息 | `:355` `api.chat()` | `POST /api/v5/chat` | **REAL** |
| 确认步骤 | `:428` `api.chat(action:'confirm')` | 真实端点 | **REAL（后端确认未校验 token）** |
| 拒绝计划 | `:435` `api.chat(action:'reject')` | 真实端点 | **REAL** |
| Plan/Step 流程 | `:228-229` `flowSteps` | 由 `renderPlan` 渲染 | **REAL（静态结构 + 真实数据源）** |
| 任务信息徽标 | `:238` `taskBadge` | `taskState()` 映射 | **REAL（但有 2 个状态词缺失，见 B005-02 §4）** |
| 牙位图谱 | `:247` 文案「设计语义 · 阶段 3 接真实 QC」 | 静态 | **PLACEHOLDER** |
| 任务轮询 | `:443` `api.task(taskId)` | 真实（非 SSE） | **REAL（轮询，非实时）** |
| 3D 模型 | 无 | 无 | **NOT_IMPLEMENTED** |

## 3. 17 项功能六态矩阵（与批次 004 复核并更新）

| # | 功能 | 判定 | 证据 |
|---|---|---|---|
| 1 | 文件上传 | **REAL_IMPLEMENTED** | `workbench.html:328` + `v5_agent_api.py:220-241`（白名单 `.obj/.stl/.ply`） |
| 2 | OBJ/STL 加载（3D） | **NOT_IMPLEMENTED** | 无 loader 代码；`viewer.html` 为静态块 |
| 3 | 三维模型显示 | **NOT_IMPLEMENTED** | 同上 |
| 4 | 牙位展示 | **PLACEHOLDER** | `workbench.html:247` 静态文案 |
| 5 | Agent 消息 | **REAL_IMPLEMENTED** | `:355` `api.chat` |
| 6 | Plan 展示 | **REAL_IMPLEMENTED** | `:377` `renderPlan(d.plan, ...)` |
| 7 | Step 状态 | **REAL_IMPLEMENTED** | `:395-407` `stepState()` + 进度 |
| 8 | 工具能力状态 | **NOT_IMPLEMENTED**（前端） | 后端 `/api/v5/capabilities` 存在；无页面消费 |
| 9 | 任务执行 | **REAL_IMPLEMENTED** | `:443` `api.task` 轮询 |
| 10 | 真实分割产物 | **NOT_IMPLEMENTED** | 无产物列表/加载 |
| 11 | QC 结果 | **NOT_IMPLEMENTED** | 无页面；后端 `/api/qc/<id>` 存在 |
| 12 | 导出 | **NOT_IMPLEMENTED** | 无入口 |
| 13 | 错误提示 | **REAL_IMPLEMENTED** | `toast(..., true)` + `normalizeError` |
| 14 | 加载状态 | **REAL_IMPLEMENTED** | `v5-loading` class 使用 |
| 15 | 空状态 | **REAL_IMPLEMENTED** | `v5-empty` class（如 `tasks.html` 空态） |
| 16 | 网络异常状态 | **REAL_IMPLEMENTED** | `api_client.js:31-35` `NETWORK`/`TIMEOUT` 归一化 + `settings.html` catch |
| 17 | 任务恢复状态 | **NOT_IMPLEMENTED** | 无刷新后恢复订阅逻辑；SSE 未接 |

**统计：REAL 9 / NOT_IMPLEMENTED 6 / PLACEHOLDER 1 / MOCK 0 / STATIC 0（页面级另计）/ UNVERIFIED 1（暂缺）**

> 与批次 004 的差异：**REAL 由 8 增至 9**——因复核发现「错误提示/加载/空态/网络异常」四类均有真实实现（批次 004 记为 1 项合计，本表拆为 4 项并全部核实）。

## 4. 无效/占位/Mock 清单

| 位置 | 内容 | 类型 | 处理要求 |
|---|---|---|---|
| `workbench.html:194` | 「视口：待接入」+ 静态网格 | PLACEHOLDER | **不得作为 3D 已实现证据** |
| `workbench.html:247` | 「设计语义 · 阶段 3 接真实 QC」 | PLACEHOLDER | 同上 |
| `viewer.html` 全页 | 渐变块 + 「Three.js 方案 B 阶段 3 接入」 | PLACEHOLDER | 同上 |
| `tasks.html` 全页 | 「阶段 2 接入」 | PLACEHOLDER | 同上 |
| `api_client.js:69` | `files()` 调 `/api/files/list` `.catch(()=>null)` | **死调用** | 端点不存在（`CF-002`）；静默吞错 |
| `api_client.js:67` | `taskEvents()` | **死方法** | 定义未调用；且实现错误（B005-02 §2） |
| `states.js:12,14,15` | `PAUSED`/`PLANNING`/`QUEUED` | **死键** | 后端不产出 |

**Mock 数量：0**（好消息：没有用假数据冒充真实，全部是「占位」而非「伪造数据」）。
**但「占位无标注」的风险仍存在**：`viewer.html` 的深色渐变块视觉上像视口，若截图验收**极易被误认为已实现** → 必须在验收清单中显式排除。

## 5. U2 视觉基准的关键冲突（`B004-I05` 复核，未解决）

| 冲突 | 一方 | 另一方 | 状态 |
|---|---|---|---|
| 3D 视口底色 | `U2_design_system.md:21` 描述为浅色系 | `U2_high_fidelity_design/01_main_workbench.html` 深青渐变；实现 `viewer.html` 也用深青 `#0f3d33→#1e4a34` | **未裁定**，阻断视觉评审结论 |
| 参考图尺寸 | 设计报告称 1120×720 | 实际参考图 1536×1024 | **未裁定**，视觉比对无法定量 |

**→ 需用户裁定 `D-19`：3D 视口底色以设计稿（深青）为准，还是以设计系统文档（浅色）为准。**

## 6. 结论

| 项 | 结果 |
|---|---|
| 九页面完整度 | **2/9 真实**（1 部分 + 1 完整）、2 占位、4 缺失、1 静态 |
| 主工作台 | **部分真实**：Agent/上传/Plan/Step/任务轮询真实；3D/牙位/产物/QC 缺失 |
| 是否存在 Mock 冒充 | **否** |
| 是否存在占位未标注 | **是**（页面有 devtag 标注，但 3D 渐变块易误认） |
| **G1 是否具备验收条件** | **否**（3 项核心功能必然不通过） |
| 本批次改动 | **零** |
