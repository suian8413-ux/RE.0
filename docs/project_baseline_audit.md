# RE.0 项目基线审计（只读）

> 审计时间：2026-11-09 · 审计范围：Git 现场、真实前后端代码、运行环境
> 结论口径：只有代码/文件/运行证据支持的内容才写“已实现”；无法确认写 UNKNOWN。
> 本文件是前端重构的基线依据，不代表任务最终交付。

## 1. 仓库与 Git 现场

| 项 | 事实 | 证据 |
|---|---|---|
| 仓库根 | `D:\RE.0` | `git worktree list` |
| 当前分支 | `main` | `git status` |
| HEAD | `755c84e feat(ui): Liquid Glass 视觉升级落地（VISUAL-001 V1 批次）` | `git log --oneline` |
| 最近提交 | 755c84e / 1af17d0 / 430554a / d84c90d / 7a6e7b7 / 6ee87e2 / 17cb4e1 / 9dbbd8d | 同上 |
| 远端 | `origin/main` 存在（未执行 push） | `git branch -a` |
| 工作区未提交 | `M docs/notes/v43_flask.log` | `git status --short` |
| 未跟踪 | `.workbuddy/memory/2026-11-05..08.md`、`docs/companion/p1/`、`docs/notes/v431_*.log`、`docs/notes/v5_main_server.log`、`research/agent_upgrade_v5/**`（a0/a1u3/batch003-006/migration_m*/phase*/r0/u0-u2 等） | 同上 |
| 前端构建产物 | **无** `package.json`、无 node_modules、无打包器；前端为原生 ES Module | 根目录与 `frontend/` 均不存在 package.json；`src/ui/v5/js` 仅 6 个 .js |
| `frontend/` 目录 | 存在但为空（0 文件） | `Get-ChildItem -Recurse frontend` 无输出 |
| 当前运行版本 | **未运行**：8000 / 8021 / 8010 均无监听 | `Get-NetTCPConnection -State Listen` |
| 计划入口 | `run.py` 默认打开 `http://localhost:8000/v5/pages/workbench.html`，可用 `RE0_ENTRY_URL` 覆盖；旧查看器 `/viewer` 保留 | `run.py:96-99` |

### 1.1 其他 AI 开发线（worktree）

`git worktree list` 共 15 个：主工作区 + `RE.0_b005_security`、`RE.0_char002`、`RE.0_char002_1`、`RE.0_character_migration`、`RE.0_imaging_migration`、`RE.0_m4a_baseline`（detached）、`RE.0_p3_channel`、`RE.0_ui_v2`、`RE.0_v5_impl`、`RE.0_v5_integration`、`RE.0_v5_phase1_1`、`RE.0_v5_phase1_2`、`RE.0_v5_stage05_langgraph`、`RE.0_visual001`。

**保护结论**：本任务只在主工作区 `src/ui/v5/**` 与 `docs/**` 新增/修改；不切换、不合并、不覆盖任何 worktree。主工作区未提交的日志与 research 目录原样保留。

## 2. 真实技术栈

| 层 | 事实 | 证据 |
|---|---|---|
| 后端 | Flask（单进程、单 app），无蓝图分层（V5 仅一个 Blueprint） | `src/server/app.py:49`、`src/server/v5_agent_api.py:86-352` |
| 入口 | `run.py → server.app.create_app()`，启动前预加载上下颌 U-Net | `run.py:225-262` |
| 数据库 | SQLite `output/agent/agent_context.db`（WAL），表：files / conversations / tasks / task_events / chat_messages | `src/agent/context/store.py:22-75, 434+` |
| 文件存储 | 本地磁盘：上传 `data/processed/v5_uploads/<session>/`、产物 `output/<sample_id>/tooth_<FDI>.stl|.glb` | `v5_agent_api.py:252-261`、manifest 实例 |
| 模型 | 3D U-Net 上下颌各一：`models/finetuned/lower_unet_best.pth`、`upper_unet_best.pth`（各 21.6MB）；判颌 `models/agent/jaw_classifier_latest.pth` | 目录实测 |
| 可视化 | Three.js 0.160.0，**仅旧查看器**通过 unpkg CDN importmap 引入 | `src/ui/teeth_viewer_web.html:1785-1797` |
| Agent | 规则 Router + 模板规划器 + 工具注册表 + 可选 VLM（独立 venv `D:\RE.0_vlm_spike`，端口 8010） | `app.py:83-91, 342-396`、`run.py:100-110` |
| 前端 | 原生 HTML/CSS/JS（ES Module），无框架、无构建、无 npm 依赖 | `src/ui/v5/**` |

