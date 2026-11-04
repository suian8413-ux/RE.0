# API 与工具地图

> 基准 commit：`f45e21b` ｜ 全部经实际核对（含契约测试）

## HTTP API（src/server/app.py）

- `/segment`：基础分割
- `/segment-enhanced`：增强分割
- 已知口径分歧 D3：服务端对缺标注强制 `on_missing_anchor="pass"`，与 Agent 管道不同——使用时注意（详见 known_issues.md）

## Agent 工具（src/agent/tools/project_tools.py，ToolRegistry 11 个）

| 工具 | 权限 | 说明 |
|---|---|---|
| list_samples | READ | 列 output/ 病例及牙数/检测结果 |
| get_sample_info | READ | 读 manifest（jaw/mode/detected/teeth/warnings） |
| get_metrics | READ | 读 agent/metrics.json（整体或单牙） |
| get_render_summary | READ | 读 render_summary.json（拼图与问题牙） |
| detect_jaw | READ | 判上/下颌（JawClassifier） |
| explain_fdi | READ | FDI 牙位解释与支持性判断 |
| search_docs | READ | BM25 文档检索（自动重建索引） |
| run_segmentation | SAFE_ACTION（需确认） | SegmentationBackend，jaw=auto |
| render_sample | SAFE_ACTION（需确认） | pyvista 多视图渲染 |
| prepare_report | SAFE_ACTION | 三视图总览+指标报告 |
| export_report | SAFE_ACTION | manifest/metrics/renders 打包 zip |

## MCP 工具（src/agent/mcp_server/server.py，11 个）

- 8 只读：list_project_files / search_project_code / read_project_file / get_file_outline / get_git_status / get_git_diff / read_training_metrics / list_model_checkpoints
- 3 受限执行（readOnlyHint=False）：run_jaw_classifier / prepare_sample_report / export_sample_report
- 安全：路径白名单（metrics.json ≤256KB、.pth 仅元数据）、越界返回 denied

## 查询辅助

- 代码检索（Agent 内）：`src/agent/retrieval/`（search_code/search_symbols/outline，零依赖）
- 生产入口：`scripts/agent_pipeline.py`（REPL/单次/--no-vlm/--adapter）
