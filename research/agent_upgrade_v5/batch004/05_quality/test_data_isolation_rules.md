# 测试数据隔离规则（D004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：D004-01（子件 6/7）｜权限 R0/R1｜状态 **IMPLEMENTED（规则设计）/ NEEDS_REVIEW**｜证据等级 VERIFIED（风险事实）/ UNVERIFIED（未运行验证）
**目标**：把阶段 0.5 隔离纪律固化为未来所有测试必须遵守的规则
**执行内容**：只读 `stage0_5/common.py:26-34`、`store.py:85,402-406`、`service.py:44`、`v5_agent_api.py:35`、`phase0_test_baseline.md`、`a0/A0_integration_test_plan.md:9-12`
**测试命令**：无｜**证据路径**：`batch004/02_recovery_testing/isolated_environment_design.md`
**风险**：制度层面已有、运行时防护未验证｜**未完成**：落地需 R2/R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：R2 批准后在测试代码强制实施

## 1. 八条强制规则

| # | 规则 | 依据 |
|---|---|---|
| 1 | **所有测试使用独立数据库**，每个测试环境明确 `root_dir` | `store.py:85` `db_path = root/"output"/"agent"/"agent_context.db"` |
| 2 | 构造 `ChatStore`/`TaskService` **前**检查路径 | `store.py:402-406` 实例化即 `executescript`；`service.py:44` 实例化即 `_recover_stale()`（P0-R1 根因） |
| 3 | **禁止测试导入** `src/server/v5_agent_api.py` | `:35` 无 provider 时 `TaskService(PROJECT_ROOT)` 兜底指向生产库（CF-006） |
| 4 | ROOT 依赖型测试**只在 worktree 运行**（端口 8021 专用，不占生产 8000） | `a0/A0_integration_test_plan.md:9-12`、`phase0_test_baseline.md` §3 |
| 5 | 测试运行**前后**记录生产数据 SHA-256 + plans 数量 | 阶段 0.5 `common.production_hashes()`；本批次扩展到 4 文件 + plans |
| 6 | 测试失败**保留现场**（日志/命令/diff/哈希/时间），不清理 | 手册 §2.5、用户 F-04 裁定 |
| 7 | **不允许**通过删除断言或放宽预期实现通过 | `B003-OBS-01` 恒真断言、T10 门槛 `>=90` 教训 |
| 8 | 所有可写路径必须在隔离根内；生产路径列入黑名单并显式断言 | `stage0_5/common.py:26-34 assert_isolated()` |

## 2. 生产路径黑名单（只读核对允许，写入禁止）

```text
D:\RE.0\output\agent\agent_context.db
D:\RE.0\output\agent\tasks.jsonl
D:\RE.0\output\agent\plans\
D:\RE.0\output\_agent\audit.jsonl
D:\RE.0\data\processed\agent_uploads\
D:\RE.0\src\inference\predictor.py          （受保护文件，任何修改禁止）
D:\RE.0\src\ui\teeth_viewer_web.html        （受保护文件，任何修改禁止）
```
测试可**只读**核对以上文件哈希；不得连接、写入、清空、迁移、覆盖。

## 3. 隔离目录约定

| 用途 | 路径 |
|---|---|
| 单元/HTTP 测试 | `<worktree>/tests/_isolated/<run_id>/` |
| 异常注入 E1~E4 | 全新 `D:\RE.0_v5_fault_injection\fi_data\`（**不复用**阶段 0.5 历史库） |
| 浏览器/E2E | 独立服务实例 + 独立 `RE0_OUTPUT_DIR`（`io/audit.py:47`）+ 隔离 DB |
| 阶段 0.5 历史库 | `D:\RE.0_v5_stage05_langgraph\stage0_5\_isolated\` → **保留但禁止复用**，也禁止清理 |

## 4. 运行时检查清单（测试启动前）

- [ ] `sys.prefix` 指向隔离 venv
- [ ] 所有可写路径前缀在隔离根内
- [ ] 未导入 `v5_agent_api.py` / 未构造生产 `TaskService`
- [ ] 生产四文件哈希已记录（before）
- [ ] 端口不占 8000（ROOT 依赖测试用 8021）
- [ ] 日志按轮次独立文件、追加写
- [ ] 失败路径会保留现场并终止，不自动清理

## 5. 与运行时防护的区别（不得混淆）

| 层 | 现状 |
|---|---|
| 文档制度 | 本文件 + 阶段 0.5 `stage0_5_environment_and_risks.md` §二 —— **已存在** |
| 启动检查 | `assert_isolated()` 仅在隔离验证代码实现，主仓测试未接入 |
| 运行时防护 | 路径白名单/拒绝测试写入生产库 → **尚未实现**（`production_data_guard_design.md` 属 003-B 未产出） |
| 自动化测试 | 隔离规则的自动断言 → 未建立 |
| 实际验证结果 | **本批次未运行任何测试**，等级 UNVERIFIED |

⚠ **不得把「制度已写」标为「保护机制已生效」**（用户 §9.3 / G003-07 同理）。

## 6. 风险与未完成

- 主仓 36 个脚本式测试中有 6 个 ROOT 依赖会写生产路径 → 必须先分类隔离
- `ChatStore.__init__` / `TaskService.__init__` 的启动副作用仍是最大隐患（P0-R1）
- 运行时防护落地需 R2/R3；本批次仅规则设计
- 生产数据前后核对：零变化
