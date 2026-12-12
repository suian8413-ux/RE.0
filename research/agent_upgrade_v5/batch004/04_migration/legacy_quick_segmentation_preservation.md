# 旧版快速分割保留方案（C004-01 重点）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：C004-01（子件 3/6）｜权限 R0/R1｜状态 **IMPLEMENTED（方案）/ NEEDS_REVIEW**｜证据等级 VERIFIED（真实调用链）
**目标**：确保核心分割功能不因 V5 架构升级消失；新智能工作台与快速分割共享病例和 3D 视口
**执行内容**：只读追踪 `teeth_viewer_web.html:1482→app.py:763-869→predictor.py:1679-1832` 全链路
**测试命令**：无｜**证据路径**：`legacy_feature_migration_status.md` §1 第 3 行、`phase0_v2/v431_migration_matrix.md` 的 `LEG-SEG-001`
**风险**：`/segment` 不写 manifest、不落库；V5 无快速分割入口｜**未完成**：真实入口需 R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：纳入 G2 契约

> **硬约束（指令 §8.3）**：旧版快速分割**必须保留**；不得为新 UI 方便修改分割算法；不得改变 FDI 牙位规则、产物命名/目录/语义；不得删除旧前端；不得把迁移描述为已完成。

## 1. 真实调用链（逐跳，VERIFIED）

| 跳 | 位置 | 事实 |
|---|---|---|
| 1 | `teeth_viewer_web.html:1482-1483` | ⚙「进行牙齿分割」`onclick="uploadAndSegment()"` |
| 2 | `:1440-1444` | `#jawType` 仅 `lower`/`upper`（**无 auto**） |
| 3 | `:1477-1479`、`:3319` | `assume_crown` 复选框 → `formData.append` |
| 4 | `:3279-3330` | 收集 `file/jaw_type/assume_crown` → `fetch(serverBase + '/segment')` |
| 5 | `app.py:763-764` | `@app.route("/segment", methods=["POST"])` |
| 6 | `app.py:778-792` | 文件校验 + 扩展名白名单 `.obj/.stl/.ply`(`:791`)；`:785-787` jaw_type 严格校验 |
| 7 | `app.py:794-800` | 临时目录 `teeth_upload_*`、`upload_name=basename(...)`、`assume_crown` 解析 |
| 8 | `app.py:803` → `:134-147` → `predictor.py:95` | `get_model(jaw_type)` → `load_model` |
| 9 | `app.py:807-815` | `predict_single(..., on_missing_anchor="pass", meta_out=cut_meta)` |
| 10 | `predictor.py:1679-1832` | 输出目录(`:1711-1712`)、`prepare_crown_input`(`:1717`)、`build_model_input`(`:1725`)、推理(`:1736`)、后处理(`:1742`)、`export_teeth_split`(`:1795-1797`) |
| 11 | `predictor.py:944-989` → `:511-531` | 写 `tooth_<fdi>.stl` / `.glb` |
| 12 | `app.py:826-849` | 返回 `{code,teeth[{name,glb_url}],sample_name,cut,msg}`；`glb_url="/output/"+rel`(`:833-834`) |
| 13 | `app.py:864-869` | finally 清理临时目录 |
| 前端 | `teeth_viewer_web.html:3369,3439,3569` | `loadSamples()` → `renderServerTeethList()` → `loadAllTeeth()` → GLTFLoader 逐颗加载 |

## 2. 必须保留的真实行为（不得改）

