# A005R-02 E2 Checkpointer 双层测试设计

**批次**：`V5-BATCH-20261107-005R`｜**任务**：A005R-02
**权限**：R0 只读 + R1 文档｜**本文件只设计，不执行**
**修订对象**：Batch005 `A005_09 §4` 的 E2 场景（原设计单层，用替身 Checkpointer）
**核心原则**：**E2-A 的证据不能被当作 E2-B 的证据**
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 原 E2 设计的问题

Batch005 `A005_09` 的 E2：

> 注入点：`on_execute_done` 后、Checkpointer `put` 前
> 注入方式：替身 Checkpointer `put` 抛异常

**问题**：替身 Checkpointer 是一个普通 Python 对象，它的 `put()` 只做「抛异常」这一件事。因此该测试**只能**证明：

- 业务代码是否捕获了这个异常；
- 捕获后是否回滚已成功的业务操作；
- 是否无条件重跑。

它**不能**证明任何与 SQLite 有关的事实：是否真的落盘、事务是否提交、崩溃后能否读取、WAL 是否回滚、连接是否泄漏、是否存在部分提交。

**更危险的推论**：如果 E2-A 通过，很容易被叙述为「Checkpoint 异常场景已验证」——这是**用控制流测试冒充持久化测试**。

---

## 2. 双层设计

### 2.1 E2-A：控制流异常注入（替身）

| 项 | 内容 |
|---|---|
| **目的** | 验证**业务代码对 Checkpoint 写失败的反应**，不验证 SQLite |
| **Checkpointer** | 替身（实现 `BaseCheckpointSaver` 最小接口，`put()` 抛指定异常） |
| **注入点** | `on_execute_done` 返回后、Checkpointer `put()` 调用时 |
| **注入异常类型** | `sqlite3.OperationalError("database is locked")`（模拟最可能的真实错误） |
| **断言** | 见 §2.2 |
| **证据** | 调用序列日志（记录 `put` 被调用次数）、业务侧 DB 状态、任务状态、异常传播路径 |
| **单次耗时** | < 5s（纯内存） |

**E2-A 断言清单**：

| # | 断言 | 通过标准 | 若失败说明 |
|---|---|---|---|
| A1 | `put()` 恰好被调用 **1 次** | == 1 | 重试逻辑不受控 |
| A2 | 异常**被捕获**，不导致进程退出 | 进程存活、返回明确错误 | 未捕获 → 崩溃 |
| A3 | 已成功的业务操作**不被回滚** | 业务表行数不变 | 过度回滚 → 数据丢失 |
| A4 | 任务**不永久停留在 `RUNNING`** | 终态 ∈ {`FAILED`,`INTERRUPTED`} | 状态悬挂 |
| A5 | **不无条件重跑** handler | handler 调用次数 == 1 | 重复执行副作用 |
| A6 | 不一致**被识别**（不是被忽略） | 产生明确日志/事件或抛出特定错误 | 静默不一致 |

### 2.2 E2-B：真实 SQLite Checkpointer 持久化验证

**分三个子场景，逐级加严**。

#### E2-B1：持久化正向契约（无异常注入）

| 项 | 内容 |
|---|---|
| **目的** | 证明 `SqliteSaver` 真的落盘、且跨连接可读 |
| **做法** | ① `with SqliteSaver.from_conn_string(db) as saver:` → `graph.invoke(...)` 执行到某 step → 记录 `thread_id` → 退出 `with`（连接关闭）<br>② 检查 `db` 文件存在、大小 > 0、`checkpoints` 表行数 > 0<br>③ **重新** `with SqliteSaver.from_conn_string(db) as saver2:` → `graph.get_state(config)` → 断言能读到 ① 的状态 |
| **断言** | B1-1 文件存在且 > 0 字节；B1-2 表行数 ≥ 1；B1-3 新连接能读到相同 `step_id` 与状态值；B1-4 `saver` 关闭后无 `.db-wal` 残留未合并（或残留但有 `.db-shm`，属正常 WAL） |
| **能证明** | 落盘真实、跨连接可读、`from_conn_string` 生命周期语义 |
| **不能证明** | 崩溃时的一致性 |

#### E2-B2：进程硬退出后的完整性

| 项 | 内容 |
|---|---|
| **目的** | 证明「进程在 `put` 之前/之后硬退出」时 SQLite 的恢复行为 |
| **做法** | 子进程 `os._exit(N)`（**不是** `sys.exit`，不触发 `finally`/`atexit`），分两个注入点：<br>B2-a：`put()` 调用**前**硬退出<br>B2-b：`put()` 返回**后**、下一个节点执行前硬退出 |
| **断言** | B2-a：DB 可打开、无损坏、该 step 的 Checkpoint **不存在**（`get_state` 返回上一 step）；B2-b：DB 可打开、该 step 的 Checkpoint **存在**且可读；两者均：`PRAGMA integrity_check` == `ok` |
| **能证明** | SQLite 在硬退出下的原子性、WAL 回滚、`integrity_check` 通过 |
| **不能证明** | 高并发下的锁竞争 |

#### E2-B3：并发与锁（**建议列为后续专项，不在本次 R2**）

