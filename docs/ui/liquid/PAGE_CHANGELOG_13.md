# 13 个 V5 页面改造清单

任务：`RE0-V5-LIQUID-FUSION-002`
范围：入口页 + 12 个业务页。所有页面共用 `liquid.css` 外壳/玻璃/间距层；下表只列页面级增量。

| # | 页面 | 文件 | 本轮视觉与布局改造 | 动效/交互 | 证据 |
|---|---|---|---|---|---|
| 1 | 入口页 | `src/ui/v5/index.html` | 1850× 玻璃主卡、46px 标题、右侧纯 CSS 液态玻璃示意（导航+内容融合缩略）、3 个数据事实条、12 个入口改 3 列（原 8 + 3 个 footer 入口 + 分割） | 主卡 `mPop`、逐项 `mRise` 40ms 递增、入口卡 hover 抬升/左侧色条、玻璃示意浮动 | [entry-1440.png](evidence/entry-1440.png) |
| 2 | 工作台总览 | `overview.html` | 统计卡语义化：病例薄荷、任务青蓝、等待确认>0 橙色、QC<70% 红色；Agent 洞察从固定浮层改为流内紫色玻璃条；图表/病例 18–20px 间距 | 统计数字滚动、图表 Tooltip、洞察条渐显、卡片 hover | [overview-1440.png](evidence/overview-1440.png)、[overview-375.png](evidence/overview-375.png) |
| 3 | 工作台 | `workbench.html` | 解除 `height:100vh` 锁定；右栏 400px；底部 3 面板 1.35fr/1fr/1fr；工作流标签 nowrap；迷你统计 2×2（窄屏）；隐藏桌宠 | 导航联动、视口工具条 Morphicons、Agent 发送/思考/确认、工作流步骤真实状态 | [workbench-1440.png](evidence/workbench-1440.png)、[workbench-375.png](evidence/workbench-375.png) |
| 4 | 病例管理 | `cases.html` | 4 统计卡 + 2 图表 + 筛选条；长 case id 换行、单元格 14px；表格 662=662 无横向滚动；详情栏 392 | 行选中、详情渐入、筛选 segmented 换行、图表 Tooltip | [cases-1440.png](evidence/cases-1440.png) |
| 5 | 三维工作站 | `viewer.html` | 3 栏 264/1fr/340；场景信息下移 56px 与工具条分层；报告图 4 列（≤1320 2 列）；QC 语义色；隐藏桌宠 | STL 真实加载、线框、牙位 eye Morphicons、工具按压、报告图预览 | [viewer-1440.png](evidence/viewer-1440.png)、[viewer-375.png](evidence/viewer-375.png) |
| 6 | Agent 工作区 | `agent.html` | 布局 620–900px 可伸缩；消息/计划/确认区 13–20px 间距；隐藏重复桌宠；输入 placeholder 缩短 | 真实消息发送、思考指示、计划卡片、确认/授权、Morphicons 发送图标 | [agent-1440.png](evidence/agent-1440.png) |
| 7 | 分割工作区 | `segment.html` | 上传/参数/最近任务 3 段式；按钮 36–44px；参数表单 16px 间距；Agent 侧栏 392 | 上传 chip、Morphicons 上传→check、生成计划、确认卡（未执行） | [segment-plan.png](evidence/segment-plan.png) |
| 8 | 任务中心 | `tasks.html` | 5 统计卡桌面一行（1240/900/480 降级）；筛选 7 项可换行；详情 440；50 行列表行高 60 | 任务选择、时间线/步骤、状态徽标、筛选切换 | [tasks-1440.png](evidence/tasks-1440.png) |
| 9 | QC 质控 | `qc.html` | 语义 hero（PASS 绿/WARN 橙/FAIL 红 + 5px 左边条）；报告/检查/牙位图谱；无病例空态 | 重新质检 Morphicons、报告折叠、牙位 tooltip、图表 | [qc-1440.png](evidence/qc-1440.png)、[qc-empty.png](evidence/qc-empty.png) |
| 10 | 文件与产物 | `artifacts.html` | 4 统计卡、文件网格 200px、报告图 4 列、右侧会话/下载说明；空态归零；报告图计数修复 | 文件选择、下载选中、图片预览浮层、刷新 Morphicons | [artifacts 证据见 business_test.json](evidence/business_test.json) |
| 11 | 知识库 | `knowledge.html` | 主搜索区 + 结果 380px 侧栏；引用卡片 16×18px；结果段落 1.75 行高 | 真实 BM25 检索、引用 path/heading/lines、搜索按钮 Morphicons | [knowledge 证据见 business_test.json](evidence/business_test.json) |
| 12 | 系统设置 | `settings.html` | 2 列面板、14 项能力表、6 层健康、MCP/VLM/Character 分区；表格滚动容器 | 健康轮询、能力表 hover、MCP 状态、Character 详情 | [settings-1440.png](evidence/settings-1440.png) |
| 13 | Character | `character.html` | 280/1fr/360 三栏、20px 间距、舞台圆角 20；标签 42px；时间线/Agent 行窄屏换行；导航 active 图标 smile-plus | 标签切换、角色形态、80 条时间线、运行时状态 | [character-1440.png](evidence/character-1440.png) |

---

## 共用改动（13 页均生效）

1. 引用 `liquid.css`（在 `app.css` 之后、`character.css` 之前）。
2. `body[data-page]` 设置每页环境色（mint/cyan/violet/orange/pink/slate），顶栏与主面板产生可感知色温。
3. 导航液态融合、选中块、触手、Morphicons 点击联动。
4. 页面标题 30px + 54px 渐变短线；内容块 520ms 逐块进入。
5. 面板/统计/表格/按钮/输入/徽标全面放大内边距与高度。
6. 900/720/480 三档响应式；375px 0 横向溢出。
7. `prefers-reduced-motion` 全量降级；页面隐藏暂停非必要光效。

---

## 页面级缺陷修复

| 页面 | 修复 |
|---|---|
| QC | 无病例时不再永久显示“正在读取病例与质检报告…”，改为空态 + 新建分割入口 |
| 产物 | 无病例时 4 个统计卡归零，文件/报告区显示空态 |
| 产物 | 报告图数量先取真实数量，再显示加载进度，避免“1 / 已就绪 4/4” |
| 病例 | 长 case id 换行 + 收紧内边距，消除表格横向滚动 |
| 任务 | 5 卡不再出现第 5 张单独占一行的失衡 |
| 工作台 | 工作流 5 步不再逐字竖排 |
| 工作台/视口 | 375px 工具条与场景信息不再重叠 |
| Agent/工作台/视口/分割 | 隐藏重复桌宠，避免遮挡关键内容 |
| Agent | 输入 placeholder 不再被截断 |
