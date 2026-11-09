# 九页面与 17 项功能状态矩阵（B004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：B004-01（子件 2/6）｜权限 R0｜状态 **VERIFIED**（只读事实）｜证据等级 VERIFIED
**目标**：U2 v1.1 与当前实现逐页对照；17 项功能六态标记，禁止把 MOCK/PLACEHOLDER/STATIC 当真实
**执行内容**：只读 `U2_high_fidelity_design/` 9 页、`src/ui/v5/` 11 文件、`api_client.js`、`app.py`/`v5_agent_api.py`
**测试命令**：无｜**证据路径**：`g1_acceptance_plan.md`、下方逐项行号
**风险**：4 页完全缺失、3 页占位｜**未完成**：真实验收｜**权限使用**：R0｜**生产数据前后核对**：零变化｜**下一步**：补实现后重验

## 1. 九页面对照表

| U2 v1.1 设计（均在 `research/agent_upgrade_v5/u2/U2_high_fidelity_design/`） | 行数 | 当前实现 | 差异 | 缺失功能 | 验收标准 |
|---|---:|---|---|---|---|
| `00_index.html` | 37 | `src/ui/v5/index.html`(57) | 简化替代：4 入口卡，其中 2 个 `cursor:default` 不可点击(`index.html:38-47`) | 九页总索引 | 导航可达全部 9 页 |
| `01_main_workbench.html` | 449 | `pages/workbench.html`(502) | 布局骨架在；**3D/牙位/产物/工具能力为占位或缺失**；色彩令牌不一致（`tokens.css:4-11` vs U2 `:7-13`） | 3D 真实视口、产物、QC、工具能力 | 五区域真实可用 |
| `02_3d_workspace.html` | 112 | `pages/viewer.html`(11) | **占位**，`:10` 自述「阶段 3 接入」 | 全部 | Three.js 真实视口 |
| `03_task_center.html` | 136 | `pages/tasks.html`(12) | **占位**，`:11` 自述「阶段 2 接入」 | 全部 | 真实任务列表/时间线 |
| `04_case_files.html` | 98 | **无** | **完全缺失** | 全部 | 病例+文件管理 |
| `05_artifacts_qc.html` | 99 | **无** | **完全缺失** | 全部 | 产物追溯 + QC |
| `06_tool_capability.html` | 88 | **无** | **完全缺失** | 全部 | 八工具四态 |
| `07_settings.html` | 76 | `pages/settings.html`(28) | 部分：仅健康六层（`settings.html:14-27` 真实调 `api.health()`） | Agent 偏好/数据存储 | 六层 + 设置项 |
| `08_states_gallery.html` | 51 | **无** | **完全缺失** | 全部 | 17 状态卡 |

**结论**：U2 九页 → 当前 **5 个 HTML**（含 index），其中 3 个占位、4 个完全缺失。`U2_high_fidelity_design/00_index.html:35` 门禁写明「设计稿须经用户审阅确认后，方可进入 U3 前端实施」。

## 2. 主工作台五区域对照（U2 `01_main_workbench.html` vs 实现）

| 区域 | U2 设计 | 当前实现 | 判定 |
|---|---|---|---|
| Agent 对话区 | AI 助手列 `:316-348` | `workbench.html:199-222`，真实 `api.chat`(`:355`)、`api.messages`(`:274`)、`api.uploadFiles`(`:328`) | REAL_IMPLEMENTED |
| Plan/Step 任务执行区 | 底部流程面板 `:352-420` | `workbench.html:227-245` + `renderPlan()` `:389-424`（读 `d.plan.steps`）、确认门禁 `:409-423`、任务轮询 `:441-453` | REAL_IMPLEMENTED（5 步名称写死 `:230-234`） |
| **三维影像视口** | 3D 主视口 `:230-314`（核心） | `workbench.html:183-195`：静态 SVG 立方体(`:188`)、空态(`:189-194`)、`:194`「视口：待接入」 | **PLACEHOLDER** |
| 工具能力区 | 工具/状态区 | **无独立区域**；侧栏 `:169`「QC 质控」、`:170`「导出管理」为无 href `<span>`；`api.capabilities()` 前端 0 调用 | **NOT_IMPLEMENTED** |
| 文件与产物区 | 缩略列 `:211-228` | `workbench.html:178-182` 三张空 `.thumb-view`，无产物列表、无 `/output/` URL | **PLACEHOLDER** |

