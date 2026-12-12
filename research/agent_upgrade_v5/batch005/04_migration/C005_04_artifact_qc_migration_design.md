# C005-04 Artifact / QC 迁移设计

**批次**：`V5-BATCH-20260707-005`｜**任务**：C005（指令 §六）
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**核心**：**QC PASS ≠ 人工复核完成 ≠ 产物验收通过**。三者必须在数据模型与 UI 上分离。

---

## 1. 现状：Artifact 没有独立数据模型

| 事实 | 证据 |
|---|---|
| **无 Artifact 表/类** | `src/` 无 `Artifact` 定义；产物靠**目录扫描**发现 |
| 产物发现方式 | `output_dir.glob("tooth_*.stl")` / `glob("tooth_*.glb")`（`service.py:409-410`） |
| 产物元数据唯一来源 | **`manifest.json`** |
| 产物 ID | **不存在**（用文件名 `tooth_<fdi>.stl` + `output_dir` 定位） |
| 所属任务关联 | 弱：`_verify` 从 `plan.steps[].result.output_dir` 反查（`:388-390`） |
| 所属病例 | `manifest.sample_id`（`Path(output_dir).name`） |
| 下载方式 | `/output/<相对路径>`（静态伺服）；`/api/download-to-desktop` 复制到桌面 |

**结论：当前是「文件系统即数据库」，无 artifact_id、无类型、无创建时间、无元数据表。**

## 2. `manifest.json` 真实结构（实读 C1 病例）

```json
{
  "schema_version": "...",
  "sample_id": "000MSZGW",
  "jaw": "lower",
  "mode": "no_cut",
  "status": "success",
  "input": { ... },
  "model": { "path": "D:\\RE.0\\models\\finetuned\\lower_unet_best.pth", "sha256": "6074931b..." },
  "re0_git": "...",
  "fdi_ids": [31,32,33,34,35,37,41,42,43,44,45,46,47],
  "teeth": [ ... 13 项 ... ],
  "warnings": ["no_annotation"],
  "detected": null
}
```

| 字段 | 可用性 | 迁移注意 |
|---|---|---|
| `sample_id` / `jaw` / `mode` / `fdi_ids` / `teeth` / `warnings` | ✅ 直接可用 | 展示层核心 |
| `model.path` | ⚠ **绝对路径** `D:\RE.0\...` | 跨环境不可用；隔离目录内**不可信** |
| `model.sha256` | ✅ | 可做模型溯源 |
| `re0_git` | ✅ | 可做版本溯源 |
| `detected` | ⚠ 可为 `null` | UI 必须处理 null |
| `status` | ✅ | 与 `warnings` 联合判断 |

## 3. 产物校验真实逻辑（`_verify`，6 项）

`service.py:383-428`：

| # | 检查 | 判定 |
|---|---|---|
| 1 | `output_dir` 存在 | `is_dir()` |
| 2 | `manifest.json` 存在且可解析 | |
| 3 | `tooth_count`：STL 数 == `manifest.fdi_ids` 数 | |
| 4 | `stl_glb_pair`：GLB 数 == STL 数 | |
| 5 | `no_wisdom`：无 18/28/38/48 | **硬编码保护 FDI 语义** |
| 6 | `sample_id` 非空 | |

**这是「产物验收」的真实现有实现（6 项自动检查）。它 ≠ QC，也 ≠ 人工复核。**

## 4. QC 真实模型（4 类 × 4 态）

| 项 | 事实 |
|---|---|
| 文件 | `src/agent/qc.py` |
| 四类质检 | A 输入 / B 结果 / C 输出 / D 任务（`:4-8`） |
| 四态 | `PASS` / `WARNING` / `FAIL` / `NOT_EVALUATED`（`:19`） |
| 汇总规则 | 取最差：`_OVERALL_ORDER = {FAIL:0, WARNING:1, NOT_EVALUATED:2, PASS:3}`（`:21`） |
| **铁律** | 「程序质检 PASS **≠** 医学正确；无法评估的项标 NOT_EVALUATED，**不编造**」（`:10`） |
| 读取 | `GET /api/qc/<sample_id>`（`app.py:572`）→ `run_full_qc` |
| 是否写文件 | **否**（已核实 `qc.py` 无 `write_text`/`open(w)`/`json.dump`） |
| 是否进工具层 | ✅ `run_quality_control`（`READ`，见 A005-04 `PERM-01`） |

## 5. 三层分离模型（迁移目标，`AQ-1`）

