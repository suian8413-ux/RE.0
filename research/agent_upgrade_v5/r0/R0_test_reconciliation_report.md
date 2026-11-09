# R0 测试统计对账报告

**复核时间**：2026-11-06 10:51（worktree `D:/RE.0_v5_phase1_2` @ `cfdd114`，逐文件独立执行）

---

## 一、精确计数（本次实测为准）

| 指标 | 上一轮报告 | 本次实测 | 判定 |
|---|---|---|---|
| 测试文件总数 | "31 个"（前后矛盾） | **36 个**（34 基线 + 2 新增） | ❌ 上轮计数错误，已修正 |
| 通过文件 | "29 个" | **30 个** | ❌ 上轮计数误差，已修正 |
| 失败文件 | 6 个 | **6 个**（文件名单完全一致） | ✅ |
| 通过用例总数 | 未报告 | **330**（30 个通过文件用例之和） | 补充 |

误差来源说明：上一轮全量回归循环排除了当时新增的 `test_tool_executor_v5.py`，实际参与循环 34 个文件（28 过 + 6 败）；报告却写"29 通过 + 6 失败"并引用"31 个文件"，两个数字均不准确。本次 R0 以逐文件实测为准，**该统计误差不影响任何阶段结论**（6 个失败文件的判定与处理均正确），登记 P2 报告质量问题。

## 二、36 文件逐文件结果

**通过（30 文件，330 用例）**：test_agent_chat 19、test_agent_metrics 6、test_agent_rag 4、test_agent_router 29、test_agent_tools 2、test_assistant_identity 18、test_auto_jaw_backend 4、test_crown_input 5、test_curvature_channel 5、test_dataset_flip 3、test_fill_label_holes 4、test_jaw_classifier 6、test_jaw_interface 5、test_label_nearest 6、test_mcp_server 29、test_mcp_status 9、test_postprocess_distance 4、test_postprocess_keep_largest 2、test_project_retrieval 7、test_propagation 12、test_split_export 7、test_tool_executor_v5 **27**、test_v42_upload 15、test_v431_execution 18、test_v431_recovery 13、test_v5_agent_core **10**、test_vlm_backend 38、test_vlm_evaluator 9、test_vlm_router 11、test_voxelizer_remap 3。

**失败（6 文件，与上轮完全一致）**：test_agent_skills、test_intent_routing、test_qc_module、test_router_safety、test_task_planner、test_task_store。

## 三、六个失败文件的环境依赖性复核

此前已建立的证据（本次复核确认有效）：

1. **纯净基线复现**：六个文件在 `9eda6dc` 纯净检出（无运行时资产）中失败输出逐字一致 → 与 V5 改动无关；
2. **主工作区全过**：六个文件在主工作区（有 `output/` 运行时资产）运行全部通过；
3. **本次 R0 复跑**：在 worktree 再次复现同样 6 个失败（失败输出与基线一致），且 worktree 本地 `output/` 落盘证明写入被隔离在 worktree 内。

**结论：六个失败均为环境依赖型预存问题（测试依赖 `output/` 运行时资产），不属于 V5 改动引入的回归。零回归结论维持成立。**

## 四、V5 新增测试

- `test_tool_executor_v5.py`：27/27（协议/执行器/权限/超时/审计/统一服务映射）。
- `test_v5_agent_core.py`：10/10（12 项验收场景中 10 项可自动化场景）。

## 五、登记问题

- P2-TEST-01：上轮测试统计计数错误（29/31 vs 实际 28→34 或 30/36）。已在本报告修正。预防措施：后续阶段报告的统计数字一律由脚本输出直接粘贴，禁止手写汇总。
