# M2-C 接口契约与依赖分析（仅设计，不执行受 P0 阻断的路径）

**任务编号**：V5-M2-AUTO-001 / M2-C
**编制日期**：2026-11-08
**基线**：`824e4e6` + M2-B 新增 `src/imaging/`
**性质**：**接口契约设计文档**。本阶段**未注册任何工具、未新增任何 HTTP 路由、未修改 Executor / Tool Registry / 确认机制 / 下载接口**。所有涉及生产工具调用的路径在 P0 解除前均为 `BLOCKED_BY_AUTHORIZATION`。

---

## 0. 设计依据（全部来自实际 V5 代码，非推测）

| 依据 | 源码位置 | 事实 |
|---|---|---|
| `ToolSpec` 契约 | `src/agent/tools/registry.py:43-58` | 字段：`name/description/permission/arguments_model/handler/requires_confirmation/timeout_s/tags/version/status/status_reason/side_effects/dependencies` |
| 权限枚举 | `src/agent/tools/protocol.py:34-37` | `READ` / `SAFE_ACTION` / `DANGEROUS`（**不是** L0/L1/L2，需映射） |
| 任务状态 | `src/agent/context/store.py:224` | `TERMINAL = {COMPLETED, FAILED, CANCELLED, INTERRUPTED}`；另有 `CREATED/PLANNING/RUNNING/WAITING_FOR_CONFIRMATION` |
| 事件词（生产真实小写） | `src/agent/runtime/service.py` | `task_created` / `task_started` / `task_confirmed` / `task_cancelled` / `task_finished` / `task_failed` / `task_interrupted` |
| V5 端点 | `src/server/v5_agent_api.py` | 8 个逻辑端点 / 10 装饰器，**无产物端点、无 SSE** |
| 工具参数 | `src/agent/tools/project_tools.py:67-72` | `RunSegmentationArgs(input_path, jaw, mode, output_dir, overwrite)` |
| 前端 manifest | `src/ui/v5/js/viewport_core.js:276-290` | 强校验 `re0.viewport.manifest/v1`；前端不拼路径 |
| 数据模型 | `src/imaging/contracts.py`（M2-B 新增） | `Artifact` / `QCReportRecord` / `ImagingResult` |

---

## 1. Agent 工具调用契约

### 1.1 命名与注册原则

- **服从 V5 现有命名与注册规范**：继续使用 `src.agent.tools.project_tools.ProjectToolbox` 的 `registry.add(ToolSpec(...))` 模式，不新建平行注册表。
- 计划书 §8.3 的 `inspect_imaging_file` / `load_3d_model` 等**仅为示例名**，不作为正式工具名。
- Agent **不得绕过 Tool Registry 直接调用 `src/imaging/`**（计划书 §3.2）。适配层是库，不是工具。

### 1.2 ToolSpec 契约符合性（M0-D02 §6 结论在 M2 后复核）

| 计划书 §8.2 字段 | V5 实际字段 | 判定 |
|---|---|---|
| `tool_id` | 无（以 `name` 作唯一键，`ToolRegistry.register` 查重） | ❌ 缺失 |
| `name` / `description` / `version` / `status` / `timeout_s` / `side_effects` / `dependencies` | 均有 | ✅ |
| `input_schema` | `arguments_model: type[BaseModel]`（pydantic v2，可导出 JSON Schema） | ⚠️ 语义等价 |
| `output_schema` | 无 | ❌ 缺失 |
| `permissions` | `permission: PermissionLevel` + `requires_confirmation` | ⚠️ 语义等价 |

**结论仍为 7 直接对应 / 2 语义等价 / 2 缺失。** M3 若决定补 `tool_id` / `output_schema`，会改动 `registry.py`（§12.3 Tool Registry 权限机制保护范围），需先走单独授权；或在登记文档中声明偏离。**本阶段不改 `registry.py`。**

### 1.3 权限映射（L0/L1/L2 → PermissionLevel）

| 计划书层级 | V5 枚举 | 确认要求 | M2-C 建议 |
|---|---|---|---|
| L0 只读 | `READ` | `requires_confirmation=False` | 产物查询 / QC 报告读取 |
| L1 普通计算 | `SAFE_ACTION` | 视副作用而定 | 文件解析、manifest 生成 |
| L2 高风险 | `SAFE_ACTION` + `requires_confirmation=True`（或 `DANGEROUS`） | 必须走 V5 现有确认机制 | 分割、导出 |

**硬约束**：不得硬编码确认通过、不得伪造票据消费、不得把 `confirm=True` 作为默认授权。**确认票据机制当前存在 8 项 P0 缺陷，因此本表仅为设计，不实施。**

### 1.4 拟接入工具清单（设计，未注册）

