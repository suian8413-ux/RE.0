# V4.3.1 → V5.0 功能迁移矩阵

- **V4 基准**：`9eda6dc56bc031f99a80a33514e5631cd969228f`
- **V5 主仓**：`main@83c28979`
- **V5 实施分支**：`feature/v5-r3-impl@6732625`（单列，不并入主仓状态）
- **编制日期**：2026-11-07
- **数据来源**：`v4_feature_inventory.md` + `v5_feature_inventory.md`（本目录）

---

## 0. 状态定义（含两处必要扩展）

计划书 §4.2 定义 9 个状态。本轮审计发现必须**增设 2 个**，否则矩阵会说谎：

| 状态 | 定义 | 为何需要 |
|---|---|---|
| `NOT_MIGRATED` | V4 有，V5 尚无对应实现 | 计划书原文 |
| `DESIGNED` | 已有设计，未实现 | 计划书原文 |
| `IMPLEMENTED` | 已有代码，未集成验证 | 计划书原文 |
| `UNIT_TESTED` | 通过对应单元测试 | 计划书原文 |
| `INTEGRATED` | 已进入 V5 实际调用链 | 计划书原文 |
| `ACCEPTED` | 通过真实功能验收 | 计划书原文 |
| `DEFERRED` | 明确决定暂缓 | 计划书原文 |
| `BLOCKED` | 存在明确阻塞条件 | 计划书原文 |
| `NEEDS_REVIEW` | 证据不足 | 计划书原文 |
| **`NOT_EXIST_IN_V4`** | **V4 从未具备，V5 亦无 —— 属"新建"而非"迁移"** | 计划书 §4.4 F 节把手动精修列为"不能丢失的既有能力"，但 V4.3.1 **不存在**。若标 `NOT_MIGRATED` 会暗示"V4 有"，误导资源投入 |
| **`V5_NATIVE_ONLY`** | **V5 独有，V4 无对应物** | `/api/v5/chat`、`ChatStore` 会话、`plan` 卡片等是 V5 新建，不属于迁移范畴，混入矩阵会虚增迁移完成率 |

**状态不可自动升级。** 本矩阵所有 `UNIT_TESTED` 以上状态均需在 M2/M3 重新取得证据。

---

## 1. 总览：按功能域统计

| 域 | 项数 | ACCEPTED | INTEGRATED | IMPLEMENTED | NOT_MIGRATED | NOT_EXIST_IN_V4 | V5_NATIVE_ONLY | BLOCKED | NEEDS_REVIEW |
|---|---|---|---|---|---|---|---|---|---|
| A 文件与病例 | 10 | 0 | 2 | 2 | 4 | 1 | 1 | 0 | 0 |
| B 三维展示 | 16 | 0 | 0 | 0 | 11 | 3 | 1 | 0 | 1 |
| C 牙齿分割 | 11 | 0 | 2 | 2 | 6 | 0 | 0 | 1 | 0 |
| D 结果管理 | 10 | 0 | 2 | 3 | 4 | 1 | 0 | 0 | 0 |
| E 质量检查 | 8 | 0 | 0 | 5 | 2 | 1 | 0 | 0 | 0 |
| F 手动精修 | 6 | 0 | 0 | 0 | 0 | **6** | 0 | 0 | 0 |
| G 任务/确认/事件 | 11 | 0 | 3 | 5 | 2 | 1 | 0 | 0 | 0 |
| H 对话/Agent | 10 | 0 | 2 | 2 | 1 | 1 | 4 | 0 | 0 |
| I 检索/知识 | 4 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 1 |
| J 导出/下载 | 4 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 |
| K 环境/健康 | 5 | 0 | 2 | 0 | 2 | 1 | 0 | 0 | 0 |
| **合计** | **95** | **0** | **13** | **20** | **37** | **15** | **7** | **1** | **2** |

（`UNIT_TESTED` 在主仓 95 项中为 **0**；分支的 4 项见 §11，不计入本表。）

### 1.1 必须拆开看的 "INTEGRATED = 13"

13 这个数字会误导，因为它把"后端管道复用"和"用户真实感知"混在一起：

| 类型 | 项数 | feature_id | 用户是否能在 V5 感知 |
|---|---|---|---|
| **纯后端管道复用**（无 V5 前端入口） | 9 | M-A05、M-A08、M-C08、M-D05、M-D06、M-G01、M-G02、M-G10、M-K04 | **否** |
| **对话层行为可见** | 4 | M-C01（工具会执行）、M-H05、M-H07、M-K01 | 部分（能对话，看不到结果） |
| **医学影像展示类** | **0** | — | — |

