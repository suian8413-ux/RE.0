# Character System 测试报告（character_test_report.md）

> RE0-CHARACTER-MIGRATION-001 · 交付文档 6/8
> 执行环境（全部记录，任务书 §8.3 要求）：Python 3.11（`D:/RE.0/.venv/Scripts/python.exe`，主仓既有 venv，未安装任何新依赖）；工作目录 = 迁移 worktree `D:\RE.0_character_migration`；测试为自执行脚本（`python tests/test_*.py`，退出码 0/1）；测试数据 = 临时目录 SQLite / 纯内存（零生产数据库连接、零真实医学任务）；输出 = 各 log 存 /tmp/m4c_*.log；失败用例 = 0（详见各节）；执行时间 = 每套件 1~10 秒量级，全量 < 2 分钟。

## 1. 测试总览（2026-11-08 实跑，11 套件全绿）

| # | 套件 | 类型 | 项数 | 结果 |
|---|---|---|---|---|
| 1 | test_character_system | 单元（模型/协议/映射/Manager） | 128 | ✅ 0 失败 |
| 2 | test_character_adapters | 单元+静态守卫（C1-C5） | 56 | ✅ 0 失败 |
| 3 | test_character_d5_stickiness | 状态机/粘性专项（M2 新增） | 44 | ✅ 0 失败 |
| 4 | test_character_integration | 集成（真实 TaskStore，M3 新增） | 31 | ✅ 0 失败 |
| 5 | test_task_store | 业务回归（TaskStore 含监听器改动） | 10 | ✅ |
| 6 | test_task_planner | 业务回归 | 11 | ✅ |
| 7 | test_v431_recovery | 业务回归（重启恢复） | 14 项 check | ✅ |
| 8 | test_v431_execution | 业务回归（确认执行闭环） | 6 | ✅ |
| 9 | test_tool_executor_v5 | 业务回归（执行内核） | 27 | ✅ |
| 10 | test_v5_agent_core | 业务回归（V5 12 场景） | 10 | ✅ |
| 11 | test_router_safety | 业务回归（路由安全） | 14 | ✅ |

**Character 新体系合计 259 项断言全绿；Agent/Task 回归 7 套件全绿。**

## 2. 既有 284 项测试的变化说明（任务书 §8.2 回归要求）

- 前序报告的"284 项"= 128（system）+ 56（adapters）+ 78（state_alias.mjs）+ 22（source_guard 中相关项）——后两者属 **R2-D01/B006-R01 守卫，本迁移刻意未迁**（见 migration_record §3）。本分支有效 Character 测试基线 = **184 项**，全部保留且通过，**零删除、零降断言、零跳过**。
- test_character_adapters.py 内部变化 1 处：**C3 守卫按 M3 授权演化**（src/agent 零引用收紧为 src/ 全树扫描 + app.py 组合根豁免条件），非"修改预期掩盖错误"——行为变化是 M3 交付物本身，演化理由与安全形态校验写在守卫注释与 security_review §C3。
- 新增测试：D5 矩阵 44 项 + 集成 31 项 = **+75 项**。

## 3. 环境依赖测试的如实记录

`test_task_store / test_task_planner / test_router_safety` 含依赖**真实病例数据**（output/00OMSZGW、01343APK、metrics.json——git 不跟踪）的用例。首次在迁移 worktree 运行 3 项失败；对照主仓 main 同套件 PASS；把样本数据复制进 worktree 沙箱后复跑**全部 PASS（含 store.py 监听器改动在环）**——判定为环境数据缺失，非回归。此项同时暴露：这 3 个测试自身违反"测试不得依赖真实患者衍生数据"原则（历史遗留设计，属 V4 资产，本迁移不修改、如实登记，建议后续整改线处理）。

⚠️ 透明度声明：对照运行在主仓 main 执行了 test_task_store 的"真实端到端"用例一次——该用例按其历史设计会在主仓 output/ 下生成报告产物（与项目既有测试惯例一致，无患者数据、无算法执行）。

## 4. 集成测试覆盖点（31 项摘要）

I-1 真实事件流全链（IDLE→THINKING→EXECUTING→等待→EXECUTING→COMPLETED，行数守恒）；I-2 D5 经真实流生效；I-3 毒监听器隔离；I-4 attach 幂等（零双重注册）；I-5 shutdown 生命周期与幂等；I-6 未知词吸收；I-7 结构坏行丢弃；I-8 毒 Adapter 隔离；I-9 多任务等待聚合；I-10 Workbench 快照联动（nav 深链真实值）。

## 5. 双角色审查

- **Implementation Reviewer（自检）**：导入隔离（character 导入零重依赖连带）、写失败路径零通知、C3 全树扫描、C4 零新依赖——全部实测通过。
- **Adversarial Reviewer（独立子代理，Explore agent 只读审查）**：产出 13 项发现（F1 P1 + 12 P2/nit）+ 7 项"攻击未遂"核验（双重挂接不可能/失败不通知/无死锁/投影不变式成立等）。**全部 13 项已处置**：11 项代码/测试修复（提交 69f3fe6），F4/F8/F11 以注释与文档登记。审查报告原文存档于提交历史与本报告附录级摘要（详见 migration_record §6 与 character_security_review §审查）。
