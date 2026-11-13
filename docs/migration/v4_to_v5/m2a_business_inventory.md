# M2-A 医学影像业务调用链盘点（M1 后复核）

**任务编号**：V5-M2-AUTO-001 / Phase M2-A
**编制日期**：2026-11-08
**基线**：`feature/v5-imaging-migration` @ `824e4e6`（M1 完成）
**方法**：只读源码核查（`grep` / `sed` / Python 导入探测），零生产数据访问、零服务启动、零保护文件修改
**目的**：**验证 M0 静态盘点结论在 M1 之后是否仍成立**，并给出 12 项业务的真实调用链与迁移判定。**不重复 M0 已完成的路由/功能数量盘点。**

---

## 0. M0 结论在 M1 后的复核结果（重点）

| # | M0 结论 | M1 后复核 | 判定 |
|---|---|---|---|
| 0.1 | V5 无 `QCReport` 实体 | **需澄清/修正**：`src/agent/qc.py:33` 有 `@dataclass QCReport`（`target`/`qc_type`/`checks`/`overall`/`created_at` + `finalize()` + `to_dict()`），四类 QC 函数齐全。M0 的准确含义应是「**无持久化表、无 API 契约、未与 Artifact/Task 关联**」，而非「不存在数据类」 | ⚠️ **修正**，M2-B 应复用而非新建 |
| 0.2 | V5 无 `Artifact` 实体 | `src/agent/context/store.py` 仍只有 5 张表（`files`/`conversations`/`tasks`/`task_events`/`chat_messages`），无 `artifacts` | ✅ 仍成立 |
| 0.3 | V4 路由 24 条 | M1 未动后端，仍 24 + V5 10 装饰器 | ✅ 仍成立 |
| 0.4 | 医学影像业务迁移完成率 0% | **M1 完成三维工作区**，但分割/产物/QC/导出/登记业务链**仍为 0%**；M1 的视口目前只能加载后端 manifest 提供的 URL，而 V5 **没有任何后端能生成该 manifest** | ⚠️ 部分变化，新缺口见 0.5 |
| 0.5 | — | **M1 新增契约 `re0.viewport.manifest/v1`**（`viewport_core.js:284` 强校验 schema），前端只接受该结构；V4 产物是 `manifest.json`（`src/agent/schemas.py:Manifest`）。**两者格式不兼容，缺一个适配层** | 🆕 M1 引入的新依赖 |
| 0.6 | V5 上传 `not_validated` | `v5_agent_api.py:261` 仍为 `validation_status="not_validated"`；V4 的 `validate_mesh()` 未被 V5 调用 | ✅ 仍成立 |
| 0.7 | `src/inference/predictor.py` 属保护范围 | 仍保护。但新发现 **`src/agent/backends/segmentation.py:SegmentationBackend.run()` 是完整的可复用调用点**：已实现判颌/模式判定/唯一目录/manifest 生成/FDI 扫描/STL-GLB 配对，且接受显式 `output_dir` | 🆕 关键复用点 |
| 0.8 | `RE0_OUTPUT_DIR` 环境变量陷阱 | **确认**：全仓只有 `src/agent/io/audit.py:47` 读取它（仅审计日志），**不控制 `OUTPUT_DIR`**（`src/utils/paths.py` 硬编码 `ROOT_DIR/output`）。隔离输出**只能靠 `SegmentationRequest.output_dir`** | ✅ 确认并给出解法 |
| 0.9 | 8 项 P0 阻断 | 仍阻断；M1 未触碰 Executor / Registry / 下载接口 | ✅ 仍成立 |
| 0.10 | V5 无 SSE、前端 2s 轮询 | 仍成立（M1 按 D-1 裁定未引入新状态通道） | ✅ 仍成立 |

**结论**：M0 的架构判断总体仍成立；两处需要修正/补充 —— `QCReport` 实际是现成 dataclass；M1 引入的前端 manifest 契约产生了新的后端适配缺口。

---

## 1. 十二项业务逐项盘点