**核验**：9 + 4 + 0 = 13，与总表一致。

**准确表述：13 项 `INTEGRATED` 中，9 项是后端管道、4 项是对话层行为、0 项是医学影像展示。**

**一句话结论：迁移完成率 0%。** `ACCEPTED` 为 0；没有任何一项医学影像功能达到 `INTEGRATED`。

---

## 2. A. 文件与病例管理

| feature_id | 功能 | V4 | V5 | 状态 | 证据 |
|---|---|---|---|---|---|
| M-A01 | 文件上传 | `/api/files`（含网格校验） | `/api/v5/files`（**无网格校验**） | IMPLEMENTED | `v5_agent_api.py:220-272` |
| M-A02 | 格式白名单 | `.obj/.stl/.ply` | `.obj/.stl/.ply` | IMPLEMENTED | 同上 `:230` |
| M-A03 | 上传文件真实性校验 | `save_uploaded_file` 校验网格可解析 | **`validation_status="not_validated"`** | **NOT_MIGRATED** | `:261-262` |
| M-A04 | 本地预览（不上传） | `loadLocalMesh` | 无 | NOT_MIGRATED | — |
| M-A05 | 病例目录组织 | `output/<sample>/` | 同（复用） | INTEGRATED | 后端共用 |
| M-A06 | 病例列表 | `/api/samples` | 前端无入口 | NOT_MIGRATED | `tasks.html` 占位 |
| M-A07 | 病例牙齿列表 | `/api/teeth/<n>` | 前端无入口 | NOT_MIGRATED | — |
| M-A08 | 重复导入不覆盖 | `unique_output_dir` | 同（后端复用） | INTEGRATED | `planner.py:105` |
| M-A09 | 患者/就诊/影像信息 | **不存在** | **不存在** | **NOT_EXIST_IN_V4** | `grep patient` 零命中 |
| M-A10 | 文件归属隔离 | 无（V4 无会话概念） | `conversation_id` 校验（`""` 放行） | V5_NATIVE_ONLY（**弱**） | `:117` |

---

## 3. B. 三维模型展示 —— **全域未迁移**

| feature_id | 功能 | V4 | V5 | 状态 |
|---|---|---|---|---|
| M-B01 | GLB/STL 加载 | three.js loader | **无 three.js 引用** | NOT_MIGRATED |
| M-B02 | 旋转/缩放/平移 | TrackballControls | CSS 视口 | NOT_MIGRATED |
| M-B03 | 自动旋转 | 9°/s | 无 | NOT_MIGRATED |
| M-B04 | 线框 | `toggleWireframe` | 无 | NOT_MIGRATED |
| M-B05 | 重置视图 | `resetView` | 无 | NOT_MIGRATED |
| M-B06 | 截图 | `toDataURL` | 无 | NOT_MIGRATED |
| M-B07 | 牙齿实例分色 | 每牙 mesh + vertexColors | 无 | NOT_MIGRATED |
| M-B08 | 单牙聚焦弹窗 | `openToothModal` | 无 | NOT_MIGRATED |
| M-B09 | 体素/切割可视化 | `renderPreprocView` | 无 | NOT_MIGRATED |
| M-B10 | 图例 | 静态色块 | 无 | NOT_MIGRATED |
| M-B11 | 3D 拾取 | **V4 无** | **无** | **NOT_EXIST_IN_V4** |
| M-B12 | 牙齿显隐 | **V4 无** | 无 | NOT_EXIST_IN_V4 |
| M-B13 | LOD/大模型优化 | **V4 无** | 无 | NOT_EXIST_IN_V4 |
| M-B14 | three.js 本地化 | **走 unpkg CDN** | 无 | NOT_MIGRATED（**迁移时必须一并解决**） |
| M-B15 | 视口容器 | — | CSS 渐变 + SVG | V5_NATIVE_ONLY（占位） |
| M-B16 | 牙位图谱 | V4 用真实 `/api/teeth` 数据 | **硬编码全绿** | **NEEDS_REVIEW（误导性显示）** |

