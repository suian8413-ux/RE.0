# V4.3.1 医学影像功能资产清单

**项目编号**：RE0-V5-MIGRATION-MASTER-001 / Phase M0
**文档编号**：M0-D01
**编制日期**：2026-11-08
**基线**：V4.3.1 结项 `9eda6dc56bc031f99a80a33514e5631cd969228f`
**主体提交**：`b652b8b8b7a6fff4e2ea9eb124558eade0f99952`　**结项修复**：`fafad56f7b4ca9fe8b90bf67ff088d002f8ade7b`
**核查环境**：隔离 worktree `D:/RE.0_imaging_migration` @ `feature/v5-imaging-migration`（HEAD `83c2897`）
**核查性质**：只读。`git show` / `git cat-file` / `grep` / `sed`，零 checkout、零服务启动、零数据库连接、零测试运行、零源码修改

---

## 0. 证据等级与来源约定

本清单混合三类证据，**必须分开读**，不得把历史结论当成本轮实测。

| 标记 | 含义 | 来源 |
|---|---|---|
| `[HIST]` | V4 结项当时的历史运行记录，本轮未复验 | `research/agent_upgrade_v431/final_report.md:130-140` |
| `[AUDIT]` | 2026-11-07 只读审计结论 | `docs/migration/v4_to_v5/_source_audit/migration_m0/*.md` |
| `[VERIFY]` | **本轮（2026-11-08）在隔离 worktree 内亲自执行的命令输出** | 见 §8 |
| `[NOT_VERIFIED]` | 证据不足或本阶段禁止验证 | — |

> **重要口径**：V4 的 `ACCEPTED` 状态一律引用 `[HIST]`。本轮 M0 禁止运行可能写数据的测试，也未启动服务，因此**没有对本清单任何一项重新取得运行时证据**。

---

## 1. 基线核查（计划书 §2.1 要求）

| 项 | 结果 | 证据 |
|---|---|---|
| 四个基线提交对象是否可达 | 全部 `cat-file -t = commit` | `[VERIFY]` §8-C1 |
| V4 → V5 提交关系 | 线性祖先链：`b652b8b` → `fafad56` → `5def934` → `9eda6dc`(结项) → … → `83c2897`(V5) | `[VERIFY]` §8-C2 |
| 是否存在独立 V4 分支 | **否**。V4 冻结体现为历史提交，无活动 V4 分支 | `[VERIFY]` `git branch -a` |
| V4 冻结代码是否被改动 | **否**。`git diff 9eda6dc5 HEAD -- src` 无文件删除；本轮零源码修改 | `[AUDIT]` + `[VERIFY]` §8-C3 |
| `main` 与远端 | `main` 领先 `origin/main` 11 提交，未推送 | `[VERIFY]` §8-C1 |
| 受保护文件 git blob 哈希 | 见 `dependency_compatibility_report.md` §6 | `[VERIFY]` §8-C4 |

---

## 2. V4 规模事实

| # | 事实 | 数值 | 证据 |
|---|---|---|---|
| 2.1 | V4.3.1 结项文件数（`git ls-tree -r 9eda6dc5`） | 310 | `[AUDIT]` |
| 2.2 | 前端 | **单文件 4503 行** `src/ui/teeth_viewer_web.html`（67 具名函数 / 32 onclick，零死按钮） | `[AUDIT]` |
| 2.3 | 服务端 | **单文件 1333 行** `src/server/app.py` | `[AUDIT]` |
| 2.4 | HTTP 路由 | **24 条**（**纠正**：见 §2.1 注） | `[VERIFY]` §8-C5 |
| 2.5 | Agent 工具 | **14 个**（8 READ + 6 SAFE_ACTION），非旧文档所写 11 个 | `[AUDIT]` `project_tools.py:134-200` |
| 2.6 | 功能项 | 47 项，按 11 个功能域组织 | `[AUDIT]` |
| 2.7 | 推理权重 | `models/finetuned/lower_unet_best.pth` / `upper_unet_best.pth` 各约 22 MB（真实存在） | `[AUDIT]` |

