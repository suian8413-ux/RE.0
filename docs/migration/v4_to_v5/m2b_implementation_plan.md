# M2-B 隔离适配实施方案

**任务编号**：V5-M2-AUTO-001 / M2-B
**编制日期**：2026-11-08
**基线**：`824e4e6`
**输入**：`m2a_business_inventory.md`、`m2a_migration_matrix.md`
**性质**：实施方案；实现与测试结果见 `M2_MIGRATION_FINAL_REPORT.md`

---

## 0. 不可突破的约束（写代码前先固定）

| # | 约束 | 落实 |
|---|---|---|
| C-1 | 不修改 Executor / Tool Registry 授权逻辑 / 确认机制 / 下载接口 | `git diff -- src/agent/v5/executor_v5.py src/agent/tools/ src/server/` 必须为空 |
| C-2 | 不修改 `src/inference/predictor.py`、V4 `teeth_viewer_web.html` | blob 哈希比对 |
| C-3 | 不通过 CLI/HTTP 绕过授权、不把测试入口包装成生产入口 | 分割 smoke 脚本**物理放在 `m2_isolated/tests/`**，不进 `src/`；不注册工具、不暴露 HTTP、不设 `confirm=True` |
| C-4 | 服务仅 `127.0.0.1` + 独立测试环境 | `serve_m2.py` 显式 `host="127.0.0.1"`，独立端口 8100 |
| C-5 | 不读/不改生产库、真实病例、正式产物 | 独立 SQLite `m2_isolated/db/m2_test.sqlite3`；独立输出 `m2_isolated/output/`；样本仅公开非患者/合成 |
| C-6 | 不伪造成功、不冒充牙齿分割验收 | 真实牙颌几何/FDI/分割质量一律 `NOT_VERIFIED`；合成样本标 `sample_kind=synthetic` |

---

## 1. 目录结构（全部在隔离 worktree 内）

```
D:/RE.0_imaging_migration/
├── src/imaging/                       # 新增纯库适配层（产品侧可复用）
│   ├── __init__.py
│   ├── contracts.py                   # Artifact / QCReportRecord / ImagingResult / ViewportManifest
│   ├── paths.py                       # 隔离根约束与路径规范化
│   ├── inputs.py                      # validate_input() 复用 V4 validate_mesh
│   ├── fdi.py                         # FDI 只读镜像 + 合法性校验
│   ├── artifacts.py                   # 产物扫描 + ArtifactStore（独立 SQLite）
│   ├── qc_adapter.py                  # 复用 qc.py 四类函数 → QCReportRecord
│   ├── manifest_adapter.py            # V4 Manifest → re0.viewport.manifest/v1
│   └── adapter.py                     # 编排（无工具注册、无 HTTP）
└── m2_isolated/                       # 独立测试环境（非产品代码）
    ├── inputs/                        # 公开非患者 / 合成样本
    ├── output/<sample_id>/            # 独立输出目录（qc.py 按 <root>/output/<sid> 定位）
    ├── db/m2_test.sqlite3             # 独立 SQLite
    ├── assets/                        # 供前端 manifest 引用的 GLB（复制）
    ├── tests/                         # 单元 / 集成 / 真实推理 smoke / 浏览器回归
    ├── logs/                          # 原始测试日志
    ├── serve_m2.py                    # 127.0.0.1:8100 独立测试服务
    └── README.md                      # 明确「仅测试，非生产入口」
```

> `src/imaging/` 是**库代码**：没有任何模块被 `app.py` / `v5_agent_api.py` / `registry` import，不注册工具、不暴露路由。M4 若要接入，需另行授权并走 Tool Registry。

---

## 2. 数据契约设计

### 2.1 唯一事实源

**`src/agent/schemas.py:Manifest`（V4）是产物事实源**，`src/imaging/` 只从它派生，不建平行任务/产物体系（计划书 §3.4 原则 3）。

### 2.2 `Artifact`（新增）

