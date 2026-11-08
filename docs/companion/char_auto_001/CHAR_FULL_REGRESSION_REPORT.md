# CHAR_FULL_REGRESSION_REPORT.md — 全量回归报告（终态）

> CHAR-AUTO-001 · 交付 7/8 · 执行环境：Python 3.11（主仓 .venv，零新依赖）；工作目录 = main worktree `D:\RE.0` @ 终态 HEAD；测试风格 = 自执行脚本退出码判定

## 1. 终态回归矩阵（main @ 提交后终态，14 套件全 PASS）

| # | 套件 | 域 | 项数 | 结果 |
|---|---|---|---|---|
| 1 | test_character_system | Character 单元 | 128 | PASS |
| 2 | test_character_adapters | Adapter+静态守卫 C1-C5 | 56 | PASS |
| 3 | test_character_d5_stickiness | D5 粘性+协议一致性 | 44 | PASS |
| 4 | test_character_integration | 事件接入+resync（真实 SQLite） | 44 | PASS |
| 5 | test_companion_pet_channel | P3 通道（新增） | 46 | PASS |
| 6 | test_b005_r02_confirmation | 确认安全矩阵（新增） | 45 | PASS |
| 7 | test_char_full_chain | **全链路 e2e 12 链路**（新增） | 22 | PASS |
| 8 | test_task_store | V4 回归 | 10 | PASS |
| 9 | test_task_planner | V4 回归 | 11 | PASS |
| 10 | test_v431_recovery | V4 回归（重启恢复） | 14 | PASS |
| 11 | test_v431_execution | V4 回归（确认闭环） | 6 | PASS |
| 12 | test_tool_executor_v5 | V5 执行内核回归 | 27 | PASS |
| 13 | test_v5_agent_core | V5 场景回归（已迁移凭据流） | 10 | PASS |
| 14 | test_router_safety | 路由安全回归 | 14 | PASS |

**合计 487 项断言/check，0 失败、0 跳过、0 降级。**（既有测试零删除零降断言；V4 环境依赖用例在 main 原生数据下通过。）

## 2. 分阶段回归轨迹

| 阶段 | 套件数 | 结果 |
|---|---|---|
| Phase 1 审查（迁移 worktree） | 11 | 全 PASS |
| Phase 2 修复后 | 11（+resync 用例） | 全 PASS |
| 合并 1 后（main@cdaf9ae） | 11 | 全 PASS |
| Phase 4 security worktree | 13 | 全 PASS |
| 合并 3 后（main@9dbbd8d） | 13 | 全 PASS |
| Phase 6 终态（main 终态 HEAD） | **14** | **全 PASS** |

## 3. 对抗测试汇总

| 轮次 | 对象 | 发现 | 处置 |
|---|---|---|---|
| R1 | 迁移批次（pre-fix） | 13 项（F1-F13） | 11 修复 + 2 文档登记（提交 69f3fe6） |
| R2 | 迁移全 diff（post-fix） | 1×P1 + 7×P2 + 4×nit（F-N1..12） | 修复 6 项 + 登记 6 项（提交 cdaf9ae） |
| R3 | B005-R02 整改 | 2×P1 + 6×P2（UI/API 管道断裂 + 加固点） | 全部修复（提交 8f93292） |
| 攻击未遂 | 拒绝双路径/粘性冲掉/聚合矛盾/TOCTOU/token 枚举/跨版本组合/监听器重入/MCP·skills·CLI 绕过 | 全部 fail closed 有代码证据 |

## 4. 执行透明度声明

执行过程中的失败（D5 首轮 4 项、集成首轮 5 项、B005 首轮 7 项、e2e 首轮 4 项）全部定位修复并复跑归零；其中真实产品缺陷 3 项（监听器绑定方法判等、协议双表矛盾、writer 退出行时序），其余为测试自身差错。无恒真断言（对抗审查两轮专项核查确认）。
