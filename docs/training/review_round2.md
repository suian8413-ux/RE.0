# SFT 种子第二轮定向修订记录

日期：2026-10-30  
范围：`data/llm_sft/seeds/seed_v1.jsonl`（50 条）  
未修改：Agent / Router / 工具注册表 / 分割后端 / 模型推理代码；prompt、schema、validator；未安装依赖、未训练。

## 1. 逐条修订

| # | 样本 | 修订 | 依据 |
|---|---|---|---|
| 1 | `proj_0009` | 区分“工具已注册”和“当前 VLM Router 可调用”；`detect_jaw` 明确为已注册但 Router 主动排除，不能直接调用 | `src/agent/vlm/router.py:35-37`、`src/agent/vlm/prompts.py:12-13` |
| 2 | `qa_0015` | “表面纹理和沟壑”改为“表面几何细节和沟壑”；明确 STL 不含纹理贴图、颜色、材质 | `README.md:3-3`、`docs/project_kb/02_pipeline.md:51-53` |
| 3 | `diag_0006` | 删除训练分类器脚本建议；改为显式指定 jaw，或联系维护人员检查权重/部署 | `src/agent/tools/jaw_classifier.py:32-33`、`183-196`；`src/agent/backends/segmentation.py:84-93` |
| 4 | `qa_0012` | 收窄为“当前管线使用 `.obj/.stl/.ply` 表面网格，不是直接处理 DICOM/CBCT 体数据”；不扩大不支持的格式结论 | `docs/project_kb/02_pipeline.md:3-7`、`docs/project_kb/01_architecture.md:3-7` |
| 5 | `diag_0005` | 区分 `output_exists` 消息标记与正式 `error.code`；overwrite 清理清单按源码精确列出 | `src/agent/backends/segmentation.py:140-161`、`src/agent/tools/registry.py:157-160` |
| 6 | `proj_0004`、`diag_0010` | 保留 `.off` 事实描述；审核记录标记“待维护人员决定是否统一 Agent 层与后端输入格式” | `src/agent/tools/project_tools.py:90-90`、`src/agent/backends/segmentation.py:20-20` |
| 7 | `result_0001` | 改写为真正的 `no_teeth` 失败结果；`error.code=tool_error`，消息含 `no_teeth`；不再描述成功结果 | `src/agent/backends/segmentation.py:179-182`、`src/agent/tools/registry.py:157-160` |
| 8 | `tool_0009` | 核实 `prepare_report` 通过 `--overview-only` 生成三视图总览 + metrics/render_summary，不生成每颗牙多视图；用户表达改为“三视图总览和指标报告” | `src/agent/tools/project_tools.py:163-168`、`435-461`；`src/agent/tools/render.py:365-402`、`430-461` |
| 9 | `qa_0009` | 将“最大边界环=牙颈缘”收窄为“通常对应主要开放边界，文档口径称牙颈缘”；要求专业复核 | `docs/project_kb/05_limitations.md:3-10`、`docs/project_kb/02_pipeline.md:51-53` |

## 2. split_group 调整

| split_group | 样本 | 原因 |
|---|---|---|
| `doc:04_fdi:quadrants` | `qa_0002`、`qa_0006` | 同一 FDI 象限知识点 |
| `code:input_formats` | `proj_0004`、`diag_0010`、`err_0004` | 同一 Agent/后端输入格式与后缀校验知识点 |
| `code:jaw_auto:threshold` | `proj_0006`、`diag_0002` | 同一自动判颌阈值/低置信度知识点 |
| `code:segmentation_mode:no_annotation` | `proj_0005`、`proj_0010`、`qa_0013`、`diag_0003`、`diag_0009` | mode、no_annotation、no_cut、切冠标注同一知识/故障族 |
| `doc:05_limitations:open_shell_boundary` | `qa_0001`、`qa_0009` | 同一开放壳/边界环知识点 |
| `tool_result:input_not_found` | `err_0002`、`diag_0004` | 同一输入文件不存在故障 |
| `doc:04_fdi:wisdom` | `proj_0002`、`qa_0008` | 保留原有同组关系 |

额外合并了 `qa_0013`、`diag_0003` 到 mode/no_annotation 组，合并 `err_0004` 到输入格式组，合并 `diag_0004`/`err_0002` 到 input_not_found 组，避免相似知识点跨 split。

## 3. 校验记录

- 总样本数：50；ID 唯一；五类数量保持 15/10/10/10/5。
- 所有样本 `human_reviewed=false`，未冒充人工审核。
- `source_refs` 文件存在，行号范围均在文件内。
- 10 个 tool_call 的工具名均在 Router 允许列表；`detect_jaw` 未用于 tool_call。
- `result_0001` 工具结果解析为 `ok=false`、`error.code=tool_error`，assistant 未声称成功。
- validator：`errors=0`；`warnings=50`，全部为 `human_reviewed=false`。

## 4. 仍需人工确认

1. **qa_0009**：最大边界环是否在所有导出结果中都等同牙颈缘，需要懂牙齿网格处理的人员复核。
2. **proj_0004 / diag_0010**：`.off` 在 Agent 层与后端支持不一致，待项目维护人员决定是否统一。
3. **qa_0015**：README 仍写“表面纹理”，与 STL 语义不一致；是否统一 README 措辞待维护人员确认。
4. **diag_0005**：`output_exists` 是错误消息标记，工具层可能返回 `tool_error`；需确认话术是否清楚。
5. **tool_0009**：`prepare_report` 只生成三视图总览 + 指标，不生成每颗牙多视图；需确认用户预期。
6. **result_0001**：`no_teeth` 是构造的工具结果，不是真实运行日志；`no_teeth` 只是消息标记，正式 code 是 `tool_error`。
7. **detect_jaw**：已注册但当前 Router 排除；若必须训练该工具的调用，需要单独设计数据或调整 Router（本轮不允许）。
8. **make_seed_sft_v2.py**：是 15→50 的历史扩容脚本，不包含本轮修订；不要用它覆盖当前 50 条。

## 5. 修改文件

- `data/llm_sft/seeds/seed_v1.jsonl`
- `docs/training/review_round2.md`（本文件）

未修改核心业务代码、prompt、schema、validator 和旧的 `scripts/make_seed_sft.py`。
