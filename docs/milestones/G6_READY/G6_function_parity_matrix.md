# G6-READY — V4/V5 功能对照矩阵

> 2026-11-08 · 依据：V4 真实代码（G0 盘点行号）+ V5 本轮验收证据。
> 医学质量列全部 NOT_VERIFIED，不进入本矩阵（见 medical_evaluation_requirements）。

| 功能 | V4 实现（G0 行号） | V5 实现（本轮证据） | 对照状态 |
|---|---|---|---|
| 文件导入 | `app.py:386` /api/files（保存+网格校验） | `/api/v5/files`（扩展名+空文件+512MB 上限；网格校验延后） | **DIFFERENT**（校验时机不同，见 I-6；G6 裁定） |
| 文件验证 | `app.py:812-816` 仅扩展名 | 七层 path_guard + 内容嗅探 + SHA | **IMPROVED** |
| 自动判颌 | `app.py:807` **用户手选 jaw_type，无自动识别** | `jaw_classifier.py:307` 真实推理（lower 0.929 / upper 0.981 实测） | **IMPROVED**（V4 无此能力） |
| 分割模式 | 手选上/下颌 + cut/no_cut | auto/upper/lower/cut/no_cut（planner 三模式） | **EQUIVALENT** |
| 牙齿分割 | predictor.py（冻结）| 同一 predictor（未修改冻结文件）| **EQUIVALENT**（同一算法资产） |
| 单牙产物 | `app.py:1002` 裸 os.listdir 数 .stl | Artifact 登记库：286 件、SHA、分页查询 | **IMPROVED** |
| QC | `app.py:572` 临时计算，不持久 | qc_reports 持久化（44 份），四类/最差态/防降级 | **IMPROVED** |
| 三维查看 | V4 workbench 外部注入 + 裸 /output 静态路由 | 受控端点按 artifact_id + SHA 校验 + 真实 GLB 14/14 | **IMPROVED**（安全与真实性） |
| 产物导出 | `/api/download-to-desktop`（app.py:1294） | 受控 `/file?download=1` + export_artifacts（SAFE_ACTION+票据）| **EQUIVALENT**（更受控） |
| 任务历史 | tasks.jsonl / app.py:666 | task_artifacts 关联 + events + 双库任务列表 | **IMPROVED** |
| 任务恢复 | 无启动恢复报告 | A4 机制（155 项）+ startup 三类分流 + 逐个确认 | **IMPROVED** |
| 上传中断/重复处理 | save_uploaded_file 空文件拒绝+网格校验 | 空文件/超限拒绝（本轮补齐）；网格校验延后 | **DIFFERENT**（并入第 1 行裁定） |

## 汇总

| 状态 | 数量 | 说明 |
|---|---|---|
| EQUIVALENT | 3 | 分割模式/算法/导出 |
| IMPROVED | 7 | 验证/判颌/产物/QC/视口/历史/恢复 |
| DIFFERENT | 2（同一问题） | 上传校验时机（V4 上传时校验 vs V5 使用时校验）——**唯一需 G6 裁定的差异** |
| REGRESSED | 0 | |
| MISSING | 0 | |
| NOT_TESTED | 0（工程层）；医学层整体 NOT_VERIFIED | |

**待用户/医学人员裁定的差异仅 1 项**：上传时校验（V4，快速反馈）vs 使用时校验（V5，避免上传期重复解析大文件）。
