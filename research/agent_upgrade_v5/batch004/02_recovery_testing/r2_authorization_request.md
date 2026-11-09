# R2 授权申请：四类异常注入隔离测试

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-02（核心交付）｜权限 **R1（编制申请）**｜状态 **NEEDS_REVIEW / 等待用户单独批准**｜证据等级 VERIFIED（申请要素）／测试结论 UNVERIFIED
**目标**：按指令 §3.1 提交具体文件、执行命令、隔离路径与预期影响，申请 R2；**获批前不执行任何 R2 操作**
**执行内容**：汇总四类异常设计、隔离环境、状态矩阵、验收标准，形成可审批清单
**测试命令**：**申请中列出的命令均未执行**｜**证据路径**：`02_recovery_testing/` 其余 4 份
**风险**：见 §6｜**未完成**：R2 实施｜**权限使用**：R1（仅文档）｜**生产数据前后核对**：零变化｜**下一步**：用户批准 / 驳回 / 要求补充

## 1. 申请事由

`S05-R01`：LangGraph Checkpoint 与 TaskService 是两套独立持久化系统，无分布式事务；阶段 0.5 只验证了正常路径一致（T07）与单侧崩溃恢复（T06），**未注入 TaskService 侧故障**。四类异常 E1~E4 是 G7 动态工作流与异常恢复验收的前置证据。

## 2. 申请范围（明确边界）

| 项 | 申请内容 |
|---|---|
| 允许 | 在**全新隔离目录**内编写/修改/运行测试代码；使用独立 SQLite；模拟故障注入；生成隔离证据 |
| **不允许** | 主仓业务代码修改（R3）、生产数据写入（R4）、生产依赖安装、合并阶段 0.5 验证代码、调用真实分割工具、连接生产 `agent_context.db` |
| 不动对象 | `src/` 下任何文件、`output/agent/*`、`predictor.py`、`teeth_viewer_web.html` |
| 复用限制 | **不复用**阶段 0.5 历史数据库（`stage0_5/_isolated/`），**不复用**生产 `root_dir` |

## 3. 具体文件清单（获批后拟新建，均在隔离目录内）

| # | 路径（相对全新隔离 worktree） | 用途 |
|---|---|---|
| 1 | `fault_injection/common.py` | 路径隔离强校验、六类 ID、台账、日志、生产哈希只读核对 |
| 2 | `fault_injection/adapters.py` | 隔离 `TaskServiceAdapter` / `Checkpointer` 替身（注入点） |
| 3 | `fault_injection/workflow.py` | 最小 StateGraph + 4 类异常注入节点 |
| 4 | `fault_injection/driver.py` | 独立进程 CLI：`e1|e2|e3|e4|recover` |
| 5 | `fault_injection/run_all.py` | 四类执行器 + 汇总 |
| 6 | `fault_injection/evidence/` | 结果 JSON、控制台日志、DB 前后哈希、注入记录、清理报告 |

**预计修改主仓文件数：0**。

## 4. 执行命令（获批后执行，本次未运行）

```bash
# 全部在全新隔离 worktree 内，使用独立 venv
<isolated>/.venv_fi/Scripts/python.exe -m venv <isolated>/.venv_fi   # 如需新建
<isolated>/.venv_fi/Scripts/python.exe fault_injection/run_all.py
```
单场景复现：`... driver.py e1` / `e2` / `e3` / `e4` / `recover`。
**环境隔离前置检查**：每个进程启动前断言所有可写路径位于隔离根，且生产文件哈希已登记（参照 `stage0_5/common.py:26-34 assert_isolated()`）。

## 5. 隔离路径与数据库

| 用途 | 路径（全部新建，不复用历史） |
|---|---|
| 隔离 worktree | 建议 `D:\RE.0_v5_fault_injection`（新分支自 `main@83c2897`） |
| 独立 venv | `<isolated>/.venv_fi` |
| Checkpoint SQLite | `<isolated>/fi_data/checkpoints.sqlite` |
| TaskService 隔离库 | `<isolated>/fi_data/task_root/output/agent/agent_context.db` |
| 幂等台账 | `<isolated>/fi_data/operation_ledger.sqlite` |
| 日志/证据 | `<isolated>/fi_data/logs/`、`fault_injection/evidence/` |

三者**物理分离**；构造 `TaskService`/`ChatStore` 前先完成路径隔离检查（避免 `store.py:402-406` 与 `service.py:44` 的启动副作用落到生产库）。

## 6. 预期影响与风险

| 项 | 评估 |
|---|---|
| 主仓代码 | 零改动 |
| 生产数据 | 零写入；仅只读 SHA-256 前后核对 |
| 运行服务 | 不启动 Flask，不占用 8000/8021 |
| 真实工具 | 不调用；仅隔离 mock |
| 主要风险 | ① 隔离路径若校验失效可能误写（由 `assert_isolated()` 拦截）；② `os._exit` 硬退出可能导致 SQLite WAL 未 checkpoint（需在证据中记录）；③ 故障注入替身与真实实现差异（须在报告标注为模拟） |
| 回滚 | 删除新增隔离目录即可；不触碰主仓；隔离证据保留不清理 |
| 失败处理 | 保留现场（日志/diff/命令/哈希），记录根因与回归证据，不删断言、不改预期 |

## 7. 证据保留清单（指令 §6.3）

测试代码、测试命令、控制台日志、数据库前后哈希、故障注入记录、测试结果、恢复结果、清理报告 —— 全部落在 `fault_injection/evidence/`，**追加写不覆盖**（吸取 `B003-OBS-04` 教训：阶段 0.5 前两轮 console 被覆盖、隔离 logs 未归档主仓）。

## 8. 审批请求

请用户明确以下之一：
1. **批准 R2**（可指定仅限于 E1~E4 中的部分场景、或要求先补隔离方案细节）
2. **驳回**（说明原因）
3. **要求补充**（例如先冻结恢复协调层方案、先定义三方对账裁决顺序）

**未获明确批准前，本批次及后续不会编写、修改或运行任何测试代码。** R3/R4 不在本申请范围。

## 9. G004-2 自检

| 条件 | 状态 |
|---|---|
| 四类异常设计完整 | ✅ `failure_injection_test_design.md`（每类 10 要素） |
| 隔离目录明确 | ✅ §5 |
| 数据库路径明确 | ✅ §5（三库物理分离） |
| 执行命令明确 | ✅ §4（未执行） |
| 预期结果明确 | ✅ `expected_state_transition_matrix.md` |
| 回滚与证据保留方案明确 | ✅ §6/§7 |
| 形成 R2 申请等待批准 | ✅ 本文件 |

**G004-2 状态：`NEEDS_REVIEW`（申请已形成，未获批准）**。
