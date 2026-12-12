# A005-08 E1-E4 异常注入执行前复核

**批次**：`V5-BATCH-20261107-005`｜**任务**：A005-04 R2 申请复核
**权限**：R0/R1（**只复核，未执行任何异常注入**）｜**状态**：`NEEDS_REVIEW`
**被复核对象**：`batch004/02_recovery_testing/` 5 份（`failure_injection_test_design.md`、`r2_authorization_request.md`、`isolated_environment_design.md`、`expected_state_transition_matrix.md`、`recovery_acceptance_criteria.md`）
**复核方式**：逐项实读原文 + 与真实代码行号对照（未运行、未改任何测试代码）

---

## 1. 指令十要素逐场景核对

### E1 Checkpoint 成功 / TaskService 写入失败

| # | 要素 | 设计是否具备 | 判据 | 缺陷 |
|---|---|---|---|---|
| 1 | 全新隔离目录 | ✅ | `r2_authorization_request.md:52`（`D:\RE.0_v5_fault_injection`） | — |
| 2 | 三套物理隔离库 | ✅ | 同文件 `:53-55`（checkpoints / task_root / ledger） | — |
| 3 | 明确测试前后状态 | ⚠ **部分** | 有「恢复后状态」「预期 TaskService 状态」；**缺「注入前基线」**（注入前 `tasks` 行数、`task_events` 计数、DB 哈希未显式要求） | 需补「before」快照项 |
| 4 | 确定故障注入点 | ✅ | `failure_injection_test_design.md:27`（`execute` 节点内 Checkpoint 后、`update_task_plan` 前） | — |
| 5 | 预期结果 | ✅ | `:28-32` | — |
| 6 | 恢复步骤 | ✅ | `:31` + `driver.py recover` | — |
| 7 | 重复执行/幂等检查 | ✅ | `:32` `invocations[op]==1` | — |
| 8 | 验证成功步骤不重复 | ✅ | `:34` | — |
| 9 | 验证两侧最终一致 | ✅ | `:35` 三方对账 | — |
| 10 | 完整保存原始日志与现场 | ✅ | `r2…§7` 证据清单 | — |

**E1 结论：9/10 具备，1 项部分（缺注入前基线）。**

### E2 TaskService 成功 / Checkpoint 失败

| # | 要素 | 具备 | 判据 | 缺陷 |
|---|---|---|---|---|
| 1-2 | 隔离目录 / 三库 | ✅ | 同 E1 | — |
| 3 | 前后状态 | ⚠ 部分 | `:42-47` 有恢复后状态；缺 before 快照 | 同 E1 |
| 4 | 注入点 | ✅ | `:42`（`on_execute_done` 后、Checkpointer `put` 前） | — |
| 5-10 | 其余 | ✅ | `:43-51` | — |

**E2 结论：9/10，1 项部分。**

### E3 两侧写入过程中进程崩溃

| # | 要素 | 具备 | 判据 | 缺陷 |
|---|---|---|---|---|
| 1-2 | 隔离 / 三库 | ✅ | — | — |
| 3 | 前后状态 | ⚠ 部分 | `:58-62`；缺 before | 同 E1 |
| 4 | 注入点 | ⚠ **不完整** | `:57`「工具成功后、Checkpoint 与 TaskService 两次写入之间」 | **未覆盖 I3 窗口**（见 §2 缺陷 X1） |
| 5-10 | 其余 | ✅ | `:59-66` | — |

**E3 结论：8/10，注入点覆盖不足为实质缺陷。**

### E4 恢复过程中再次崩溃

| # | 要素 | 具备 | 判据 | 缺陷 |
|---|---|---|---|---|
| 1-2 | 隔离 / 三库 | ✅ | — | — |
| 3 | 前后状态 | ⚠ 部分 | `:72-77` | 同 E1 |
| 4 | 注入点 | ✅ | `:69`（恢复协调层补写事件后、终态写入前） | — |
| 5-10 | 其余 | ✅ | `:73-80`，且**主动声明** `S05-R07` 会重复终态事件（`:76`） | — |

**E4 结论：9/10，1 项部分；诚实声明 `S05-R07` 加分。**

## 2. 复核发现的 5 处实质缺陷

### X1（**P0**）I3 窗口完全未覆盖 —— 「handler 成功 → 台账落账未完成」

**事实链**：
- 幂等台账写在 **Adapter 内部、handler 返回后立即执行**（`stage0_5/tool_adapter.py` 的 `record_operation`）
- E3 注入点写作「工具成功后、**Checkpoint 与 TaskService** 两次写入之间」→ 此时台账**已落账**
- 因此 **「handler 成功但台账未落账」的窗口没有任何场景覆盖**

**后果**：恢复时台账查不到 → 重复执行已成功的副作用工具。这正是 `S05-R01` 的最危险表现，也是 `B005-R03` 的验证缺口。

**为何原设计漏掉**：设计者把「双持久化」理解为「Checkpoint + TaskService」，但实际存在**三写**（Checkpoint / TaskService / 幂等台账）。**第三方写被忽略**。

**建议**：新增 **E3b**（或把 E3 拆为 E3a/E3b）：
```
注入点：record_operation() 的 INSERT 之前
方法：handler 返回后、INSERT 前 os._exit(9)
预期：恢复时台账无记录 → 若实现无「预写意图(W1)」→ 必然重复执行
判定：要么重复执行（记录为 FAIL，证明缺口真实存在），要么靠 W1 预写意图阻止
```

