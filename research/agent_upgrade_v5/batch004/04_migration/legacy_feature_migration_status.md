# 旧功能迁移状态（C004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：C004-01（子件 1/6）｜权限 R0/R1｜状态 **VERIFIED**（只读事实）｜证据等级 VERIFIED
**目标**：沿用既有 `LEG-*` 功能 ID 与 20 feature 矩阵，逐项确认真实调用链与迁移状态，禁止把未迁移说成已完成
**执行内容**：只读核查 `src/ui/teeth_viewer_web.html`、`src/server/app.py`、`src/agent/tools/project_tools.py`、`src/agent/backends/segmentation.py`、`src/inference/predictor.py`、`src/agent/qc.py`、`src/agent/runtime/service.py`、`src/agent/context/store.py`、`src/agent/planner.py`
**测试命令**：无｜**证据路径**：`phase0_v2/v431_migration_matrix.md`、`phase0_v2/phase0_api_inventory.md`、本文件行号
**风险**：多数 V5 侧仍 NOT_STARTED；`/segment` 无 manifest｜**未完成**：真实迁移需 R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：按 `migration_dependency_matrix.md` 排序

> **不重新发明功能编号**：沿用 `phase0_v2/v431_migration_matrix.md` 的 20 个 `LEG-*` ID 与五类分类（原样 3 / 适配 12 / 重构 2 / 暂缓 1 / 批准后废弃 2）。

## 1. 十类重点功能真实调用链与状态

| # | 功能 | 真实入口（带行号） | 真实实现 | V5 现状 | 迁移分类 | 状态 |
|---|---|---|---|---|---|---|
| 1 | 文件上传 | 旧 `teeth_viewer_web.html:1417-1419,2650` → `app.py:386-413` → `context/upload.py:66` | trimesh 校验 + `FileStore.add` | V5 `v5_agent_api.py:220-272` 批量上传（`not_validated`，无几何校验） | 适配 | **IMPLEMENTED（部分）**，缺进度/刷新重查/8 类异常测试 |
| 2 | 自动判颌 | `project_tools.py:152-155` 注册 `detect_jaw` → `jaw_classifier.py:175-190`；内部 `resolve_auto_jaw` `:284`；backend `segmentation.py:89-105` | 三路径并存；V4 计划链 `planner.py:190-196,345-349` 回填 jaw | V5 未接入 | 适配 | **NOT_STARTED** |
| 3 | 牙齿分割（快速） | `teeth_viewer_web.html:1482` → `:3279-3330` → `app.py:763-869` → `predictor.py:1679-1832` | 直连 `predict_single`，**不落库、不写 manifest** | V5 无快速分割入口（静态卡） | 原样保留 | **NOT_STARTED**（详见 `legacy_quick_segmentation_preservation.md`） |
| 4 | 牙齿分割（专业版） | `project_tools.py:180-186,418-454` → `segmentation.py:76-263` → `predictor.py:1679` → `planner.py:337-338` → `service.py:220-245` | SAFE_ACTION + 确认 + 900s + 原子 manifest | V5 `agent_core.py`/`executor_v5.py` 已接工具层 | 适配 | **IMPLEMENTED（部分）**，端到端 GPU UNVERIFIED |
| 5 | 3D Viewer | `teeth_viewer_web.html:1785-1792`(Three.js r160 CDN)、`:3487/3589/3948`(GLTF)、`:4196-4209`(PLY/STL)、`:4134-4169`(手写 OBJ) | 16 色 `TOOTH_COLORS` `:3549-3566` | `viewer.html` 11 行占位；`workbench.html:183-195` 静态 SVG | 重构 | **NOT_STARTED**（共享模块提取需行为测试先行） |
| 6 | 牙位展示 | `predictor.py:45-53` FDI 14 类映射；`project_tools.py:381-394` 白名单；`qc.py:144-147`/`service.py:417-420` no_wisdom | HTML 内**无** FDI 白名单实现（仅 Python 侧） | `workbench.html:455-469` 硬编码示意网格（MOCK） | 适配 | **NOT_STARTED** |
| 7 | Artifact 管理 | `schemas.py:33-45` `Manifest`；`segmentation.py:220-251` 原子写；`app.py:1233-1236` 伺服 | **无独立 Artifact 数据模型/表**；V5 仅 `v5/context.py:23,52-54` 的 `list[str]` 弱登记 | 前端 0 消费 `/output/` | 适配 | **NOT_STARTED** |
| 8 | QC | `app.py:572-580` → `qc.py:234-246` → 四子检测；`service.py:383-428` `_verify()` 独立产物验收 | 四态 `PASS/WARNING/FAIL/NOT_EVALUATED`(`qc.py:19-21`)；`/api/qc` 默认只跑 3 类（`:236-238`） | 前端 0 调用 | 适配 | **NOT_STARTED** |
| 9 | 模型导出 | `app.py:1253-1277`/`:1280-1308` 桌面复制；`project_tools.py:543-578` zip 报告；`app.py:1148-1226` cut_preview | `~/Desktop/牙齿分割结果/<sample>/` | 前端 0 调用 | 原样保留 | **NOT_STARTED** |
| 10 | 任务历史 | `app.py:636-691` SQLite 优先 + `taskstore.py:69-91` JSONL 回退 | 双事实源（`agent_context.db` + `tasks.jsonl` 66 行） | V5 `api_client.js:65` 定义但 0 调用；`tasks.html` 占位 | 适配 | **NOT_STARTED** |