> **§2.1 注（本轮纠错，重要）**：M0 审计清单 `v4_feature_inventory.md §1` 列了 25 条路由，但其 R11 与 R25 是**同一条** `/api/download-all-to-desktop`，属重复计数。本轮实测 `grep -c "@app.route" src/server/app.py = 24`；`app.py:49` 为 `Flask(__name__, static_folder=None)`，显式禁用了 Flask 内置 `/static` 路由，因此不存在第 25 条。全仓 `24 + 10(V5 装饰器) = 34`，与 `grep -rn "@[a-z_]*\.route" src/ --include=*.py | wc -l = 34` 一致。**本迁移项目一律采用 24 条**。

---

## 3. 逐项功能资产（计划书 §5.2-A 要求的 11 个字段）

字段缩写：`入口`=入口函数或 API，`输入`/`输出`=数据，`依赖库`=第三方，`依赖模块`=业务模块，`测试`=现有测试，`证据`=真实运行证据，`难度`=迁移难度，`风险`=迁移风险。

### 3.1 三维工作区（M1 迁移主体）

| 功能 | 源码路径 | 入口 | 输入 | 输出 | 依赖库 | 依赖模块 | 测试 | 证据 | 难度 | 风险 |
|---|---|---|---|---|---|---|---|---|---|---|
| GLB/STL 加载 | `src/ui/teeth_viewer_web.html` | `loadServerTeethList` / `renderServerTeethList`；`/output/<path:filepath>`(`app.py:1233`) | 产物相对路径 | three.js Scene Mesh | **three.js 0.160.0（unpkg CDN）** | `output/<sample>/` | 结项浏览器第 10 步 | `[HIST]` 结项 §4 | 中 | **CDN 离线不可用**（R-09） |
| 旋转/缩放/平移 | 同上 | `TrackballControls`（2026-10-07 由 OrbitControls 替换） | 鼠标事件 | 相机矩阵 | three.js examples | — | 结项浏览器 | `[HIST]` | 低 | 版本绑定 |
| 视角重置 | 同上 | `resetView()` + `Box3.setFromObject` | Scene | 相机位置 | three.js | — | 代码级 | `[AUDIT]` | 低 | — |
| 自动旋转 | 同上 | `toggleAutoRotate`，`MAIN_AUTO_ROTATE_DPS = 9.0` | 开关 | 动画帧 | three.js | — | 代码级 | `[AUDIT]` | 低 | — |
| 线框切换 | 同上 | `toggleWireframe` | 开关 | `material.wireframe` | three.js | — | 代码级 | `[AUDIT]` | 低 | — |
| 截图导出 | 同上 | `window.exportScreenshot` → `renderer.domElement.toDataURL` | Canvas | PNG dataURL | 浏览器原生 | — | 代码级 | `[AUDIT]` | 低 | — |
| 牙齿实例分色 | 同上 | 每牙独立 Mesh + `vertexColors` | GLB 列表 | 多 Mesh 场景 | three.js | `tooth_<FDI>.glb` | 结项 §4 | `[HIST]` | 中 | 需 FDI 语义保真 |
| 单牙独立展示 | 同上 | `openToothModal(index)` → **独立 WebGLRenderer** | 牙索引 | 弹窗渲染 | three.js | 单牙 GLB | 结项 §4 | `[HIST]` | 中 | 双 renderer 资源释放 |
| 体素点云 / 切割面 | 同上 | `renderPreprocView` / `renderCutView` | `/preprocess-view`、`/cut-preview` 响应 | `THREE.Points` | three.js | 预处理链 | 代码级 | `[AUDIT]` | 中 | 依赖标注锚点 |
| 图例 | 同上 | `legendList` 渲染 | 静态数据 | 色块表 | 无 | — | 代码级 | `[AUDIT]` | 低 | — |
| 资源释放 | 同上 | `clearModel()` 释放 geometry/material | — | — | three.js | — | 代码级 | `[AUDIT]` | 中 | **未 dispose 全部对象**，大模型内存风险 |

**V4 三维能力的真实边界（必须写清，防止 M1 过度设计）**

| 能力 | V4 是否存在 | 证据 |
|---|---|---|
| 3D 射线拾取（视口内点选牙齿） | **不存在** | 无 `Raycaster`、无 `intersectObjects` |
| 单牙显隐开关 | **不存在** | 无 per-tooth `visible` 控制 |
| LOD / 分块加载 | **不存在** | 无相关代码 |
| three.js 本地化 | **未完成** | 结项报告 §8 列为未完成项 |
| 牙齿"选择"的真实形态 | **侧栏列表点选 → 单牙弹窗** | `openToothModal`，非 3D 拾取 |