| 项 | 内容 |
|---|---|
| **目的** | 验证 `SqliteSaver` 在多线程/多进程下的锁行为（对应 `UNKNOWN #5`） |
| **为何不在 R2** | 需要构造并发写同一 `thread_id`，且失败模式不确定（可能死锁、可能 `database is locked`）；一旦挂起会污染整轮证据。**风险高于收益** |
| **处置** | 登记为 `E5`（并发专项），单独申请 |

---

## 3. 证据边界对照（本设计的核心表）

| 事实 | E2-A | E2-B1 | E2-B2 |
|---|---|---|---|
| 业务代码是否捕获 put 异常 | ✅ | ❌ | ❌ |
| 业务操作是否被回滚 | ✅ | ❌ | ⚠ 间接 |
| 是否无条件重跑 | ✅ | ❌ | ⚠ 间接 |
| Checkpoint 真的落盘 | ❌ | ✅ | ✅ |
| 跨连接可读 | ❌ | ✅ | ✅ |
| 硬退出后 DB 完整 | ❌ | ❌ | ✅ |
| put 前 vs 后状态差异 | ❌ | ❌ | ✅ |
| 锁竞争 | ❌ | ❌ | ❌ |

**使用规则**：
- 引用「Checkpoint 异常已处理」时，**只能**引用 E2-A 的 A1~A6；
- 引用「Checkpoint 持久化正常」时，**只能**引用 E2-B1 的 B1-1~B1-4；
- 引用「崩溃后 Checkpoint 一致」时，**只能**引用 E2-B2；
- **任何情况下不得把 E2-A 通过表述为「E2 通过」**。

---

## 4. E2-B 在 R2 范围内是否安全

| 检查项 | 结论 |
|---|---|
| 是否需要新建 venv | 否（沿用 E1-E4 的隔离 venv） |
| 是否需要真实 `TaskService` | **否**（E2-B 只测 Checkpoint 层，可独立于业务） |
| 是否需要真实工具 | 否（用 mock 节点） |
| 是否会写生产 | **否**（`SqliteSaver` 指向 `<isolated>/fi_data/checkpoints.sqlite`） |
| 是否需要 monkey-patch 库内部 | **否**（E2-B 用 `os._exit` 而非改库代码） |
| 是否需要多进程 | **是**（B2 必须独立进程，否则 `os._exit` 杀掉测试进程） |
| 风险点 | `from_conn_string` 的 context manager 若未正确关闭，可能残留锁 → 需在 driver 中强制 `gc` + 显式 `close` |

**结论：E2-B1 与 E2-B2 可在 R2 内安全实现。E2-B3 不在本次范围。**

---

## 5. 拟定文件结构（获批后新建，全部在隔离目录）

```
fault_injection/
├── e2_common.py          # 最小 StateGraph（3 节点）、mock 工具、断言工具
├── e2a_stub_saver.py     # 替身 Checkpointer（实现 BaseCheckpointSaver 最小接口）
├── e2a_driver.py         # E2-A：单进程，注入 put 异常
├── e2b1_driver.py        # E2-B1：两段 with，验证落盘与跨连接可读
├── e2b2_driver.py        # E2-B2：子进程 os._exit(前/后)，父进程校验完整性
└── evidence/
    ├── e2a_{result.json, console.log, call_trace.txt}
    ├── e2b1_{result.json, console.log, db_stats.txt, state_dump.txt}
    └── e2b2_{result.json, console.log, integrity_before.txt, integrity_after.txt}
```

**预计修改主仓文件数：0。**

---

## 6. 通过判定

| 场景 | 通过条件 |
|---|---|
| E2-A | A1~A6 全过；任一不过 → `TEST_INVALID` 或 `DEFECT_REPRODUCED`（按 A005R-03 分类） |
| E2-B1 | B1-1~B1-4 全过 |
| E2-B2 | B2-a 与 B2-b **双向**都对；`integrity_check` == `ok` |

**禁止**：
- 用 E2-A 的结果补 E2-B 的结论；
- 在 E2-B2 中用 `sys.exit()` 代替 `os._exit()`（会走 `finally`，失去崩溃语义）；
- 在 E2-B 中 monkey-patch `SqliteSaver` 的方法（等于把 B 降级为 A）。

---

## 7. 与 E3b 的关系

E2 与 E3b 的交界在「`put` 之后、业务落账之前」：

| 场景 | 崩溃点 | 主要断言 |
|---|---|---|
| E2-B2-b | `put` 返回后 | Checkpoint 存在 |
| **E3b** | handler 成功后、`record_operation` INSERT 前 | **handler 是否重跑** |

两者**不重叠**：E2-B2 只看 Checkpoint 层，E3b 只看幂等台账层。**必须分别执行、分别报告。**

---

## 8. 状态

| 项 | 状态 |
|---|---|
| 本设计是否可执行 | **否**（需 R2-1 批准） |
| 是否已编写任何代码 | **否**（0 字节） |
| E2-A 是否可替代 E2-B | **否，明确禁止** |
| E2-B3 是否在本次范围 | **否**，登记为 E5 专项 |
| 当前 | `READY_FOR_USER_REVIEW` |