| 工具 | 权限 | 输入 | 输出 | 依赖 M2-B 模块 | P0 阻断 |
|---|---|---|---|---|---|
| `inspect_imaging_input` | READ | `file_id` | `InputDescriptor` | `imaging.inputs.validate_input` | 否 |
| `build_imaging_manifest` | READ | `sample_id` | `re0.viewport.manifest/v1` | `imaging.adapter.ImagingAdapter` | 否 |
| `get_imaging_artifacts` | READ | `sample_id` | `list[Artifact]` | `imaging.artifacts.ArtifactStore` | 否 |
| `get_qc_report` | READ | `sample_id` | `QCReportRecord` | `imaging.qc_adapter` | 否 |
| `run_segmentation` | SAFE_ACTION | 见 §2 | `SegmentationResult` | V4 `SegmentationBackend` | ⛔ **是**（生产工具接入） |
| `export_artifact` | SAFE_ACTION | `artifact_id` | 下载 URL | Artifact 服务 | ⛔ **是**（下载接口 P0） |

---

## 2. 参数 Schema（设计草案，未落地）

沿用 V4 `RunSegmentationArgs`（`project_tools.py:67-72`）并增加 M2-B 所需的引用字段：

```python
class ImagingSegmentationArgs(BaseModel):
    # 输入：file_id 而非本地路径，避免 P0 R-02 任意路径读取
    file_id: str
    jaw: Literal["lower", "upper", "auto"] = "auto"
    mode: Literal["auto", "cut", "no_cut"] = "auto"
    # 输出：由服务端签发 output_dir，客户端不得指定绝对路径
    output_dir: str | None = None
    overwrite: bool = False
    # 契约扩展
    sample_kind: Literal["patient", "public", "synthetic"] = "synthetic"
    emit_viewport_manifest: bool = True
    run_qc: bool = True
```

**校验规则**：
- `file_id` 必须能解析到 `FileStore` 中 `conversation_id` 匹配当前会话的记录（现有 V5 校验 `v5_agent_api.py:111-127` 对空串放行，属已知弱点，M4 需修）。
- 禁止 `input_path` / 绝对路径 / `..` 进入任何工具参数。
- `output_dir` 必须由服务端在隔离根内签发，不接受客户端路径。
- `overwrite=False` 默认，保留 V4「不覆盖既有产物」语义。

---

## 3. 输入文件引用方式

| 项 | 契约 |
|---|---|
| 标识符 | `file_id`（UUID，来自 `FileStore.add`） |
| 解析 | 服务端 `files_store.get(file_id)` → `actual_storage_path`，经 `safe_join` 根约束 |
| 校验 | 复用 V4 `validate_mesh()` 真实解析；V5 当前 `not_validated` 缺口需先补齐 |
| 禁止 | 客户端提交 `input_path`、绝对路径、`..`、盘符 |
| 状态 | `validation_status` ∈ `validated` / `invalid` / `not_validated`；**不得把 not_validated 当 validated** |

M2-B 已在隔离层实现 `imaging.inputs.validate_input()`；生产入口修复归 M4（需后端改动授权，且邻接 P0 R-03）。

---

## 4. 产物引用方式

| 项 | 契约 |
|---|---|
| 标识符 | `artifact_id`（稳定哈希，M2-B `contracts.Artifact`） |
| 事实源 | V4 `schemas.Manifest` + 磁盘真实文件，SQLite 只存元数据 |
| URL | **由后端签发**，形如 `/artifacts/<artifact_id>`；前端不拼路径、不暴露本地绝对路径 |
| 一致性 | 产物存在 ⇔ 有业务记录；记录 ⇔ 文件存在且 SHA-256 匹配（M2-B `verify_consistency` 已实现并测试） |
| 下载 | ⛔ **P0 阻断**：V4 两条 `download-*-to-desktop` 含目录穿越，M2/M3 不得修复或新增下载能力，须单独授权 |
| FDI | 仅合法 14 类；智齿 18/28/38/48 不得伪造为分割成功 |

---

## 5. 任务事件映射设计

以 V5 生产真实**小写**事件词为准（`runtime/service.py`），不做大写转换：

| 医学影像动作 | Task 状态 | 事件词 | 载荷 |
|---|---|---|---|
| 文件校验通过 | `CREATED` | `task_created` | `file_id`, `validation_status` |
| 分割开始 | `RUNNING` | `task_started` | `sample_id`, `jaw`, `mode` |
| 等待确认 | `WAITING_FOR_CONFIRMATION` | `task_confirmed`（现状；**确认机制 P0 未修前不得依赖**） | `plan_id`, `plan_version` |
| 产物登记完成 | `RUNNING` → `COMPLETED` | `task_finished` | `artifact_ids`, `qc_overall` |
| 分割/QC 失败 | `FAILED` | `task_failed` | `error_code`, `diagnostics` |
| 取消 | `CANCELLED` | `task_cancelled` | `reason` |
| 重启恢复 | `INTERRUPTED` | `task_interrupted` | `worker_id`, `recover_stale` |

