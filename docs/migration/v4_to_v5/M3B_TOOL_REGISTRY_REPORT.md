# M3-B2 工具注册报告（Tool Registry 医学影像接入）

- **阶段**：M3-B2
- **新增文件**：`src/agent/tools/imaging_tools.py`、`src/agent/tools/v5_registry.py`
- **修改文件**：`src/agent/tools/registry.py`、`src/agent/tools/executor.py`、`src/server/app.py`、`src/server/v5_agent_api.py`、`src/agent/v5/agent_core.py`
- **未修改**：`src/agent/tools/project_tools.py`（V4 14 个工具声明零改动）、`src/inference/predictor.py`、`src/ui/teeth_viewer_web.html`、`src/imaging/**`

---

## 1. 工具去重决定（§4.4「不得为凑数机械拆分」）

§4.4 给出 8 个候选工具名，并明确「上述名称是规划候选，最终以真实接口和业务需求为准」。实际盘点后：

| 候选 | 决定 | 依据 |
|---|---|---|
| `validate_imaging_input` | **新建** | M2 `validate_input()` 未暴露为工具；`check_mesh` 只做几何完整性、不做格式/大小/路径/哈希 |
| `inspect_imaging_file` | **不新建** | 与 `validate_imaging_input`（已返回 vertices/faces/extents/sha256）+ 既有 `check_mesh` 完全重叠 |
| `classify_jaw` | **不新建** | 与既有 `detect_jaw`（`JawClassifier.predict_file`）功能完全重复 |
| `run_segmentation` | **复用既有** | V4 已注册，含 `requires_confirmation=True`、900s 超时、真实 `SegmentationBackend` |
| `list_artifacts` | **新建** | `ArtifactStore` 无工具入口 |
| `get_artifact` | **新建** | 同上；额外做文件存在性 + SHA-256 一致性校验 |
| `get_qc_report` | **新建** | 既有 `run_quality_control` 是**即时**算法 QC；本工具查**持久化** `QCReportRecord` |
| `export_artifacts` | **新建** | 既有 `export_report` 按 sample 打包 manifest/metrics/renders，**无 artifact_id 粒度、无哈希校验** |
| `collect_imaging_result` | **新建** | 分割后处理（扫描→登记→QC→manifest）无工具入口 |
| `get_viewport_manifest` | **新建** | M4-C 后端 manifest 的唯一读取入口 |

**净增 6 个工具**（不是 8 个），覆盖 §4.4 全部 8 项职责：2 项由既有工具承担，1 项为编排链的必需补充。

---

## 2. 七个新增工具（实测契约）

| 工具 | 权限 | 确认 | 幂等 | 超时 | 真实实现 |
|---|---|---|---|---|---|
| `validate_imaging_input` | READ | ✗ | pure | 120s | `src/imaging/inputs.validate_input` + 大小上限 |
| `collect_imaging_result` | SAFE_ACTION | ✓ | idempotent | 300s | `src/imaging/adapter.ImagingAdapter.process_sample` |
| `list_artifacts` | READ | ✗ | pure | 60s | `ArtifactStore.records` |
| `get_artifact` | READ | ✗ | pure | 60s | `ArtifactStore` + `sha256` 复算 |
| `get_qc_report` | READ | ✗ | pure | 60s | `ArtifactStore.qc_reports` + `qc_adapter.qc_summary` |
| `get_viewport_manifest` | READ | ✗ | pure | 60s | 读盘 + `validate_viewport_manifest` |
| `export_artifacts` | SAFE_ACTION | ✓ | non_idempotent | 300s | 根约束 + 哈希校验 + zip |

全部带 `audit_metadata = {"domain": "medical_imaging", "module": "src/imaging", "data_class": …}`。

### 2.1 每个工具的安全约束（不依赖上层自觉）

| 工具 | 约束 |
|---|---|
| `validate_imaging_input` | `safe_join(root, path)` 拒绝绝对路径 / `..` / 符号链接越界；格式白名单 `.obj/.stl/.ply`；大小上限 |
| `collect_imaging_result` | `sample_id` 正则 `^[A-Za-z0-9][A-Za-z0-9._-]*$`；要求 `output/<sid>/manifest.json` 真实存在；`input_path` 走 `safe_join` |
| `list_artifacts` | `limit` 有界 1–1000；`sample_id` 走同一正则 |
| `get_artifact` | 记录命中后校验文件存在 + SHA-256 一致，否则 `artifact_file_missing` / `artifact_integrity_mismatch` |
| `get_qc_report` | 无记录返回 `NOT_EVALUATED`，不升级为 PASS |
| `get_viewport_manifest` | 读盘后按 `re0.viewport.manifest/v1` 校验，不合法即失败 |
| `export_artifacts` | 只接受 `artifact_ids`；`dest_name` 仅 `[A-Za-z0-9._-]{1,80}`；写入固定 `output/_exports/`；拒绝覆盖；逐文件 SHA-256 校验 |

---

## 3. 分割链的分工（设计决定 `D-M3B-01`）

`ImagingAdapter.process_sample()` 要求 `output/<sample_id>/manifest.json` **已存在**——它是后处理适配器，不跑分割。因此：