| 字段 | 类型 | 说明 |
|---|---|---|
| `artifact_id` | str | 稳定 ID：`sample_id:kind:fdi:format` 的 SHA-256 前 16 位 |
| `sample_id` | str | 来自 `Manifest.sample_id` |
| `kind` | enum | `input` / `tooth_stl` / `tooth_glb` / `manifest` / `qc_report` |
| `fdi_id` | int \| null | 仅单牙产物；合法 FDI 才填 |
| `format` | str | `obj/stl/ply/glb/json` |
| `rel_path` | str | 相对隔离根，**不含 `..`、不含绝对路径** |
| `url_hint` | str | 由后端给定（M2-B 测试用 `/m2-assets/...`） |
| `sha256` / `size_bytes` | str / int | 文件真实校验值 |
| `created_at` | str | ISO8601 |

### 2.3 `QCReportRecord`（新增）

直接序列化 `src/agent/qc.py:QCReport.to_dict()`，**不新建 QC 数据类**（R-M2-06）。表字段：`report_id / sample_id / qc_type / overall / payload_json / created_at`。四态 `PASS/WARNING/FAIL/NOT_EVALUATED` 原样保留。

### 2.4 `re0.viewport.manifest/v1`（M1 已有契约，M2-B 生成）

```json
{
  "schema": "re0.viewport.manifest/v1",
  "source": "m2-isolated-adapter",
  "sample_id": "...", "jaw": "lower", "mode": "no_cut",
  "warnings": ["no_annotation"],
  "sample_kind": "synthetic",
  "qc_summary": {"overall": "WARNING", "types": {...}},
  "objects": [
    {"id":"tooth-31","name":"FDI 31","url":"/m2-assets/.../tooth_31.glb",
     "format":"glb","color":"#14b8a6","fdi":31}
  ]
}
```

`loadManifest()` 只校验 `schema` 并消费 `objects`；扩展字段向后兼容。`fdi` 仅在 `FDI_MAP_LOWER/UPPER` 合法且文件真实存在时填，**否则为 null**。

---

## 3. 模块职责与复用关系

| 模块 | 职责 | 复用的 V4 代码（只读） | 新增内容 |
|---|---|---|---|
| `paths.py` | 根约束：`safe_join(root, rel)` 拒绝绝对路径 / `..` / 越界 | `project_tools._validate_sample_id` 的思路 | 独立实现（不改 P0 区域） |
| `inputs.py` | 格式白名单 + 真实网格解析 + 尺度检查 | `src.agent.context.upload.validate_mesh` | 隔离根约束、`InputDescriptor` |
| `fdi.py` | FDI 合法性、14 类映射、智齿拒绝 | `predictor.FDI_MAP_LOWER/UPPER` 值镜像 | 只读常量 + 校验函数 |
| `artifacts.py` | 扫描 `tooth_<FDI>.{stl,glb}` + manifest，登记/校验 | `schemas.Manifest`、`segmentation.FDI_PATTERN` 正则语义 | SQLite 表 + 双向一致性校验 |
| `qc_adapter.py` | 跑四类 QC 并持久化 | `qc.run_input_qc/result_qc/output_qc/task_qc` + `QCReport` | 表结构、异常不降级断言 |
| `manifest_adapter.py` | V4 Manifest → viewport manifest | `schemas.Manifest.model_dump()` | 字段映射、URL builder、`fdi` 约束 |
| `adapter.py` | 编排 `validate → scan → register → qc → viewport manifest` | 上述全部 | `ImagingResult`、失败可诊断 |

**零修改文件清单**：`src/inference/predictor.py`、`src/agent/qc.py`、`src/agent/schemas.py`、`src/agent/backends/segmentation.py`、`src/agent/context/upload.py`、`src/agent/tools/**`、`src/server/**`、`src/ui/teeth_viewer_web.html`、`src/ui/v5/js/viewport_core.js`。

---

## 4. 分割调用隔离策略（R-M2-02 / R-M2-03）

```python
# m2_isolated/tests/segmentation_smoke.py —— 仅测试脚本，不进 src/
from src.agent.backends.segmentation import SegmentationBackend
from src.agent.schemas import SegmentationRequest

req = SegmentationRequest(
    input_path=str(isolated_input),      # 隔离样本
    jaw="lower",                          # 显式，避免不确定判颌
    mode="auto",                          # 无标注 → no_cut + warning
    output_dir=str(isolated_output),      # ★ 显式隔离输出，RE0_OUTPUT_DIR 不管用
    overwrite=False,
)
result = SegmentationBackend().run(req)
```

