# G1 Mock / 占位 / 静态 / 无效控件全局清单（B004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：B004-01（子件 5/6）｜权限 R0｜状态 **VERIFIED**｜证据等级 VERIFIED（静态代码事实）/ 部分 UNVERIFIED（运行时行为）
**目标**：防止 UI 用模拟数据冒充真实功能；逐项登记数据来源与真实化条件
**执行内容**：只读全量 Grep `src/ui/v5/` 与后端路由
**测试命令**：无｜**证据路径**：`g1_page_feature_matrix.md`｜**风险**：静态按钮易被误算已迁移功能｜**未完成**：真实化需 R3｜**权限使用**：R0｜**生产数据前后核对**：零变化｜**下一步**：按清单逐项真实化

## 1. 全局登记表（指令 §7.3 六态）

| 页面 | 功能 | 数据来源 | 判定 | 当前状态 | 真实化条件 |
|---|---|---|---|---|---|
| `workbench.html` | 3D 视口 | 静态 SVG 立方体 `:188` | **PLACEHOLDER** | `:194`「视口：待接入」 | Three.js 共享模块 + 真实 GLB 加载 + 交互/释放/resize |
| `workbench.html` | 牙位图谱 | 硬编码 FDI 数组 `:457`、固定状态 `:463-464` | **MOCK** | `:247`「设计语义 · 阶段 3 接真实 QC」 | 接 `manifest.json fdi_ids` + QC/人工复核真实数据 |
| `workbench.html` | 三张缩略卡 `:178-182` | 空 div + 渐变背景 `:43` | **PLACEHOLDER** | 无产物/QC 数据 | 接 `/output/<path>` + manifest + `/api/qc` |
| `workbench.html` | 工作流程 5 步名称 `:230-234` | 写死文本 | **STATIC** | 仅文案由 `renderPlan()` 更新 | 由 `d.plan.steps` 全量驱动 |
| `workbench.html` | 初始问候 `:206`、空态 `:189-194`、任务信息 `—` `:240-243` | 写死 | **STATIC** | 非 API 驱动 | 空/加载/无数据状态由真实数据驱动 |
| `workbench.html` | 工具能力区 | 无 | **NOT_IMPLEMENTED** | `api.capabilities()` 定义但 0 调用 | 接 `v5_agent_api.py:304-308` |
| `workbench.html` | QC / 导出 | 无 | **NOT_IMPLEMENTED** | 前端 0 调用 `app.py:572,1253,1280` | 接真实端点 + 产物 |
| `workbench.html` | 任务恢复状态 | 仅恢复消息 `:272-278` | **NOT_IMPLEMENTED** | `states.js:22` `pause_resume:false` | LangGraph 恢复 + 状态对账（G7） |
| `workbench.html` | 文件上传 | 真实后端 `v5_agent_api.py:220-272` | **REAL_IMPLEMENTED** | `not_validated` 未做几何校验 | 补 8 类异常与进度展示 |
| `workbench.html` | Agent 消息/Plan/Step/错误/网络异常 | 真实 API | **REAL_IMPLEMENTED** | 见矩阵 | 已可用（端到端 GPU 分割 UNVERIFIED） |
| `viewer.html` | 三维工作区 | 无 | **PLACEHOLDER** | 11 行、`:10`「阶段 3 接入」 | 完整 3D 工作区 |
| `tasks.html` | 任务中心 | 无 | **PLACEHOLDER** | 12 行、`:11`「阶段 2 接入」 | 真实任务列表/时间线 |
| `settings.html` | 健康六层 | 真实 `api.health()` `:17` | **REAL_IMPLEMENTED** | 仅六层 | 补 Agent 偏好/数据存储 |
| `index.html` | 快速分割 / 3D 工作区入口卡 | 无 | **STATIC** | `:38-47` 两个 `cursor:default` 不可点击 | 对应页面实现后可导航 |
| `04/05/06/08` 四个设计页 | 全部功能 | 无 | **NOT_IMPLEMENTED** | 文件不存在 | 新建真实页面 |

## 2. 无效 / 静态控件清单（不得算已迁移功能）

| 位置 | 内容 | 问题 |
|---|---|---|
| `workbench.html:165,167,169,170` | 侧栏 4 个无 href `<span>`（病例管理/AI 助手/QC 质控/导出管理） | 不可点击 |
| `workbench.html:151` | 顶部「工作台」active span | 静态 |
| `workbench.html:184` | 视口工具条 6 个 `<span>` 图标 | 无 onclick |
| `workbench.html:186` | 右侧 5 个 `.vp-tool` | 无 onclick |
| `workbench.html:188` | 方位立方体 SVG | 静态装饰 |
| `workbench.html:209-212` | 4 个 chip | 仅 `data-fill` 填输入框(`:474`)，不发送 |
| `index.html:38-47` | 2 个 `cursor:default` 入口卡 | 不可点击 |
| `api_client.js:69` | `files()` → `GET /api/files/list` | **后端无此路由**；404 被 `.catch(()=>null)` 静默吞掉；全仓 0 调用 |
| `api_client.js:67` | `taskEvents()` 把 SSE 当 JSON 消费 | `CF-001` BLOCKING（`app.py:539-569` 真实 SSE） |

**前端 0 调用的 7 个 API 方法**：`api_client.js:50,61,62,65,67,68,69`（`sessions`/`plan`/`capabilities`/`tasks`/`taskEvents`/`cancelTask`/`files`）。

## 3. 占位说明文字（明证，非本次推断）

`index.html:41,46,51`；`tasks.html:11`；`viewer.html:10`；`workbench.html:191-192,247,258`；`api_client.js:69`。其中 `workbench.html:258` 自述「3D 视口与工具执行为开发状态（**未冒充真实能力**）」，本清单沿用该口径。

## 4. 疑似缺陷（静态推断，UNVERIFIED，需实跑确认）

| 项 | 位置 | 说明 |
|---|---|---|
| 轮询恢复调度 | `store.js:64` | `schedule(p._key \|\| p)` 传对象作 key；`:62` `pollers.forEach` 回调未接 key |
| SSE 消费 | `api_client.js:67` | 静态可判定协议不兼容，但运行时表现未实跑 |
| `/api/files/list` 落入 404 | `app.py:416` | `phase0_api_inventory.md:128` 自标「静态高置信推断，未实跑」 |

## 5. 与迁移矩阵的对应（交叉检查项）

`v431_migration_matrix.md` 中 `LEG-SEG-001`（快速分割）、`LEG-QC-001`、`LEG-EXPORT-001`、`LEG-FDI-001` 均不得因「新 UI 有静态按钮/示意网格」被标为已迁移。C004-01 的 `legacy_feature_migration_status.md` 已沿用本清单口径。

## 6. 风险与未完成

- 3D 视口、牙位、产物均为占位/Mock → G1 不通过
- 无效控件数量多，易在验收中被误计为功能
- 所有真实化需 R3 主仓代码修改授权；本批次只登记、不修改
- 生产数据前后核对：零变化