| 层 | 定义 | 数据来源 | 谁产生 | 现状 |
|---|---|---|---|---|
| **L1 算法执行结果** | 分割是否跑完、产出了什么 | `manifest.status` + 产物文件 | 推理 | ✅ 有 |
| **L2 产物验收** | 产物是否完整/一致 | `_verify()` 6 项 | 系统自动 | ✅ 有（在 `_verify` 内） |
| **L3 程序 QC** | 影像/结果质量四态 | `run_full_qc` 4 类 | 系统自动 | ✅ 有 |
| **L4 人工复核** | 医生是否审阅并认可 | **无任何存储** | 人 | ❌ **完全缺失** |

**关键缺口：L4 人工复核无数据模型。** 现状 `NEEDS_REVIEW` 只是任务状态词，**不记录谁复核、何时、结论**。

## 6. 迁移设计（`AQ-1` 目标态）

### 6.1 Artifact 数据模型（建议，需 R3/R4）

| 字段 | 类型 | 来源 |
|---|---|---|
| `artifact_id` | `str` | 新增（建议 `art_{case}_{fdi}_{sha8}`） |
| `case_id` / `sample_id` | `str` | `manifest.sample_id` |
| `task_id` | `str \| None` | `plan.steps[].result`（Agent 路径有；快速路径**无**） |
| `artifact_type` | `enum` | `tooth_mesh` / `manifest` / `metrics` / `render` / `qc_report` / `zip` |
| `fdi_id` | `int \| None` | 文件名 `tooth_<fdi>` |
| `path` | `str` | 相对 `output/` |
| `format` | `str` | `stl` / `glb` / `json` / `png` / `zip` |
| `size_bytes` | `int` | `stat` |
| `sha256` | `str` | 计算（当前**不计算**产物哈希） |
| `created_at` | `str` | `stat.mtime`（**注意：不是业务时间**） |
| `verified` | `bool` | `_verify` 结果 |
| `qc_status` | `str \| None` | `run_full_qc` 汇总 |
| `review_status` | `enum` | `NOT_REVIEWED` / `REVIEWED_OK` / `REVIEWED_REJECTED`（**新增**） |

**不引入 Artifact 表的替代方案**：继续目录扫描 + 前端聚合。**缺点**：无法记录 L4 人工复核、无法做产物级权限。**建议引入（D-20）。**

### 6.2 UI 展示契约（`05_artifacts_qc` 页，当前缺失）

| 区块 | 必须展示 | 数据源 | 禁止 |
|---|---|---|---|
| 产物列表 | 牙位、格式、大小、校验状态 | Artifact 聚合 | 前端拼绝对路径 |
| 产物校验 | 6 项逐项 ✓/✗ | `_verify` | 只显示总 ✓ |
| QC 结果 | 4 类 × 4 态 + 证据 | `/api/qc/<id>` | **把 `NOT_EVALUATED` 显示为 PASS** |
| 人工复核 | 状态、复核人、时间、备注 | **L4（需新建）** | 把 QC PASS 显示为「已复核」 |
| 导出 | 单牙/全部、目标路径 | `export_report` | 静默覆盖 |

### 6.3 三态不得混淆（硬规则）

| 展示 | 合法 | 非法 |
|---|---|---|
| QC | 「QC：PASS（程序质检，不等于医学正确）」 | 「质量合格」 |
| 人工复核 | 「未复核」 | 「已通过」（当 L4 不存在时） |
| 产物验收 | 「产物一致（6 项校验通过）」 | 「结果正确」 |

## 7. 迁移步骤（供后续 R3，本批次不执行）

| # | 步骤 | 依赖 | 风险 |
|---|---|---|---|
| 1 | 前端产物列表（聚合 `manifest` + `glob`） | 无 | 低 |
| 2 | 产物校验展示（调 `_verify` 逻辑，需暴露 API） | 需新端点 | 中 |
| 3 | QC 页接入 `/api/qc/<id>` | 无 | 低 |
| 4 | `05_artifacts_qc` 页面实现 | U2 设计稿 | 中 |
| 5 | L4 人工复核模型 + API | **DDL (R4)** | 高 |
| 6 | 产物 sha256 计算（性能影响 1354 文件） | 无 | 中（可懒算） |

## 8. 本批次动作与结论

| 项 | 状态 |
|---|---|
| 代码修改 | **零** |
| 产物生成/删除 | **零** |
| QC 重跑 | **零** |
| 是否改变产物语义 | **零** |
| Artifact 页 | **NOT_IMPLEMENTED** |
| QC 页 | **NOT_IMPLEMENTED** |
| L4 人工复核 | **完全缺失**（`B005-R15`） |