| 保障 | 说明 |
|---|---|
| 不改保护文件 | `SegmentationBackend` / `predictor` 均为只读 import |
| 不绕过授权 | 不经过 `ToolExecutor`、不设 `confirm=True`、不调用 `registry`、不启动 Flask；纯库函数直调 |
| 不暴露生产入口 | 脚本位于 `m2_isolated/tests/`，无 `__main__` 服务、无 CLI 注册、无路由 |
| 输出隔离 | `output_dir` 显式指向 `m2_isolated/output/<sample_id>`；测试前断言该路径在隔离根内且为空 |
| 不冒充验收 | 合成网格输出的 FDI 标签无医学意义；`sample_kind=synthetic` + 报告 `NOT_VERIFIED` |

---

## 5. 测试计划

| 层 | 脚本 | 断言 | 样本 |
|---|---|---|---|
| 单元 | `test_contracts.py` | 路径穿越拒绝、FDI 14 类合法/智齿非法、Artifact ID 稳定、QC 四态不降级 | 无需网格 |
| 单元 | `test_inputs.py` | 合法 STL/OBJ/GLB、空网格、非法后缀、超大坐标、路径越界 | 隔离生成 |
| 集成 | `test_adapter.py` | 预置产物目录 → scan → register → qc → viewport manifest；存在⇔记录双向；重复运行不覆盖 | 预置合成单牙 STL/GLB |
| 集成 | `test_qc_adapter.py` | 缺 manifest / 缺 GLB / 出现智齿 → 期望 FAIL/WARNING，**不得被改成 PASS** | 构造异常目录 |
| 真实推理 | `segmentation_smoke.py` | 调用链可达、产物成对、manifest 与磁盘一致、warnings 含 `no_annotation`、QC 识别 `no_cut` 降级 | 隔离合成网格 |
| 前端契约 | `test_viewport_manifest.py` | `build_viewport_manifest()` 输出通过 M1 `loadManifest()` 校验；真实浏览器加载 GLB | 产物 GLB 复制 |
| 浏览器 | `e2e_m2.mjs` | 127.0.0.1:8100 服务 + Chrome CDP，真实加载 manifest 中的单牙 GLB | 同上 |
| 回归 | M1 `e2e_m1.mjs --phase=all` | 46/46 不退化 | 公开模型 |

**所有失败保留原始日志**，禁止删除失败用例或降低断言。

---

## 6. M2-B 验收标准（逐条可判定）

| # | 标准 | 判定方式 |
|---|---|---|
| 1 | 独立适配层可工作 | `test_adapter.py` 全通过 |
| 2 | 文件输入输出契约通过测试 | `test_inputs.py` 正负例 |
| 3 | 产物与 QC 数据契约完整 | `Artifact`/`QCReportRecord` 表 + 双向一致性断言 + 四态断言 |
| 4 | manifest 能正确描述测试产物 | `viewport_manifest` 条目 ↔ 真实文件一一对应，`schema` 通过 M1 校验 |
| 5 | 隔离样本完成允许范围内的处理 | smoke 日志（成功或明确失败记录） |
| 6 | 所有失败均有记录 | `m2_isolated/logs/` + 最终报告失败章节 |
| 7 | 不存在伪造成功状态 | 合成样本标 `sample_kind=synthetic`；`fdi` 不伪造；QC WARNING 不降级；真实牙颌 `NOT_VERIFIED` |

---

## 7. M2-C 交付边界（只设计，不执行）

| 交付 | 状态 |
|---|---|
| Agent 工具调用契约 / 参数 Schema / 文件与产物引用 / 任务事件映射 / QC 反馈契约 / 前端刷新恢复契约 | `m2c_interface_contracts.md` |
| 生产工具接入（Agent → Tool Registry → run_segmentation） | ⛔ `BLOCKED_BY_AUTHORIZATION` |
| 下载接口修复/新增下载能力 | ⛔ `BLOCKED_BY_AUTHORIZATION` |

---

## 8. 实施顺序

1. 建 `m2_isolated/` 目录与隔离证明（路径、DB、输出根、样本来源清单）
2. 实现 `src/imaging/` 8 个模块
3. 单元 + 集成测试（先跑，失败即修）
4. 真实推理 smoke（设超时，失败如实记录）
5. 前端 manifest 契约 + 浏览器验收
6. M2-C 契约文档
7. 对抗审查 + 回归 M1 + 最终报告 + commit

**不等待用户逐项批准；遇 P0 阻断继续其他独立任务。**
