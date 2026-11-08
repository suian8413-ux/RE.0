# Character System 迁移记录（character_migration_record.md）

> RE0-CHARACTER-MIGRATION-001 · 交付文档 5/8
> 日期：2026-11-08

## 1. 迁移概要

| 项 | 值 |
|---|---|
| 来源 | `feature/v5-r3-impl` @ `6732625`（worktree D:\RE.0_v5_impl），基线 main@`83c2897`，merge-base=main HEAD |
| 目标 | 新分支 `feature/character-system-migration`（worktree `D:\RE.0_character_migration`，自 main@83c2897 建立） |
| 提交链 | `8d4c18b` 迁移核心 → `dd6ba64` D5 修复 → `dd7803c` 事件接入 → `69f3fe6` 审查修复 →（本文档提交） |
| 合并状态 | **未合并**（main 合流需用户单独授权，当前 READY_FOR_RELEASE_REVIEW） |

## 2. 迁入清单（11 文件）

`src/character/`（9 文件 890 行）：`__init__.py`、`models.py`(113)、`event_protocol.py`(163)、`state_mapper.py`(92)、`manager.py`(232)、`interfaces.py`(50)、`adapters/__init__.py`(11)、`adapters/workbench.py`(115)、`adapters/desktop.py`(108)
+ `tests/test_character_system.py`(504)、`tests/test_character_adapters.py`(335)

来源提交：`0cc8567`（Character 第一批）+ `cb535b0`（C5 守卫）中与上述文件相关的版本。

## 3. 刻意排除清单（5 文件，属 R2-D01/B006-R01 范围，未迁移）

| 文件 | 原因 | 去向 |
|---|---|---|
| src/ui/v5/js/states.js（改动） | 确认按钮安全门禁 FEATURE_FLAGS.confirm_actions=false（B005-R02 整改方向） | 随确认机制整改线另行合流 |
| src/ui/v5/pages/workbench.html（改动） | 同上门禁表达式 | 同上 |
| src/ui/v5/pages/state-badges.html | 研究用 harness（非产品 UI） | 随 R2-D01 线 |
| tests/test_v5_state_alias.mjs | states.js 状态别名守卫 | 同上 |
| tests/test_v5_state_source_guard.py | 状态源交叉守卫（G1-G8） | 同上 |

**注意**：本迁移分支的 main 基线不含 R2-D01 门禁——main 上前端确认按钮仍是旧行为（main 的已知确认缺陷由 B005-R02 整改线处理，与本迁移正交，见 security_review §B005-R02）。

## 4. 新增/修改（迁移工作产物）

| 文件 | 变更 | 说明 |
|---|---|---|
| src/character/manager.py | 修改（+~90 行） | D5 粘性：_waiting 集合投影、_waiting_leave 判定、protected/unknown 计数、offline/reset/_degrade 清理 |
| src/character/state_mapper.py | 修改（+7 行） | F1：TASK_FINISHED_STATUS_MAP 补 REJECTED→IDLE |
| src/character/__init__.py | 修改（docstring） | F13：反向依赖契约更新 |
| **src/character/integration.py** | **新增（155 行）** | CharacterRuntime + attach_character_runtime |
| src/agent/context/store.py | 修改（+~55 行） | TaskStore 事件监听器（post-commit 通知，event_id 携带，F8 同步耦合登记） |
| src/server/app.py | 修改（+~25 行） | 组合根单点接线 _attach_character_runtime（guarded，降级安全）+ F4 出口登记 |
| tests/test_character_d5_stickiness.py | **新增** | D5 矩阵 44 项 |
| tests/test_character_integration.py | **新增** | 真实 TaskStore 集成 31 项 |
| tests/test_character_adapters.py | 修改（C3 守卫演化） | src/ 全树扫描 + importlib/__import__ 绕过模式 + app.py 单点豁免条件 |
| docs/companion/character_migration/*.md | 新增 | 本套 8 份交付文档 |

## 5. 里程碑执行记录

| 里程碑 | 结果 | 门禁 |
|---|---|---|
| M0 核查 | 基线/来源/15 词/10 态/D5 位置/接入点全部核实；排除清单确定 | Gate 0 ✅ |
| M1 迁移 | 11 文件迁入；基线 184/184 通过；零 R2-D01/Agent 核心带入 | Gate 1 ✅ |
| M2 D5 | manager 层粘性 + 44 项矩阵；既有 184 项回归全绿 | Gate 2 ✅ |
| M3 接入 | store 监听器 + integration + app.py 单点 + C3 演化；31 项集成测试（含 1 项真实缺陷检出：绑定方法 is 判等失效） | Gate 3 ✅ |
| M4 验收 | 11 套件全绿 + 对抗审查 13 项发现全部处置 | Gate 4 ✅ |

## 6. 执行中发现并修复的问题（实施/测试差错记录，如实保留）

| # | 问题 | 处置 |
|---|---|---|
| 1 | D5 首轮 4 项失败：受保护路径 unknown 未计数（实现改进）+ 3 项测试差错（task_status 期望违背既有语义 / ev() 用 id("") 生成 event_id 引发意外去重 / 并发终态断言不确定） | 实现补计数；测试逐一修正 |
| 2 | D5-11 断言两次误算（吸收 vs 去重语义混淆、恒真断言） | 改为精确断言 |
| 3 | I 系 5 项失败：**TaskStore 监听器 is 判等对绑定方法失效（真实缺陷）** + 4 项测试算术错误 | store 改 == 判等；测试修正 |
| 4 | 环境：迁移 worktree 缺 git 不跟踪的真实病例数据，3 个环境依赖测试失败 | 复制样本至 worktree 沙箱复跑 → 全 PASS，判定非回归（对照 main 基线） |

## 7. 回滚方案

迁移分支独立存在，main 零改动 → 回滚 = 删除分支与 worktree（`git worktree remove D:\RE.0_character_migration && git branch -D feature/character-system-migration`）。合流后回滚 = main `git revert` 4 个合并引入的提交（均为增量，无 schema/数据迁移）。
