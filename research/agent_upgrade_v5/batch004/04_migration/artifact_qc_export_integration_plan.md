# Artifact / QC / 导出接入方案（C004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：C004-01（子件 5/6）｜权限 R0/R1｜状态 **IMPLEMENTED（方案）/ NEEDS_REVIEW**｜证据等级 VERIFIED（真实字段与语义）
**目标**：明确产物追溯、QC 四态与三语义区分、导出能力的接入，不改变现有业务语义
**执行内容**：只读 `schemas.py:33-45`、`qc.py`、`service.py:88-133,383-428`、`app.py:572-580,1233-1236,1253-1308`、`project_tools.py:543-578`、真实 `output/00OMSZGW/manifest.json`
**测试命令**：无｜**证据路径**：本文件 + `legacy_feature_migration_status.md` §4
**风险**：无独立 Artifact 数据模型；QC/人工复核/产物验收易混淆｜**未完成**：实施需 R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：G2 冻结

## 1. Artifact 真实现状

| 项 | 事实 |
|---|---|
| 唯一产物清单 | `manifest.json`（`schemas.py:33-45`；`segmentation.py:220-251` 写 `manifest.json.tmp` 后 `os.replace` 原子替换） |
| 真实字段 | `schema_version/sample_id/jaw/mode/status/input{path,sha256}/model{path,sha256}/re0_git/fdi_ids[]/teeth[{fdi_id,stl_path,glb_path}]/warnings[]/detected` |
| 独立 Artifact 模型/表 | **不存在**（`store.py` 5 表无 artifacts）；V5 仅 `v5/context.py:23,52-54` 的 `list[str]` 弱登记 |
| 产物伺服 | `/output/<path:filepath>` → `send_from_directory(OUTPUT_DIR, ...)`（`app.py:1233-1236`）；`glb_url` 相对路径(`:833-834`) |
| 新 UI 现状 | `workbench.html:178-182` 三张空 div；`api_client.js` 无 qc/产物/导出方法；前端 **0 消费** `/output/` |

**设计原则**：新 UI 通过 API 获取产物信息，**不得在前端拼接任意本地路径**（手册 §10.1）。Adapter 的 `artifact_refs` 只放后端返回的 `/output/...` 引用（`re0_tool_adapter_contract_v1.md` §3）。

## 2. QC 四态与三语义区分（必须保留）

| 概念 | 代码依据 | 语义 |
|---|---|---|
| **算法执行结果** | `segmentation.py:253-263` `SegmentationResult`；`manifest.status="success"` | 分割是否跑完、产物是否成对 |
| **QC 检查结果** | `qc.py:19-21` 四态 `PASS/WARNING/FAIL/NOT_EVALUATED`；`finalize()` 取最差态(`:40-47`)；`run_full_qc`(`:234-246`) | 程序化检查（牙数/牙位/网格健康/产物/manifest.status）；**`qc.py:10,245` 明示「程序质检 PASS ≠ 医学正确」** |
| **人工复核结果** | `qc.py:245` 声明；`service.py:334-335` INTERRUPTED 文案「需人工复核」；`_recover_stale()` `:46-86` | 流程/人工处置状态，**不是 QC 四态之一** |
| **产物验收结果** | `service.py:383-428` `_verify()`（manifest、stl==fdi、glb==stl、无智齿、有 sample_id）；`:230-236` 失败把 COMPLETED 改判 FAILED；`_artifact_state()` `:88-133` | 业务层终态判定 |

⚠ **易混淆点**：`app.py:661` 把 `WAITING_FOR_CONFIRMATION` 显示为 `needs_review`、`taskstore.py:8` 把 `needs_confirmation→needs_review` —— 这是「等待用户确认是否执行」，**与结果人工复核语义不同**，迁移时不得混用。

**真实行为差异（如实登记）**：`qc.py:4-8` 文档写「四类质检」，但 `run_full_qc` 默认只跑 3 类（`:236-238`），`run_input_qc`(`:66-103`) 仅在显式传 `input_path` 时执行；`app.py:578` **未传** → `/api/qc/<sid>` 实际返回 3 类报告。是否为设计意图 UNKNOWN，不得擅自修改。

## 3. QC 页面最少展示项（手册 §10.2）

检查时间（`QCReport.created_at` `:33-50`）、对应 Task（`task_id`）、对应 Artifact（`manifest`/`/output/`）、检查项目（`checks[]`）、检查结果（四态）、失败原因、人工复核状态（**与 PASS 分列**）、产物验收状态（`_verify` 的 `ok`）。

## 4. 导出真实现状与保留要求

| 出口 | 位置 | 行为 |
|---|---|---|
| 单牙下载到桌面 | `app.py:1253-1277` | `<Desktop>/牙齿分割结果/<sample>/<tooth>`，`shutil.copy2` |
| 批量下载 | `app.py:1280-1308` | 仅复制 `.stl`，返回计数 |
| zip 报告 | `project_tools.py:543-578` | 打包 manifest/metrics/render_summary/qc_report/patient_note + renders → `output/<sample>/agent/reports/<sample_id>_report_<ts>.zip` |
| 切割预览 | `app.py:1148-1226` | `output/cut_preview/<base>_cut_preview.obj`，`download_url` 相对 `/output/` |

**保留要求**：接口与产物格式零改动；不覆盖其他病例文件；旧 UI 两个下载按钮恒 disabled 的缺陷（`teeth_viewer_web.html:1547,1550,3474-3475`）属**受保护文件**，修复需用户单独授权，不与迁移混同。

## 5. 接入步骤建议（需 R3）

1. G2 冻结 Artifact 数据契约（以 `Manifest` 为源，不新建第二产物事实源）
2. 后端新增/复用查询端点返回 `{sample_id, manifest, teeth[], qc_summary, verify_result}`（**本批次不改变旧 API 行为**）
3. 新 UI `05_artifacts_qc`（当前缺失）与产物区接真实数据，四态与三语义分列
4. 导出按钮接 `app.py:1253/1280` 与 zip 报告，验证 7 项（文件生成/格式/路径/下载/内容可读/失败反馈/不覆盖）
5. 逐项回归：用 `output/00OMSZGW/`（PASS 候选）与 `output/01343APK/`（FAIL 负例）

## 6. 风险与未完成

- 无独立 Artifact 模型 → 追溯链依赖 manifest 文件存在；快速分割产物无 manifest 的兼容策略 UNKNOWN
- QC 三语义混淆与 `needs_review` 命名陷阱
- `/api/qc` 实际 3 类报告与文档「四类」差异 UNKNOWN
- 全部实施需 R3；本批次仅方案与只读核查
- 生产数据前后核对：零变化（仅只读查看 manifest 字段，未写）