## 3. 17 项功能六态矩阵（`REAL_IMPLEMENTED / MOCK / PLACEHOLDER / STATIC / NOT_IMPLEMENTED / UNVERIFIED`）

| # | 功能 | 判定 | 证据（行号） |
|---|---|---|---|
| 1 | 文件上传 | **REAL_IMPLEMENTED** | `workbench.html:216-220,301-341`；`api_client.js:51-57`；`v5_agent_api.py:220-272`（`validation_status="not_validated"` 未做网格校验） |
| 2 | OBJ/STL 加载 | **NOT_IMPLEMENTED** | `workbench.html:189-192`、`viewer.html:10`；v5 全树无 Three.js/loader/canvas |
| 3 | 三维模型显示 | **PLACEHOLDER** | `workbench.html:183-195` |
| 4 | 牙位展示 | **MOCK** | `workbench.html:455-469` 硬编码 FDI 数组(`:457`)、固定状态(`:463-464`)、`:247`「设计语义 · 阶段 3 接真实 QC」 |
| 5 | Agent 消息 | **REAL_IMPLEMENTED** | `api_client.js:44-49`；`workbench.html:355-357,371-387`；`v5_agent_api.py:94-217` |
| 6 | Plan 展示 | **REAL_IMPLEMENTED** | `workbench.html:371-379,389-424`；`v5_agent_api.py:184-190` |
| 7 | Step 状态 | **REAL_IMPLEMENTED**（骨架静态） | `workbench.html:394-408`；`states.js:28-32`；5 步名称写死 `:230-234` |
| 8 | 工具能力状态 | **NOT_IMPLEMENTED** | 无该区；`api_client.js:62` 定义但 0 调用；后端 `v5_agent_api.py:304-308` 已存在 |
| 9 | 任务执行 | **REAL_IMPLEMENTED**（触发/轮询链路），端到端 GPU 分割 **UNVERIFIED** | `workbench.html:426-432,441-453`；`v5_agent_api.py:151-177` |
| 10 | 真实分割产物 | **PLACEHOLDER** | `workbench.html:178-182`；`app.py:1233-1236` 路由真实但前端 0 消费 |
| 11 | QC 结果 | **NOT_IMPLEMENTED** | `workbench.html:247`；`api_client.js` 无 qc 方法；`app.py:572-573` 存在但 0 调用 |
| 12 | 导出 | **NOT_IMPLEMENTED** | `workbench.html:170` 无 href span；`app.py:1253,1280` 未调用 |
| 13 | 错误提示 | **REAL_IMPLEMENTED** | `api_client.js:24-35,38-40`；`workbench.html:358-360,372` |
| 14 | 加载状态 | **REAL_IMPLEMENTED**（局部） | `workbench.html:88,326,331,346`；`components.css:34-35`；主体无 spinner |
| 15 | 空状态 | **STATIC** | `workbench.html:189-194,206,240-243` 写死 |
| 16 | 网络异常状态 | **REAL_IMPLEMENTED** | `api_client.js:31-35`；`workbench.html:289-293`；`store.js:40-42` |
| 17 | 任务恢复状态 | **NOT_IMPLEMENTED** | `workbench.html:272-278` 仅恢复消息；`states.js:22` `pause_resume:false` |

**统计**：REAL_IMPLEMENTED 8 / NOT_IMPLEMENTED 5 / PLACEHOLDER 2 / MOCK 1 / STATIC 1；另 1 项端到端 UNVERIFIED。**无一项**因「页面存在」被算作真实功能。

## 4. 风险与未完成

- 4 个设计页完全缺失、3 个占位 → G5（九页面）与 G1 均不具备通过条件
- 参考图 `comparison/reference_image_original.jpg` 真实存在（1536×1024），但 `U2_reference_image_analysis.md:12` 记 1120×720，尺寸矛盾 UNKNOWN；比对对象是 U2 设计稿截图，**不是当前实现**（无实现截图）
- `api_client.js:67` 把 SSE 端点当 JSON 消费（`CF-001` BLOCKING）；`:69` `/api/files/list` 无效调用
- `store.js:64` 疑似缺陷（静态推断 UNVERIFIED）
- 全部真实验收需用户单独授权；本批次只做只读盘点
