# Phase 1.2-B：真实工具入口映射（tool_capability_mapping.md）

| 项 | 内容 |
|---|---|
| 基线 | worktree `feature/v5-phase1.2-tool-system` @ main `9eda6dc` |
| 核验方式 | 代码定位 + 合成注册表路由测试（tests/test_tool_executor_v5.py 27/27）+ 全量回归 |

## 1. V4 现有 14 工具清单（TD-19 实测核验）

`list_samples / get_sample_info / get_metrics / get_render_summary / detect_jaw / check_mesh / explain_fdi / search_docs / run_quality_control / query_task_history / run_segmentation / render_sample / prepare_report / export_report`
（注册点 `project_tools.py:136-203`；数量断言防漂移 `tests/test_tool_executor_v5.py::test_td19_tool_count_is_14`）

## 2. V5 八工具映射表

| V5 tool_id | 真实入口 | 证据 | 适配方式 | 能力状态 |
|---|---|---|---|---|
| capability.list | `UnifiedToolService._capability_list` ← `ToolRegistry.capability_report()` | registry.py 新增方法 | side registry 注册真实 ToolSpec，走同一执行器语义 | AVAILABLE |
| model.inspect | `get_sample_info`（复合：可选 `check_mesh`） | project_tools.py:139/158 | 参数适配 `ModelInspectArgs(sample_id, include_mesh_check)`，mesh 结果并入 data | AVAILABLE |
| jaw.classify | `detect_jaw` | project_tools.py:148 | 直接别名（参数透传底层校验） | AVAILABLE |
| segmentation.run | `run_segmentation` | project_tools.py:184（SAFE_ACTION，confirm 门禁，timeout 900s） | 直接别名 | AVAILABLE（分割回归门禁见 §4） |
| segmentation.qc | `run_quality_control` | project_tools.py:172 | 直接别名 | AVAILABLE |
| model.export | `export_report` | project_tools.py:198 | 直接别名 | AVAILABLE |
| artifact.inspect | `get_sample_info` | project_tools.py:139（manifest/tooth_count/has_metrics/has_renders/存在性警告） | 直接别名 | AVAILABLE |
| project.search | `search_docs` | project_tools.py:161（BM25 检索真实实现） | 直接别名；**修正 v1.0 误判，不登记 NOT_IMPLEMENTED** | AVAILABLE |

适配层实现：`src/agent/tools/unified.py`（别名全部经 `ToolExecutor.execute_v5` → 既有 `registry.call` 内核，统一校验/超时/审计；结果 `tool_id` 保持 V5 别名标识）。

## 3. TD-17 处理结果

实测 7 处格式白名单（upload.py:20、project_tools.py:101、skills/jaw_classification:8、skills/segmentation_workflow:14、vlm/router.py:47、/segment app.py:786、/segment-enhanced app.py:897）均为 `{.obj,.stl,.ply}`，唯一不一致为 backend `segmentation.py:20` 多出 `.off`。`.off` 无法通过任何真实入口到达 backend（工具层 `_validate_input_path` 与 HTTP 旁路均先拒绝），属不可达死配置。**修正：backend 白名单统一为三格式**（带注释说明），断言固化于测试。

## 4. 分割保护契约（硬门禁）

- `predict_single` / `SegmentationBackend` / 产物规则 / QC / manifest / 确认机制：本阶段**零改动**（backend 仅白名单一行+注释）。
- `run_segmentation` 的 SAFE_ACTION 确认门禁、900s 超时、输出目录约束全部保持。
- 真实分割回归：Phase 1.2-D/E 集成验证项；若无法执行真实分割（无模型/无授权样本），按授权书标记 UNVERIFIED，不以 Mock 冒充。

## 5. TD-19 处理结果

`capabilities/registry.py` 注释"当前 13 个"已修正为如实描述，并以 `test_td19_tool_count_is_14` 断言注册数量防漂移；同步核实无重复注册、无未注册暴露（14 ToolSpec ↔ registry.names() 14）。
