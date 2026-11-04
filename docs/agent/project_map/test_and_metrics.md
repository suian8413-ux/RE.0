# 测试与指标地图

> 基准 commit：`f45e21b` ｜ 由 tests/ 真实清单核对（2026-11-05）

## 测试套件（25 个文件，逐文件运行，独立 main() 入口）

```bash
# 全量回归（RE.0 venv）
for t in tests/test_*.py; do D:/RE.0/.venv/Scripts/python.exe "$t"; done
```

| 分组 | 文件 |
|---|---|
| Agent 工具/聊天/指标/RAG | test_agent_tools, test_agent_chat, test_agent_metrics, test_agent_rag |
| Router/Skills/MCP | test_agent_router(29项), test_agent_skills(122项), test_mcp_server(29项) |
| 路由安全（V3.0 新增） | test_router_safety(14项) |
| 项目检索 | test_project_retrieval(7组) |
| VLM 后端/评估/路由 | test_vlm_backend(38项), test_vlm_evaluator, test_vlm_router |
| 分割/预处理/数据 | test_auto_jaw_backend, test_crown_input, test_curvature_channel, test_dataset_flip, test_fill_label_holes, test_jaw_classifier, test_jaw_interface, test_label_nearest, test_propagation, test_split_export, test_postprocess_distance, test_postprocess_keep_largest, test_voxelizer_remap |

## 助手能力指标（evals/）

- 50 题金标测试集：`evals/baseline/testset.json`（事实/工具/证据三指标）
- 六配置对照：A 37.91 → B1 48.33 → C 75 → **C2 90（生产）**；B4 57.5（不上生产）
- V3.0 新维度 16 题：`evals/v3_audit/testset_v3.json`
- 运行器：`run_baseline.py`（--adapter/--rag/--tag）、`run_audit.py`

## 已知口径噪声（评测器）

- forbid 子串误伤（"不是 CBCT"含"是 CBCT"）；同义低报（"不会"≠"默认"）；字面变体（1–14 vs 1-14）。
