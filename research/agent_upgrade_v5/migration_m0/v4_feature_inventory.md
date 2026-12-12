# V4.3.1 功能事实清单（只读审计）

- **审计对象**：`9eda6dc56bc031f99a80a33514e5631cd969228f`（V4.3.1 结项提交，2026-11-05 13:39）
- **代码基线**：`b652b8b8b7a6fff4e2ea9eb124558eade0f99952` + 结项修复 `fafad56f7b4ca9fe8b90bf67ff088d002f8ade7b`
- **审计日期**：2026-11-07
- **审计方式**：`git show`（零 checkout，零工作区写入）+ 现有文档交叉验证
- **重要前提**：`git ls-tree -r 9eda6dc5` 共 **310 文件**；`git diff` 显示 V4.3.1 → main **零文件删除**

> 本清单只记录「代码里真实存在、可定位」的能力。文件名/按钮名不作为存在性证据。
> 每项标注证据位置与 V4 侧验收状态。

---

## 0. 基线事实（先看这四条）

| # | 事实 | 证据 |
|---|---|---|
| 0.1 | V4.3.1 前端是**单个 4503 行 HTML 文件** | `src/ui/teeth_viewer_web.html`（`wc -l`） |
| 0.2 | V4.3.1 服务端是**单个 1333 行 Flask 应用** | `src/server/app.py`（`wc -l`） |
| 0.3 | V4.3.1 有 **25 条 HTTP 路由**、**14 个 Agent 工具** | 见 §1、§4 |
| 0.4 | V4.3.1 结项记录 **312/312 单元回归 PASS、HTTP 14/14、浏览器 10 步、重启恢复、并发专项** | `research/agent_upgrade_v431/final_report.md:130-140` |

**关于 0.4 的口径**：312/312 是结项当时一次性脚本运行结果，**当前主仓 `.venv` 无 pytest**，无 `run_all.py`，36 个测试文件均为自执行 `main()` 脚本。本轮 M0 **未重跑**（属只读审计，禁止运行可能写数据的测试）。因此 V4 的 `ACCEPTED` 状态以**结项报告为历史证据**引用，不以本轮复验为据。

---

## 1. HTTP 路由全清单（25 条）

来源：`git show 9eda6dc5:src/server/app.py | grep -nE "@app\.(route|get|post)"`