> 计划书 §6.2 第 9 项「牙齿选择」在 V4 中即上述侧栏形态，属**迁移**；若 M1 要做「视口内点选」，那是**新建**，不得计入迁移完成率。

### 3.2 文件上传与解析（M2 迁移主体）

| 功能 | 源码路径 | 入口 | 输入 | 输出 | 依赖库 | 依赖模块 | 测试 | 证据 | 难度 | 风险 |
|---|---|---|---|---|---|---|---|---|---|---|
| 上传 + 网格校验 | `src/agent/context/upload.py` | `POST /api/files`(`app.py:386`) → `save_uploaded_file` | multipart `.obj/.stl/.ply` | `file_id` + 文件卡 | `trimesh` | `FileStore`(SQLite `files` 表) | 契约测试 | `[HIST]` 结项 §4 第 3 步 | 低 | V5 入口丢失校验，见 M0-R-03 |
| 格式白名单 | `src/server/app.py` | `_accept_mesh_upload` / `_ALLOWED_INPUT_SUFFIXES` | 后缀 | 200/400 | 无 | — | 契约测试 | `[AUDIT]` | 低 | — |
| 本地网格预览（不上传） | `src/ui/teeth_viewer_web.html` | `loadLocalMesh` + `parseObjText` | 本地 OBJ 文本 | 前端 Mesh | 无 | — | 代码级 | `[AUDIT]` | 中 | — |
| 重复导入不覆盖 | `src/agent/planner.py` | `unique_output_dir` → `<base>_v431_<ts>` | 样本名 | 唯一目录 | 无 | 文件系统 | 结项 §3.4 | `[HIST]` | 低 | 迁移须保留 |
| 病例↔任务关联 | `manifest.json` + `tasks.plan` + `sample_id` | — | 分割结果 | 关联记录 | 无 | TaskStore | 结项 §3 | `[HIST]` | 中 | 双事实源风险 R-07 |
| 病例列表 / 牙齿列表 | `app.py:972` / `app.py:996` | `GET /api/samples`、`/api/teeth/<sample_name>` | — | JSON | 无 | `output/` 目录 | 代码级 | `[AUDIT]` | 低 | **后者无路径边界**（M1.2 A-12） |

> **「病例」的真实语义**：V4 的病例 = `output/` 下的一个目录名（如 `00OMSZGW`）。**没有**患者姓名、性别、年龄、就诊号、CBCT 序列、DICOM 元数据。`grep -icE "病例|患者|patient"` 仅 6 处，全部是「病例 ID = 目录名」。计划书 §2.3 已明确排除「患者档案体系建设」，因此本迁移**沿用目录即病例**，不新建 patient 实体。

### 3.3 牙齿分割（M2 迁移主体）

| 功能 | 源码路径 | 入口 | 输入 | 输出 | 依赖库 | 依赖模块 | 测试 | 证据 | 难度 | 风险 |
|---|---|---|---|---|---|---|---|---|---|---|
| 基础分割 | `src/server/app.py:763` → `src/inference/predictor.py` | `POST /segment` → `predict_single` | 三角网格 OBJ/STL/PLY | 14 颗牙 STL+GLB + manifest | `torch` / `trimesh` / `scipy` / `scikit-image` | `models/finetuned/*.pth`、`prepare_crown_input` | 结项 §3.1 | **`[HIST]` 实测样本 `00OMSZGW`，14 颗牙，25.2s** | 高 | `predictor.py` 属保护范围，不得修改 |
| 增强分割（顶点标签） | `app.py:872` | `POST /segment-enhanced` → `predict_single_enhanced` | 同上 | 顶点 + 标签 + GLB | 同上 | 同上 | 代码级 | `[AUDIT]`（浏览器表现 `NOT_VERIFIED`） | 高 | — |
| 手动颌位 / 自动判颌 | `app.py` / `detect_jaw` | `jaw_type` form；`resolve_auto_jaw`(阈值 0.70) | 网格 | `lower`/`upper` | `torch`（判颌权重） | `models/agent/jaw_classifier_latest.pth` | 结项 | `[HIST]` | 中 | 权重缺失需降级 |
| 牙冠域切割 | `src/preprocess/` | `trim_crown_only` + `find_annotation` | 网格 + 同名标注 JSON | 切割后网格 | `trimesh` | `data/annotations/` | 结项 §3.1 `mode=cut` | `[HIST]`（Dice 约 0.87） | 高 | **无标注时降为 `no_cut` 并出 `NO_CUT_WARNING`**（Dice 约 0.43~0.54） |
| 异常分类 | `src/server/app.py` | `MissingCrownAnchorError`→400 / `CrownInputError`→422 / 其他→500 | 异常 | HTTP 码 | 无 | — | 代码级 | `[AUDIT]` | 低 | — |
| 智齿医学规则 | `docs/project_kb/segmentation_workflow.md` | 14 类 = 每颌 14 颗 FDI 牙 | — | — | 无 | — | 结项 | `[HIST]` | 低 | **18/28/38/48 不在支持范围，不得擅自扩大** |
| 真实 CBCT 端到端 | — | — | — | — | — | — | — | **仓库无 CBCT 数据，`BLOCKED`** | — | 计划书本迁移不承诺 |

