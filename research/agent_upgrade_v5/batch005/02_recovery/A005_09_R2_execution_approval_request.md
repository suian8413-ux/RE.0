# A005-09 R2 执行审批申请（修订版）

**批次**：`V5-BATCH-20261107-005`｜**状态**：`NEEDS_REVIEW`（**等待用户单独批准**）
**申请性质**：R2 授权申请。**本批次未编写、未修改、未运行任何测试代码**
**前置**：`batch004/02_recovery_testing/` 5 份 + 本批次 `A005_08_E1_E4_review.md`（含 5 处缺陷修正）
**对应风险**：`S05-R01`（双持久化无事务）、`S05-R02`（恢复冲突）、`S05-R07`（重复终态事件）、`B005-R03`（I3 窗口）

---

## 1. 申请范围（精确边界）

| 项 | 内容 |
|---|---|
| **申请事项** | 在**全新隔离 worktree + 独立 venv + 三套独立 SQLite** 中执行 5 个异常注入场景（E1/E2/E3a/E3b/E4） |
| **申请权限** | **仅 R2**（隔离测试代码编写与运行） |
| **不申请** | R3（主仓代码）、R4（生产数据）、生产依赖安装、真实分割工具调用、受保护文件修改 |
| **预计产物** | 5 份结果 JSON + 5 份控制台日志 + 注入前/后 DB 哈希 + 对账矩阵 + 清理报告 |
| **主仓文件修改数** | **0** |

## 2. 相对批次 004 原申请的 5 处修订

| # | 修订 | 原因 |
|---|---|---|
| **R-1** | **新增 E3b**：`handler 成功 → record_operation INSERT 前` 崩溃 | 原设计漏掉第三方写（幂等台账），最危险的 I3 窗口无覆盖（`A005_08 §X1`） |
| **R-2** | **修正 venv 创建命令**：`D:/RE.0/.venv/Scripts/python.exe -m venv <isolated>/.venv_fi` | 原文用「被创建对象的 python」创建自身，**必然失败**（`§X2`） |
| **R-3** | **E1/E2 改用真实 `TaskService` + monkey-patch**，禁止用替身替代整个 TaskService | 替身会导致「真实 `finish_task` 幂等缺陷从未被执行」（`§X3`） |
| **R-4** | **新增注入前基线快照**（`before.json`） | 十要素第 3 项要求「前后状态」，原设计只有「后」（`§X4`） |
| **R-5** | **明确声明不覆盖并发幂等**，并发登记为独立 E5（不在本次范围） | 避免申请范围膨胀（`§X5`） |

## 3. 隔离环境（获批后新建，不复用任何历史库）

| 用途 | 路径 |
|---|---|
| 隔离 worktree | `D:\RE.0_v5_fault_injection`（新分支 `feature/v5-fi`，自 `main@83c2897`） |
| 独立 venv（**修正后命令**） | `"D:/RE.0/.venv/Scripts/python.exe" -m venv "D:/RE.0_v5_fault_injection/.venv_fi"` |
| Checkpoint SQLite | `<isolated>/fi_data/checkpoints.sqlite` |
| TaskService 隔离库 | `<isolated>/fi_data/task_root/output/agent/agent_context.db` |
| 幂等台账 | `<isolated>/fi_data/operation_ledger.sqlite` |
| 日志 / 证据 | `<isolated>/fi_data/logs/`、`<isolated>/fault_injection/evidence/` |

**三道硬校验**（每个进程启动时执行，任一失败即 `SystemExit`）：
1. 所有可写路径 `Path.resolve()` 后必须 `is_relative_to(<isolated>)`
2. 生产四文件哈希必须等于登记值（`38ea250927a5`/`46805f36c421`/`c223d521f649`/`f8d6fd2997c1`）
3. `assert 'D:/RE.0/output' not in str(write_path)` 且 `assert 'D:/RE.0_v5_stage05_langgraph' not in str(write_path)`

## 4. 五个场景（含新增 E3b）

| 场景 | 注入点 | 注入方式 | 核心断言 |
|---|---|---|---|
| **E1** | Checkpoint 已写、`update_task_plan` 前 | monkey-patch `TaskService.update_task_plan` 抛 `sqlite3.OperationalError` | 工具 1 次；任务不永久 RUNNING；Checkpoint 不被重判为未执行 |
| **E2** | `on_execute_done` 后、Checkpointer `put` 前 | 替身 Checkpointer `put` 抛异常 | 已持久化业务操作不被回滚；不一致被**发现**；不无条件重跑 |
| **E3a** | 工具成功后、Checkpoint 与 TaskService 两次写入之间 | 独立进程 `os._exit(7)` | 中断位置可识别；收敛确定态；事件无空洞 |
| **E3b（新增）** | **`record_operation` 的 INSERT 之前** | handler 返回后 `os._exit(9)` | ⭐ **核心**：若实现无「预写意图」，必然重复执行 → 该结果**如实记录为 FAIL**，证明缺口；有 W1 则 0 重跑 |
| **E4** | 恢复协调层「补写事件后、终态写入前」 | 恢复进程硬退出后重启恢复 | 恢复可重复；终态事件 ≤1 次（`S05-R07` 若复现则如实记录） |

