# C005-03 Agent 分割工具集成设计

**批次**：`V5-BATCH-20260707-005`｜**任务**：C005（指令 §六-7）
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**要求**：Agent 调分割**必须**经 `RE0ToolAdapter → Tool Registry → TaskService`，不得直调业务函数
**本批次**：只设计，**未改任何代码**

---

## 1. 真实调用链（现状，逐跳行号）

```
Agent 意图 "把下颌分割出来"
  │
  ▼ V5Agent（agent_core.py）
  ├─ create_task(plan)            → TaskService.create_task（service.py:434）→ status=CREATED
  │                                  task_id = task_{YYYYmmdd_HHMMSS}_{uuid8}（:437-438）
  ▼
PlanStep.action = "segmentation.run"（V5 别名）
  │
  ▼ V5Executor.execute（executor_v5.py）
  │  ⚠ 现存缺陷：task_id=plan.plan_id（:108）+ confirm=True 硬编码（:109）
  ▼
UnifiedToolService.call(ToolCallRequest)     （unified.py:88）
  │  _ALIASES["segmentation.run"] = ("run_segmentation", None)（:74）
  ▼
ToolExecutor.execute_v5(request)             （executor.py:131）
  │  arguments_model.model_validate（:95）
  │  requires_confirmation and not confirm → CONFIRMATION_REQUIRED（:98-101）
  │  call_with_timeout(handler, parsed, 900.0)（:104-106）
  ▼
ProjectToolbox._run_segmentation(args)       （project_tools.py:179-186 handler）
  │  _validate_input_path（:180）
  │  output_dir 必须 is_relative_to(output_root)（:184-188）否则 ToolExecutionError
  ▼
SegmentationBackend().run(SegmentationRequest)  （backends/segmentation.py:76）
  │  写 output/<case>/ + manifest.json 原子替换（:240-251）
  ▼
predict_single(...)                           （segmentation.py:179 → predictor.py）
  │  ⚠ 受保护文件，零改动
  ▼
产物：tooth_<fdi>.glb / tooth_<fdi>.stl + manifest.json
```

## 2. 契约要求的调用链（目标态，在 A005 契约下）

```
V5Agent
  ▼
RE0ToolAdapter.call(AdapterRequest{
    tool_id: "segmentation.run",
    operation_id: "{graph_thread_id}:{step_id}",   ← A005-03
    task_id: <真实 task_id>,                        ← 修正 executor_v5:108 漂移
    step_id, graph_thread_id,
    arguments: {input_path, jaw, mode, output_dir, overwrite},
    confirm: <用户真实确认>,                        ← 去掉硬编码 True
    confirmation_token: <A005-05 协议>
  })
  │ ① 幂等查账 → 命中则直接返回
  │ ② 权限预检：segmentation.run = L1（SAFE_ACTION + requires_confirmation）
  │ ③ 令牌校验（A005-05 §2.4 六项）
  ▼
UnifiedToolService.call（不变）
  ▼
ToolExecutor.execute_v5（不变）
  ▼
run_segmentation → SegmentationBackend → predict_single（不变）
  ▼
AdapterResult{
    success, result(=SegmentationResult dict), error, retryable,
    operation_id, duration_ms(≈任务耗时), artifact_refs=[manifest_path, output_dir],
    warnings, audit_id, tool_status, duplicate_suppressed
  }
  ▼
V5Agent 写 TaskService：
    record_event(task_id, "step_succeeded"/"step_failed", step_id=..., detail=...)
    update_task_plan(task_id, plan_v2)
```

**三条变更点（全部需 R3）**：
1. `executor_v5.py:108` `task_id` 由 `plan.plan_id` 改为真实 `task_id`
2. `executor_v5.py:109` `confirm` 由硬编码 `True` 改为显式用户确认结果
3. 新增 Adapter 层（含幂等台账、令牌校验、audit_logger 注入）

## 3. 参数契约核对（`RunSegmentationArgs` vs 真实需求）

| 参数 | 类型 | 必需 | 默认 | 真实作用 | C 线备注 |
|---|---|---|---|---|---|
| `input_path` | `str` | ✅ | — | 输入网格路径；`_validate_input_path` 校验 | 必须是**服务器可访问路径**，非上传临时文件 → V5 需先把上传文件落到 `data/processed/agent_uploads/` 再传路径 |
| `jaw` | `Literal["lower","upper","auto"]` | ❌ | **`"auto"`** | 颌位；`auto` 触发 `AutoJawConfidenceError` 门禁 | **默认即 auto** → 置信度不足会失败；**不是 400 语义，见 §5** |
| `mode` | `Literal["auto","cut","no_cut"]` | ❌ | **`"auto"`** | 切割模式 | 快速路径**无此参数** → 两模式差异根源 |
| `output_dir` | `str\|None` | ❌ | `None` | 指定输出；必须 `is_relative_to(output_root)` | 越界 → `ToolExecutionError("invalid_output_dir")` |
| `overwrite` | `bool` | ❌ | `False` | 覆盖既有产物 | **危险**：会覆盖同病例历史产物 → 契约层应归 L2（需确认） |

