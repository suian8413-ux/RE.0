# V4 → V5 功能映射矩阵

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M0
**文档编号**：M0-D03
**编制日期**：2026-11-08
**V4 基准**：`9eda6dc56bc031f99a80a33514e5631cd969228f`（V4.3.1 结项）
**V5 基准**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**数据来源**：`M0-D01` + `M0-D02` + `_source_audit/migration_m0/v4_v5_migration_matrix.md`（95 项原始矩阵）
**性质**：只读盘点结论，**不代表任何功能已迁移**

---

## 0. 状态定义（11 态）

计划书 §5.2-B 要求区分「已完整实现 / 已部分实现 / 只有静态 UI / 只有接口定义 / 尚未实现 / 已知缺陷」。本矩阵沿用已有审计的 11 态，并做等价映射：

| 状态 | 含义 | 对应计划书分类 |
|---|---|---|
| `ACCEPTED` | 通过真实功能验收（**本矩阵为 0**） | 已完整实现 |
| `INTEGRATED` | 已进入 V5 实际调用链 | 已完整实现（需复核） |
| `IMPLEMENTED` | 有代码，未集成验证 | 已部分实现 |
| `UNIT_TESTED` | 通过单元/自执行测试 | 已部分实现 |
| `PARTIAL` | 部分链路 / 有接口无呈现 | 只有接口定义 |
| `STATIC_UI` | 只有静态占位 | 只有静态 UI |
| `NOT_MIGRATED` | **V4 有，V5 尚无对应实现** | 尚未实现 |
| `NOT_EXIST_IN_V4` | **V4 从未具备，V5 亦无 → 新建，非迁移** | 范围外 |
| `V5_NATIVE_ONLY` | V5 独有，V4 无对应物 | 不计入迁移率 |
| `BLOCKED` | 存在明确阻塞条件 | 范围外 |
| `NEEDS_REVIEW` | 证据不足 / 已知缺陷 | 已知缺陷 |

> **增设 `NOT_EXIST_IN_V4` 与 `V5_NATIVE_ONLY` 的原因**：用 `NOT_MIGRATED` 描述「手动精修」会暗示 V4 曾经拥有它，导致按迁移立项、低估 3~5 倍工作量；把 V5 原生能力计入矩阵则会虚增迁移完成率。

---

## 1. 总览（95 项 / 11 域）

| 域 | 项数 | ACCEPTED | INTEGRATED | IMPLEMENTED | NOT_MIGRATED | NOT_EXIST_IN_V4 | V5_NATIVE_ONLY | BLOCKED | NEEDS_REVIEW |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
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

### 1.1 必须拆开看的「INTEGRATED = 13」

| 类型 | 项数 | feature_id | 用户是否能在 V5 感知 |
|---|---:|---|---|
| 纯后端管道复用（无 V5 前端入口） | 9 | M-A05、M-A08、M-C08、M-D05、M-D06、M-G01、M-G02、M-G10、M-K04 | **否** |
| 对话层行为可见 | 4 | M-C01（工具会执行）、M-H05、M-H07、M-K01 | 部分（能对话，看不到结果） |
| **医学影像展示类** | **0** | — | — |

核验：9 + 4 + 0 = 13 ✓

> **准确结论：迁移完成率 0%。** `ACCEPTED` 为 0，没有任何一项医学影像功能达到 `INTEGRATED`。V4 代码一行未丢（`git diff 9eda6dc5 HEAD -- src` 零文件删除），但 V5 一样没接上 —— 迁移的问题不是「代码没了」，是「能力没接上」。

---

## 2. 核心逐项映射表（计划书 §5.2-C 结构）

列定义：**迁移方式** = 直接复用 / 适配 / 迁移重建 / 新建（非迁移） / 排除；**测试标准** = 该阶段可判定的验收条件，全部要求真实数据，禁止 Mock 冒充。

### 2.1 M1：三维工作区（对应计划书 §6）