| # | 事实 | 证据 |
|---|---|---|
| 1 | **不调用 TaskService、不落库、不写 `task_events`** | `app.py` 中 `_get_task_service()` 调用点仅 `:496/513/522/533/542/647`；`segment()` `:763-869` 内无一处 |
| 2 | **不写 `manifest.json`**（`predict_single` 也不写） | `predictor.py:1679-1829` 无 `json.dump`；manifest 由专业版 `segmentation.py:220-251` 写 |
| 3 | `assume_crown` **不改变推理/切割**，只静默告警 | `app.py:813` `on_missing_anchor="pass"` 硬编码；`:800,816-817` 仅控制 `NO_CUT_WARNING` 文案 |
| 4 | 输入白名单 `.obj/.stl/.ply`，`jaw_type` 仅 lower/upper | `app.py:785-791` |
| 5 | 上颌输出目录追加 `_upper` | `predictor.py:216-227` |
| 6 | 产物 `tooth_<fdi>.stl/.glb`，FDI 14 类 | `predictor.py:45-53,511-531` |
| 7 | `glb_url` 一律 `/output/` 相对 URL | `app.py:833-834` |
| 8 | 增强分割旁路 `POST /segment-enhanced` 返回顶点/标签、不落盘单牙文件 | `app.py:872-965`、`:917-924` |

**衍生风险（如实登记）**：因不写 manifest，`/api/qc/<sample_id>` 对 `/segment` 产物会判 `FAIL`（`qc.py:117-123`）。这是**既有真实行为**，迁移时不得为了「统一」擅自修改算法或补写 manifest；兼容策略需用户裁定（UNKNOWN）。

## 3. 与专业版共享同一工具层（手册 §8.4）

| 入口 | 当前实现 | 迁移目标 |
|---|---|---|
| 快速分割 | `app.py:763` 直连 `predict_single` | **保留接口与产物格式零改动**；新 UI 提供独立快速分割入口，内部仍走既有 `/segment` |
| Agent 分割 | `project_tools.py:180-186` → `segmentation.py:178-185` → **同一个 `predict_single`** | 经 `RE0ToolAdapter` 调用，不改算法 |
| 共享点 | 两者最终都到 `predictor.py:1679` | 不得维护两套分割算法 |

**注意**：`segmentation.py:178-185` 注释明确「复用原有预测流程，不修改 predictor.py」。迁移方案必须延续。

## 4. 新工作台与快速分割共享病例和 3D 视口

| 共享项 | 设计要求 | 现状 |
|---|---|---|
| 病例状态 | 快速分割与智能工作台共用 `currentCase`（`store.js:7-16` 已有 `LS_CASE`） | 已有单例，但切换清理未验证 |
| 3D 视口 | 同一 `SceneManager`/`ModelLoader` 渲染两类产物 | `workbench.html:183-195` 仍为静态 SVG（PLACEHOLDER） |
| 产物列表 | 同一 `/output/<path>` + manifest（若有） | 前端 0 消费 |
| 任务状态 | 快速分割无 Task；专业版有 Task | 不得强行给快速分割造 Task 事实源 |

## 5. 当前 V5 侧缺口

- `src/ui/v5/index.html:38-47` 的「快速分割」入口卡 `cursor:default` **不可点击**
- `workbench.html` 无快速分割表单（file/jaw_type/assume_crown）
- 无 `POST /segment` 的前端调用；`api_client.js` 无该方法
- 结论：**快速分割在新 UI 中 NOT_STARTED**，不是「已迁移」

## 6. 实施步骤建议（需 R3，非本批次）

1. G2 冻结后，在 `api_client.js` 增加 `quickSegment(formData)` → `POST /segment`（后端零改动）
2. 新建快速分割页面/面板，参数与旧 UI 一致（file / jaw_type lower|upper / assume_crown）
3. 响应 `teeth[].glb_url` 交给共享 3D 模块加载；刷新 `GET /api/samples`
4. 产物/QC 展示如实说明「快速分割产物无 manifest，QC 可能 FAIL」，不掩盖
5. 回归：同一输入分别经旧 UI 与新 UI 快速分割，比对产物 9 项（目录/文件/大小/格式/牙数/牙位/可加载/QC/展示）

## 7. 风险与未完成

- 涉及真实推理（GPU/权重）与 `output/` 写入 → 实跑需单独授权并评估不覆盖已有病例（`segmentation.py:154-169` 保护仅专业版路径有效）
- 受保护文件 `predictor.py`、`teeth_viewer_web.html` 零改动
- `/segment` 无 manifest 的兼容策略 UNKNOWN，待用户裁定
- 全部实施需 R3；本批次仅方案
- 生产数据前后核对：零变化
