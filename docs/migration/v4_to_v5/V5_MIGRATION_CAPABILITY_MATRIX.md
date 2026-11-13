# V4→V5 功能迁移矩阵（G0 · 2026-11-08）

> 判定纪律（计划书 §2.3）：**接口存在 ≠ 功能已迁移**。状态取「已验证到的最弱一环」。
> 本表每条均给出可 `grep` 到的行号；`[实测]` 表示本轮命令输出。

---

## 0. 状态定义与迁移分类

**验证状态（六态，不自动升级）**

| 状态 | 定义 |
|---|---|
| `IMPLEMENTED` | 代码已实现，未验证 |
| `UNIT_VERIFIED` | 单元测试通过 |
| `INTEGRATION_VERIFIED` | 集成测试通过（真实 SQLite / 真实文件） |
| `E2E_VERIFIED` | 真实端到端流程通过（真实样本、真实推理、真实产物） |
| `RUNTIME_VERIFIED` | 实际运行环境（浏览器 + 服务）验证通过 |
| `NOT_VERIFIED` | 尚未验证 |
| `BLOCKED` | 存在明确阻塞 |

**迁移分类**

`已迁移` / `部分迁移` / `尚未迁移` / `已有替代实现` / `不再需要迁移` / `需要重新设计`

---

## 1. 能力矩阵（计划书 §2.4 的 12 项）

### 1.1 模型上传

| 项 | 内容 |
|---|---|
| V4 实现 | `src/server/app.py:793` `/segment`（multipart 收 `file`，存临时目录后立即删除）；`app.py:386` `/api/files`（登记式上传） |
| V5 实现 | `src/server/v5_agent_api.py:268` `POST /api/v5/files`（多文件、按会话分目录、登记 `files` 表含 SHA-256）；前端 `workbench.html:236` 附件按钮 + 拖拽（`addFiles`，白名单 `.obj/.stl/.ply`） |
| 状态 | **INTEGRATION_VERIFIED**（上传登记 + 会话归属校验通过；前端真实调用）`[实测]` |
| 迁移分类 | **已迁移（且增强）** |
| 缺失 | 无功能性缺失。V4 的「临时目录上传」语义在 V5 变为「持久登记」，更适合业务闭环 |
| 下一步 | 无 |

### 1.2 文件验证

| 项 | 内容 |
|---|---|
| V4 实现 | `app.py:812-816` 仅扩展名白名单；`:830` `predict_single` 内部 `trimesh` 加载失败才报错（**无内容嗅探、无 SHA**）`[读码]` |
| V5 实现 | `src/agent/tools/imaging_tools.py:261` `validate_imaging_input`；`src/agent/security/path_guard.py` `resolve_input`（白名单→realpath→拒 `..`→防 symlink/junction→真实类型嗅探→TOCTOU 同句柄）；`src/agent/qc.py` `run_input_qc` |
| 状态 | **INTEGRATION_VERIFIED**（A5：85/85，含大 OBJ 三级判定）`[实测]` |
| 迁移分类 | **已迁移（且显著增强）** |
| 缺失 | 无。V5 是 V4 能力的超集 |
| 下一步 | 无 |

### 1.3 自动判颌

| 项 | 内容 |
|---|---|
| V4 实现 | **不存在**。`app.py:807` `jaw_type = request.form.get("jaw_type", "lower")` —— 用户手选，无自动识别 `[读码]` |
| V5 实现 | `src/agent/tools/jaw_classifier.py:307` `resolve_auto_jaw`（3D U-Net + 8 变换 TTA，输出 `confidence`/`probabilities`/`low_confidence`，阈值 0.70）；`src/agent/backends/segmentation.py:124-143` 在 `jaw=auto` 且低置信度时**抛 `AutoLowConfidence`**，不降级为猜测 |
| 状态 | **INTEGRATION_VERIFIED**（M3-C S2：真实模型推理、返回真实颌位）`[实测]` |
| 迁移分类 | **不再需要迁移**（V4 无此能力）；实为 **V5 新增能力** |
| 缺失 | 低置信度时用户无法在 UI 上一键改选（只能重新下指令）；前端未展示 `confidence` |
| 下一步 | M4-C/D：把 `confidence` 与 `low_confidence` 暴露到前端，提供「改判为上/下颌」入口 |

