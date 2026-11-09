# G1 真实数据验收场景（B004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：B004-01（子件 6/6）｜权限 R0/R1｜状态 **IMPLEMENTED（场景设计）/ NEEDS_REVIEW**｜证据等级 VERIFIED（数据存在）/ UNVERIFIED（未实跑）
**目标**：定义使用真实病例/网格/产物的验收场景，禁止用 Mock 冒充
**执行内容**：只读统计 `output/`、`data/` 下的真实产物与输入；核查 manifest 字段（`output/00OMSZGW/manifest.json`）
**测试命令**：无（未实跑）｜**证据路径**：`g1_acceptance_plan.md` §4｜**风险**：无 CBCT；多数场景当前 BLOCKED｜**未完成**：实跑｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户授权实跑

## 1. 真实数据清单（只读实测）

| 类别 | 路径 | 实测 |
|---|---|---|
| 完整病例（首选） | `output/00OMSZGW/` | `manifest.json` + 14 颗 `tooth_31..37/41..47.stl/.glb` + `agent/`；`jaw=lower, mode=no_cut, status=success, warnings=[], detected=null` |
| cut 模式病例 | `output/00OMSZGW_v431_20261105_085804/` | `mode=cut`、`re0_git=b0e629b` |
| QC 负例 | `output/01343APK/` | **无 manifest** → `/api/qc` 诚实 FAIL（`qc.py:117-123`） |
| 空目录负例 | `output/013H3Y8H_upper/`、`output/01M0RWA6/` | 0 条目，用于空状态 |
| 切割预览产物 | `output/cut_preview/` | 4 个 `*_cut_preview.obj` |
| 输入网格 | `data/raw/inference/0Y047OQK_lower.stl`；`data/raw/train/lower/*.obj`(600)、`upper/*.obj`(600)；`data/processed/agent_uploads/.../*.ply` | 表面网格 OBJ/STL/PLY |
| 标注 | `data/annotations/{lower,upper}/*.json` | `paths.py:98-105 find_annotation` |
| 全局 | `output/`：39 manifest / 678 STL / 677 GLB / 4 OBJ；`data/`：1327 OBJ / 43 STL / 5 PLY | — |

⚠ **无 CBCT/DICOM/NIfTI/NRRD**（按文件名+扩展名全仓检索零匹配；`data/` 下 1206 个 `.npy` 未做内容级扫描 → UNKNOWN）。指令 §7.4 的「真实 CBCT/OBJ」只能按**表面网格 OBJ/STL/PLY** 落地，不得虚构 CBCT 输入。

**manifest 真实字段**（`schemas.py:33-45`；实读 `output/00OMSZGW/manifest.json:1-106`）：`schema_version/sample_id/jaw/mode/status/input{path,sha256}/model{path,sha256}/re0_git/fdi_ids[]/teeth[{fdi_id,stl_path,glb_path}]/warnings[]/detected`。

## 2. 场景（每个含 ID/数据/步骤/预期/实际/证据/结论）

### S1 真实产物 3D 加载（核心，当前 BLOCKED）
数据：`output/00OMSZGW/tooth_31.glb`（及 14 颗）。步骤：服务启动 → 打开工作台 → 通过 `/output/00OMSZGW/tooth_31.glb` 加载 → 旋转/缩放/平移 → 切换模型 → 离开重进。预期：Three.js 真实渲染、交互生效、资源释放、无重复初始化。**当前 `workbench.html:183-195` 为静态 SVG → BLOCKED**。

### S2 真实牙位与 manifest 对照
数据：`output/00OMSZGW/manifest.json` 的 `fdi_ids`（31–37、41–47）。步骤：加载病例 → 牙位图谱渲染 → 与 manifest 逐一比对。预期：14 颗、无 18/28/38/48、颜色/状态来自真实数据。**当前 `workbench.html:455-469` 硬编码示意网格 → BLOCKED（MOCK）**。

### S3 真实 QC 四态
数据：`output/00OMSZGW/`（期望 PASS/WARNING）与 `output/01343APK/`（无 manifest → FAIL）。步骤：`GET /api/qc/<sample_id>` → 新 UI 展示 reports/checks/overall → 验证「QC PASS ≠ 人工复核完成」的四态区分。预期：四态如实呈现、前端不二次加工（`app.py:574` 注释）。**当前前端 0 调用 QC → BLOCKED**。

### S4 真实导出
数据：`output/00OMSZGW/tooth_31.stl`。步骤：单牙导出 → 批量导出 → 检查目标目录文件真实生成、格式、内容可读、不覆盖其他病例。证据：`app.py:1253-1277`/`:1280-1308`。**当前前端 0 调用 → BLOCKED**。

### S5 真实 Agent 对话闭环（部分可实跑）
数据：`data/raw/inference/0Y047OQK_lower.stl` 或 `data/raw/train/lower/00OMSZGW_lower.obj`。步骤：上传 → 自然语言「分割这个病例并检查质量」→ Plan 展示 → 确认 → 任务状态 → 产物。预期：真实 `file_ids` 挂载（`v5_agent_api.py:108-127` 归属校验）、Plan 含 `run_segmentation/run_quality_control`。**当前上传+对话+Plan+确认链路 REAL_IMPLEMENTED；但 GPU 端到端分割 UNVERIFIED，产物展示 PLACEHOLDER** → 部分 BLOCKED。

### S6 空/失败/网络异常真实状态
数据：`output/01343APK/`（QC FAIL）、空目录、停服务模拟断网、HTTP 500 注入。预期：明确区分空/加载/成功/失败/断网/500/无数据/任务中断八态。**当前空状态 STATIC、任务恢复 NOT_IMPLEMENTED** → 部分 BLOCKED。

### S7 快速分割兼容（旧能力不丢失）
数据：同一输入网格。步骤：旧 `/segment` 与专业版工具链分别执行 → 比对产物命名/格式/牙数。预期：`/segment` 产物无 manifest（`app.py:763-869` 不写），专业版有 manifest（`segmentation.py:220-251`）—— **该差异必须如实呈现**，不得为了统一而修改算法或产物语义。需单独授权实跑（涉及真实推理）。

## 3. 证据要求

每个场景：用例 ID、输入文件绝对路径 + sha256（大文件可只记路径/大小，避免读取）、操作步骤、预期、**实际**、产物目录检查结果（文件数/大小/格式/牙位）、截图、控制台/网络日志、结论、时间、HEAD。

## 4. 失败判定

- 使用 Mock/STATIC/PLACEHOLDER 数据冒充真实产物 → **FAIL**
- 3D 视口不可交互或加载的不是真实 GLB → G1 不通过
- 牙位与 manifest 不一致、出现 18/28/38/48 → FAIL（FDI 规则受保护）
- QC 四态被前端二次加工 → FAIL
- 导出未真实生成文件或覆盖其他病例 → FAIL
- 涉及真实推理/服务启动的场景未经用户授权 → **不执行，标 BLOCKED**

## 5. 风险与未完成

- 多数场景当前 BLOCKED，源于 3D/产物/QC/导出未实现（见 `g1_mock_placeholder_inventory.md`）
- 真实分割涉及模型权重/GPU，且可能写 `output/` → 需单独授权，且必须评估对生产产物目录的影响（**不得覆盖已有病例**，`segmentation.py:154-169` 有非空目录保护）
- 全部场景未实跑，证据等级 UNVERIFIED；本批次仅设计
- 生产数据前后核对：零变化（仅只读统计）