```
validate_imaging_input   → 输入校验（格式/大小/几何/哈希）
run_segmentation         → 真实分割（V4 既有工具，需确认，900s）
collect_imaging_result   → 扫描产物 → 登记 Artifact → 4 类 QC → 生成并持久化 viewport manifest
get_viewport_manifest    → 后端 manifest 读取（前端唯一数据源）
```

**为什么不合并成一个工具**：

1. 复用它必须在工具层重新实现 `SegmentationBackend` 的编排（§4.4 明确禁止「从 Agent 工具中复制医学影像业务逻辑」）；
2. 三步原子化后，任务系统能对「分割失败」与「后处理失败」给出不同错误码，用户可诊断；
3. `run_segmentation` 已在 V4 生产使用，合并会改变既有工具语义与超时策略。

---

## 4. 注册装配（单一入口，不改 V4 工具表面）

新增 `src/agent/tools/v5_registry.py::build_v5_registry(root_dir, db_path=, sample_kind=)`：

```python
registry = ProjectToolbox(root_dir=root_dir).registry   # V4 14 个工具
register_imaging_tools(registry, root, …)                # + 影像 7 个工具
return registry
```

只在 **V5 的三个装配点**调用：

| 位置 | 作用 |
|---|---|
| `src/server/app.py::_get_task_service`（原 107–110 行） | 生产唯一入口 |
| `src/server/v5_agent_api.py::_get_task_service`（兜底分支） | 无注入时的测试路径 |
| `src/agent/v5/agent_core.py::_default_registry` | 未传 registry 时的兜底 |

**为什么不改 `project_tools.py` 的 `_register_tools()`**：那会影响 V4 CLI（`cli.py`）、MCP server、`agent_pipeline.py` 等 6 个非 V5 装配点，让影像工具出现在 V4 工具表面。M3-B 的目标是 V5 迁移，不应扩大 V4 暴露面。

### 样本来源标记

`resolve_sample_kind()` 默认 `uploaded`（用户上传，非医学验证样本），可用 `RE0_IMAGING_SAMPLE_KIND` 覆盖。**绝不默认 `verified`/`clinical`。**

---

## 5. 实测结果

```
$ <venv-python> -c "build_v5_registry(...)…"
tool count: 21
names: ['check_mesh', 'collect_imaging_result', 'detect_jaw', 'explain_fdi',
        'export_artifacts', 'export_report', 'get_artifact', 'get_metrics',
        'get_qc_report', 'get_render_summary', 'get_sample_info',
        'get_viewport_manifest', 'list_artifacts', 'list_samples',
        'prepare_report', 'query_task_history', 'render_sample',
        'run_quality_control', 'run_segmentation', 'search_docs',
        'validate_imaging_input']
contracts_complete(domain="medical_imaging"): True
```

- 工具总数 **21 = V4 14 + 影像 7**。
- 影像域契约完备性 **True / 0 问题**。
- 重复注册安全：第二次 `register_imaging_tools` 后仍为 21（T9 实测 `21 -> 21`）。
- 所有工具共用同一 `ToolExecutor`（`ToolRegistry.__init__` 内构造），票据门禁与输出契约校验对 21 个工具一致生效。

---

## 6. 与 §4.4「run_segmentation 十二步要求」的对照

| §4.4 要求 | 落点 | 状态 |
|---|---|---|
| 1 检查输入文件 | `validate_imaging_input` / `run_segmentation` 内 `_validate_input_path` | ✅ |
| 2 验证输入格式 | 同上（白名单 `.obj/.stl/.ply`） | ✅ |
| 3 检查上下颌参数 | `RunSegmentationArgs.jaw: Literal["lower","upper","auto"]` | ✅ |
| 4 检查分割模式 | `RunSegmentationArgs.mode: Literal["auto","cut","no_cut"]` | ✅ |
| 5 检查授权状态 | `ToolExecutor` 票据门禁（`run_segmentation` 需确认） | ✅ |
| 6 使用受控 output_dir | `_run_segmentation` 校验 `output_dir` 必须在 `output_root` 下 | ✅ |
| 7 明确 overwrite 策略 | `RunSegmentationArgs.overwrite` 默认 `False` | ✅ |
| 8 真实调用后端 | `SegmentationBackend().run(request)` | ✅ |
| 9 检查真实输出 | `collect_imaging_result` 扫描真实文件 + 一致性校验 | ✅ |
| 10 登记 Artifact | `ImagingAdapter` → `ArtifactStore.register` | ✅ |
| 11 生成 QCReport | `qc_adapter.run_all_qc` → `save_qc` | ✅ |
| 12 返回真实结果/错误 | 全部经 `ToolResult` / `ToolError`；无牙返回 `no_teeth`（M2 实测） | ✅ |

12 项全部落地，跨 3 个工具协作完成（见 §3 设计决定）。

---

## 7. 结论

- **M3-B2 PASS**：7 个工具注册、契约完备、全部经统一 Executor。
- 净增 6 个而非 8 个，2 个候选与既有工具重复，按 §4.4 不重复创建。
- V4 工具声明与 `project_tools.py` 零改动。
- 遗留差距 `R-M3B-06`（V4 14 工具无 `idempotency`/`output_schema`）已在 M3-B1 报告如实登记。
