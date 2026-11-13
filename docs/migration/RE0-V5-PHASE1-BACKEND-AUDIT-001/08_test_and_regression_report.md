# 08 测试与回归报告（Phase 5，2026-11-09 审计复跑）

## 三类区分（任务书 §八）

- **测试通过**：下表全部套件。
- **真实业务通过**：truth_e2e 全用户流（今日 SEGMENTATION_COMPLETED +
  昨日 ×5）；G3 真实推理 41 项；浏览器 12 项操作（昨日）。
- **医学质量**：**NOT_VERIFIED**（无专业医学评价，不随工程绿灯改变）。

## 复跑矩阵（全部当日重跑）

| 套件 | 结果 |
|---|---|
| test_v5_agent_core（含终态拒绝） | 11/11 |
| test_tool_executor_v5（门禁矩阵） | 27/27 |
| test_char_full_chain | 24/24 |
| test_character_workspace_api | 19/19 |
| test_agent_skills | 117 项 |
| test_agent_router | 29 项 |
| A1 迁移链 | 116/116 |
| A3 reconcile | 73/73 |
| A4 启动恢复 | 155/155 |
| A5 路径安全 | 85/85（2 SKIP 登记项） |
| 故障注入 | 77/77 |
| M5-B 功能完整性 | 36/36（2 NOT_TESTED 同前） |
| M5-C 安全验收 | 24/24 |
| B1 产物 API | 83/83 |
| m3_security（含旁路审查） | 7/7 |
| m2_isolated（合成样本重建后） | 8/8 |
| test_ui_credential_flow | 12/12 |
| 新增对抗探针 T1-T7 | 7/7（见 04） |
| 真实链路 truth_e2e | SEGMENTATION_COMPLETED（今日） |

## 失败测试基线对照（禁止删测试/加 SKIP 制造全绿——遵守）

- 本轮复跑**零失败**。
- 唯一历史失败：test_intent_routing F04（训练问句被过宽拦截）——
  imaging 基线同样失败（继承项），代码路径与融合无关，登记 K-I01/R-04；
  未删除、未加 SKIP，原样保留失败。
- 2 项 SKIP 均有环境理由（Windows symlink 特权），非制造全绿。

## 测试数据缺失消解记录（审计期间的合法夹具操作）

- m2_isolated 合成样本缺失 → 用官方 make_samples.py 重建（非患者数据）
  → 8/8。属「不影响其他开发线的测试夹具临时操作」授权范围。

结论：**测试与回归 PASS**（真实业务当日复核通过；医学质量 NOT_VERIFIED）。