| V4 功能 | V4 源码 | V5 对应模块 | 当前状态 | 迁移方式 | 依赖 | 测试标准 |
|---|---|---|---|---|---|---|
| GLB/STL 加载 | `teeth_viewer_web.html` `renderServerTeethList`；`/output/<path>` `app.py:1233` | `src/ui/v5/pages/workbench.html` 视口区（当前 `:183-196` 占位） | `STATIC_UI` | **适配重建**（不得整文件覆盖 V5） | three.js 0.160.0 本地化、`TrackballControls` | 真实样本 GLB 加载可见；加载失败有明确错误反馈 |
| 旋转 / 缩放 / 平移 | `TrackballControls` | 同上 | `NOT_IMPLEMENTED` | 适配 | 同上 | 三轴交互实测 |
| 视角重置 | `resetView()` + `Box3.setFromObject` | 同上 | `NOT_IMPLEMENTED` | 迁移逻辑 | 同上 | 复位后包围盒居中 |
| 自动旋转 9°/s | `toggleAutoRotate` | 同上 | `NOT_IMPLEMENTED` | 迁移逻辑 | 同上 | 开关生效 |
| 线框切换 | `toggleWireframe` | 同上 | `NOT_IMPLEMENTED` | 迁移逻辑 | 同上 | 材质状态切换 |
| 截图 | `exportScreenshot` | 同上 | `NOT_IMPLEMENTED` | 迁移逻辑 | Canvas | PNG 可保存 |
| 牙齿实例分色 | 每牙独立 Mesh + `vertexColors` | 同上 | `NOT_IMPLEMENTED` | 适配 | `tooth_<FDI>.glb` 产物 | 多对象独立显示，颜色可区分 |
| 单牙独立展示 | `openToothModal(index)` 独立 renderer | 同上 + 产物卡片 | `NOT_IMPLEMENTED` | 适配 | Artifact 登记（M2） | 单牙可见、FDI 编号正确 |
| 体素/切割可视化 | `renderPreprocView` / `renderCutView` | 辅助区（可选） | `NOT_IMPLEMENTED` | 低优先级迁移 | `/preprocess-view`、`/cut-preview` | 真实响应渲染 |
| 图例 | `legendList` | 视口辅助区 | `NOT_IMPLEMENTED` | 迁移 | FDI 映射 | 与真实产物一致 |
| 资源释放 | `clearModel()`（**未 dispose 全部对象**） | 视口组件生命周期 | `NOT_IMPLEMENTED` | 迁移 + 补强 | three.js | 重复加载不泄漏、内存可回落 |
| 视口内 3D 拾取 | **V4 不存在** | — | `NOT_EXIST_IN_V4` | **新建（非迁移）** | `Raycaster` | 若立项才验收 |
| 单牙显隐 / LOD | **V4 不存在** | — | `NOT_EXIST_IN_V4` | 新建或排除 | — | 计划书 §6.2 要求显隐，需明确为新建 |

> **计划书 §6.2 第 9 项「牙齿选择」的真实归属**：V4 的形态是「侧栏列表点选 → 单牙弹窗」，属迁移；若 M1 采用视口内点选，则该子项属新建，须在验收报告中单列，不得计入迁移完成率。

### 2.2 M2：医学影像核心（对应计划书 §7）

| V4 功能 | V4 源码 | V5 对应模块 | 当前状态 | 迁移方式 | 依赖 | 测试标准 |
|---|---|---|---|---|---|---|
| 上传 + 网格校验 | `POST /api/files` → `save_uploaded_file` | `POST /api/v5/files` `v5_agent_api.py:220` | `DEFECT`（`:261` `not_validated`） | **适配补齐校验** | `trimesh`、`FileStore` | 损坏网格被拒；合法网格生成 file_id |
| 格式白名单 | `_ALLOWED_INPUT_SUFFIXES` | `v5_agent_api.py:230` | `IMPLEMENTED` | 直接复用 | — | 白名单外返回 400 |
| 重复导入不覆盖 | `unique_output_dir` | 同链（V5 复用） | `INTEGRATED`（后端） | 直接复用 | 文件系统 | 同名二次运行不覆盖既有产物 |
| 真实分割 | `/segment` → `predict_single`（`src/inference/predictor.py`） | `planner_v5` → `run_segmentation` 工具 | `INTEGRATED`（后端） | **外围适配，禁改 predictor.py** | `torch`、上下颌 `.pth`、牙冠标注 | 隔离样本真实推理，非 Mock；产物数量与 manifest 一致 |
| 牙冠域切割 | `trim_crown_only` + `find_annotation` | 同上 | `INTEGRATED`（后端） | 直接复用 | `data/annotations/` | 有标注 Dice 约 0.87；无标注出 `NO_CUT_WARNING` 且不伪造 |
| 自动判颌 | `detect_jaw` / `resolve_auto_jaw`(0.70) | 同上 | `INTEGRATED`（后端） | 直接复用 | `jaw_classifier_latest.pth` | 缺失权重时如实降级 |
| FDI 语义 / 智齿规则 | `tooth_<FDI>.stl`、14 类 | 产物层 | `NOT_MIGRATED`（V5 无呈现） | 迁移语义 | manifest | 18/28/38/48 不伪造成功 |
| manifest.json | `output/<sample>/manifest.json` | **拟新增 `artifacts` 登记（M2 设计项）** | `PARTIAL`（仅文件） | 适配 + 补齐 | SQLite | 产物存在 ⇔ 有业务记录；记录 ⇔ 文件存在 |
| 单牙 STL/GLB 成对 | `output/<sample>/` | 产物层 | `NOT_MIGRATED`（V5 无入口） | 迁移 | Artifact | 可查询、可下载、数量一致 |
| 四类 QC | `src/agent/qc.py:66/109/…` | `run_quality_control` 工具 | `IMPLEMENTED`（无展示） | 直接复用 + 建报告呈现 | QC 结果数据 | PASS/WARNING/FAIL/NOT_EVALUATED 四态不弱化；异常能识别 |
| 前端 QC 面板 | `GET /api/qc/<sample_id>` + `loadQcReport` | V5 产物/QC 区 | `STATIC_UI`（空 div） | 适配重建 | QC 接口 | 真实四态渲染，WARNING 不得显示为 PASS |
| 单牙 / 整例下载 | `app.py:1253` / `:1280`（**均含 P0 穿越**） | V5 导出接口 | `NOT_MIGRATED` | **迁移 + 必须先修 P0** | 路径规范化、根约束 | 下载内容正确；`../` 被拒 |