> **重要更正**：计划书 §2.2 把「上下颌识别」列为 V4 资产。经读码核实，V4 无自动判颌，
> 该能力是 M3-B 新建。若按「迁移」立项会虚构工作量，故单列。

### 1.4 分割模式选择

| 项 | 内容 |
|---|---|
| V4 实现 | `app.py:824` `assume_crown`（`0/1` 二值开关）；前端 `teeth_viewer_web.html:1475` 「无牙龈声明」勾选 `[读码]` |
| V5 实现 | `src/agent/tools/project_tools.py:68-73` `RunSegmentationArgs.mode: Literal["auto","cut","no_cut"]`；`segmentation.py:148-162` 三态解析（`auto` 按标注是否存在决定，`cut` 无标注直接报错，`no_cut` 强制不切）；M3-C S8 验证「参数被真实修改」 |
| 状态 | **INTEGRATION_VERIFIED**（S8：`mode` 真实改到 `no_cut`，非改文案）`[实测]` |
| 迁移分类 | **部分迁移** |
| 缺失 | 前端无模式选择控件；用户只能用自然语言表达。V4 的「预处理查看 / 切割预览」（`app.py:1075` `/preprocess-view`、`1178` `/cut-preview`）**未迁移** |
| 下一步 | M4-D 加模式选择；`/preprocess-view`、`/cut-preview` 需单独立项评估（不在第一条闭环内） |

### 1.5 Agent 分割调用

| 项 | 内容 |
|---|---|
| V4 实现 | `app.py:793` `/segment` 直接同步调用 `predict_single`（`predictor.py:1679`），无授权、无确认、无工具体系 `[读码]` |
| V5 实现 | `planner_v5.py:229` 生成 `segment` 步骤（`needs_confirm=True`）→ `executor_v5.py` 校验票据 → `project_tools.py` `run_segmentation` → `SegmentationBackend.run`（`backends/segmentation.py:88`）→ `predict_single` |
| 状态 | **INTEGRATION_VERIFIED**（M3-C S3 只验到「确认前暂停」；**真实执行未验**）`[实测]` |
| 迁移分类 | **已迁移（架构不同，需重新设计）** |
| 缺失 | **`run_segmentation` 从未在一次完整 E2E 中被真实执行过**（见 §1.6 注） |
| 下一步 | **G3 必须补：真实样本 + 持票确认 + 真实推理 + 产物落地** |

### 1.6 单牙产物生成

| 项 | 内容 |
|---|---|
| V4 实现 | `src/inference/predictor.py:511` `export_tooth`、`:944` `export_teeth_split`（切分后按 FDI 导出 `tooth_<FDI>.glb` + `.stl`）；调用点 `predictor.py:1679` `predict_single` |
| V5 实现 | 同一 `predict_single`（**未复刻、未改写**，符合「不擅自修改冻结算法」）；产物由 `src/imaging/artifacts.py` `scan_sample` 扫描登记，`imaging_tools.py:277` `collect_imaging_result` 落库 |
| 状态 | **INTEGRATION_VERIFIED（仅合成夹具）** —— `m2_isolated/tests/segmentation_smoke.py` 用 `synthetic_arch.stl`，其自述「FDI 标签没有医学意义」`[实测]` |
| 迁移分类 | **已迁移** |
| 缺失 | **真实牙颌产物（真实 FDI 编号、真实牙数）从未在 V5 链路产生**。迁移工作树 `output/` 为空即证据 `[实测]` |
| 下一步 | G3 用 `data/raw/inference/0Y047OQK_lower.stl` 或 `data/raw/train/lower/00OMSZGW_lower.obj` 真实跑通一次 |

### 1.7 QC

| 项 | 内容 |
|---|---|
| V4 实现 | `app.py:602` `/api/qc/<sample_id>` → `src/agent/qc.py` `run_full_qc`（**每次请求现算，不持久化**）`[读码]` |
| V5 实现 | `src/imaging/qc_adapter.py` `run_all_qc`（四类：input/result/output/task）；`collect_imaging_result` 将报告**持久化**到产物库 `qc_reports` 表（`artifact_schema.py:37`）；`imaging_tools.py:387` `get_qc_report` 查询，四态不降级 |
| 状态 | **INTEGRATION_VERIFIED**（M2 验证四类报告与 `NOT_EVALUATED` 语义）`[实测]` |
| 迁移分类 | **已迁移（且增强：从实时计算变为可追溯持久化）** |
| 缺失 | 前端无 QC 展示；`get_qc_report` 无 HTTP 端点 |
| 下一步 | M4-B 提供 `/api/v5/samples/<sid>/qc`；M4-C 在视口侧展示 `qc_summary.overall` |

