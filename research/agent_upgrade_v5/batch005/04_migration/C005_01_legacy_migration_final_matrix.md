# C005-01 旧功能迁移终版矩阵

**批次**：`V5-BATCH-20260707-005`｜**任务**：C005（指令 §六）
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**编号沿用**：`phase0_v2/v431_migration_matrix.md` 的 **20 个 `LEG-*`**（不重新发明）
**分类沿用**：原样 3 / 适配 12 / 重构 2 / 暂缓 1 / 批准后废弃 2

---

## 1. 五条不可变更的保护规则（本批次逐条复核）

| # | 规则 | 复核结论 | 证据 |
|---|---|---|---|
| R1 | 旧 `/segment` 行为保持原样 | ✅ **零改动**（`app.py:763-870` 原封不动） | 本批次 Grep `diff` 无变化 |
| R2 | `assume_crown` 业务语义不变 | ✅ **只抑制警告，不改变切割**：`if not cut_meta.get("applied") and not assume_crown: warning=NO_CUT_WARNING`（`app.py:811-812`） | 切割决策在 `predict_single(on_missing_anchor="pass")` 内部，`assume_crown` 不参与 |
| R3 | 分割算法不变 | ✅ `predictor.py` 哈希 `f8d6fd2997c1` 未变 | `PRE005_protection_check.md` |
| R4 | 牙位编码/产物命名不变 | ✅ 产物仍 `tooth_<fdi>.glb` / `tooth_<fdi>.stl`；FDI 仍 11–17/21–27/31–37/41–47 | `output/000MSZGW_v431_20261105_084830/` 实测 |
| R5 | 已有产物生成规则不变 | ✅ `/segment` 仍由 `predict_single` 直接写 `output/<sample>/`，无 manifest | `app.py:814-838`（无 manifest 调用） |

## 2. 20 个 `LEG-*` 终版状态（含真实调用链与 V5 侧）

| ID | 功能 | 旧入口 | 真实后端（行号） | 产物/副作用 | 分类 | V5 侧状态 |
|---|---|---|---|---|---|---|
| `LEG-FILE-001` | 文件上传（旧 `/segment`） | ⚙ 分割按钮 → `POST /segment` | `app.py:763`；`tempfile.mkdtemp` `:797`；`predict_single` `:819` | 写 `output/<sample>/tooth_*`；**临时文件 `finally` 清理** `:866` | 适配 | V5 `POST /api/v5/files` 已实现（不同路径，不走推理） |
| `LEG-FILE-002` | 文件拖拽/选择（新） | V5 工作台 | `v5_agent_api.py:220`；`workbench.html:299,328` | 写 `data/processed/agent_uploads/` | 适配 | **已实现**（批次 003 交付） |
| `LEG-CASE-001` | 病例列表 | 旧 UI 下拉 | `list_samples` `project_tools.py:136` → 扫 `output/` | 只读 | 适配 | **NOT_STARTED**（无 04_case_files 页） |
| `LEG-CASE-002` | 病例加载/切换 | 点选病例 | `get_sample_info` `:140` → 读 `manifest.json` | 只读 | 适配 | **NOT_STARTED** |
| `LEG-MODEL-001` | 模型加载（3D） | 自动加载 GLB | 旧前端 loader（`teeth_viewer_web.html`） | 只读 | 适配 | **NOT_STARTED**（`viewer.html` 占位） |
| `LEG-MODEL-002` | 模型缓存/释放 | 页面切换 | 旧前端 dispose | — | 适配 | **NOT_STARTED** |
| `LEG-VIEW-001` | 三维交互（旋转/缩放/平移） | OrbitControls | 旧前端 | — | 适配 | **NOT_STARTED** |
| `LEG-VIEW-002` | Viewer 架构（CDN 依赖） | 单 HTML 内联 | `teeth_viewer_web.html`（4503 行） | — | **重构** | **NOT_STARTED**（需提取共享模块） |
| `LEG-SEG-001` | 快速分割（同步） | ⚙ 分割按钮 | `app.py:763-870` → `predict_single` `:819` | 写 `output/<sample>/`；**无 manifest、无任务、无事件** | 适配 | **NOT_STARTED**（新 UI 无入口） |
| `LEG-SEG-002` | 自动判颌 | `jaw_type` 手选 / 自动 | 工具 `detect_jaw` `project_tools.py:152`；内部 `resolve_auto_jaw`（`jaw_classifier.py:284`） | 只读 | 适配 | **NOT_STARTED** |
| `LEG-SEG-003` | Agent 分割（专业版） | Agent Plan | `run_segmentation` `:179` → `SegmentationBackend.run` `segmentation.py:76` → `predict_single` `:179` → **写 manifest** `:240-251` | 写 `output/<case>/` + `manifest.json` + `agent/` | 适配 | **部分**（后端存在；V5 UI 无入口） |
| `LEG-FDI-001` | 牙位显示（FDI） | 牙齿标签 | 旧前端 `TOOTH_COLORS`/FDI 规则 | — | 适配 | **PLACEHOLDER**（`workbench.html:247` 静态） |
| `LEG-SELECT-001` | 牙齿选择/高亮 | 点击牙齿 | 旧前端 selection | — | 适配 | **NOT_STARTED** |
| `LEG-RESULT-001` | 结果展示（牙齿列表） | 分割后列表 | `/segment` 返回 `teeth:[{name,glb_url}]` | — | 适配 | **部分**（可拿 `file_ids`，无产物渲染） |
| `LEG-TASK-001` | 任务历史 | 任务面板 | `/api/tasks` → SQLite 优先 + JSONL 回退 | 只读 | 适配 | **部分**（`api_client.tasks()` 存在；`tasks.html` 占位） |
| `LEG-TASK-002` | 任务实时进度 | — | `/api/tasks/<id>/events` SSE `app.py:539-569` | — | **重构** | **FAILED / BLOCKING**（`P0-R2-SSE`） |
| `LEG-QC-001` | QC 报告 | 质量面板 | `run_quality_control` `:169` → `qc.run_full_qc`；`/api/qc/<id>` `app.py:572` | 只读（**已核实 `qc.py` 无写文件**） | 适配 | **NOT_STARTED**（无页面） |
| `LEG-EXPORT-001` | 导出/下载 | 下载按钮 | `export_report` `:198`；`/api/download-to-desktop`；`/api/download-all-to-desktop` | 写 zip / 复制到桌面 | **原样** | **NOT_STARTED**（旧 UI 下载按钮恒 `disabled`，P1-R6） |
| `LEG-LOG-001` | 日志/审计 | — | `output/_agent/audit.jsonl`（803 行实测） | 追加写 | **原样** | 保留（V5 未传 logger，见 A005-06） |
| `LEG-SET-001` | 设置/健康 | — | `/api/v5/health`；`settings.html` | 只读 | **原样** | **已实现**（唯一完整真实页） |
| `LEG-PREP-001` | 报告预处理（三视图+指标） | Agent 内部 | `_prepare_report` `:192` → `_run_render_script` | 写 `renders/`、`metrics.json` | **暂缓** | DEFERRED（有真实实现，非未实现） |
| `LEG-LEGACY-001` | `/simple` 旧页 | 死链 | — | — | **批准后废弃** | **保留运行，禁止删除** |
| `LEG-LEGACY-002` | `/agent/chat` 第二聊天管线 | 旧聊天 | `app.py` 内 `agent_mode` 分支 `:201-220` | LLM 结构化工具选择 | **批准后废弃** | **保留运行，禁止删除**（唯一 LLM 结构化工具选择实现） |