### 2.3 M3：Agent 与工具（对应计划书 §8）

| V4 功能 | V4 源码 | V5 对应模块 | 当前状态 | 迁移方式 | 依赖 | 测试标准 |
|---|---|---|---|---|---|---|
| 14 个工具注册 | `project_tools.py:134-200` | `ToolRegistry`（V5 复用同一套） | `INTEGRATED` | 直接复用 | `ToolSpec` 契约 | 参数校验、权限边界、真实 Task |
| ToolSpec 11 项契约 | — | `registry.py:43-58` | `PARTIAL`（缺 `tool_id` / `output_schema`） | M3 门禁裁定 | 保护范围评估 | 不得声称「已遵守 11 项」 |
| 能力探测 | — | `capability_resolver.py` | `DEFECT`（全默认 `AVAILABLE`） | 补 `probe()` | 模型/依赖存在性 | 模型缺失时报不可用 |
| Agent 读产物 / 解释 QC | `get_render_summary`、`run_quality_control` 工具 | V5 Agent 工具链 | `NOT_IMPLEMENTED`（V5 呈现层） | 适配 + 呈现 | Artifact / QCReport | Agent 能引用真实产物与 QC 结论 |
| 确认 / 重规划 | `confirm_and_continue` / `replan_and_execute` | V5 Agent | `IMPLEMENTED` / **`DEFECT`** | **§12.3 保护，需单独授权** | Grant 机制 | 失败不得描述为成功；不重复执行副作用 |

### 2.4 M4：工作台闭环（对应计划书 §9）

| V4 功能 | V5 对应 | 当前状态 | 迁移方式 | 测试标准 |
|---|---|---|---|---|
| 任务历史 / 详情 / 计划渲染 | `pages/tasks.html`（12 行占位）+ `api.task()` | `STATIC_UI` / `INTERFACE_ONLY` | 适配重建 | 刷新后能恢复真实任务与产物 |
| 任务确认 / 取消 | `api.confirmTask()` / `api.cancelTask()` 已封装 | `INTERFACE_ONLY`（无入口） | 适配 | 仅展示真实支持的能力 |
| 会话恢复 | `restoreSession()` + `api.messages()` | `INTEGRATED` | 直接复用 | 刷新后对话可恢复 |
| 牙位图谱 | `renderTeeth()` `:456-469` | **`DEFECT`**（12 格无条件全绿） | **必须修**（M1 前） | 无病例时不得显示「已检出」 |
| SSE 消费 | V4 `app.py:539` 有 SSE，V5 无端点 | `NOT_IMPLEMENTED` | M1 门禁裁定单一通道 | 长任务（900s）状态可靠 |

---

## 3. 明确排除 / 不计入迁移的项

