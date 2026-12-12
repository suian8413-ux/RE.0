# RE.0 页面完成清单

> 口径：只标记代码与运行证据支持的状态；“完整”指主路径可用，不代表医学质量验证。
> 截图目录：`docs/frontend_rebuild/screenshots/`。

## 1. 页面总览

| # | 页面 | 路由 | 状态 | 主要能力 |
|---|---|---|---|---|
| 0 | 入口 | `/v5/` | 完整 | 真实健康探测、六个业务入口、旧查看器入口 |
| 1 | 工作台 | `/v5/pages/workbench.html` | 完整 | 病例选择、真实 3D、Agent 计划/授权/进度、真实牙位图、工作流程/任务信息 |
| 2 | 病例管理 | `/v5/pages/cases.html` | 完整（有限制） | 目录扫描、manifest 聚合、搜索/颌筛选/排序、详情、QC、报告图、产物直下 |
| 3 | 三维工作站 | `/v5/pages/viewer.html` | 完整 | 真实 STL 加载、旋转/缩放/平移、牙位选择/隔离/显隐、线框、截图、QC、产物、报告图 |
| 4 | 分割工作区 | `/v5/pages/segment.html` | 完整 | 上传、真实参数说明、Agent 规划、授权、进度、最近任务 |
| 5 | 任务中心 | `/v5/pages/tasks.html` | 完整 | 列表/筛选、详情、步骤、事件 SSE、取消、失败任务产物救援 |
| 6 | QC 质控 | `/v5/pages/qc.html` | 完整 | 四态总览、四类报告明细、牙位状态、manifest/metrics 摘要、重新质检 |
| 7 | Agent 工作区 | `/v5/pages/agent.html` | 完整 | 身份、工具能力、任务历史、对话/计划/授权/结果 |
| 8 | 文件与产物 | `/v5/pages/artifacts.html` | 完整（有限制） | 病例产物、类型筛选、搜索、多选下载、报告图、会话附件元信息 |
| 9 | 知识库 | `/v5/pages/knowledge.html` | 完整 | 经 Agent 的 BM25 检索、path/heading/lines 引用、历史查询 |
| 10 | 系统设置 | `/v5/pages/settings.html` | 完整 | 六层健康、14 工具、身份、MCP、VLM、Character、入口兼容 |
| 11 | Character | `/v5/pages/character.html` | 保留增强 | 原 CHAR 工作台全部标签页 + 全站外壳统一 |

## 2. 逐页说明

### 2.1 工作台
- 真实数据：`/api/samples` 选择病例，`/api/teeth` + `/output/*.stl` 加载 3D，`/output/*/manifest.json` 展示颌/模式/FDI，`/api/qc` 展示四态，`/agent/metrics.json` 驱动牙位网格警告。
- 默认病例：优先选择含 manifest、status=success 且牙数 ≥ 8 的最新病例，避免单牙/冒烟样本作为主展示。
- Agent：复用统一 `agent_console.js`；病例切换时更新上下文与快捷词，快捷词携带真实 sample_id。
- 底部：工作流程来自真实 plan steps；任务信息来自轮询 payload；牙位图谱来自 manifest + metrics，不再是写死示意。
- 空/加载/错误：视口空态、加载进度、WebGL 不可用、病例加载失败均有明确提示。

### 2.2 病例管理
- 统计卡：病例总数、已登记 manifest、上颌、下颌（全部来自真实目录/manifest）。
- 列表：真实 sample 名、输入文件、颌/模式、牙数、manifest 状态、时间。
- 详情：manifest 字段、自动判颌来源/置信度、FDI 图谱、报告图、产物下载、QC。
- 限制：后端没有患者主数据/CRUD/分页，本页不做假字段；默认最多读取 80 个样本。

### 2.3 三维工作站
- Three.js 0.160.0 已 vendor 到 `src/ui/v5/vendor/three/`，离线可用。
- 逐牙 STL 加载，按牙位生成色相；点击牙位聚焦、隔离、显隐、线框、重置、截图。
- 右侧 QC 四类报告、逐牙产物、报告图像；底部报告图可放大。
- 限制：不是 CBCT/DICOM 体渲染；仅表面网格产物。

### 2.4 分割工作区
- 上传区支持拖拽/选择、类型白名单、文件计数。
- 参数区只展示真实契约：自动判颌、后端默认模式、唯一输出目录、服务端凭据授权；不提供无效开关。
- “添加到 Agent 并生成计划”将文件交给 Agent 控制台并发送真实目标；后续计划/授权/进度均在同一控制台。
- 最近任务来自 `/api/tasks` 真实记录。

### 2.5 任务中心
- 状态筛选（待授权/执行中/已完成/失败/已取消/已中断）。
- 详情：plan、步骤状态、进度、错误、结果、完成核验、事件时间线。
- 实时：SSE 优先，连接失败/结束降级为 2.5s 轮询。
- 取消：调用 `/api/tasks/<id>/cancel`，文案明确“安全点停止”。
- 重启恢复：顶部提示 INTERRUPTED 任务数量，声明不自动重跑。
- 失败救援：当任务被判 FAILED 但 plan 中已有 `output_dir`，展示黄色提示、输出目录与三维/QC/产物入口（见 `business_validation.md`）。

### 2.6 QC 质控
- 四态总览、四类报告（result/output/task，input 视请求而定）逐项 check。
- 牙位状态由 manifest.fdi_ids + metrics.summary 推导，明确“程序质检 PASS ≠ 医学正确”。
- 重新质检通过 `getQc(name, {force:true})` 绕过前端缓存。