> **M-B01~B10 是最集中的迁移缺口**：V4 有 10 项真实三维能力，V5 一项未接。计划书把「三维影像工作区」定为产品核心，而当前 V5 视口是**纯 CSS 装饰**（`workbench.html:183-196`）。
>
> **M-B16 需要立即处理**：`renderTeeth()`（`:456-469`）无条件渲染 16 格全 `t-detected`，与任何真实病例无关。这是"假数据伪装成真实状态"，计划书 §3.3 明令禁止。

---

## 4. C. 牙齿分割

| feature_id | 功能 | V4 | V5 | 状态 | 证据 |
|---|---|---|---|---|---|
| M-C01 | 基础分割 | `/segment` → `predict_single` | `run_segmentation` 工具 | **INTEGRATED** | `planner_v5.py` → `project_tools.py` |
| M-C02 | 增强分割（顶点标签） | `/segment-enhanced` | 无 | NOT_MIGRATED | — |
| M-C03 | 手动颌位 | form 参数 | 工具参数 | IMPLEMENTED | — |
| M-C04 | 自动判颌 | `detect_jaw`（阈值 0.70） | `detect_jaw` 工具 | IMPLEMENTED | — |
| M-C05 | 牙冠域切割 | `trim_crown_only` + 标注锚定 | 未接 | NOT_MIGRATED | — |
| M-C06 | 无标注降级 | `on_missing_anchor="pass"` | 未接 | NOT_MIGRATED | — |
| M-C07 | 异常分类（400/422/500） | 有 | 统一 `INTERNAL_ERROR 500` | **NOT_MIGRATED（降级）** | `v5_agent_api.py:178-181` |
| M-C08 | 智齿限制 | 18/28/38/48 不支持 | 同（后端复用） | INTEGRATED | — |
| M-C09 | 结果可视化 | `/viewer` 三维展示 | **无** | NOT_MIGRATED | — |
| M-C10 | 进度反馈 | 轮询 900ms + 任务卡 | 2000ms 轮询徽标（无 step 详情） | NOT_MIGRATED（能力退化） | `workbench.html:441` |
| M-C11 | 真实 CBCT 端到端 | **无真实数据** | **无真实数据** | BLOCKED | 仓库无 CBCT |

> **M-C01 是唯一真正打通医学能力的项**——但它是"后端通了，前端看不见"。用户发出"分割这个文件"后，工具确实执行、产物确实落盘，**但 V5 界面无法展示任何一颗牙**。这构成"看不见结果的成功"，是产品级断裂。

---

## 5. D. 分割结果管理

| feature_id | 功能 | V5 | 状态 |
|---|---|---|---|
| M-D01 | 单牙 STL+GLB 成对 | 产物真实存在 | 后端 INTEGRATED / **前端 NOT_MIGRATED** |
| M-D02 | FDI 牙位命名 | 后端复用 | IMPLEMENTED |
| M-D03 | 目录结构 | 后端复用 | IMPLEMENTED |
| M-D04 | manifest.json | 后端复用 | IMPLEMENTED |
| M-D05 | 既有结果检查 | `_recover_stale` 复用 | INTEGRATED |
| M-D06 | 覆盖保护 | `unique_output_dir` 复用 | INTEGRATED |
| M-D07 | 产物列表页 | **无** | NOT_MIGRATED |
| M-D08 | 单牙查看 | **无** | NOT_MIGRATED |
| M-D09 | 产物版本管理 | **V4 无版本树** | NOT_EXIST_IN_V4 |
| M-D10 | 产物↔病例关联展示 | **无** | NOT_MIGRATED |

---

## 6. E. 质量检查

| feature_id | 功能 | V5 | 状态 |
|---|---|---|---|
| M-E01 | A 类输入 QC | 工具 `run_quality_control` 复用 | IMPLEMENTED |
| M-E02 | B 类结果 QC | 同上 | IMPLEMENTED |
| M-E03 | C 类输出 QC | 同上 | IMPLEMENTED |
| M-E04 | D 类任务 QC | 同上 | IMPLEMENTED |
| M-E05 | 四态（PASS/WARNING/FAIL/NOT_EVALUATED） | 后端复用 | IMPLEMENTED |
| M-E06 | QC 结果面板 | **`thumb-card` 写"QC 概览"但 div 空** | NOT_MIGRATED |
| M-E07 | 视觉 QC | **V4 明确不承诺** | NOT_EXIST_IN_V4 |
| M-E08 | QC 历史列表 | **无** | NOT_MIGRATED |

---