字段：`V4 实现` / `V4 调用链` / `V5 现状` / `完成度` / `迁移方式` / `依赖安全能力` / `测试方式`。

### 1 输入文件解析

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/agent/context/upload.py:30 validate_mesh()`（真实 trimesh 解析，返回 ok/detail/vertices/faces/extents）；`:66 save_uploaded_file()`；`src/agent/tools/project_tools.py:231 _validate_input_path()` |
| V4 调用链 | `POST /api/files` → `save_uploaded_file` → `validate_mesh` → `FileStore.add`；工具链 `run_segmentation` → `_validate_input_path` |
| V5 现状 | `v5_agent_api.py:220 /api/v5/files` **只做后缀白名单 + 落盘**，`:261 validation_status="not_validated"`；后端无 `validate_mesh` 调用 |
| 完成度 | `PARTIAL`（登记有，校验缺） |
| 迁移方式 | **直接复用** `validate_mesh()`，在隔离适配层调用；**不改** `v5_agent_api.py`（避免碰后端与 P0 邻接面） |
| 依赖安全能力 | 路径规范化与根约束（P0 R-02 未修，故 M2-B 只在隔离测试目录内自行约束）；格式白名单 |
| 测试方式 | 合法网格 / 空网格 / 非网格后缀 / 超大坐标 / 路径穿越 五组，断言 `ok` 与拒绝原因 |

### 2 牙颌模型预处理

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/preprocess/`：`mesh_loader.py`、`normalization.py`、`voxelizer.py`、`curvature.py`、`synth_crown_only.py`；`predictor.py:136 preprocess_mesh()`、`:230 prepare_crown_input()` |
| V4 调用链 | `predict_single` → `prepare_crown_input`（`trim_crown_only` → `normalize_and_align` → `voxelize` 128³ 双通道）→ `run_inference` |
| V5 现状 | 无独立预处理入口；`predictor.py` 被工具链间接调用 |
| 完成度 | `NOT_MIGRATED`（无 V5 侧入口） |
| 迁移方式 | **直接复用**，通过 `SegmentationBackend` 间接调用；M2-B 只做「预处理输入契约」封装与记录，不重写算法 |
| 依赖安全能力 | 同名标注 JSON 锚点（`data/annotations/`，隔离环境无 → 走 `no_cut` 并出 `no_annotation` 警告） |
| 测试方式 | 记录 `cut_info`/`warnings`；验证无标注时不伪造 `cut` 成功 |