**边界**：
- 不允许前端自行伪造任务成功状态；状态只能来自 `TaskService`。
- 不允许产物存在但无业务记录，也不允许记录指向不存在文件。
- **P0 阻断**：`task_confirmed` 路径上的票据缺失 / `_YES` 授权 / `confirm=True` 客户端可控未修，M2-C **不实现、不触发**该路径。

---

## 6. QC 结果反馈契约

| 项 | 契约 |
|---|---|
| 数据类 | 复用 V4 `src.agent.qc.QCReport`（`to_dict()`），M2-B 持久化为 `QCReportRecord`，**不新建 QC 类** |
| 四态 | `PASS` / `WARNING` / `FAIL` / `NOT_EVALUATED`，原样保留 |
| 整体 | 取最差检查；`NOT_EVALUATED` 不升级为 `PASS`；`WARNING` 不得自动改 `PASS` |
| 防伪造 | `imaging.qc_adapter.assert_no_downgrade()` 校验 overall 与最差检查一致（已通过测试） |
| 语义 | **QC PASS ≠ 医学诊断正确**；`dental_semantics=NOT_VERIFIED` 时不得声称分割质量通过 |
| 前端 | QC 面板由后端提供 `QCReportRecord`，前端不得自行计算或降级 |

---

## 7. 前端刷新与恢复数据契约

| 项 | 契约 |
|---|---|
| 视口 manifest | `re0.viewport.manifest/v1`，由后端注入 `window.RE0_VIEWPORT_MANIFEST` / `<meta name="re0-viewport-manifest">` / `?manifest=<完整URL>` |
| 注入时机 | 任务完成且 `Artifact` 登记后，后端签发 manifest URL；M2-B 已生成 manifest **文件**，HTTP 端点归 M4 |
| 缓存 | 测试服务 `Cache-Control: no-store`；刷新后重新真实加载，不从缓存伪造成功 |
| 空态 | 未注入 manifest 时显示真实空视口 + 明确提示（M1 已实现，W1/W3 验证） |
| 牙位图谱 | 仅当后端真实产物清单含合法 FDI 时标 `detected`；M1 空态已验证（W2/W6） |
| 任务/产物恢复 | 需 V5 新增任务列表与产物查询端点（当前 8 端点无此能力）；归 M4，且不得新建第二套事实源 |
| 状态通道 | D-1 裁定「单一通道」；当前 V5 2000ms 轮询、无 SSE，长任务 900s 超时问题未解（M4） |

---

## 8. 依赖分析：哪些能先做、哪些被 P0 阻断

| 工作 | 依赖 | 状态 |
|---|---|---|
| 适配层库 `src/imaging/` | 无 | ✅ M2-B 已完成 |
| 产物/QC/manifest 契约与隔离测试 | 无 | ✅ M2-B 已完成 |
| 前端 manifest 生成与浏览器加载 | M1 视口 | ✅ M2-B 已完成 |
| `inspect_imaging_input` / `get_imaging_artifacts` / `get_qc_report` 等**只读工具注册** | Tool Registry（**§12.3 保护**） | ⛔ 需评估：新增 ToolSpec 不改 registry 代码，但涉及权限机制，**本阶段不实施** |
| `run_segmentation` 生产工具接入 | Executor 确认机制 + P0 8 项 | ⛔ **BLOCKED_BY_AUTHORIZATION** |
| 下载 / 导出能力 | 两条下载接口 P0 穿越 | ⛔ **BLOCKED_BY_AUTHORIZATION** |
| V5 上传补齐网格校验 | 后端改动 + P0 R-03 邻接 | ⏸ M4（需后端改动授权） |
| 产物 HTTP 端点 / manifest 注入 | 后端新增路由 | ⏸ M4 |
| 任务-产物-Artifact 联动 / 刷新恢复 | TaskService + 新端点 | ⏸ M4 |
| 真实牙颌样本验证 | 合规样本与授权 | ⏸ **NOT_VERIFIED** |

---

## 9. M2-C 自检

| 检查项 | 结果 |
|---|---|
| 所有接口设计以实际 V5 架构为依据 | ✅ §0 逐项给出源码位置 |
| 未执行受 P0 阻断的工具调用路径 | ✅ 未注册工具、未新增路由、未改 Executor/Registry |
| 未把设计写成已实现 | ✅ §1.4 / §2 明确标注「设计，未注册/未落地」 |
| 未绕过授权 | ✅ 无 `confirm=True`、无票据伪造、无 HTTP 生产入口 |
| 依赖与阻断关系清晰 | ✅ §8 |

**M2-C 判定：PASS（仅交付契约与依赖分析）。**
