# INTRAORAL_SEGMENTATION_REGRESSION_REPORT.md — 回归报告

## 1. 适配层回归(工作树 D:\RE.0_seg_adapter)

| 测试 | 结果 |
|---|---|
| tests/test_model_priority.py(改写守卫) | **19/19** |
| tests/test_seg_adapter.py(新增行为回归) | **9/9** |
| legacy 链路:agent_tools/auto_jaw_backend/jaw_interface/crown_input/propagation/split_export/fill_label_holes/postprocess_*/voxelizer_remap/dataset_flip/label_nearest/curvature_channel | 全绿 |
| 缺牙系:missing_engine 18/missing_pipeline 12/missing_annotations 11/mesh_evidence 7 | 全绿 |
| 执行链:tool_executor_v5 27/v431_execution 18/v431_recovery 13/v5_agent_core 11/taskstore 词表 17 | 全绿 |
| 其他:agent_chat 19/agent_skills 117/agent_router 29/mcp 29/vlm_router 11/vlm_evaluator 9/vlm_backend 38/identity 18/case_context 11/v42_upload 15/project_retrieval 7/jaw_classifier 6/agent_metrics 6/agent_rag 4 | 全绿 |

**失败清单(经 HEAD 版文件替换法实证为 HEAD 既有,非适配层引入)**:qc_module、task_store、task_planner、intent_routing、router_safety、v5_brain_engine、central_intel_tools——共性=依赖其他 AI 未提交的修复或 output/ 运行时数据(gitignore,新工作树天然没有)。这些测试在主树(含未提交修复)下通过。

## 2. 基准回归(候选实测)

| 套件 | 结果 |
|---|---|
| pointops shim 单元测试 | 全绿(kNN 排序/批次隔离、ball 命中、FPS 计数、stratified 全对+自环、CRPE 形状) |
| RE.0 基线 152 次(cut 76+nocut 76) | **0 失败**;逐例 JSON+汇总在 results/baseline/ |
| TIN 冒烟 | forward 通过(2 例,~57s/颌);语义输出未达成(见 MODEL_SELECTION §2) |

## 3. 待生产切换后必跑(已设计未执行)

完整回归矩阵(STL/PLY/OBJ 输入×上下颌×全弓/部分弓/缺牙×FDI×QC×缺牙接口×导出×结果包×历史×异常×版本追踪)已在任务书 §八 列出;影子对比脚本(新旧模型同病例双跑+diff 报告)为适配层自然延伸,候选准入后 1-2 天可交付。