### 3 上下颌识别

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/agent/tools/jaw_classifier.py:175 JawClassifier`、`:284 resolve_auto_jaw(confidence_threshold=0.70)`；`SegmentationBackend.run` 的 `jaw="auto"` 分支 |
| V4 调用链 | `run_segmentation(jaw=auto)` → `SegmentationBackend.run` → `resolve_auto_jaw` → 低置信度抛 `AutoLowConfidence` → 要求显式指定 |
| V5 现状 | 工具链复用 V4（`planner_v5` 的 segment step 走同一 registry）；权重 `models/agent/jaw_classifier_latest.pth` 在隔离 worktree 内存在 |
| 完成度 | `INTEGRATED`（后端管道），但 V5 前端无结果呈现 |
| 迁移方式 | **直接复用**；M2-B 显式传 `jaw="lower"` 避免隔离样本触发不确定判颌，并单独记录 `auto` 分支契约 |
| 依赖安全能力 | 置信度阈值 0.70；模型文件缺失抛 `AutoNotImplemented` 而不静默降级 |
| 测试方式 | 契约测试：显式 jaw / auto 低置信度异常 / 权重缺失异常 三分支 |

### 4 cut / no_cut 模式

| 字段 | 内容 |
|---|---|
| V4 实现 | `SegmentationBackend.run:100-125`；`find_annotation()`（`src/utils/paths.py`）；`predict_single(on_missing_anchor="pass")` |
| V4 调用链 | `mode=auto` → 有同名标注则 `cut`，无则 `no_cut` + `warnings=["no_annotation"]`；`mode=cut` 且无标注 → `SegmentationBackendError` |
| V5 现状 | 同 V4（工具链复用），但 V5 前端不展示 `mode` / `warnings` |
| 完成度 | `INTEGRATED`（后端），`NOT_MIGRATED`（呈现） |
| 迁移方式 | **直接复用 + 契约记录**：M2-B 的 `manifest_adapter` 必须把 `mode` 与 `warnings` 原样透传到前端契约，**WARNING 不得改成 PASS** |
| 依赖安全能力 | 无标注时不得静默声称 `cut` 成功（医学语义） |
| 测试方式 | 断言隔离环境 `mode == "no_cut"`、`warnings` 含 `no_annotation`；构造强制 `cut` 且无标注 → 期望明确报错 |

### 5 牙齿分割模型调用

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/inference/predictor.py:1679 predict_single()`（**保护文件**）；`src/agent/backends/segmentation.py:72 SegmentationBackend` |
| V4 调用链 | `run_segmentation` 工具 → `ProjectToolbox._run_segmentation`(`project_tools.py:418`) → `SegmentationBackend.run(SegmentationRequest)` → `predict_single(...)` → 返回 `SegmentationResult` |
| V5 现状 | `planner_v5.py:82` 生成 `segment` step，`executor_v5` 调 registry → 同一工具链。**M2 不接入该生产路径**（P0 阻断） |
| 完成度 | `INTEGRATED`（生产工具链已通，但受 P0 阻断不得作为 M2 生产入口） |
| 迁移方式 | **隔离调用（仅测试）**：M2-B 在隔离脚本里直接 `import SegmentationBackend` 并传显式 `output_dir`。**不注册工具、不暴露 HTTP、不设 confirm=True、不改 Executor/Registry** |
| 依赖安全能力 | **P0 阻断**：生产工具接入需单独授权；`run_segmentation` 的 `requires_confirmation=True` 与确认绕过缺陷未修 |
| 测试方式 | ①契约层：`SegmentationRequest` 构造/输出目录隔离 ②真实推理 smoke（隔离合成样本，见 §2 限制） ③真实牙颌分割质量 **NOT_VERIFIED** |

### 6 单牙结果生成

| 字段 | 内容 |
|---|---|
| V4 实现 | `predictor.py:944 export_teeth_split()`、`:511 export_tooth()`、`:871 split_mesh_by_vertex_labels()` |
| V4 调用链 | `predict_single` → 顶点标签传播 → 按类切分原始网格 → 每 FDI 导出 `tooth_<FDI>.stl` + `.glb` |
| V5 现状 | 无 V5 侧产物呈现；M1 视口可加载 GLB 但无产物 URL 来源 |
| 完成度 | `NOT_MIGRATED`（V5 侧） |
| 迁移方式 | **直接复用 + 登记适配**：M2-B 扫描产物目录，生成 `Artifact` 记录与前端 manifest 条目 |
| 依赖安全能力 | 产物存在 ⇔ 有业务记录；STL/GLB 必须成对；文件数必须与 `fdi_ids` 一致 |
| 测试方式 | 断言成对性、数量一致性、文件真实可解析、SHA-256 登记 |

### 7 FDI 牙位映射

| 字段 | 内容 |
|---|---|
| V4 实现 | `predictor.py:45 FDI_MAP_LOWER`（31–37/41–47）、`:50 FDI_MAP_UPPER`（11–17/21–27）；`export_teeth_split:966` 反查 |
| V4 调用链 | 类别 id 1–14 → `id_to_fdi` → `tooth_<FDI>`；未知 cls_id 跳过 |
| V5 现状 | M1 `viewport_core.js` 的 manifest 条目有可选 `fdi` 字段，恒 `null`；无映射逻辑 |
| 完成度 | `NOT_MIGRATED` |
| 迁移方式 | **适配**：M2-B 定义 `FDI_MAP_LOWER/UPPER` 的**只读镜像**（不修改 predictor），用于校验产物文件名合法性；不擅自扩大到 18/28/38/48 |
| 依赖安全能力 | 智齿规则；不得把不存在的牙位伪造为分割成功 |
| 测试方式 | 14 类映射表逐项断言；非法 FDI / 智齿出现 → QC FAIL |

