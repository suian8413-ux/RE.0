# U2 组件清单

**版本**：v1.0（2026-11-06）· U3 实施的组件开发清单

## 一、基础组件

| 组件 | 变体 | 设计稿出处 |
|---|---|---|
| Button | primary / ghost / confirm(琥珀) / danger-confirm | 全部页面 |
| Badge（状态徽章） | run / wait / ok / fail / cancel / review / four-state tool | 03/06/08 |
| Card | 面板卡 / 计划卡 / 指标行 | 01/03/05 |
| Toast | info / warn / error | 01（:1722 现有体系沿用） |
| Modal | 单牙详情 / 二次确认 | 02 |
| Input + 附件条 | 文本框 + 文件 chip | 01 |
| Toggle | on / off | 07 |
| Progress bar | 任务进度 / 步骤进度 | 03 |
| Timeline（事件流） | 圆点+连线 | 03 |
| Tooltip / 图例 | 3D 视口图例 | 01/02 |

## 二、业务组件

| 组件 | 数据源 | 设计稿出处 |
|---|---|---|
| NavSidebar（六项+徽章） | /api/tasks 计数 | 全部 |
| TopBar（病例切换/连接/VLM 模式） | /api/samples、/agent/vlm/status | 全部 |
| PlanCard（计划卡片+步骤列表+版本号） | TaskPlan | 01 |
| ExecBar（底部任务执行条） | /api/tasks/<id> 轮询 | 01 |
| TaskCard / TaskDetail | /api/tasks、/events | 03 |
| CaseList / FileRow | /api/files、/api/samples | 04 |
| QCMetricRow / VerdictCard | /api/qc/<s> | 05 |
| FDIChart（牙位图谱） | tooth_*.stl + manifest + qc | 02/05 |
| ToolCard（四态） | capability.list | 06 |
| McpStatusRow | /api/mcp/status | 06 |
| StateGallery | 17 态规范 | 08 |

## 三、现有组件承接（不推倒重来）

- 3D 渲染核心（Three.js importmap、tooth modal、View controls/Legend/Statistics 逻辑）逻辑保留，仅重新布局与视觉化。
- 聊天消息流（双模式、pendingChatFiles、sessionId）逻辑保留。
- Toast / Loading overlay 视觉升级为设计系统规范。

## 四、新增组件（前端不存在，U3 新开发）

PlanCard · ExecBar · TaskDetail 时间线 · FDIChart 状态分区 · ToolCard 四态 · QCMetric 行 · 病例切换器 · 产物追溯链视图。

## 五、文件清单（U2_high_fidelity_design/）

`00_index.html`（总索引）· `01_main_workbench.html` · `02_3d_workspace.html` · `03_task_center.html` · `04_case_files.html` · `05_artifacts_qc.html` · `06_tool_capability.html` · `07_settings.html` · `08_states_gallery.html`