> **推理链保护**：`src/inference/predictor.py` 在本项目 §12.3 属默认不得修改。本轮已记录其 git blob 哈希 `1ec23674aef10cbb8ff6f1b329c77f6e75a44950`（见 `dependency_compatibility_report.md` §6）。迁移只允许**外围适配**（调用方、参数准备、产物登记），不得改推理实现。

### 3.4 单牙结果管理（M2）

| 功能 | 源码路径 | 入口 | 输入 | 输出 | 依赖库 | 依赖模块 | 状态 |
|---|---|---|---|---|---|---|---|
| 单牙 STL + GLB 成对 | `output/<sample>/tooth_<FDI>.stl` / `.glb` | 分割链 | 网格 | 文件对 | `trimesh` | `unique_output_dir` | `[HIST]` ACCEPTED |
| FDI 牙位命名 | `tooth_31.stl` … | 分割链 | 类别 id | 文件名 | 无 | FDI 映射表 | `[HIST]` ACCEPTED，**必须保留真实 FDI 语义** |
| manifest.json | `output/<sample>/manifest.json` | 分割链 | 结果 | `jaw/mode/detected/teeth/warnings/status/re0_git` | 无 | — | `[HIST]` ACCEPTED |
| 既有结果检查 | `service.py` `_recover_stale` | 重启 | 目录/manifest/STL/GLB | 任务状态 | 无 | TaskStore | `[HIST]` 结项 §5 VERIFIED |
| 覆盖保护 | `unique_output_dir` | 每次运行 | 基名 | 唯一目录 | 无 | 文件系统 | `[HIST]` ACCEPTED |
| 产物版本管理 | **不存在**（仅时间戳目录名，无版本树/回滚） | — | — | — | — | — | `NOT_EXIST_IN_V4` |

**真实产物目录结构**：

```
output/
├── <sample_id>/                       # 病例目录
│   ├── tooth_<FDI>.stl                # 单牙 STL（开放壳，非 watertight 属正常）
│   ├── tooth_<FDI>.glb                # 单牙 GLB（3D 加载用）
│   ├── manifest.json
│   └── agent/{metrics.json, render_summary.json}
├── <sample_id>_upper/                 # 上颌后缀
├── <base>_v431_<YYYYmmdd_HHMMSS>/     # Agent 分割生成，不覆盖
├── cut_preview/<base>_cut_preview.obj
└── _agent/ , _reports/                # 被 list_samples 排除
```

### 3.5 QC（M2）

| 功能 | 源码路径 | 入口 | 覆盖 | 状态 |
|---|---|---|---|---|
| A 类输入 QC | `src/agent/qc.py:66` | `run_input_qc` | 存在/格式/解析/尺度 | `[AUDIT]` IMPLEMENTED |
| B 类结果 QC | `src/agent/qc.py:109` | `run_result_qc` | 牙数/缺牙/多牙/智齿/单牙健康 | `[AUDIT]` IMPLEMENTED |
| C 类输出 QC | `src/agent/qc.py` | `run_output_qc` | manifest/metrics/renders/STL-GLB 配对 | `[AUDIT]` IMPLEMENTED |
| D 类任务 QC | `src/agent/qc.py` | `run_task_qc` | `manifest.status`/`re0_git`/审计 | `[AUDIT]` IMPLEMENTED |
| 四态 | `src/agent/qc.py:19-21` | PASS / WARNING / FAIL / **NOT_EVALUATED** | — | `[HIST]` 结项 §7 ACCEPTED |
| 前端 QC 面板 | `app.py:572` + `loadQcReport` | `GET /api/qc/<sample_id>` | 四态渲染 | `[HIST]` 结项 §4 第 11 步 |
| 视觉 QC | **不存在**（4B 视觉塔未训练） | — | — | 明确不承诺 |

