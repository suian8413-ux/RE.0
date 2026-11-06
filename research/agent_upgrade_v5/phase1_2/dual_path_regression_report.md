# Phase 1.2-E：VLM/Rule 双链路回归报告（dual_path_regression_report.md）

| 项 | 内容 |
|---|---|
| 执行时间 | 2026-11-06 10:10~10:20（UTC+8） |
| 环境 | worktree `D:/RE.0_v5_phase1_2` @ `2db0d51`（Python 3.13 venv，无服务运行） |
| 基线方法 | 纯净基线对照：同 commit `9eda6dc` 检出临时 worktree 跑同批测试，逐项比对 |

## 1. 双链路核心回归（全部通过）

| 测试 | 结果 | 说明 |
|---|---|---|
| tests/test_vlm_router.py | **11/11 PASS** | VLM 工具选择链路（消费冻结的 specs()） |
| tests/test_vlm_backend.py | **38/38 PASS** | VLM 后端契约 |
| tests/test_vlm_evaluator.py | **9/9 PASS** | VLM 结果评估 |
| tests/test_agent_chat.py | **19/19 PASS** | Rule 模式 + VLM 模式（FakeVLMRouter），含记忆文件/确认/身份路由 |
| tests/test_agent_router.py | **29 项 PASS** | AgentRouter 主链路（registry.call 消费方） |
| tests/test_v431_execution.py | **18 项 PASS** | V4.3.1 执行链路保护性回归 |
| tests/test_v431_recovery.py | **13 项 PASS** | 重启恢复 |
| tests/test_mcp_server.py | **29 项 PASS** | MCP 消费方 |
| tests/test_task_planner.py | 11 项 PASS* | *在主工作区通过（见 §2） |
| tests/test_tool_executor_v5.py（新增） | **27/27 PASS** | specs() 冻结断言 / envelope 兼容 / 映射 |

## 2. 全量回归与零回归判定

31 个既有测试文件 + 1 个新增文件。判定方法：worktree（含改动）vs 纯净基线（9eda6dc）对照。

- **29 个文件：改动前后结果一致且通过**（含全部双链路/执行/恢复/MCP/上传）。
- **6 个文件**（test_agent_skills / test_intent_routing / test_qc_module / test_router_safety / test_task_planner / test_task_store）在纯净基线上**逐字复现相同失败**——为 `9eda6dc` 环境依赖型预存问题（fresh checkout 缺运行时资产）；在主工作区（具备 output/ 资产）**全部通过**（test_agent_skills 122 项 / test_task_planner 11 项 / test_qc_module 14 项 / test_intent_routing 17 项 / test_router_safety 14 项 / test_task_store 10 项）。
- **改动引入的回归数 = 0**。

## 3. 过程事件（P1，已修复并留证）

主工作区运行 test_task_planner 时，其文档化的 `root_dir=ROOT` 行为向生产 `output/agent/tasks.jsonl` 追加了 2 条合成测试记录（10:18:37/10:18:46）。处置：
1. 验证原始 66 条记录完好（状态分布 13/41/12、ID 范围与 Phase 1.1 盘点一致）；
2. 备份至 `phase1_1/snapshots/tasks_jsonl_backup_incident_20261106.jsonl`；
3. 精确移除末尾 2 条，恢复后文件大小 **48167 B 与 Phase 1.1 登记值完全一致**（决定性验证）；
4. 流程修正：ROOT 依赖型测试今后仅在具备隔离的根目录环境运行，不得在主工作区直接执行。

## 4. 真实分割回归状态

本阶段未执行真实 GPU 分割（无隔离运行时授权样本环境；以 Mock 冒充被禁止）。分割保护以以下证据替代并登记缺口：
- `run_segmentation` 工具定义/确认门禁/900s 超时/输出约束零改动（代码比对）；
- `test_v431_execution` / `test_agent_tools` / `test_auto_jaw_backend` 覆盖分割链路装配与 QC；
- TD-17 白名单修正经 7 入口实测确认行为等价。
→ 登记 UNVERIFIED：真实分割端到端回归（转入 Phase 2/6 验收，与既有 V4 B 类风险合并跟踪）。
