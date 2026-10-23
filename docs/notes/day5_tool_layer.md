# Day 5：Agent 工具层

日期：2026-10-23

## 目标

让 Agent/VLM 通过受控工具操作 RE.0：列病例、查结果、跑分割、渲染、导出报告。
不接 VLM；先把 Tool Registry 和权限/审计建好。

## 新增文件

- `src/agent/tools/registry.py`
  - `ToolRegistry` / `ToolSpec` / `ToolResult`
  - `PermissionLevel`：READ / SAFE_ACTION / DANGEROUS
  - 参数 Pydantic 校验、异常包装、确认门禁、审计 ID
- `src/agent/tools/project_tools.py`
  - `ProjectToolbox` / `build_registry`
  - 10 个 MVP 工具
- `src/agent/io/audit.py`
  - JSONL 审计：`output/_agent/audit.jsonl`
- `tests/test_agent_tools.py`
  - 注册表、读工具、路径穿越、确认门禁、导出、审计

## 工具清单

### READ

| 工具 | 说明 |
|---|---|
| `list_samples(limit, offset)` | 列出 `output/` 病例、牙数、manifest/metrics/renders 状态 |
| `get_sample_info(sample_id)` | 读 manifest：jaw/mode/detected/teeth/warnings |
| `get_metrics(sample_id, tooth_id?)` | 读 `agent/metrics.json` |
| `get_render_summary(sample_id)` | 读 `agent/render_summary.json` |
| `detect_jaw(input_path)` | 判颌分类器，返回 jaw/confidence/probabilities |
| `explain_fdi(tooth_id)` | FDI 象限/牙名/是否被当前模型覆盖 |
| `search_docs(query, top_k)` | 关键词检索 README/docs；Day 6 换 embedding |

### SAFE_ACTION

| 工具 | 确认 | 说明 |
|---|---|---|
| `run_segmentation(input_path, jaw, mode, output_dir, overwrite)` | 是 | 调 `SegmentationBackend` |
| `render_sample(sample_id, force, size)` | 是 | subprocess 调 `src.agent.tools.render` |
| `export_report(sample_id, include_renders)` | 否 | zip 打包 manifest/metrics/renders |

### DANGEROUS（不注册）

`delete_sample`、`clean_output`、`retrain`、`change_config`、`run_shell`、
`write_arbitrary_file`。`ToolRegistry` 默认拒绝注册 DANGEROUS。

## CLI

```bat
python -m src.agent.cli tools
python -m src.agent.cli call list_samples --args "{\"limit\":5}"
python -m src.agent.cli call get_sample_info --args "{\"sample_id\":\"01343APK_upper\"}"
python -m src.agent.cli call get_metrics --args "{\"sample_id\":\"01343APK_upper\",\"tooth_id\":16}"
python -m src.agent.cli call explain_fdi --args "{\"tooth_id\":18}"
python -m src.agent.cli call run_segmentation --confirm --args "{\"input_path\":\"...\",\"jaw\":\"auto\"}"
python -m src.agent.cli call render_sample --confirm --args "{\"sample_id\":\"...\"}"
python -m src.agent.cli call export_report --args "{\"sample_id\":\"...\"}"
```

退出码：

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 2 | `--args` 非法 JSON |
| 7 | SAFE_ACTION 未确认 |
| 1 | 工具返回错误（看 `error.code`） |

## 端到端验证

用 `01343APK_upper.obj` 通过工具层跑：

1. `run_segmentation --jaw auto`：判 upper（0.9986），mode=cut，13 颗牙；
2. `render_sample --size 256`：生成 13 颗牙的 beauty/diag 拼图；
3. `get_metrics --tooth_id 16`：返回 FDI 16 指标；
4. `get_render_summary`：返回 collages；
5. `export_report`：生成 zip。

审计日志示例：

```json
{"tool":"run_segmentation","permission":"SAFE_ACTION","ok":true,...}
{"tool":"render_sample","permission":"SAFE_ACTION","ok":true,...}
```

## 环境

- 读工具、`run_segmentation`：项目 `.venv`（torch）；
- `render_sample`：默认 `D:\RE.0_agent\.venv\Scripts\python.exe`（pyvista）；
  可用 `RE0_AGENT_PYTHON` 覆盖；
- 审计与报告：`output/` 已 gitignore。

## 已知限制

- `list_samples` 只扫 `output/` 顶层；`output/_auto_test/upper` 这类嵌套测试目录不会列出。
- 旧病例没有 `manifest.json`，`get_sample_info` 会返回 `manifest_missing`，jaw/mode 为 null。
- `search_docs` 是关键词检索，不是 embedding RAG；Day 6 替换。
- `render_sample` 默认复用已有 `render_summary.json`；需要重跑加 `force=True`。
- `export_report` 默认包含 renders；渲染图多时 zip 较大。

## 测试

```text
tests/test_agent_tools.py  2/2 passed
tests/test_jaw_classifier.py 6/6 passed
tests/test_auto_jaw_backend.py 4/4 passed
tests/test_agent_metrics.py 6/6 passed
```

## 下一步

Day 6：项目知识库 + RAG（替换 `search_docs` 的关键词检索）。