## 3. 关键领域事实（纠正性结论）

1. **输入不是 CBCT/DICOM 体数据**。真实管线输入是表面网格 `.obj/.stl/.ply`，输出逐牙 STL/GLB；项目知识库明确写明“不是 DICOM/NIfTI 体数据管线”（`docs/project_kb/01_architecture.md`）。任何“CBCT 三维体渲染”页面都属于**未实现/UNKNOWN**，不得伪造。
2. **“病例”= `output/` 下的样本目录**（sample_id），没有患者主数据、没有病例 CRUD、没有用户体系。`/api/samples` 只是目录扫描（`app.py:1130-1151`）。
3. **无用户认证/权限系统**：全库无 login/token 鉴权；唯一授权语义是任务确认凭据（B005-R02 一次性服务端 token）。`/api/v5/chat` 仅做文件归属校验（`v5_agent_api.py:113-130`）。
4. **任务状态事实源唯一**：V4 编排与 V5 Agent 共用同一 `TaskService` 单例与同一 SQLite（`app.py:104-115`、`v5_agent_api.py:26-36`）。
5. **Character 系统是只读旁路**：只消费 task_events，不写回任务语义（`app.py:118-160`）。

## 4. 运行环境与可用数据

- Python 虚拟环境：`D:\RE.0\.venv\Scripts\python.exe` 存在；`run.py` 会自检依赖并自动切换（`run.py:44-86`）。
- 现有真实产物样本（可用于前端验证）：
  - `output/72a55394_00OMSZGW_v431_20261108_164919`（lower，13 颗，manifest 完整）
  - `output/d2d2eaf1_00OMSZGW_v431_20261108_163024`（lower，13 颗）
  - `output/chat_test_upper`（upper，12 颗）
  - `output/_smoke_*` 等测试样本
- 当前无服务在跑；E2E 前需以 `.venv` 启动，建议 `RE0_VLM_AUTOSTART=0` 避免拉起 VLM 子进程。

## 5. 基线下前端真实状态（摘要）

| 页面 | 路径 | 真实度 |
|---|---|---|
| 入口 | `/v5/`（`src/ui/v5/index.html`） | 真实链接 + 多处“阶段 N 接入”占位 |
| 智能工作台 | `/v5/pages/workbench.html` | 对话/上传/计划/确认已接真实 `/api/v5/chat`；3D 视口为占位；牙位图谱为**写死示意** |
| 任务中心 | `/v5/pages/tasks.html` | 纯占位（12 行），未接 `/api/tasks` |
| 三维工作区 | `/v5/pages/viewer.html` | 纯占位（11 行），无 Three.js |
| 设置 | `/v5/pages/settings.html` | 仅六层健康检查 |
| Character | `/v5/pages/character.html` | 已接真实 `/api/v5/character`（含隔离测试面板） |

## 6. UNKNOWN / 未验证项

- VLM 模型能否在本机成功加载（依赖独立 venv 与权重）——UNKNOWN，本任务不触碰。
- `pyvista` 渲染工具（render_sample）在当前环境是否可执行——UNKNOWN（未在本轮运行）。
- `docs/companion/p1/` 未跟踪交付物的下游状态——UNKNOWN，保持原样。
- 任何“权限管理/知识库独立页面”的后端接口——**不存在**，非 UNKNOWN 而是确认缺失。