### 8 STL / GLB 导出

| 字段 | 内容 |
|---|---|
| V4 实现 | `predictor.export_tooth()`（trimesh 导出）；`SegmentationBackend` 的 `FDI_PATTERN` 扫描 |
| V4 调用链 | 同 6 |
| V5 现状 | V4 静态路由 `/output/<path>` 仍在且安全（`send_from_directory`）；V5 蓝图无产物路由 |
| 完成度 | `NOT_MIGRATED`（V5 无端点/无前端产物列表） |
| 迁移方式 | **适配**：M2-B 只生成**相对 URL 由后端给定**的 manifest 条目，不新增 HTTP 路由、不改下载接口（P0） |
| 依赖安全能力 | 下载接口含 P0 目录穿越，M2-B **不提供下载能力** |
| 测试方式 | manifest 中 URL 与真实文件一一对应；URL 不含绝对本地路径 |

### 9 QC 质量检查

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/agent/qc.py`：`run_input_qc`(:66) / `run_result_qc`(:109) / `run_output_qc`(:175) / `run_task_qc`(:207)；`QCReport` dataclass(:33)、`Check`(:25)；四态 `PASS/WARNING/FAIL/NOT_EVALUATED`(:19) |
| V4 调用链 | 工具 `run_quality_control` → 四类函数 → `QCReport.finalize()`（取最差状态）→ `to_dict()` |
| V5 现状 | 工具复用 V4；**无持久化、无 API、无 `QCReport` 表**；V5 前端 QC 区仍为空态 |
| 完成度 | `IMPLEMENTED`（后端函数）/ `NOT_MIGRATED`（V5 数据契约与呈现） |
| 迁移方式 | **复用 dataclass + 补持久化契约**：M2-B 定义 `qc_reports` 表结构（设计 + 隔离 SQLite 实现），序列化 `QCReport.to_dict()`，**不改 `qc.py`** |
| 依赖安全能力 | WARNING 不得自动改 PASS；`NOT_EVALUATED` 保留；QC PASS ≠ 医学诊断正确 |
| 测试方式 | 四类 QC 各跑一遍；构造缺失 manifest / 缺 GLB / 出现智齿 → 断言 FAIL/WARNING 不降级 |

### 10 结果目录与产物登记

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/agent/planner.py:105 unique_output_dir()`；`SegmentationBackend.run` 的目录非空保护与 manifest 原子写（`manifest.json.tmp` → `os.replace`） |
| V4 调用链 | 分割 → `output/<sample_id>/` → `manifest.json`（`schemas.py:Manifest`）→ QC 用 `_manifest()` 读取 |
| V5 现状 | 无 `artifacts` 表；`TaskService._artifact_state()`(`runtime/service.py:88`) 只从 `tasks.plan` 推断，不是产物事实源 |
| 完成度 | `NOT_MIGRATED` |
| 迁移方式 | **适配 + 设计**：M2-B 新增 `Artifact` 数据模型与隔离登记实现，**复用 `Manifest` 为唯一事实源**，不建平行任务体系 |
| 依赖安全能力 | 计划书 §3.4 原则 5/6；产物路径根约束；不覆盖既有产物 |
| 测试方式 | 产物存在⇔有记录、记录⇔文件存在；重复运行不覆盖；manifest 与磁盘一致 |