| # | 路由 | 方法 | 行号 | 功能 | 副作用 |
|---|---|---|---|---|---|
| R01 | `/` | GET | 739 | 健康检查 JSON | 无 |
| R02 | `/viewer` | GET | 745 | 返回 V4 查看器 HTML | 无 |
| R03 | `/segment` | POST | 758 | 基础分割（上传→推理→GLB 列表） | **写 output/** |
| R04 | `/segment-enhanced` | POST | 867 | 增强分割（返回顶点+标签） | 写 output/ |
| R05 | `/api/samples` | GET | 967 | 历史样本列表 | 无 |
| R06 | `/api/teeth/<sample_name>` | GET | 991 | 样本牙齿列表 | 无 |
| R07 | `/preprocess-view` | POST | 1040 | 预处理可视化（归一化+128³ 体素） | 无持久化 |
| R08 | `/cut-preview` | POST | 1143 | 牙冠域切割预览 | **写 output/cut_preview/** |
| R09 | `/output/<path>` | GET | 1228 | 产物静态服务 | 无 |
| R10 | `/api/download-to-desktop` | POST | 1248 | 单牙 STL 存到**服务器桌面** | **写桌面** |
| R11 | `/api/download-all-to-desktop` | POST | 1275 | 整例 STL 存到桌面 | **写桌面** |
| R12 | `/api/identity` | GET | 328 | 助手身份 | 无 |
| R13 | `/api/files` | POST | 381 | 文件上传+网格校验 → file_id | **写上传目录** |
| R14 | `/api/files/<file_id>` | GET | 411 | 文件卡查询 | 无 |
| R15 | `/agent/chat` | POST | 249 | 通用对话（Router/Rule/VLM） | 视工具而定 |
| R16 | `/agent/v3/chat` | POST | 421 | 专业版：文件→计划→任务→确认→执行 | **可触发分割** |
| R17 | `/api/tasks` | GET | 631 | 任务列表 | 无 |
| R18 | `/api/tasks/<task_id>` | GET | 505 | 任务详情 | 无 |
| R19 | `/api/tasks/<task_id>/confirm` | POST | 514 | **确认并续跑** | **执行工具** |
| R20 | `/api/tasks/<task_id>/cancel` | POST | 525 | 取消任务 | 写取消标记 |
| R21 | `/api/tasks/<task_id>/events` | GET | 534 | **SSE 事件流** | 无 |
| R22 | `/api/qc/<sample_id>` | GET | 567 | 四态 QC 报告 | 无 |
| R23 | `/api/mcp/status` | GET | 578 | MCP 生态真实状态 | 无 |
| R24 | `/agent/vlm/status` | GET | 591 | VLM 依赖自检 | 无 |
| R25 | `/api/download-all-to-desktop` | POST | 1275 | 见 R11 | 写桌面 |

**高风险路由标注**：R03/R04（写产物）、R10/R11（写服务器桌面）、R19（执行工具）、R16（可触发执行）。全部**无身份认证**——`grep -rn "before_request\|Authorization\|api_key\|login_required" src/server/` 零命中。

---

## 2. 前端功能块（4503 行 / 67 个具名函数 / 32 个 onclick）

来源：`grep -oE "^\s*(async )?function [a-zA-Z0-9_]+" src/ui/teeth_viewer_web.html`

| # | 功能域 | 代表函数 | 真实动作 |
|---|---|---|---|
| U01 | 手动/自动模式切换 | `setUIMode` | 仅切换侧栏显隐（`sidebar-body.auto-mode`），**非牙齿编辑** |
| U02 | 服务器连接 | `connectServer`, `getServerUrl`, `switchPath` | 探测 `/api/identity` |
| U03 | 本地上传+分割 | `uploadAndSegment` | POST `/segment`（multipart） |
| U04 | 增强分割 | `uploadAndSegmentEnhanced`, `renderEnhancedMesh` | POST `/segment-enhanced` |
| U05 | 本地网格预览 | `loadLocalMesh`, `parseObjText` | 纯前端解析，不上传 |
| U06 | 历史样本 | `loadSamples`, `loadSampleTeeth`, `renderServerTeethList` | GET `/api/samples`、`/api/teeth/<n>` |
| U07 | 单牙弹窗 | `openToothModal`, `closeToothModal`, `animateModal` | 独立 `WebGLRenderer` 渲染单牙 |
| U08 | QC 面板 | `loadQcReport`, `openQcForSample` | GET `/api/qc/<id>` |
| U09 | 任务历史 | `loadTaskHistory`, `renderTaskCard`, `upsertTaskCard`, `toggleTaskDetail`, `renderPlanSteps` | GET `/api/tasks` |
| U10 | 任务轮询 | `startTaskPolling`, `stopTaskPolling` | `setInterval(tick, 900)`（**900ms 轮询，非 SSE**） |
| U11 | 确认/取消 | `confirmTask`, `cancelTask` | POST `/api/tasks/<id>/confirm|/cancel` |
| U12 | 对话 | `sendChatMessage`, `sendChatText`, `sendChatChoice`, `appendChatMessage`, `appendRouterReply` | POST `/agent/chat`、`/agent/v3/chat` |
| U13 | 聊天附件 | `uploadChatFile`, `renderChatFileChip`, `appendFileCard`, `runFileAction` | POST `/api/files` |
| U14 | 预处理可视化 | `runPreprocAction`, `renderPreprocView`, `pickPreprocFile` | POST `/preprocess-view` |
| U15 | 切割预览 | `renderCutView` | POST `/cut-preview` |
| U16 | 下载 | `downloadServerSTL`, `downloadAllSTL` | POST `/api/download-*-to-desktop` |
| U17 | 三维控制 | `resetView`, `toggleWireframe`, `toggleAutoRotate`, `window.exportScreenshot`, `spinAroundViewUp` | three.js 场景操作 |
| U18 | 图例 | `legendList` 渲染 | 静态色块表 |
| U19 | MCP 状态 | `loadMcpStatus` | GET `/api/mcp/status` |
| U20 | UI 骨架 | `showToast`, `toggleCollapse`, `scrollChat`, `setUIMode` | 纯前端 |

**静态完整性检查**（本轮实测）：32 个 `onclick="fn()"` 引用的函数**全部有定义**（含 1 处 `window.X = function` 形式），**零死按钮**。

---

## 3. 三维能力明细

| # | 能力 | 实现 | 状态 |
|---|---|---|---|
| 3.1 | 渲染引擎 | three.js **0.160.0，来自 unpkg CDN** | 真实，**依赖外网** |
| 3.2 | 相机控制 | `TrackballControls`（2026-10-07 替换 OrbitControls） | 真实 |
| 3.3 | 自动旋转 | `MAIN_AUTO_ROTATE_DPS = 9.0` | 真实 |
| 3.4 | 线框切换 | `currentMesh.material.wireframe` | 真实 |
| 3.5 | 视角重置 | `resetView()` + `Box3.setFromObject` | 真实 |
| 3.6 | 截图 | `renderer.domElement.toDataURL` | 真实 |
| 3.7 | 牙齿分离 | 每颗牙独立 mesh + `vertexColors` | 真实 |
| 3.8 | 单牙聚焦 | `openToothModal(index)` → 独立 renderer | 真实 |
| 3.9 | 体素点云 | `THREE.Points`，色 `#3ddc84` | 真实（预处理视图） |
| 3.10 | 切割面示意 | 材质 `#e8b45c` | 真实 |
| 3.11 | 3D 拾取（点选牙齿） | **无 Raycaster、无 intersectObjects** | **不存在** |
| 3.12 | 牙齿显示/隐藏 | 无 per-tooth `visible` 开关 | **不存在** |
| 3.13 | LOD / 分块加载 | 无 | **不存在** |
| 3.14 | 资源释放 | `clearModel()` 释放 geometry/material | 真实（无 dispose 全部对象） |
| 3.15 | 本地化 three.js | 未做（结项报告 §8 列为未完成项） | **未完成** |

**关键澄清**：用户计划书第四章 B 节列的「模型选择 / 三维交互」，在 V4 中的真实形态是**侧栏列表点选 → 单牙弹窗**，不是 3D 射线拾取。工作台若设计"在视口里点牙齿"，属于**新功能**，不是迁移。

---

## 4. Agent 工具（14 个，非文档所写 11 个）

来源：`src/agent/tools/project_tools.py:134-200`

| # | 工具名 | 权限 | 需确认 | 超时 | 副作用 |
|---|---|---|---|---|---|
| T01 | `list_samples` | READ | 否 | — | 无 |
| T02 | `get_sample_info` | READ | 否 | — | 无 |
| T03 | `get_metrics` | READ | 否 | — | 无 |
| T04 | `get_render_summary` | READ | 否 | — | 无 |
| T05 | `detect_jaw` | READ | 否 | — | 无 |
| T06 | `check_mesh` | READ | 否 | — | 无 |
| T07 | `explain_fdi` | READ | 否 | — | 无 |
| T08 | `search_docs` | READ | 否 | — | 无 |
| T09 | `run_quality_control` | READ | 否 | — | 无 |
| T10 | `query_task_history` | READ | 否 | — | 无 |
| T11 | `run_segmentation` | SAFE_ACTION | **是** | **900s** | 写 output/ |
| T12 | `render_sample` | SAFE_ACTION | **是** | 600s | 写 renders/ |
| T13 | `prepare_report` | SAFE_ACTION | 否 | 300s | 写 reports/ |
| T14 | `export_report` | SAFE_ACTION | 否 | 120s | 写 zip |

**文档偏差**：`docs/agent/project_map/api_and_tools.md` 写「ToolRegistry 11 个」，基准 commit `f45e21b`。V4.3.1 已增至 14 个（新增 T06/T09/T10 及 QC 四类）。**该文档需更新**，否则迁移设计会漏掉三个工具。

**路径边界不对称**（重要）：
- `_validate_sample_id`（`:217`）限制在 `output_root` 内 ✔
- `output_dir` 参数（`:420-425`）限制在 `output_root` 下 ✔
- `_validate_input_path`（`:231-241`）**只校验文件存在 + 后缀，无根目录限制** ✘

---

## 5. 功能清单（按计划书第四章分类）

### A. 文件与病例管理

| ID | 功能 | V4 实现 | 验收证据 | V4 状态 |
|---|---|---|---|---|
| F-A01 | 文件上传 + 网格校验 | `/api/files` → `save_uploaded_file`（`context/upload.py`） | 结项 §4 浏览器第 3 步 | ACCEPTED |
| F-A02 | 格式支持 `.obj/.stl/.ply` | `_accept_mesh_upload`、`_ALLOWED_INPUT_SUFFIXES` | 代码 + 契约测试 | ACCEPTED |
| F-A03 | 本地文件预览（不上传） | `loadLocalMesh` + `parseObjText` | 代码 | IMPLEMENTED |
| F-A04 | 病例组织 | `output/<sample>/` 目录即病例 | 结项 §7 | ACCEPTED |
| F-A05 | 病例列表 + 牙数 | `/api/samples`（统计 `.stl`） | 代码 | IMPLEMENTED |
| F-A06 | 病例牙齿列表 | `/api/teeth/<sample_name>` | 代码 | IMPLEMENTED |
| F-A07 | 重复导入不覆盖 | `unique_output_dir` → `<base>_v431_<ts>` | 结项 §3.4 | ACCEPTED |
| F-A08 | 病例↔任务关联 | `manifest.json` + `tasks.plan` + `sample_id` | 结项 §3 | ACCEPTED |
| F-A09 | 患者/就诊/影像学信息 | **无 patient/case_id/DICOM/影像序列** | `grep -icE "病例\|患者\|patient"` 仅 6 处，全是「病例 ID」= 目录名 | **不存在** |

> **重要**：V4 的「病例」= `output/` 下的一个目录名（如 `00OMSZGW`）。没有患者姓名、性别、年龄、就诊号、CBCT 序列、DICOM 元数据。计划书第七章「生成病例上下文」「病例组织方式」需要在 M1 重新定义——这是**新建**，不是迁移。

### B. 三维模型展示

| ID | 功能 | V4 | 状态 |
|---|---|---|---|
| F-B01 | GLB/STL 加载 | `/output/<path>` + three.js loader | ACCEPTED（结项 §4 第 10 步「3D 加载」） |
| F-B02 | 旋转/缩放/平移 | TrackballControls | ACCEPTED |
| F-B03 | 自动旋转 9°/s | `toggleAutoRotate` | IMPLEMENTED |
| F-B04 | 线框 | `toggleWireframe` | IMPLEMENTED |
| F-B05 | 重置视图 | `resetView` | IMPLEMENTED |
| F-B06 | 截图 | `exportScreenshot` | IMPLEMENTED |
| F-B07 | 牙齿实例分色 | 每牙独立 mesh + vertexColors | ACCEPTED |
| F-B08 | 单牙聚焦弹窗 | `openToothModal` | IMPLEMENTED |
| F-B09 | 体素/切割可视化 | `renderPreprocView`、`renderCutView` | IMPLEMENTED |
| F-B10 | 图例 | 静态色块 | IMPLEMENTED |
| F-B11 | 3D 拾取选择 | **无** | 不存在 |
| F-B12 | 显隐控制 | **无** | 不存在 |
| F-B13 | LOD/大模型优化 | **无** | 不存在 |
| F-B14 | three.js 本地化 | **无，走 unpkg CDN** | 未完成 |

### C. 牙齿分割

| ID | 功能 | V4 | 证据 | 状态 |
|---|---|---|---|---|
| F-C01 | 基础分割 | `/segment` → `predict_single` | 结项 §3.1：14 颗牙 / 25.2s | ACCEPTED |
| F-C02 | 增强分割（顶点标签） | `/segment-enhanced` → `predict_single_enhanced` | 代码 | IMPLEMENTED |
| F-C03 | 手动颌位 | `jaw_type` form 参数 | 代码 | ACCEPTED |
| F-C04 | 自动判颌 | `detect_jaw` / `resolve_auto_jaw`（阈值 0.70） | 代码 + 测试 | ACCEPTED |
| F-C05 | 牙冠域切割（标注锚定） | `trim_crown_only` + `find_annotation` | 结项 §3.1 mode=cut | ACCEPTED |
| F-C06 | 无标注降级 | `on_missing_anchor="pass"` + `NO_CUT_WARNING` | 代码 | ACCEPTED（**见风险 R-04**） |
| F-C07 | 异常分类 | `MissingCrownAnchorError`→400 / `CrownInputError`→422 / 其他→500 | 代码 | IMPLEMENTED |
| F-C08 | 智齿限制 | 18/28/38/48 不在 14 类 | `segmentation_workflow.md` | ACCEPTED（限制已知） |
| F-C09 | 真实 CBCT 端到端 | **无真实 CBCT 数据**；实测样本为 `00OMSZGW`（三角网格） | 结项 §3.1 | **BLOCKED** |

### D. 分割结果管理

| ID | 功能 | V4 | 状态 |
|---|---|---|---|
| F-D01 | 单牙 STL+GLB 成对 | `output/<sample>/tooth_<FDI>.stl/.glb` | ACCEPTED |
| F-D02 | FDI 牙位命名 | `tooth_31.stl` … | ACCEPTED |
| F-D03 | 目录结构 | 见 §6 | ACCEPTED |
| F-D04 | manifest.json | jaw/mode/detected/teeth/warnings/status/re0_git | ACCEPTED |
| F-D05 | 既有结果检查 | `_recover_stale` 检查目录/manifest/STL/GLB | ACCEPTED（结项 §2.3-2） |
| F-D06 | 覆盖保护 | `unique_output_dir` 唯一目录 | ACCEPTED（结项 §3.4） |
| F-D07 | 产物↔病例关联 | manifest + 目录名 | ACCEPTED |
| F-D08 | 产物版本管理 | **仅靠时间戳目录名，无版本树/回滚** | 不存在 |

### E. 质量检查

| ID | 功能 | V4 | 证据 | 状态 |
|---|---|---|---|---|
| F-E01 | A 类输入 QC | `run_input_qc`（存在/格式/解析/尺度） | `qc.py:66` | IMPLEMENTED |
| F-E02 | B 类结果 QC | `run_result_qc`（牙数/缺牙/多牙/智齿/单牙健康） | `qc.py:109` | IMPLEMENTED |
| F-E03 | C 类输出 QC | `run_output_qc`（manifest/metrics/renders/STL-GLB 配对） | `qc.py` | IMPLEMENTED |
| F-E04 | D 类任务 QC | `run_task_qc`（manifest.status/re0_git/审计） | `qc.py` | IMPLEMENTED |
| F-E05 | 四态 | PASS / WARNING / FAIL / NOT_EVALUATED | `qc.py:19-21` | ACCEPTED（结项 §7） |
| F-E06 | 前端 QC 面板 | `/api/qc/<id>` + `loadQcReport` | 结项 §4 第 11 步 | ACCEPTED |
| F-E07 | 视觉 QC | **无**（4B 视觉塔未训练） | `quality_control.md` 铁律 | 不存在（明确不承诺） |

### F. 手动精修 —— **V4 不存在**

| 计划书条目 | V4 事实 | 证据 |
|---|---|---|
| 原有手动分割操作 | 不存在 | `grep -inE "精修\|编辑\|修正\|brush\|eraser\|sculpt\|paint\|笔刷\|手工修"` → 仅 4 处 `dragover`（拖拽上传） |
| 牙齿实例编辑 | 不存在 | 无任何顶点/面片修改代码 |
| 结果修正 | 不存在 | 无写入 STL 的编辑路径 |
| 可视化交互编辑 | 不存在 | 无 Raycaster、无 gizmo |
| 保存/重新加载 | 只有「下载到桌面」（`download-to-desktop`），无回写 | `app.py:1248` |
| 手动/自动衔接 | `manual`/`auto` 是**上传模式**，不是编辑模式 | `setUIMode`（`:2389`） |

> **这是本轮最重要的单点结论**：计划书第四章 F 节把「手动精修」列为"重要的产品能力，不能因为 Agent 化而丢失"，但 **V4.3.1 从未具备该能力**。
> 因此该项在迁移矩阵中**不能标 `NOT_MIGRATED`**——`NOT_MIGRATED` 意味着"V5 尚无对应实现"，隐含"V4 有"。正确状态是 **`NOT_EXIST_IN_V4`**（新增状态，见矩阵 §0）。

### G. 任务 / 确认 / 事件

| ID | 功能 | V4 | 状态 |
|---|---|---|---|
| F-G01 | TaskStore（task_id/状态/plan_version/事件/worker_id） | `context/store.py` | ACCEPTED |
| F-G02 | 任务列表 | `/api/tasks`（SQLite 优先，回退 `tasks.jsonl`） | ACCEPTED |
| F-G03 | 任务详情 | `/api/tasks/<id>` | ACCEPTED |
| F-G04 | 确认续跑 | `/api/tasks/<id>/confirm` → `execute_plan(resume=True, confirm=True)` | ACCEPTED（**见风险 R-01**） |
| F-G05 | 取消 | `/api/tasks/<id>/cancel`（线程标记） | ACCEPTED（进程级取消未做） |
| F-G06 | SSE 事件流 | `/api/tasks/<id>/events` | **IMPLEMENTED，前端零消费** |
| F-G07 | 重启恢复 | `_recover_stale`（worker_id + 30min cutoff） | ACCEPTED（结项 §5 VERIFIED） |
| F-G08 | 前端状态更新 | 900ms 轮询 | ACCEPTED |
| F-G09 | 暂停/恢复 | 无 | 不存在（`FEATURE_FLAGS.pause_resume=false`） |

### H. 对话 / Agent

| ID | 功能 | V4 | 状态 |
|---|---|---|---|
| F-H01 | 通用对话（Router/Rule/VLM 三模式） | `/agent/chat` | ACCEPTED |
| F-H02 | 专业版对话（文件→计划→任务→确认→执行） | `/agent/v3/chat` | ACCEPTED |
| F-H03 | 意图路由 | `router/router.py` + `dispatcher.py` | ACCEPTED |
| F-H04 | 解释性拒绝（F2 修复） | 三段式回答 | ACCEPTED |
| F-H05 | RAG 检索 | `rag/` + `retrieval/`（BM25） | ACCEPTED |
| F-H06 | MCP 桥 | `router/mcp_bridge.py` + `mcp_server/`（11 工具） | ACCEPTED |
| F-H07 | 会话持久化 | `chat_messages` 表（ChatStore） | IMPLEMENTED |
| F-H08 | 多轮任务指代（"刚才那个任务"） | 无 | 不存在（结项 §8 未完成项） |

### I. 检索 / 知识

| ID | 功能 | V4 | 状态 |
|---|---|---|---|
| F-I01 | 项目文档 BM25 检索 | `search_docs` | ACCEPTED |
| F-I02 | 项目知识地图 | `docs/agent/project_map/`（12 篇） | ACCEPTED（**部分内容滞后，见 §4**） |
| F-I03 | MCP 11 工具（8 只读 + 3 受限） | `mcp_server/server.py` | ACCEPTED |
| F-I04 | 代码检索 | `retrieval/`（search_code/search_symbols/outline） | ACCEPTED |

### J. 导出 / 下载

| ID | 功能 | V4 | 状态 |
|---|---|---|---|
| F-J01 | 报告打包 zip | `export_report` | ACCEPTED |
| F-J02 | 单牙下载到桌面 | `/api/download-to-desktop`（**写服务器本机桌面**） | IMPLEMENTED |
| F-J03 | 整例下载到桌面 | `/api/download-all-to-desktop` | IMPLEMENTED |
| F-J04 | 产物静态访问 | `/output/<path>` | ACCEPTED |

### K. 环境 / 健康

| ID | 功能 | V4 | 状态 |
|---|---|---|---|
| F-K01 | 助手身份 | `/api/identity` | ACCEPTED |
| F-K02 | MCP 生态状态 | `/api/mcp/status`（`connection_state=not_applicable` 如实降级） | ACCEPTED |
| F-K03 | VLM 依赖自检 | `/agent/vlm/status`（不加载模型） | ACCEPTED |
| F-K04 | 启动依赖自检 + 自动切 venv | `run.py:_check_runtime` | ACCEPTED |
| F-K05 | 身份认证 / 授权 | **零** | 不存在 |

---

## 6. 产物目录结构（真实）

```
output/
├── <sample_id>/                       # 病例目录（= sample_id）
│   ├── tooth_<FDI>.stl                # 单牙 STL（开放壳，非 watertight 属正常）
│   ├── tooth_<FDI>.glb                # 单牙 GLB（3D 加载用）
│   ├── manifest.json                  # jaw/mode/detected/teeth/warnings/status/re0_git
│   └── agent/
│       ├── metrics.json               # 拓扑/边界环/法线/距离/单牙指标
│       └── render_summary.json        # 拼图与问题牙
├── <sample_id>_upper/                 # 上颌：目录名带 _upper 后缀
├── <base>_v431_<YYYYmmdd_HHMMSS>/     # Agent 分割生成（unique_output_dir，不覆盖）
├── cut_preview/<base>_cut_preview.obj # 切割预览（归一化空间坐标）
└── _agent/ , _reports/                # 被 list_samples 排除的内部目录
```

证据：`docs/agent/project_map/segmentation_workflow.md` + `planner.py:105-119` + `project_tools.py:245-256`

---

## 7. 本清单的边界（未核实项）

| 项 | 原因 | 标记 |
|---|---|---|
| 312/312 测试当前是否仍全通过 | M0 禁止运行测试 | NEEDS_REVIEW |
| 真实 CBCT 数据端到端 | 仓库无 CBCT 数据 | BLOCKED |
| 大模型（>50 万面）性能 | 无样本、无基准 | NEEDS_REVIEW |
| `/segment-enhanced` 的实际浏览器表现 | 结项报告只覆盖 `/segment` 路径 | NEEDS_REVIEW |
| V4 前端在非 Chrome 浏览器表现 | 结项仅 Chrome headless | NEEDS_REVIEW |

---

**审计结论**：V4.3.1 在**分割 → 产物 → QC → 三维展示**主链上是真实、有验收证据的；在**病例实体、手动精修、3D 拾取、SSE 消费、身份认证**五个方面**不存在**。迁移设计必须以这五条为"新建项"，而非"迁移项"。
