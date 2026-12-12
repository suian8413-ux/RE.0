# G1 主工作台真实运行验收方案（B004-01 核心）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：B004-01（子件 1/6）｜权限 R0/R1（准备+只读检查）｜状态 **IMPLEMENTED（方案编制）／NEEDS_REVIEW（未获用户验收）**｜证据等级 VERIFIED（现状事实）/ UNVERIFIED（未实跑）
**目标**：把 G1 从抽象设计验收变成可执行的真实验收流程；**G1 准备完成 ≠ G1 通过**
**执行内容**：只读核查 U2 v1.1 九页面、当前 `src/ui/v5/`、`app.py`/`v5_agent_api.py` 路由、服务状态、真实数据候选
**测试命令**：**本批次未运行任何验收命令**（启动服务/浏览器操作需单独授权）｜**证据路径**：`03_ui_g1/` 其余 5 份、`research/agent_upgrade_v5/u2/U2_high_fidelity_design/`
**风险**：3D 视口/产物/QC/导出均为占位；服务未运行；当前实现无运行时截图｜**未完成**：真实验收执行｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户授权 G1 实跑

> **门禁状态**：G1 仍 `NOT_STARTED`（`batch003/00_baseline/master_progress_v3.md` §3）。本方案是**准备**，不构成 G1 通过，也不解除 `P0-R3`。

## 1. 产品定位与视觉基线（用户已确认方向）

**医学影像 + AI 智能工作站** = 专业医学影像软件 + 现代 AI 工作台 + 三维影像工作站融合；薄荷绿/青色/白色/浅灰医疗科技基调；**3D 视口是核心区域**，不得变成装饰图片；Agent 负责组织任务、任务系统负责执行状态、QC 负责质量判断。

U2 v1.1 主工作台（`U2_high_fidelity_design/01_main_workbench.html`，449 行）真实结构：topbar 52px(`:18`)、side 148px(`:36`)、views 216px(`:47`)、AI 列 296px(`:87`)、bottom 158px(`:125`)；3D 主视口 `:230-314`、AI 助手列 `:316-348`、底部三面板 `:352-420`。设计令牌 `U2_design_system.md:9-21`（`--primary #0D9488`、`--mint #99F6E4`，**浅色视口底、禁止纯黑**`:21`）。

⚠ **已确认不一致**：当前 `src/ui/v5/css/tokens.css:4-8` 用 `--mint:#34d399`/`--teal:#14b8a6`，与 U2 命名和值均不同；`tokens.css:10-11` 深青视口（`#0f3d33`/`#1e4a34`）与 U2 浅色视口规定冲突（`g1_visual_review_checklist.md` §2）。

## 2. 启动方式与访问路径（设计，未执行）

| 项 | 内容 |
|---|---|
| 解释器 | **必须使用项目 venv**：`D:\RE.0\.venv\Scripts\python.exe run.py`（禁止系统 Python；`run.py:26-71` 的 `os.execv` 自动切换在后台非交互环境会静默退出，见 `batch003/reports/batch003_initial_preflight_report.md` F/P1-R10） |
| 端口 | `run.py:74` `PORT=8000`；`app.py:1339` `app.run(host="0.0.0.0", port=8000, debug=False)` |
| 默认入口 | `run.py:75-79` `http://localhost:8000/v5/pages/workbench.html`（可由 `RE0_ENTRY_URL` 覆盖为 `/viewer`） |
| 页面路由 | `/v5/`、`/v5`、`/v5/<path:filename>` → `v5_agent_api.py:333-340` `send_from_directory(_UI_V5_DIR)`，`_UI_V5_DIR=src/ui/v5`(`:18-19`) |
| 旧入口 | `/viewer` → `app.py:750-756` `send_file(teeth_viewer_web.html)` |
| 产物 | `/output/<path>` → `app.py:1233-1236` |
| 当前服务状态 | **未运行**（`netstat` 无 8000/8021 LISTENING）；本批次未启动 |

### T1 启动检查（设计）
① 确认 venv 与 `python --version` → ② 执行启动命令 → ③ 确认进程与 8000 监听 → ④ 检查启动日志无 ERROR/Traceback → ⑤ 记录 `GET /` 健康检查（`app.py:744-747`）→ ⑥ 记录生产数据哈希前后。

## 3. T2～T6 验收流程（设计，逐项见 `g1_interaction_test_matrix.md`）

