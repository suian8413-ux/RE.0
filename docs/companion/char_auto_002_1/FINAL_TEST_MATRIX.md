# FINAL_TEST_MATRIX.md — 精确测试构成（合并后 main 实测，勘误声明）

**勘误**：此前文档"521/531 项"为跨阶段口径混加。本表为合并后 main 一次连续运行的**权威构成**：
16 py 套件 + 1 mjs = **515 项断言，515 PASS / 0 FAIL / 0 SKIP**。

| 套件 | 项数 | 域 | 新增批次 |
|---|---|---|---|
| test_character_system | 128 | 001 迁移 | 001 |
| test_character_adapters | 56 | 001 迁移（含 C1-C5/M3 演化守卫） | 001 |
| test_character_d5_stickiness | 44 | 001 D5 | 001 |
| test_character_integration | 44 | 001 接入+resync | 001 |
| test_companion_pet_channel | 46 | 002 P3 | 002 |
| test_pet_tool_broadcast | 9 | 002 tool 播报 | 002 |
| test_b005_r02_confirmation | 45 | 002.1 前置 B005-R02 | 002.1 前置 |
| test_char_full_chain | 22 | 002 全链路 e2e | 002 |
| test_character_workspace_api | 19 | **002.1 工作台 API（新增）** | 002.1 |
| test_ui_credential_flow.mjs | 10 | **002.1 UI 守卫（新增）** | 002.1 |
| test_task_store / planner / recovery / execution / tool_executor_v5 / agent_core / router_safety | 10/11/14/6/27/10/14 | V4/V5 既有回归 | 既有 |
| **合计** | **515** | | 新增 102（002.1 视角：19+10），其余 413 为 001/002 既有 |

既有测试零删除、零降断言、零 SKIP。命令：`python tests/<suite>.py`（逐套件退出码 0）+ `node tests/test_ui_credential_flow.mjs`。