### 2.7 Agent 工作区
- 控制台：历史恢复、文件附件、计划卡、授权条、任务进度、结果卡、知识引用。
- 右侧：身份与能力状态、当前任务、14 工具、任务历史。
- 失败任务同样显示真实结构化步骤结果（`renderStepResults`）。

### 2.8 文件与产物
- 病例产物：manifest.json、逐牙 STL/GLB、报告 PNG；类型筛选与搜索；多选下载。
- 报告图像：4 张 overview，缺失自动隐藏。
- 会话附件：从 `/api/v5/sessions/<sid>/messages` 的 `metadata.attachments` 读取文件名/大小/sha；后端无源文件下载端点，页面明示只读元信息。

### 2.9 知识库
- 查询经 `/api/v5/chat` 触发知识意图，Agent 调用 `search_docs`；展示 path/heading/lines/score 与片段。
- 不伪造独立搜索 API；历史查询保存在 localStorage。

### 2.10 系统设置
- 健康六层、身份、14 工具表（权限/确认/超时/状态）、MCP、VLM、Character。
- VLM 8s 超时显示“未响应”，主服务不受影响；MCP 如实显示 stdio `not_applicable`。
- 明确声明无账户/角色权限体系。

## 3. 未完成 / 不在范围

| 项 | 原因 |
|---|---|
| CBCT/DICOM、MPR、体渲染 | 后端不存在该管线 |
| 患者主数据、病例 CRUD、用户/角色权限 | 后端无此模型 |
| 独立知识库搜索 HTTP API | 后端只有 `search_docs` 工具 |
| 上传源文件浏览器下载 | 后端没有文件列表/下载端点 |
| 任务中心直接确认 | 确认必须携带 Agent 会话下发的服务端一次性 token；任务中心只提供取消与详情，确认在 Agent 控制台完成 |
| 自由 LLM 规划、新工具、新任务类型 | 核心语义受保护，未改动 |

## 4. 2026-11-09 多彩化与数据可视化增强（VISUAL-002 补充批次）

依据用户补充设计要求（辅助五色 / 彩色卡片 / Liquid Glass 扩展 / 真实数据图表），规范见 `ui_design_spec.md` §2.1、§3、§11。

**新增基础设施**
- `tokens.css`：`--aux-mint/cyan/violet/orange/pink` 辅助五色四元组。
- `src/ui/v5/js/charts.js`：手写 SVG 图表模块（环形/趋势/柱状/横向条形/迷你趋势 + tooltip + 空态），零依赖。
- `src/ui/v5/js/data/stats.js`：`/api/v5/stats` 适配层（60s TTL）。
- `src/server/v5_agent_api.py`：新增只读 `GET /api/v5/stats`（全量任务状态/14 日趋势/耗时百分位/QC overall 分布/output 病例扫描/上传量），60s 缓存；不改动任何既有端点。

**逐页接入（全部真实数据）**
| 页面 | 新增 |
|---|---|
| 入口 | 六卡图标位辅助五色区分 |
| 工作台 | 视口下 `.wb-insight` 统计条：执行中/今日完成/待确认/失败彩色 mini 卡 + 近 14 日任务量 sparkline（失败整条隐藏不阻塞） |
| 病例管理 | 4 统计卡 tint 化；颌分布环形图 + 近 14 日新增趋势 + 每例牙数分布柱状图 |
| 任务中心 | 5 张总览 tint 卡（全部/执行中/已完成/待确认/失败）+ 状态分布环形图（状态语义色）+ 近 14 日任务量趋势（新建/完成双系列） |
| QC 质控 | 检查项结果分布环形图 + 各类检查通过数横向条形图（实时 /api/qc 聚合） |
| Agent 工作区 | 身份卡内嵌能力状态环形图（可用/降级/不可用/未实现） |
| Character | 总览卡轻度 tint；事件时间线 tab 事件类型分布横向条形图 |
| 玻璃 | Character 悬浮组件、Agent 授权条、输入区快捷 chips 轻玻璃化 |

**语义色约定**：状态/QC 图表一律用状态四态色（失败=红、待复核=薰衣草），构成类图表按 `CHART_PALETTE` 五色顺序；详情见规范 §11。

## 5. 2026-11-10 高色彩低密度改版（VISUAL-002 参考稿批次）

依据用户参考设计稿升级为「高色彩、低数据密度 + 满屏液态玻璃」方向，规范见 `ui_design_spec.md` §1/§2.2。

- **新增页面 `overview.html` 工作台总览**（run.py 默认入口已指向）：四张粉彩大统计卡（环形 emoji 徽章 + 大数字 + 真实周环比）、近 7 日三系列胶囊柱状图（新建/完成/失败）、QC 质量分布环形图 + 侧栏统计、最近病例表（状态来自最近关联任务）、左下 Agent 洞察玻璃卡（CharacterRuntime 快照 5s 轮询）、「✦ 数据摘要」渐变按钮（本机真实统计即时生成）。
- **后端**：`/api/v5/stats` daily 增加 `failed` 按日计数（真实失败任务）。
- **全站外壳**：页面背景改薄荷基色彩色渐变（玻璃可感知的前提）；侧栏改为悬浮圆角玻璃卡（22px），激活项青→蓝渐变胶囊白字；导航改 emoji 彩色图标并新增「工作台总览」项；顶栏/连接胶囊/头像玻璃化。
- **组件**：`.stat` 升级为大卡（148px 高、36px 数字、右上环形徽章）；`barChart` 支持多系列分组与胶囊圆棒（rx=barW/2、零值不画）；图表 tooltip 改白玻璃；`CHART_PALETTE` 换鲜艳五色。
- 验证：8 页内联脚本语法通过；浏览器实测 overview/workbench/tasks/cases 截图于 `screenshots/ui_overview_colorful.png` 等。