### 11 任务状态和执行历史

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/agent/context/store.py` 5 表；`src/agent/runtime/service.py:32 TaskService`（`start`/`confirm`/`cancel`/`_recover_stale`/`payload`） |
| V4 调用链 | `/api/tasks*` + SSE `/api/tasks/<id>/events`；`TaskService._run_inner` 写 `task_events` |
| V5 现状 | 复用同一 `TaskService`；`v5_agent_api.py` 只有 `/api/v5/plans/<plan_id>` 反查，无任务列表端点；无产物关联 |
| 完成度 | `INTEGRATED`（任务本体）/ `NOT_MIGRATED`（与 Artifact/QCReport 关联） |
| 迁移方式 | **暂缓生产接入**（P0 阻断确认机制）；M2-C 只交付事件映射契约设计 |
| 依赖安全能力 | **P0**：`confirm` 路径与 `_YES` 授权绕过未修；不得在 M2 触碰 |
| 测试方式 | M2-C 契约文档静态一致性检查；不执行生产任务路径 |

### 12 前端 manifest 数据注入

| 字段 | 内容 |
|---|---|
| V4 实现 | `src/server/app.py:996 /api/teeth/<sample_name>` 返回 `{teeth:[{name, glb_url}]}`；`teeth_viewer_web.html:3405 loadSampleTeeth()` → `renderServerTeethList()` |
| V4 调用链 | 前端 fetch → 枚举 `output/<sample>/tooth_*.glb` → 拼 `/output/<sample>/<file>` URL → GLTFLoader |
| V5 现状 | **M1 改为 `re0.viewport.manifest/v1`**（`viewport_core.js:276-290` 强校验 `schema`，条目含 `id/name/url/format/color/fdi`），来源由 `window.RE0_VIEWPORT_MANIFEST` / meta / `?manifest=` 注入。**V5 后端没有任何生成该结构的实现** |
| 完成度 | `DESIGNED`（前端契约已实现）/ `NOT_IMPLEMENTED`（后端注入） |
| 迁移方式 | **适配（M2-B 核心）**：把 V4 `Manifest` + 磁盘产物转换为 `re0.viewport.manifest/v1`，`fdi` 只在真实产物有合法 FDI 时填，**URL 由后端给定、前端不拼路径** |
| 依赖安全能力 | 根约束（禁止把绝对路径或 `..` 写进 URL）；不得伪造 `detected` 牙位 |
| 测试方式 | 生成 manifest → 用 M1 的 `loadManifest` 在真实浏览器加载 → 断言 5 类对象全部 `loaded`、FDI 展示正确 |

---

## 2. 隔离推理的可行性结论与诚实边界

| 项 | 结论 |
|---|---|
| 权重 | `models/finetuned/lower_unet_best.pth` / `upper_unet_best.pth` 各 22,656,223 B，判颌权重 1,162,167 B，**均在隔离 worktree 内**（git 跟踪） |
| 运行环境 | Python 3.11.3 + torch 2.11.0+cu128，`cuda_available=True`，`device_count=1` |
| 安全调用点 | `SegmentationBackend.run(SegmentationRequest(input_path=..., jaw="lower", mode="auto", output_dir=<隔离目录>))`，**零修改保护文件** |
| 隔离关键 | `RE0_OUTPUT_DIR` 只影响 `src/agent/io/audit.py` 的审计日志，**不控制分割输出**；必须显式传 `output_dir`。`find_annotation` 在隔离 worktree 无 `data/annotations/` → `mode=no_cut` + `warnings=["no_annotation"]` |
| **限制（必须登记）** | 样本规则禁止真实患者/病例数据，隔离环境只有公开非患者模型与合成网格。**合成网格不是牙颌几何，模型输出的 FDI 标签没有医学意义** |
| **验证状态** | 真实牙颌几何语义、FDI 映射正确性、分割质量（Dice）→ **`NOT_VERIFIED`**。M2-B 的真实推理 smoke 只证明「调用链可达、产物/manifest/QC 契约有效」，**绝不作为牙齿分割验收通过** |

---

## 3. M2-A 与 P0 的边界

| 项 | 状态 |
|---|---|
| 生产工具调用接入（Agent → Tool Registry → run_segmentation） | ⛔ **P0 阻断**，M2-C 只做契约设计 |
| 下载接口（两条 `download-*-to-desktop`） | ⛔ **不修改、不提供新下载能力** |
| Executor / Tool Registry 授权逻辑 / 确认机制 | ⛔ 零改动 |
| 隔离适配层（纯库 + 测试脚本） | ✅ 允许，不注册工具、不暴露 HTTP、不设 `confirm=True` |
| `predictor.py` / `qc.py` / `schemas.py` / `segmentation.py` | ✅ 只读复用，**零修改** |