**每场景必产出**：`before.json`、`after.json`、`result.json`、`console.log`、`ledger_dump.csv`、`events_diff.txt`

## 5. 拟定文件清单（获批后新建，全部在隔离目录）

| # | 路径 | 用途 |
|---|---|---|
| 1 | `fault_injection/common.py` | 路径三校验、六类 ID、台账、日志、生产哈希核对 |
| 2 | `fault_injection/adapters.py` | 真实 `TaskService` 装配 + monkey-patch 注入器 + 替身 Checkpointer |
| 3 | `fault_injection/workflow.py` | 最小 StateGraph + 5 个注入节点 |
| 4 | `fault_injection/driver.py` | 独立进程 CLI：`e1\|e2\|e3a\|e3b\|e4\|recover` |
| 5 | `fault_injection/run_all.py` | 5 场景执行器 + 对账汇总 |
| 6 | `fault_injection/evidence/` | 上述 6 类产物 |

**预计修改主仓文件数：0。**

## 6. 执行命令（获批后执行）

```bash
# ① 建 worktree 与 venv
cd /d/RE.0 && git worktree add -b feature/v5-fi "D:/RE.0_v5_fault_injection" main@83c2897
"D:/RE.0/.venv/Scripts/python.exe" -m venv "D:/RE.0_v5_fault_injection/.venv_fi"

# ② 安装依赖（仅隔离 venv，镜像源）
"D:/RE.0_v5_fault_injection/.venv_fi/Scripts/python.exe" -m pip install \
  --no-cache-dir --index-url https://mirrors.cloud.tencent.com/pypi/simple/ \
  --trusted-host mirrors.cloud.tencent.com \
  "langgraph==0.2.76" "langchain-core==0.3.29" "langgraph-checkpoint-sqlite==2.0.1"

# ③ 执行（每场景独立进程）
cd "D:/RE.0_v5_fault_injection"
./.venv_fi/Scripts/python.exe fault_injection/run_all.py 2>&1 | tee fault_injection/evidence/run_all_console.log
```

**逐场景复现**：`./.venv_fi/Scripts/python.exe fault_injection/driver.py e3b` 等。

## 7. 通过判定（每场景）

| # | 判定项 | 通过标准 |
|---|---|---|
| P1 | handler 调用次数 | 每 `operation_id` **恰好 1 次**（E3b 允许记录为失败取证） |
| P2 | 终态事件 | ≤1 次（E4 若 >1 → 记录 `S05-R07` 复现） |
| P3 | 任务状态 | 不得永久停留 `RUNNING`；不得把未知态写成 `COMPLETED` |
| P4 | 两侧一致性 | 三方对账（Checkpoint / TaskStore / 台账）结论明确，不允许「无法判定」当作通过 |
| P5 | 事件序列 | 无空洞（连续 `event_id` 或在允许跳空时说明原因） |
| P6 | 生产零污染 | 生产四文件哈希前后一致 |

**禁止**：跳过失败用例、放宽断言、修改预期值使测试通过。

## 8. 回滚与清理

| 项 | 方案 |
|---|---|
| 回滚 | 删除 `D:\RE.0_v5_fault_injection` worktree + 分支（**需单独确认**，因涉及删除） |
| 清理 | 证据保留在主仓 `research/agent_upgrade_v5/batch006/` 后再清理隔离库 |
| 失败保留 | 任何场景失败 → 保留现场（`fi_data/` 全目录），不清理，报告中登记 |

## 9. 风险与限制（如实声明）

| # | 限制 |
|---|---|
| L1 | **不覆盖并发幂等**（`INSERT OR IGNORE` 竞争），独立 E5，未申请 |
| L2 | **不覆盖真实工具**（全部为隔离 mock 工具），真实 `predictor.py` 不参与 |
| L3 | **不覆盖 LangGraph 1.x**（锁定 0.2.76） |
| L4 | 超时线程不可强杀（`protocol.py:71-72`）可能让后台重复产生副作用，E1/E3 仅观测不修复 |
| L5 | 恢复协调层方案未定（TaskService 主导 vs 独立协调层），E4 按「独立协调层」假设执行 |
| L6 | `finish_task` 幂等整改属 R3，不在本申请范围 |

## 10. 需用户裁定（4 项）

| ID | 决策 |
|---|---|
| **R2-1** | 是否批准本申请（含新增 E3b、修正 venv 命令、真实 TaskService） |
| **R2-2** | E3b 若证明「I3 窗口必然重复执行」，是否接受该结论为**已知缺陷**并进入后续 R3 修复，而非视为测试失败中止 |
| **R2-3** | 是否允许在获批后**新建 worktree**（`D:\RE.0_v5_fault_injection`）与**新建 venv** |
| **R2-4** | 执行完成后是否授权清理隔离库（保留证据到主仓后删除） |

## 11. 申请结论

| 项 | 状态 |
|---|---|
| 十要素完整性（含修订） | **10/10**（补 before 快照后） |
| 隔离安全性 | **6/6** |
| 覆盖完整性 | **9/10**（并发未覆盖，已声明） |
| 执行状态 | **未执行（0 字节）** |
| 当前 | **`NEEDS_REVIEW`** |

**本申请不构成执行授权。用户明确批准 R2-1~R2-4 后，方可在后续批次执行。**