### X2（**P0**）venv 创建命令不可执行

**原文**（`r2_authorization_request.md:39`）：
```bash
<isolated>/.venv_fi/Scripts/python.exe -m venv <isolated>/.venv_fi
```
**问题**：用「尚不存在的 venv 里的 python」去创建该 venv —— 鸡生蛋悖论，命令**必然失败**。
**正确写法**（与阶段 0.5 实际做法一致）：
```bash
"D:/RE.0/.venv/Scripts/python.exe" -m venv "<isolated>/.venv_fi"
```
**性质**：文档缺陷，非设计缺陷；但若不修，获批后会**卡在第一步**。

### X3（**P1**）E1/E2 用「替身」替代真实 `TaskService`，与 E4 需要真实行为矛盾

**事实**：
- E1 注入方法：`隔离 TaskServiceAdapter 替身使 record_event/update_task_plan 抛 OperationalError`（`:28`）
- E4 预期：需要观测真实 `finish_task` 的重复终态事件（`service.py:459-471`，`:76`）

**矛盾**：若 E1/E2 用替身，则**真实 `TaskService` 的幂等缺陷从未被执行**；若 E4 用真实，则 E1/E2 的「写入失败」无法注入到真实 `TaskService` 内部（除非 monkey-patch 方法）。

**建议**：明确分层——
| 场景 | 用真实还是替身 | 理由 |
|---|---|---|
| E1 | **真实 `TaskService` + monkey-patch `update_task_plan` 抛错** | 保留真实 `add_event`/`create` 行为 |
| E2 | **真实 `TaskService` + 替身 Checkpointer** | TaskService 必须真实 |
| E3/E3b | **两者都真实** | 崩溃点不涉及失败注入 |
| E4 | **两者都真实** | 必须观测真实 `finish_task` 重复事件 |

**不接受**「用替身跑 E1 就宣称验证了 TaskService 一致性」。

### X4（**P1**）缺「注入前基线快照」要求

十要素第 3 项「明确测试前后状态」：现有设计只写「预期/恢复后」，**未要求记录注入前的**：
- `tasks` 表行数与状态分布
- `task_events` 最大 `event_id` 与计数
- 三个 SQLite 的文件哈希
- handler 调用计数器初值

**后果**：无法证明「测试期间只发生了预期变化」，也无法排除测试本身污染了隔离库的既有数据。

**建议**：每个场景执行前 `before.json`，执行后 `after.json`，逐项 diff。

### X5（**P2**）并发幂等（T-05）不在覆盖范围

`INSERT OR IGNORE` + `PRIMARY KEY` 的并发行为（谁赢、是否双执行）**无场景覆盖**。该风险独立于 E1-E4。

**建议**：登记为 **E5（并发同 `operation_id`）**，不纳入本次 R2 申请（避免扩大范围），但在 R2 批准文本中明确「不覆盖并发」。

## 3. 隔离要求复核（指令 §6.3）

| 要求 | 复核结果 |
|---|---|
| 全新隔离目录 | ✅ `D:\RE.0_v5_fault_injection`（新分支自 `main@83c2897`） |
| 禁止连接生产数据库 | ✅ 三库全在新目录；且要求构造前做路径断言 |
| 禁止复用阶段 0.5 历史数据库 | ✅ **明确不复用**（`:52`） |
| 禁止复用生产 `root_dir` | ✅ `task_root` 在 `fi_data/` 下 |
| 构造 `TaskService`/`ChatStore` 前完成路径隔离检查 | ✅ 已写入（引用 `store.py:402-406` + `service.py:44` 副作用） |
| 保留测试代码/命令/日志/前后哈希/注入记录/结果/恢复结果/清理报告 | ✅ 7 类齐备（`r2…§7`） |

**隔离要求：6/6 满足。**

## 4. 与 A005-01/03 契约的一致性

| 检查 | 结论 |
|---|---|
| `operation_id` 键语义 | ✅ 一致（`graph_thread_id:step_id`） |
| 三键贯通（`task_id`+`step_id`+`operation_id`） | ⚠ E1-E4 只验证 `operation_id` 与 `task_id`，**未验证 `step_id`→事件关联** |
| Checkpoint ≠ Plan Snapshot | ✅ 设计中未把 Checkpoint 当 Plan 版本 |
| Adapter 不写任务终态 | ⚠ 设计中 `on_execute_done` 由 Adapter 触发 TaskService 写入 → **需明确「触发」还是「执行」**（若 Adapter 直接写终态，违反 B3 边界） |

## 5. 结论

| 项 | 结果 |
|---|---|
| 可提交审批？ | ✅ **可以，但必须先修 X1/X2**（X1 是覆盖缺口，X2 会阻断执行） |
| 覆盖完整性 | **8.5/10**（缺 I3 窗口、缺 before 基线、缺并发） |
| 隔离安全性 | **6/6 满足** |
| 是否已执行 | **否，一个字节都未执行** |
| 状态 | **`NEEDS_REVIEW`**，等待用户裁定 X1~X5 处置 |

> **最重要的一条**：E1-E4 当前设计**无法证明幂等成立**，因为最危险的窗口（执行成功/落账前崩溃）没有场景覆盖。若直接批准原样执行，会得到「4 类全绿但幂等仍不成立」的假阳性结论。