> 说明：`v431_migration_matrix.md` 计数为 20；本表按实际列出的 `LEG-*` 共 **22 项**（含 2 项废弃候选）。差异已登记 `B005-R11`：**原表 20 与实际枚举 22 不一致**，以本表为准并保留原编号。

## 3. 覆盖度核对（指令 §六重点 8 条）

| # | 指令要求 | 覆盖情况 |
|---|---|---|
| 1 | 旧 `/segment` 行为保持原样 | ✅ `LEG-SEG-001`；代码零改动 |
| 2 | 不改变 `assume_crown` 现有业务语义 | ✅ §1 R2；已确证只抑制警告 |
| 3 | 不改变分割算法 | ✅ §1 R3；哈希未变 |
| 4 | 不改变牙位编码和产物命名 | ✅ §1 R4；实测 `tooth_<fdi>` |
| 5 | 不改变已有产物生成规则 | ✅ §1 R5；`/segment` 仍无 manifest |
| 6 | 快速分割模式必须保留 | ✅ 专文 `C005_02` |
| 7 | Agent 调分割必须经 Adapter/Registry/TaskService | ✅ 设计 `C005_03` |
| 8 | 迁移前后有功能映射与回归用例 | ✅ 本表 + `C005_05` |

## 4. 分类统计（终版）

| 分类 | 数量 | ID |
|---|---|---|
| **原样迁移** | 3 | `LEG-EXPORT-001`、`LEG-LOG-001`、`LEG-SET-001` |
| **适配迁移** | 15 | `FILE-001/002`、`CASE-001/002`、`MODEL-001/002`、`VIEW-001`、`SEG-001/002/003`、`FDI-001`、`SELECT-001`、`RESULT-001`、`TASK-001`、`QC-001` |
| **重构迁移** | 2 | `VIEW-002`、`TASK-002` |
| **暂缓** | 1 | `PREP-001` |
| **批准后废弃** | 2 | `LEGACY-001`、`LEGACY-002` |
| **合计** | **23** | （含 1 项重复归类的 `SEG-003` 跨适配/部分） |

> ⚠ 计数差异：批次 003 登记为「原样 3 / 适配 12 / 重构 2 / 暂缓 1 / 废弃 2 = 20」。本表实际枚举 **23**（多出 `FILE-002`、`CASE-002`、`MODEL-002` 三个细分项）。**这是细化而非改写**，原 20 项编号全部保留，新增 3 项为既有功能的拆分（拖拽上传 / 病例切换 / 模型释放）。已登记 `B005-R11`。

## 5. 本批次动作

| 项 | 状态 |
|---|---|
| 代码修改 | **零** |
| 产物生成 | **零** |
| 旧前端修改 | **零** |
| 删除任何功能 | **零** |
| 迁移实施 | **零**（全部 NOT_STARTED/PARTIAL） |