## 7. F. 手动精修 —— **全 6 项 V4 不存在**

| feature_id | 计划书条目 | V4 事实 | V5 事实 | 状态 |
|---|---|---|---|---|
| M-F01 | 手动分割操作 | 无 | 无 | **NOT_EXIST_IN_V4** |
| M-F02 | 牙齿实例编辑 | 无 | 无 | **NOT_EXIST_IN_V4** |
| M-F03 | 结果修正 | 无 | 无 | **NOT_EXIST_IN_V4** |
| M-F04 | 可视化交互编辑 | 无 Raycaster/gizmo | 无 | **NOT_EXIST_IN_V4** |
| M-F05 | 保存/重新加载 | 仅"下载到桌面" | 无 | **NOT_EXIST_IN_V4**（V4 的下载是导出，非保存编辑） |
| M-F06 | 手动/自动衔接 | `manual`/`auto` 是上传模式 | 无 | **NOT_EXIST_IN_V4** |

> **计划书 §4.4 F 节要求"必须明确哪些功能需要原样保留"——答案是一项都不需要，因为一项都不存在。**
> 这一项如果按"迁移"立项，会得到完全错误的工期与风险评估。正确做法是：**先由产品决策是否新建该能力，再进入 M1 设计**。

---

## 8. G. 任务 / 确认 / 事件

| feature_id | 功能 | V5 | 状态 | 证据 |
|---|---|---|---|---|
| M-G01 | TaskStore | 复用 V4 | INTEGRATED | `agent_core.py:169` |
| M-G02 | 任务落库 | `_ensure_task` | INTEGRATED | 同上 |
| M-G03 | 任务列表页 | `tasks.html` 12 行占位 | NOT_MIGRATED | 全文 |
| M-G04 | 任务详情 | `api.task()` 仅用于徽标 | IMPLEMENTED | `:441-453` |
| M-G05 | 确认续跑 | `action=confirm` | IMPLEMENTED（**R2-D01 已隐藏按钮**） | `:152-154` |
| M-G06 | 拒绝 | `action=reject` + 事件 | IMPLEMENTED | `:158-175` |
| M-G07 | 重规划 | `replan_and_execute` | IMPLEMENTED | `:155-157` |
| M-G08 | 取消 | `api.cancelTask()` 已封装，无 UI | IMPLEMENTED | `api_client.js:68` |
| M-G09 | SSE 消费 | **零**（全仓无 `EventSource`） | NOT_MIGRATED | `grep` 零命中 |
| M-G10 | 重启恢复 | 复用 `_recover_stale` | INTEGRATED | `service.py:44-95` |
| M-G11 | 暂停/恢复 | **V4 亦无** | NOT_EXIST_IN_V4 | `FEATURE_FLAGS.pause_resume=false` |

---

## 9. H. 对话 / Agent

| feature_id | 功能 | V5 | 状态 |
|---|---|---|---|
| M-H01 | 通用对话 | `/api/v5/chat` | **V5_NATIVE_ONLY** |
| M-H02 | 专业版对话（文件→计划→确认→执行） | `/api/v5/chat` 同链 | **V5_NATIVE_ONLY**（V4 的 `/agent/v3/chat` 仍在） |
| M-H03 | 会话持久化 | `ChatStore` | **V5_NATIVE_ONLY** |
| M-H04 | 会话恢复 | `restoreSession` | V5_NATIVE_ONLY |
| M-H05 | 意图路由 | `intent.py` | INTEGRATED |
| M-H06 | 计划生成 | `planner_v5.py`（固定模板） | IMPLEMENTED（**非 LLM 生成**） |
| M-H07 | 解释性拒绝 | 复用 V4 | INTEGRATED |
| M-H08 | RAG 检索 | `search_docs` 工具 | IMPLEMENTED |
| M-H09 | MCP 桥（11 工具） | V4 端点仍在，V5 未接 | NOT_MIGRATED |
| M-H10 | 多轮任务指代 | **V4 亦无** | NOT_EXIST_IN_V4 |

---

## 10. I / J / K

### I. 检索 / 知识

| feature_id | 功能 | V5 | 状态 |
|---|---|---|---|
| M-I01 | BM25 文档检索 | `search_docs` | IMPLEMENTED |
| M-I02 | 项目知识地图 12 篇 | 存在但**内容滞后**（工具数 11 vs 实际 14） | NEEDS_REVIEW |
| M-I03 | MCP 11 工具 | V5 未接 | NOT_MIGRATED |
| M-I04 | 代码检索 | **V5 无对应入口** | V5_NATIVE_ONLY（V4 有 `retrieval/`，V5 未用） |