## 2. 20 个 `LEG-*` 状态汇总（沿用既有编号）

| 分类 | ID | 状态共性 |
|---|---|---|
| 原样迁移(3) | `LEG-EXPORT-001`、`LEG-LOG-001`、`LEG-SET-001` | 接口/产物格式保留；V5 侧多数 NOT_STARTED |
| 适配迁移(12) | `LEG-FILE-001/002`、`LEG-CASE-001/002`、`LEG-MODEL-001/002`、`LEG-VIEW-001`、`LEG-SEG-001/002/003`、`LEG-FDI-001`、`LEG-SELECT-001`、`LEG-RESULT-001`、`LEG-TASK-001`、`LEG-ERR-001` | 仅 `LEG-FILE-002`、`LEG-RESULT-001`、`LEG-TASK-001`、`LEG-ERR-001`、`LEG-SEG-003` 在 V5 有部分实现 |
| 重构(2) | `LEG-VIEW-002`（CDN/轮询）、`LEG-TASK-002`（SSE） | `LEG-TASK-002` = FAILED/BLOCKING |
| 暂缓(1) | `LEG-PREP-001` | DEFERRED（有真实实现，非未实现） |
| 批准后废弃(2) | `LEG-LEGACY-001`(`/simple` 死链)、`LEG-LEGACY-002`(`/agent/chat` 第二聊天管线) | **保留运行，禁止删除**（`LEG-LEGACY-002` 是唯一 LLM 结构化工具选择实现） |

## 3. 禁止的伪完成判定

- ❌ 静态按钮（`workbench.html:165-171` 4 个无 href span）≠ 已迁移功能
- ❌ 占位页（`tasks.html`/`viewer.html`）≠ 已实现页面
- ❌ 硬编码牙位示意网格 ≠ 真实牙位展示
- ❌ `/api/v5/files` 上传可用 ≠ 文件管理/产物管理完成
- ❌ 文档设计完成 ≠ 代码实现完成（用户 §3.2 第 15 条）
- ❌ 模拟工具 ≠ 真实工具（用户 §3.2 第 13 条）

## 4. 保护语义清单（不得改变，带真实行号）

FDI 14 类白名单 `predictor.py:45-53` / `project_tools.py:381-394` / `qc.py:144-147` / `service.py:417-420`（18/28/38/48 永不产出）；输入白名单 `.obj/.stl/.ply`（`app.py:791`、`segmentation.py:24`、`qc.py:79`）；`jaw_type` 仅 `lower|upper`（`app.py:785-787`）；`/segment` 的 `on_missing_anchor="pass"` 硬编码（`app.py:813`）；上颌目录追加 `_upper`（`predictor.py:216-227`）；输出目录非空保护（`segmentation.py:154-169`）；manifest 只收成对 STL+GLB 且原子替换（`:204-206,240-251`）；QC 四态取最差（`qc.py:40-47`）、**程序 QC PASS ≠ 医学正确**（`:10,245`）；`_verify` 失败把 COMPLETED 改判 FAILED（`service.py:230-236`）；重启不自动重跑（`:46-86`）；`run_segmentation` 必须确认（`project_tools.py:182`）；`glb_url` 一律 `/output/` 相对路径（`app.py:833-834`）。

## 5. 风险与未完成

- 10 类重点功能中仅 1 类 V5 侧部分实现（上传）、1 类部分（专业版分割），其余 NOT_STARTED
- `/segment` 产物无 manifest → `/api/qc` 会判 FAIL，兼容策略 UNKNOWN（登记，不擅自改算法）
- 全部真实迁移需 R3；本批次仅文档与只读核查
- 快速分割必须保留（下份文件专述）
- 生产数据前后核对：零变化