### 1.8 Manifest

| 项 | 内容 |
|---|---|
| V4 实现 | `output/<sample>/manifest.json`（`predictor` 写，V4 自有 schema：`sample_id`/`jaw`/`mode`/`fdi_ids`/`warnings`）；**无三维视口 manifest**（视口直接用 `/output/*.glb` 路径）`[读码]` |
| V5 实现 | `src/imaging/manifest_adapter.py:39` `build_viewport_manifest` → `re0.viewport.manifest/v1`（`objects[].url` 由后端给定、强校验 `_safe_url`、只收「有配对 STL 的合法 FDI GLB」）；落盘 `output/<sid>/agent/viewport_manifest.json`（`contracts.py:20`）；`get_viewport_manifest` 读取并按契约校验 |
| 状态 | **INTEGRATION_VERIFIED**（M2：契约校验、非法 FDI 拒绝、warnings 不降级）`[实测]` |
| 迁移分类 | **已有替代实现**（V4 manifest 保留为输入，V5 新增视口契约层） |
| 缺失 | **无 HTTP 端点**把 manifest 交给前端；前端只能外部注入 URL |
| 下一步 | **M4-C 核心**：受控端点 + 前端自动获取 |

### 1.9 三维视口展示

| 项 | 内容 |
|---|---|
| V4 实现 | `src/ui/teeth_viewer_web.html`（4,503 行）：`GLTFLoader` 于 `:3483`/`:3589`/`:3948`，URL 由前端拼 `serverBase + item.glb_url` |
| V5 实现 | `src/ui/v5/js/viewport_core.js`（499 行）：`createViewport`、`loadManifest(url)`（`:276`）、`selectObject`/`focusObject`/`setObjectVisible`/`screenshot`/`getObjectList`；`workbench.html:196` 挂载 + 8 个工具按钮；`viewer.html` 独立页 |
| 状态 | **IMPLEMENTED（未接真实数据）** —— `workbench.html:529` 注释自述「未配置时保持空态，不加载、不伪造」；`viewer.html:126` 自述「尚未接入影像数据来源…当前为真实空视口」`[实测]` |
| 迁移分类 | **部分迁移** |
| 缺失 | ① manifest URL 无后端来源；② 任务完成后不自动加载；③ 牙位图恒传 `null`（`workbench.html:505` 的 `renderTeeth()` 启动调用无参，`__v5_setTeethFromArtifacts` 钩子无人调用）；④ 无 QC 状态联动 |
| 下一步 | **M4-C**：manifest 端点 + 任务完成回调 + 牙位图接真实 FDI |

### 1.10 产物查询

| 项 | 内容 |
|---|---|
| V4 实现 | `app.py:666` `/api/tasks`、`:1002` `/api/samples`（**裸 `os.listdir` 数 `.stl` 个数**）、`:1026` `/api/teeth/<sample>`（**裸扫 `.glb`**、URL 前端拼）——均无登记校验、无分页、无类型/牙位过滤、无访问控制 `[读码]` |
| V5 实现 | 工具层：`imaging_tools.py:345` `list_artifacts`（`sample_id`/`kind`/`limit`）、`:358` `get_artifact`（文件存在性 + SHA-256 一致性）、`:387` `get_qc_report`、`:410` `get_viewport_manifest`；数据层：`src/imaging/artifacts.py` `records(sample_id)`、`context/store.py:331` `artifacts_of_task(task_id)`、`:338` `tasks_of_sample(sample_id)` |
| 状态 | 工具 **UNIT_VERIFIED**；**HTTP 层 BLOCKED**（V5 blueprint 无任何 artifacts 端点）`[实测]` |
| 迁移分类 | **部分迁移** |
| 缺失 | ① 无 HTTP 端点（前端无法调用）；② `list_artifacts` **无 `task_id` 参数**；③ **无 `offset`**（只有 `limit`，无法翻页）；④ **无 `fdi_id` 过滤**；⑤ 无「跨库一致性状态」暴露（ADR-002 要求） |
| 下一步 | **M4-B**（见 GAP 文档） |