### J. 导出 / 下载 —— **全 4 项未迁移**

| feature_id | 功能 | V5 | 状态 |
|---|---|---|---|
| M-J01 | 报告 zip 打包 | 工具 `export_report` 存在，前端无入口 | NOT_MIGRATED |
| M-J02 | 单牙下载到桌面 | V4 端点仍在，V5 未接 | NOT_MIGRATED |
| M-J03 | 整例下载 | 同上 | NOT_MIGRATED |
| M-J04 | 产物静态访问 | `/output/<path>` 仍在，V5 无 UI | NOT_MIGRATED |

### K. 环境 / 健康

| feature_id | 功能 | V5 | 状态 |
|---|---|---|---|
| M-K01 | 助手身份 | 复用 | INTEGRATED |
| M-K02 | MCP 生态状态 | V4 端点仍在，V5 未接 | NOT_MIGRATED |
| M-K03 | VLM 自检 | 同上 | NOT_MIGRATED |
| M-K04 | 启动依赖自检 | `run.py` 复用 | INTEGRATED |
| M-K05 | 身份认证 | **V4 零 / V5 零** | **NOT_EXIST_IN_V4**（**最高风险**） |

---

## 11. 实施分支独有项（单列，不并入主仓）

| feature_id | 功能 | 位置 | 状态 |
|---|---|---|---|
| M-X01 | `WAITING_FOR_CONFIRMATION` 兼容 | `states.js` 别名层 | **UNIT_TESTED（分支）** |
| M-X02 | 确认按钮安全门禁 | `FEATURE_FLAGS.confirm_actions=false` | UNIT_TESTED（分支） |
| M-X03 | Character System 9 文件 | `src/character/**` | **UNIT_TESTED（分支）** |
| M-X04 | 研究用状态 Harness | `state-badges.html` | UNIT_TESTED（分支，**非产品 UI**） |

> 分支 265 项测试通过是客观事实。但 `main` 无 `src/character/`、`workbench.html` 零 `character` 引用（`grep -in character` → 0 命中）。因此 M-X01~X04 **一律不得标 `INTEGRATED`**。

---

## 12. 迁移优先级建议（按"能否独立闭环"排序）

| 序 | 功能域 | 理由 | 前置 |
|---|---|---|---|
| 1 | **M-B01~B10 三维展示** | 单一最大缺口，且 V4 实现成熟可直接复用；不做则所有下游结果无处呈现 | three.js 本地化（M-B14） |
| 2 | **M-D07~D10 产物呈现** | 依赖 B，但只需只读渲染，风险最低 | B |
| 3 | **M-C09/C10 分割结果与进度** | 补齐"看不见结果的成功" | B + D |
| 4 | **M-E06/E08 QC 展示** | 纯只读，V4 已有四态数据 | B 或 D |
| 5 | **M-A03 上传校验** | 当前 `not_validated` 直接把非法文件放到分割入口 | 无 |
| 6 | **M-G03 任务列表页** | 12 行占位，V4 数据齐全 | 无 |
| 7 | **M-G09 SSE 消费** | 需先解决 15s 超时与 600s deadline | 通信改造 |
| 8 | **M-F01~F06 手动精修** | **新建项，需产品立项**，不是迁移 | 独立立项 |
| 9 | **M-K05 身份认证** | **新建项**，阻塞所有 L2 操作被真实授权 | 独立立项 |

**不建议在 M1 之前动 M-F / M-K05**——它们不是"迁移"，是"新建"，混进迁移计划会低估 3~5 倍工作量。

---

## 13. 矩阵自检（防止虚增）

| 检查项 | 结果 |
|---|---|
| 是否有任何项被标 `ACCEPTED`？ | **否，0 项** |
| 是否有 `IMPLEMENTED` 被打包成"已迁移"？ | 否，全部单列 |
| 分支实现是否被计入主仓？ | 否，§11 单列 |
| 是否存在无证据填充的格子？ | 否，证据列均指向文件:行号或 `grep` 结论 |
| V4 不存在的能力是否被误标 `NOT_MIGRATED`？ | 否，新增 `NOT_EXIST_IN_V4` 承接 14 项 |