> **迁移铁律**：不得把 WARNING 自动改成 PASS；不得把 QC PASS 等同于医学诊断正确；`NOT_EVALUATED` 必须原样保留（计划书 §7.5）。

### 3.6 任务 / 事件 / 导出（M2–M4）

| 功能 | 源码路径 | 入口 | 状态 |
|---|---|---|---|
| TaskStore（task_id/状态/plan_version/事件/worker_id） | `src/agent/context/store.py` | 5 张 SQLite 表 | `[HIST]` ACCEPTED |
| 任务列表 / 详情 | `app.py:636` / `:510` | `GET /api/tasks`、`/api/tasks/<id>` | `[HIST]` ACCEPTED |
| 确认续跑 | `app.py:519` | `POST /api/tasks/<id>/confirm` → `execute_plan(resume=True, confirm=True)` | `[HIST]` ACCEPTED（**P0 风险 R-01**） |
| 取消 | `app.py:530` | `POST /api/tasks/<id>/cancel`（线程标记，进程级取消未做） | `[HIST]` ACCEPTED |
| SSE 事件流 | `app.py:539` | `GET /api/tasks/<id>/events` | `[AUDIT]` **IMPLEMENTED，前端零消费** |
| 重启恢复 | `service.py:46-86` `_recover_stale`（worker_id + 30min cutoff，绝不自动重跑） | — | `[HIST]` 结项 §5 VERIFIED |
| 前端状态更新 | `startTaskPolling` | `setInterval(tick, 900)` 900ms 轮询 | `[HIST]` ACCEPTED |
| 报告打包 | `export_report` 工具 | zip | `[HIST]` ACCEPTED |
| 单牙下载到桌面 | `app.py:1253` | `POST /api/download-to-desktop` | `[AUDIT]` **P0 目录穿越（M1.2 A-1/F-8）** |
| 整例下载到桌面 | `app.py:1280` | `POST /api/download-all-to-desktop` | `[AUDIT]` **P0 目录穿越（M1.2 A-1）** |
| 产物静态访问 | `app.py:1233` `/output/<path:filepath>` | `send_from_directory` | `[AUDIT]` 已安全 |

---

## 4. V4 明确**不存在**的能力（不得列为迁移项）

| 项 | 证据 | 计划书处置 |
|---|---|---|
| 患者档案 / DICOM / CBCT 序列 | `grep -icE "病例\|患者\|patient"` 仅 6 处，均为目录名 | §2.3 明确排除 |
| 手动精修 6 项（笔刷/橡皮/顶点编辑/回写） | `grep -inE "精修\|brush\|eraser\|sculpt\|pen"` → 仅 4 处 `dragover`（拖拽上传）；`manual`/`auto` 是**上传模式**不是编辑模式 | 属**从零新建**，不是迁移 |
| 3D 拾取、单牙显隐、LOD | 无 `Raycaster` / `visible` 开关 / 分块逻辑 | 属新建 |
| 身份认证 / 授权 | `grep -rn "before_request\|Authorization\|api_key\|login_required" src/server/` → **零命中** | 属新建，且计划书 §12.3 保护授权核心 |
| 视觉 QC、多轮任务指代、暂停/恢复、产物版本树 | 结项报告 §8 未完成项 / 代码核查 | 不在本次迁移范围 |

> 这五类若按「迁移」立项，会低估 3~5 倍工作量且无任何 V4 代码可复用。迁移矩阵为此增设 `NOT_EXIST_IN_V4` 状态，避免用 `NOT_MIGRATED` 暗示「V4 有」。

---

## 5. V4 真实运行证据（历史，本轮未复验）