| 阶段 | 覆盖 | 关键判定 |
|---|---|---|
| **T2 浏览器访问** | 打开主工作台、控制台错误、网络请求、静态资源、布局 | 无 JS 报错；`api_client.js` 请求返回 200；九区域布局比例与 U2 对照 |
| **T3 核心交互** | Agent 输入/发送/加载态/任务创建/状态展示/页面切换/文件选择/文件列表/错误提示 | 未实现的项**必须标 BLOCKED**，不得伪造成功 |
| **T4 3D Viewer** | 真实初始化、加载真实模型、旋转/缩放/平移、加载失败、重复初始化、资源释放、resize | **不得用静态截图冒充可交互 Viewer**；当前 `workbench.html:183-195` 是静态 SVG 占位 → 预期 `BLOCKED` |
| **T5 文件与产物** | 选择/上传状态/文件列表/产物列表/下载/QC/错误态 | 无真实后端能力的标 `Mock` 或 `NOT_IMPLEMENTED` |
| **T6 页面状态** | 空/加载/成功/失败/断网/HTTP 500/无数据/任务中断 | 逐状态截图 + 网络面板记录 |

## 4. 真实测试数据（只读核查，不读大文件）

| 用途 | 路径 | 数量/说明 |
|---|---|---|
| 完整病例（首选） | `output/00OMSZGW/` | manifest + 14 颗 `tooth_31..37/41..47.stl/.glb` + `agent/`，`jaw=lower, status=success` |
| cut 模式样本 | `output/00OMSZGW_v431_20261105_085804/` | `mode=cut` |
| QC 负例 | `output/01343APK/` | 无 manifest → 诚实 FAIL（`tests/test_qc_module.py:70-72`） |
| 输入网格 | `data/raw/inference/0Y047OQK_lower.stl`；`data/raw/train/lower/*.obj`（600）、`upper/*.obj`（600） | OBJ/STL/PLY 表面网格 |
| 全局 | `output/`：39 manifest / 678 STL / 677 GLB；`data/`：1327 OBJ / 43 STL / 5 PLY | **无 CBCT/DICOM/NIfTI**（按文件名+扩展名判定，未做内容级扫描 → UNKNOWN） |

> 指令 §7.4 要求「真实 CBCT/OBJ 数据」：仓库内只有**表面网格 OBJ/STL/PLY**，无 CBCT 体数据；端到端场景须按此事实设计，不得虚构 CBCT 输入。

## 5. 截图与证据要求（每个用例）

用例 ID、前置条件、操作步骤、预期结果、**实际结果**、截图（页面全屏 + 关键区域）、控制台日志、网络请求记录（URL/状态码/响应摘要）、结论（PASS/FAIL/BLOCKED）、测试时间、代码版本（HEAD）。
**当前实现无任何运行时截图**（U2 `screenshots/` 6 张是**设计稿**截图，不是实现截图）→ G1 视觉比对材料缺失，必须补拍（`g1_visual_review_checklist.md` §4）。

## 6. 失败判定

- 任一核心区域为 `PLACEHOLDER`/`STATIC`/`MOCK` 却被宣称真实 → FAIL
- 3D 视口无法加载真实 GLB 或不可交互 → G1 **不通过**
- Agent 对话不能体现任务组织与执行状态 → 不通过
- 服务启动失败 / 控制台报错 / 静态资源 404 → 不通过
- 依赖后端未实现的能力 → 标 `BLOCKED`，不算通过也不伪造失败

## 7. 预期结论（基于当前只读事实，未实跑）

| 区域 | 当前状态 | G1 预期 |
|---|---|---|
| Agent 对话 / Plan / Step / 错误提示 / 网络异常 | REAL_IMPLEMENTED | 可验 |
| 3D 视口 / 产物 / 牙位 | PLACEHOLDER / MOCK | **BLOCKED** |
| 工具能力 / QC / 导出 / 任务恢复 | NOT_IMPLEMENTED | **BLOCKED** |
| 空状态 | STATIC | 需真实数据驱动 |

→ **G1 当前不具备通过条件**；本方案只完成「可执行验收准备」。

## 8. 权限与下一步

- 权限：R0/R1；未启动服务、未打开浏览器、未改前端代码
- 下一步：用户单独授权「G1 真实运行验收」（启动服务 + 浏览器证据，可能涉 R2）；或在 B/C 线补齐 3D/产物/QC 实现后再验收
- **不得**把 G004-3 准备完成标记为 G1 验收通过