| 类别 | 项数 | 依据 |
|---|---:|---|
| `NOT_EXIST_IN_V4`（手动精修 6、3D 拾取/显隐/LOD 3、身份认证 1、患者档案 1、其他 4） | 15 | V4 从未具备；按迁移立项会低估 3~5 倍工作量 |
| `V5_NATIVE_ONLY`（`/api/v5/chat`、`ChatStore` 会话、计划卡等） | 7 | V5 原生，不属于 V4→V5 迁移 |
| Character System / 桌宠 / 角色立绘 | — | 计划书 §2.3 第 1–3 项明确排除；`feature/v5-r3-impl` 分支内容不得并入 |
| 患者档案体系 | — | 计划书 §2.3 第 4 项明确排除 |
| V4 旧系统功能升级 | — | 计划书 §2.3 第 7 项、§2.4 V4 冻结规则 |

---

## 4. 迁移顺序依据（计划书 §5.4「迁移顺序有依据」）

依赖图 `_source_audit/migration_m0/migration_dependency_graph.md` 的硬串行链：

```
M-B14 three.js 本地化 ──硬──▶ M-B01 模型加载 ◀──硬── M-A03 上传校验
                                   │硬
                                   ▼
                          M-B02~B06 视角控制
                                   │硬
                                   ▼
                    M-D07 产物列表 ──硬──▶ M-C09 分割结果展示 / M-E06 QC 面板
                                   │软
                                   ▼
                          M-C10 进度 / M-G09 SSE
```

**`M-B01` 是整条主链的总闸**：它不通，`M-D07 / M-C09 / M-E06 / M-C10` 全部无法验收，V5 永远停在「Agent 能说、看不见结果」。这与计划书把 M1（三维工作区）排在 M2（医学影像核心）之前完全一致。

三个可并行低风险支线：①任务可见性 ②`ToolSpec.status` 真实探测 ③牙位图谱误导性显示清理。

---

## 5. 六个冲突点（必须在 M1 前裁定事实源）

| # | 冲突 | 双方 | 建议裁定 | 影响阶段 |
|---|---|---|---|---|
| D-1 | 双状态通道 | V4 SSE（`app.py:539`，零消费） vs V5 2000ms 轮询 | V5 只用一条通道；解决 15s 超时与 600s deadline | M1 / M4 |
| D-2 | 双计划事实源 | 内存 `context.current_plan` vs DB `tasks.plan` | **`tasks.plan` 为唯一事实源**，内存仅缓存并每次从 DB 刷新 | M1 契约 |
| D-3 | 双病例概念 | V4「`output/<dir>` 即病例」 vs 计划书「患者+就诊+影像序列」 | **沿用目录即病例**（患者档案已被 §2.3 排除） | M2 全部产物路径 |
| D-4 | 双上传通道 | V4 `/api/files`（有校验） vs V5 `/api/v5/files`（`not_validated`） | V5 入口补齐网格校验，或明确延迟校验责任边界 | M2 |
| D-5 | 双分割入口 | V4 `/segment`、`/segment-enhanced` vs V5 `run_segmentation` | 共用 `unique_output_dir`，风险低，回归确认 | M2 |
| D-6 | 双前端 | `teeth_viewer_web.html`(4503 行，保护) vs `workbench.html`(502 行) | M1 定功能归属表；**不得整文件覆盖 V5** | M1 |

---

## 6. 矩阵自检（防止虚增，计划书 §5.4）

| 检查项 | 结果 |
|---|---|
| 是否有任何项被标 `ACCEPTED`？ | **否，0 项** |
| 是否把 `IMPLEMENTED` 打包成「已迁移」？ | 否，20 项单列 |
| 分支实现是否计入主仓？ | 否，`feature/v5-r3-impl` 单列 §8 of M0-D02 |
| 是否存在无证据填充的格子？ | 否，均指向文件:行号或 grep 结论 |
| V4 不存在的能力是否误标 `NOT_MIGRATED`？ | 否，15 项用 `NOT_EXIST_IN_V4` 承接 |
| 是否把静态占位标为已迁移？ | 否，`viewer.html`/`tasks.html`/`settings.html`/视口/缩略图均标 `STATIC_UI` |
| 是否把「V4 路由 25 条」的错误数字带入？ | 否，本轮实测纠正为 **24 条**（见 M0-D01 §2.1 注） |
| 是否有运行时验证结论？ | **否**，`RUNTIME_CONFIRMED = 0`，全为静态审计 |

---

**结论**：95 项功能已有逐项归属、状态、迁移方式、依赖与测试标准；37 项 `NOT_MIGRATED` 构成后续 M1–M4 的工作主体；15 项 `NOT_EXIST_IN_V4` 与 7 项 `V5_NATIVE_ONLY` 被显式剔除，不会虚增完成率。**当前迁移完成率 0%，本阶段未实施任何迁移。**