## 4. 关键业务语义（不得改变）

| # | 语义 | 代码依据 | 契约要求 |
|---|---|---|---|
| 1 | FDI 支持范围 11–17/21–27/31–37/41–47 | manifest 实测 `fdi_ids=[31,…,47]` | Adapter 与 UI **不得**推断 18/28/38/48 |
| 2 | 未检出 ≠ 临床缺失 | `warnings=['no_annotation']`；`detected=None` | UI 必须显示「未检出」，不得写「缺失」 |
| 3 | `mode=no_cut` 时候选域不切割 | `CutMeta.applied` | 展示层需区分「切割域」与「牙冠域」 |
| 4 | 自动判颌置信度不足 → 明确失败 | `AutoJawConfidenceError`（`segmentation.py:35-41`） | 映射为 `INVALID_ARGUMENT` 或专用码，**不得**报 `TOOL_EXECUTION_FAILED` |
| 5 | 无同名标注时 `on_missing_anchor` 行为 | 快速 `pass`；后端默认 | 两条路径语义不同，**不得统一** |
| 6 | 产物原子写入 | `manifest.json.tmp` + `os.replace`（`:241-251`） | Adapter 不得假设 manifest 半成品 |

## 5. 错误映射（业务 → `V5_ERROR_CODES`）

| 真实异常/状态 | 现状映射（实测） | 契约建议 | 是否已有码 |
|---|---|---|---|
| `ToolExecutionError("invalid_output_dir")` | `TOOL_EXECUTION_FAILED`（`executor.py:112-114`） | `INVALID_ARGUMENT` | ✅ |
| **`AutoJawConfidenceError`** | ⚠ **未被 `project_tools.py` 捕获**（Grep 零命中）→ 落入 `executor.py:121-124` 通用 `except Exception` → **`TOOL_EXECUTION_FAILED` + `message="AutoJawConfidenceError: ..."`** | `INVALID_ARGUMENT` + `detail.reason=AUTO_JAW_LOW_CONFIDENCE` | ✅（码已有，映射需改） |
| `MissingCrownAnchorError` | 快速路径 400 `reason=no_annotation`（`app.py:857-859`） | `ARTIFACT_MISSING`（语义更准） | ❌ 需 D-03 |
| `CrownInputError` | 快速 422 `reason=cut_failed`（`:861-863`） | `INVALID_ARGUMENT` + `reason=CUT_FAILED` | ✅ |
| 「未检测到任何牙齿」 | 快速 400 `code=1`（`:830-834`） | `RESULT_INVALID` | ✅（语义勉强） |
| 超时 900s | `TOOL_TIMEOUT`（`executor.py:109-111`） | 同 | ✅ |
| 产物缺失（manifest 未生成但 status=success） | **无检测** | `ARTIFACT_MISSING` | ❌ 需 D-03 |

> **重要发现 `B005-R14`**：`AutoJawConfidenceError` 是**业务语义明确的失败**（判颌置信度不足），却因未被捕获而降级为 `TOOL_EXECUTION_FAILED`，前端/Agent 会把它当「系统故障」而非「需要用户手选颌位」。**修复需 R3（在 `_run_segmentation` 内 try/except 转 `ToolExecutionError("auto_jaw_low_confidence")`）。**

## 6. 集成前置条件（全部未满足）

| # | 条件 | 状态 |
|---|---|---|
| 1 | Adapter 契约冻结（`A005-07` F-01~F-12） | ⚠ 待用户冻结 |
| 2 | `D-04` 批准（修正 `task_id`/`confirm`） | ⚠ 待裁定 |
| 3 | `D-06` 批准（令牌校验） | ⚠ 待裁定 |
| 4 | 3D 共享模块（展示产物） | ❌ 未实现 |
| 5 | 产物列表 API（前端取 `manifest`/`tooth_*`） | ❌ 未实现 |
| 6 | 真实分割执行授权（R3 + GPU/权重） | ❌ 未授权 |
| 7 | 幂等台账生产实现 | ❌ 未实现 |

**→ Agent 分割集成**当前不可实施**。设计到此为止。**

## 7. 本批次动作

| 项 | 状态 |
|---|---|
| 代码修改 | **零** |
| 真实分割调用 | **零** |
| 产物生成 | **零** |
| `predictor.py` / `teeth_viewer_web.html` | **零改动** |
