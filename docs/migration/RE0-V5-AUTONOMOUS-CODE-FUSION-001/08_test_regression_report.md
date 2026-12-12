# 08 测试回归报告

## 基线核实

先在 imaging 原始树跑同一批测试确定基线，再在融合树判定「回归 vs 继承」
——所有失败先对照基线归类，不允许把继承失败谎报为全绿。

## 最终回归矩阵（融合树，全部重新执行）

| 套件 | 结果 |
|---|---|
| tests/ 40 套（agent_core/executor/store/skills/router/character 全系…） | 全绿（下述 2 项诚实 SKIP） |
| test_v5_agent_core（含新增终态拒绝测试） | 11/11 |
| test_tool_executor_v5（门禁矩阵） | 27/27 |
| test_agent_skills（含裸 confirm=True 负向断言） | 117 项 + 1 SKIP（无训练集） |
| test_agent_router（CLI 回调票据链） | 29 项 |
| test_char_full_chain（统一 API 移植版） | 24/24 |
| test_character_workspace_api | 19/19 |
| test_ui_credential_flow.mjs（静态守卫，按统一语义移植） | 12/12 |
| A1 迁移链 / A2 / A3 / A5 / 故障注入 / B1 / D1 / E1 / M5-A | PASS |
| A4 启动恢复 | 155/155 |
| M5-B 功能完整性 | 36/36 |
| M5-C 安全验收 | 24/24 |
| m3_security（HTTP 回归+旁路审查 T7） | 7/7 |
| G3 真实推理链路 | 41/41 |
| truth_e2e 全用户流（×3 次） | SEGMENTATION_COMPLETED ×3 |
| v431 执行链路 | 18/18 |

## 数据基线类失败（非回归，已用样本复制消解）

隔离树最初缺 gitignored 真实样本导致 5 项失败（task_store/task_planner/
qc_module/router_safety/intent_routing）+ m5c 真实样本组 + m5ab 夹具。
判定依据：相关代码文件（router/planner/taskstore/qc）与 imaging HEAD
**零 diff** → 差异必然来自数据。复制 imaging 树测试样本后全部转绿。
m2_isolated T8 同类（适配层编排需真实样本形态）。

## 测试自身修正（不自欺）

- test_char_full_chain：main 旧 API（token/invalidate_plan/单确认链/
  confirmation_invalid）→ 统一 API 移植；collect mock 按「0 产物=失败」
  评估契约修正。
- test_ui_credential_flow：main 实现形态守卫 → 统一语义守卫（强度不降，
  新增 C3b/C7b/C9b）。
- test_agent_skills：新增「裸 confirm=True 无票据 → needs_confirmation」
  负向断言（E3 收口回归防线）。
- test_v5_agent_core：新增终态任务凭据拒绝测试。
- model-training 数据断言：无数据环境诚实 SKIP（非跳过失败）。

## 唯一遗留失败

- test_intent_routing F04：「我们最新训练模型的准确率是多少」被判 blocked
  （imaging 基线同样失败）——训练相关权限规则过宽，fail-closed 方向安全，
  登记 K-I01（见 12）。

结论：**回归 PASS**（1 项继承缺陷登记在案）。