| 项 | 结果 | 出处 |
|---|---|---|
| 单元回归 | 312/312 PASS | `[HIST]` `research/agent_upgrade_v431/final_report.md:130-140` |
| HTTP 验收 | 14/14 | 同上 |
| 浏览器业务闭环 | 10 步 | 同上 |
| 真实分割 | 样本 `00OMSZGW`（三角网格），14 颗牙 / 25.2s | `[HIST]` 结项 §3.1 |
| 重启恢复 / 并发专项 | VERIFIED | `[HIST]` 结项 §5 |
| 本轮是否重跑 | **否**（M0 只读，且当前 `.venv` 无 pytest，36 个测试文件为自执行 `main()` 脚本） | `[VERIFY]` |

---

## 6. 迁移难度与风险汇总

| 域 | 项数 | 主要难度 | 主要风险 |
|---|---|---|---|
| 三维工作区 | 11 项成熟 + 4 项不存在 | three.js 本地化、双 renderer 资源释放 | CDN 离线、大模型内存、V5 前端零依赖 |
| 文件与病例 | 8 项 | 上传校验需回填 V5 | `not_validated` 直达推理（P0 R-03） |
| 分割 | 9 项 | `predictor.py` 保护、牙冠锚点 | 无标注降级 Dice 0.43~0.54；CBCT BLOCKED |
| 结果管理 | 8 项 | FDI 语义保真、manifest 一致性 | 下载目录穿越（P0 ×2） |
| QC | 7 项 | 四态语义不得弱化 | WARNING→PASS 的诱惑 |
| 任务/事件 | 9 项 | 双事实源、双状态通道 | 确认绕过（P0 R-01）、15s 超时 vs 25.2s 分割 |

---

## 7. 本清单边界（`NOT_VERIFIED` / `BLOCKED`）

| 项 | 原因 | 标记 |
|---|---|---|
| 312/312 当前是否仍全通过 | M0 禁止运行可能写数据的测试 | `NOT_VERIFIED` |
| `/segment-enhanced` 浏览器表现 | 结项报告只覆盖 `/segment` 路径 | `NOT_VERIFIED` |
| >50 万面大模型性能 | 无样本、无基准 | `NOT_VERIFIED` |
| 真实 CBCT 端到端 | 仓库无 CBCT 数据 | `BLOCKED` |
| V4 前端非 Chrome 表现 | 结项仅 Chrome headless | `NOT_VERIFIED` |

---

## 8. 本轮实测命令与输出（`[VERIFY]`）

在 `D:/RE.0_imaging_migration`（HEAD `83c2897`）执行：

```bash
# C1 基线
$ git -C /d/RE.0 rev-parse HEAD
83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3
$ git -C /d/RE.0 branch --show-current
main
$ git -C /d/RE.0 status --porcelain=v1 -b | head -1
## main...origin/main [ahead 11]

# C2 提交关系（节选）
$ git -C /d/RE.0 log --oneline -12
83c2897 (HEAD -> main, ...) feat(v5-phase3): 旧UI新版本入口 + 聊天文件拖拽/选择
...
9eda6dc docs: V4.3.1 正式结项报告
fafad56 V4.3.1 结项修复：重启恢复与任务可靠性
b652b8b V4.3.1：文件上下文+任务化确认+真实分割闭环

# C3 四个基线提交对象
$ for c in 9eda6dc... fafad56... b652b8b... 83c2897...; do git cat-file -t $c; done
commit  ×4

# C4 保护文件 blob 哈希
$ git ls-tree -r HEAD --format='%(objectname) %(path)' -- src/inference/predictor.py ...
1ec23674aef10cbb8ff6f1b329c77f6e75a44950 src/inference/predictor.py
c3df9d79e4aea896a63296d038a8bc9c7f64b755 src/ui/teeth_viewer_web.html

# C5 路由计数（纠正 25 → 24）
$ grep -c "@app.route" src/server/app.py
24
$ grep -c "@bp.route\|@v5_agent.route" src/server/v5_agent_api.py
10
$ grep -rn "@[a-z_]*\.route" src/ --include=*.py | wc -l
34
$ grep -n "Flask(__name__" src/server/app.py
49:app = Flask(__name__, static_folder=None)
```

---

**结论**：V4.3.1 在「上传 → 解析 → 分割 → 单牙产物 → QC → 三维展示 → 下载」主链上是**真实、有历史验收证据**的成熟实现，可直接作为迁移来源；在患者档案、手动精修、3D 拾取、身份认证四方面**从未具备**，必须从迁移范围中剔除或单列为新建。V4 冻结版本本轮未被修改。