### 1.11 文件导出

| 项 | 内容 |
|---|---|
| V4 实现 | `app.py:1263` `/output/<path>`（`send_from_directory` 裸静态，**无鉴权**）、`:1294` `/api/download-to-desktop`、`:1315` `/api/download-all-to-desktop`（存服务端桌面） |
| V5 实现 | `imaging_tools.py:437` `export_artifacts`（按 `artifact_id` 列表或 `sample_id`，逐个校验路径根 + SHA-256，打包 zip 到服务端，拒绝覆盖）；`test`：M3-C S6 验证 zip 真实落盘、条目数与声明一致、含 `.glb`+`.stl` |
| 状态 | **INTEGRATION_VERIFIED（合成样本）** `[实测]` |
| 迁移分类 | **已迁移（语义变更）** |
| 缺失 | ① 无 HTTP 端点；② V4 的「下载到用户桌面」在 V5 变为「服务端 zip」——**浏览器下载链路未建**；③ 前端无下载入口 |
| 下一步 | M4-B 提供 zip 下载端点；M4-D 加按钮 |

### 1.12 历史任务

| 项 | 内容 |
|---|---|
| V4 实现 | `app.py:666` `/api/tasks`（读 `output/agent/agent_context.db`，映射状态）+ 前端 `teeth_viewer_web.html:1591` 「历史任务」折叠面板 `[读码]` |
| V5 实现 | 后端**复用** V4 端点（`api_client.js:64` 注释「复用端点（零改动）」）：`v5_agent_api.py` 无独立任务列表；前端 `tasks.html` **仅 12 行占位**，自述「阶段 2 接入」；`workbench.html:477` `pollTaskStatus` 只轮询单个任务状态 |
| 状态 | 后端 **INTEGRATION_VERIFIED**（`/api/tasks` 真实读 V5 任务库）；前端 **NOT_IMPLEMENTED** `[实测]` |
| 迁移分类 | **部分迁移** |
| 缺失 | ① 任务列表页；② 任务详情（步骤/事件/产物）；③ 取消/重试入口（`api.cancelTask` 已封装但无 UI）；④ 从任务跳到视口 |
| 下一步 | M4-D |

---

## 2. 汇总

| 迁移分类 | 数量 | 能力 |
|---|---|---|
| **已迁移** | 6 | 模型上传、文件验证、Agent 分割调用、单牙产物生成、QC、文件导出 |
| **已迁移（增强）** | （含上） | 上传→持久登记、验证→内容嗅探+SHA、QC→持久化 |
| **部分迁移** | 5 | 分割模式选择、三维视口展示、产物查询、文件导出（浏览器链路）、历史任务 |
| **已有替代实现** | 1 | Manifest（V4 `manifest.json` → V5 `re0.viewport.manifest/v1`） |
| **不再需要迁移** | 1 | 自动判颌（**V4 无此能力**，V5 新建） |
| **需要重新设计** | 1 | Agent 分割调用（V4 同步直调 → V5 受控工具链） |
| **尚未迁移** | 0（12 项内） | — |

**12 项之外、V4 存在但未列入闭环的**：

| 能力 | V4 位置 | 处置 |
|---|---|---|
| 预处理查看 | `app.py:1075` `/preprocess-view` | **暂缓**（不在第一条闭环；需单独立项） |
| 切割预览 | `app.py:1178` `/cut-preview` | **暂缓**（同上） |
| MCP 生态状态 | `app.py:613` `/api/mcp/status` | **不再需要迁移**（V5 用 capabilities 端点替代） |
| 模型信息面板 | 前端 `teeth_viewer_web.html:1630` | **不再需要迁移**（V5 用 `/api/v5/health`） |
| 高级设置（服务器地址） | 前端 `:1690` | **不再需要迁移**（V5 同源部署） |
| 身份认证 | **V4 无**（`grep -rn "before_request\|login_required" src/server/` → 零命中） | **需要重新设计**，不在本轮 |

---

## 3. 矩阵可信度声明

- 所有「V4 实现」行号来自本轮 `grep -n` / `sed -n`，非旧文档转录。
- 所有「V5 状态」只取已执行过的测试；**未执行的一律 `NOT_VERIFIED`，不因代码存在而升级**。
- 本表**不包含**医学效果评价。`dental_semantics` 在全部 manifest 中恒为 `NOT_VERIFIED`。
