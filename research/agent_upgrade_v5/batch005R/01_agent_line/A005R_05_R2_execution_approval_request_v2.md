# A005R-05 R2 执行审批申请 v2

**批次**：`V5-BATCH-20261107-005R`｜**任务**：A005R-05
**性质**：R2 授权申请（**申请，不是授权；本文件不构成任何执行许可**）
**状态**：`READY_FOR_USER_REVIEW`
**替换对象**：Batch005 `A005_09_R2_execution_approval_request.md`（v1）
**本批次是否已执行**：**否**。未建 worktree、未建 venv、未装依赖、未写测试代码、未运行

---

## 0. v2 相对 v1 的六处实质变更

| # | 变更 | 原因 | 影响 |
|---|---|---|---|
| **V-1** | **E4 从本申请剥离**，改为「待 `J-05` 裁定后单独申请」 | v1 的 E4 假设了不存在的独立协调层（`A005R_01`、`J-05`） | 申请范围缩小，E4 不再阻塞其余 4 场景 |
| **V-2** | E2 拆为 **E2-A / E2-B1 / E2-B2** | v1 用替身冒充真实 Checkpointer（`A005R_02`） | 证据能力明确分离 |
| **V-3** | E3b 结果改 **三分类**（取消 `FAIL`） | 复现缺陷 ≠ 测试失败（`A005R_03`） | 防止「为通过而改断言」 |
| **V-4** | 路径检查从 3 库扩至 **12 类资源 + 5 层检查** | v1 漏日志/证据/CSV/临时文件（`A005R_04`） | 隔离覆盖完整 |
| **V-5** | worktree 基线写**完整 40 位哈希** | 短引用有歧义风险（指令 A005R-05 要求） | 可复现 |
| **V-6** | 新增「异常停止条件」与「现场保留」独立章节 | v1 只有「失败保留」一句话 | 可审计 |

---

## 1. 精确执行范围

| 项 | 内容 |
|---|---|
| **执行场景** | `E1`、`E2-A`、`E2-B1`、`E2-B2-a`、`E2-B2-b`、`E3a`、`E3b`（共 7 个子场景） |
| **不执行** | `E4`（待 `J-05`）、`E2-B3`（并发，登记 E5）、`E5`（并发专项）、任何真实工具调用 |
| **申请权限** | **仅 R2**（隔离测试代码编写与运行） |
| **不申请** | R3（主仓业务代码）、R4（生产数据/DDL）、生产依赖安装、真实分割、受保护文件修改 |
| **主仓文件修改数** | **0** |
| **预计产物** | 7 份 `result.json` + 7 份 `console.log` + 12 类路径清单 + 前后哈希 + 台账 dump + 完整性报告 |
| **预计耗时** | < 10 分钟（全部为进程内/子进程短任务，无模型推理） |
| **是否需要 GPU** | **否** |
| **是否需要网络** | 仅 pip 装 3 个包（隔离 venv，镜像源） |

---

## 2. 新建 worktree 方案

| 项 | 值 |
|---|---|
| 路径 | `D:/RE.0_v5_fault_injection` |
| 分支 | `feature/v5-fi`（新分支） |
| **基线（完整哈希）** | **`83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`** |
| 命令 | `git worktree add -b feature/v5-fi "D:/RE.0_v5_fault_injection" 83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| 校验 | `git -C D:/RE.0_v5_fault_injection rev-parse HEAD` 必须等于上述完整哈希（**逐字符比对，不接受短哈希**） |
| 是否影响主仓 | 否（新增工作树目录 + 新增分支引用；主仓工作区文件不变） |
| 是否包含模型权重 | **是**（实测 `git ls-files models/` = 3 个 `.pth`，共 ~45MB，非 LFS） |
| 是否包含 `data/raw` | **否**（`.gitignore:2`）→ 本申请**不需要** raw 数据 |
| 是否包含 `output/` | **否**（`.gitignore:6`）→ 首次运行时自动创建 |
| 是否包含 `.venv` | **否**（`.gitignore:21`）→ 见 §3 |

---

## 3. 独立 venv 方案

| 项 | 值 |
|---|---|
| 路径 | `D:/RE.0_v5_fault_injection/.venv_fi` |
| **创建命令（修正后）** | `"D:/RE.0/.venv/Scripts/python.exe" -m venv "D:/RE.0_v5_fault_injection/.venv_fi"` |
| 为何用主仓 python 创建 | 隔离目录内**尚无** python；用「被创建对象的 python 创建自身」是 v1 的鸡生蛋缺陷（`A005_08 §X2`） |
| 依赖（3 个，锁定版本） | `langgraph==0.2.76`、`langchain-core==0.3.29`、`langgraph-checkpoint-sqlite==2.0.1` |
| 安装命令 | `"<ISO>/.venv_fi/Scripts/python.exe" -m pip install --no-cache-dir --index-url https://mirrors.cloud.tencent.com/pypi/simple/ --trusted-host mirrors.cloud.tencent.com langgraph==0.2.76 langchain-core==0.3.29 langgraph-checkpoint-sqlite==2.0.1` |
| 是否装生产依赖 | **否**。不装 torch/trimesh/flask/pydantic |
| 是否复用主仓 venv | **否**（只借用其 `python.exe` 作为 venv 创建器，创建后完全独立） |
| 校验 | `<ISO>/.venv_fi/Scripts/python.exe -c "import langgraph, langchain_core; print('ok')"` |

**风险声明**：`langgraph-checkpoint-sqlite==2.0.1` 会自带 `aiosqlite`/`sqlite3` 依赖，与生产 `pydantic 2.14.3`（`S05-R05` UNKNOWN）**是否冲突未知**——但因为 venv 独立，**冲突不影响主仓**。

---

## 4. 三库物理隔离

严格按 `A005R_04` 执行。摘要：

| 库 | 绝对路径 | 创建者 |
|---|---|---|
| Checkpoint | `<ISO>/fi_data/checkpoints.sqlite` | `SqliteSaver.from_conn_string` |
| TaskService | `<ISO>/fi_data/task_root/output/agent/agent_context.db` | `TaskService.__init__`（`store.py:86/110`） |
| 幂等台账 | `<ISO>/fi_data/operation_ledger.sqlite` | `e3_driver.py::ensure_ledger()` |

**12 类可写资源**（含 `tasks.jsonl`、`plans/`、`audit.jsonl`、`logs/`、`evidence/`、`*.csv`、`tmp/`、`artifacts/`、`renders/`、`reports/`）全部纳入路径检查。

**5 层检查**：绝对路径 → `resolve`+`is_relative_to` → 符号链接拒绝 → 字符串黑名单 → 父目录存在性。

**临时文件额外处理**：同时设 `TMPDIR`/`TEMP`/`TMP` 环境变量 **与** `tempfile.tempdir`（模块级缓存，缺一不可）。

---

## 5. 真实 TaskService 装配方式

| 项 | 做法 | 为什么 |
|---|---|---|
| **装配** | `TaskService(root_dir=<ISO>/fi_data/task_root, registry=<mock registry>)` | 用**真实类**，让真实 `_recover_stale()`/`finish_task()` 被执行 |
| **root_dir** | 指向 `fi_data/task_root`，让它自己算出 `output/agent/agent_context.db` | **不改 `store.py`**；改结构就变成改被测代码 |
| **registry** | 最小 mock registry（1 个假工具） | E1/E3 不测工具实现，只测状态流转 |
| **禁止** | 用替身 `TaskService` 替换整个类 | 会导致真实 `finish_task` 幂等缺陷（`S05-R07`）**永不被执行**（`A005_08 §X3`） |
| **允许** | monkey-patch **单个方法**（如 `update_task_plan` 抛异常） | 这是注入手段，不是替换被测对象 |
| **禁止** | monkey-patch `_recover_stale` 本身 | 它是被测对象之一 |

**判据**：若某个测试中 `TaskService` 的任何公开方法被整体替换，该测试**作废**。

---

## 6. 七个场景的完整注入点

| 场景 | 注入点（精确） | 注入方式 | 核心断言 | 证据 |
|---|---|---|---|---|
| **E1** | Checkpoint 已写、`TaskService.update_task_plan()` 调用时 | monkey-patch 该方法抛 `sqlite3.OperationalError` | 工具调用 **1 次**；任务不永久 `RUNNING`（**必须先起第二个进程**——`_recover_stale` 只在 `TaskService.__init__` 触发，同进程内不会重跑）；Checkpoint 不被重判为未执行 | `before/after/result` + 调用序列 + **进程 A/B 标记** |
| **E2-A** | `on_execute_done` 返回后、替身 `put()` 内 | 替身 saver `put()` 抛 `OperationalError("database is locked")` | A1~A6（见 `A005R_02 §2.1`） | `call_trace.txt` + 6 断言 |
| **E2-B1** | 无异常 | 两段 `with SqliteSaver.from_conn_string(db)` | B1-1~B1-4：文件/行数/新连接可读/WAL | `db_stats.txt` + `state_dump.txt` |
| **E2-B2-a** | `put()` 调用**前** | 子进程 `os._exit(21)` | DB 完整、该 step Checkpoint **不存在** | `integrity_after.txt` |
| **E2-B2-b** | `put()` 返回**后** | 子进程 `os._exit(22)` | DB 完整、该 step Checkpoint **存在且可读** | 同上 |
| **E3a** | 工具成功后、Checkpoint 与 TaskService 两次写之间 | 独立进程 `os._exit(7)` | 中断位置可识别；收敛到确定态；事件无空洞 | 事件序列 diff |
| **E3b** | handler 成功返回后、`record_operation` 的 INSERT **之前** | 独立进程 `os._exit(9)` | **三分类**（`A005R_03`）：`PASS` / `DEFECT_REPRODUCED` / `TEST_INVALID` | 八项必录字段 |

**E4（不在本申请）**：待 `J-05` 裁定后，按其结论重写注入点与断言。

---

## 7. before / after / result 三类证据

| 类 | 内容 | 采集时机 |
|---|---|---|
| `before.json` | ① 生产四文件哈希 ② 隔离目录 12 类路径清单（应为空或仅预建） ③ 三库状态（应为 `ABSENT`） ④ 隔离 venv 包清单 | 每场景**开跑前** |
| `after.json` | ① 生产四文件哈希（须 == before） ② 三库哈希/大小/行数 ③ 12 类路径实际清单 ④ `PRAGMA integrity_check` | 每场景**结束后**（含失败） |
| `result.json` | ① 分类（`PASS`/`DEFECT_REPRODUCED`/`TEST_INVALID`/`FAIL`） ② 断言逐项 ③ 判定路径 ④ 异常/堆栈 | 每场景结束 |

**强制**：`before.json` 若缺失，该场景 `result.json` 必须标 `TEST_INVALID`——**没有基线就无法证明「前后一致」**（`A005_08 §X4` 的修正）。

---

## 8. 生产哈希检查

| 时点 | 动作 |
|---|---|
| 整轮开始前 | 记录四文件 + plans 计数（写入 `preflight_hash.json`） |
| 每场景前 | 复核（轻量，只 `stat` + `sha256`） |
| 每场景后 | 复核 |
| 整轮结束 | 复核 + 与 `preflight_hash.json` 逐字节比对 |

**任一不一致 → 立即 `SystemExit(12)` + 中止整轮 + 保留现场**（不继续跑剩余场景）。

---

## 9. 异常停止条件（触发即整轮终止）

| # | 条件 | 动作 |
|---|---|---|
| 1 | 生产四文件任一哈希变化 | 中止 + 保留现场 + 报告 |
| 2 | 任一路径检查 L1~L5 失败 | 中止（**不降级为警告**） |
| 3 | `PRAGMA integrity_check` != `ok` | 中止 |
| 4 | 发现写入命中生产黑名单 | 中止 |
| 5 | 隔离目录出现非预期文件（不在 12 类清单内） | 中止 |
| 6 | `TaskService` 被整体替换（代码审查发现） | 中止 |
| 7 | venv 中出现生产依赖（torch/flask 等） | 中止 |
| 8 | 任一场景耗时 > 120s | 中止（防挂起） |

**"中止"的定义**：停止后续场景、不清理现场、写 `ABORTED.json`（含触发条件与现场路径）、报告。

---

## 10. 失败现场保留策略

| 情形 | 处理 |
|---|---|
| 任一场景 `FAIL` / `TEST_INVALID` | **保留** `fi_data/` 全目录（含 WAL/SHM）+ `evidence/` |
| E3b = `DEFECT_REPRODUCED` | **保留**（这是最有价值的现场） |
| 全部 `PASS` | 保留 `evidence/`，`fi_data/` 可提议清理（需 `R2-4`） |
| 触发 §9 任一条件 | **保留全部**，不清理 |

**永不删除**：`evidence/`、`result.json`、`console.log`、`preflight_hash.json`。

---

## 11. E2 替身与真实 Checkpointer 的证据边界

| 结论表述 | 允许引用的场景 | **禁止**引用 |
|---|---|---|
| 「业务代码能处理 Checkpoint 写失败」 | E2-A | — |
| 「Checkpoint 真的落盘且可读」 | E2-B1 | E2-A |
| 「硬退出后 Checkpoint 一致」 | E2-B2 | E2-A / E2-B1 |
| 「E2 通过」 | **任何单一场景都不足以支持此表述** | 全部 |

**硬规则**：报告中**不得出现**「E2 通过」这一整体结论，只能出现「E2-A 通过」「E2-B1 通过」「E2-B2 通过」。

---

## 12. E4 架构假设与 J-05 的关系

| 项 | 说明 |
|---|---|
| v1 的 E4 假设 | 「独立恢复协调层」（`A005_09 §9 L5` 自述） |
| 代码实际 | **无此层**。`_recover_stale()` 在 `TaskService.__init__` 同步执行（`service.py:44`），是单侧孤儿清理，不是多源对账 |
| 结论 | v1 的 E4 **测的是不存在的架构**，其结果无论 PASS/FAIL 都无意义 |
| 本申请处置 | **E4 移出本申请**。待 `J-05` 裁定后，按裁定结论重写 E4 的注入点与断言，再单独申请 |
| 若 `J-05` 选方案 A（TaskService 主导） | E4 断言变为：「TaskService 标 `INTERRUPTED` 后，图恢复请求必须被拒绝」 |
| 若 `J-05` 选方案 B（独立协调层） | E4 需先实现协调层（R3），届时 E4 才可写 |

**因此：本申请不含 E4，也不承诺 E4 的时间。**

---

## 13. 授权清单（请逐项批准/否决）

| ID | 授权项 | 范围 | 不批准的后果 |
|---|---|---|---|
| **R2-1** | 批准执行 §6 的 **7 个子场景**（E1/E2-A/E2-B1/E2-B2-a/E2-B2-b/E3a/E3b） | 仅隔离环境 | 4 项 P0/P1 风险（`R03`/`R16`/`R22` + `R20` 的一半）无法关闭 |
| **R2-2** | 若 E3b = `DEFECT_REPRODUCED`，**接受为已知缺陷**并进入后续 R3，而非视为失败中止 | 分类口径 | E3b 一旦复现缺陷就会被误判为「测试失败」，可能导致重跑洗掉证据 |
| **R2-3** | 批准新建 `D:/RE.0_v5_fault_injection` worktree + `.venv_fi` + 安装 3 个包 | 环境创建 | `R2-1` 无法执行 |
| **R2-4** | 批准在**全部 PASS** 的前提下清理 `fi_data/`（`evidence/` 永久保留） | 清理 | 磁盘残留（低风险） |
| **R2-5** | 是否同意 **E4 暂缓**，待 `J-05` 裁定后单独申请 | 范围 | 若不同意，需先裁定 `J-05` 才能批准 R2-1 |

**建议：R2-1~R2-4 全部批准；R2-5 选择「同意暂缓」。**

---

## 14. 如实声明的限制（7 项）

| # | 限制 |
|---|---|
| L1 | **不覆盖并发幂等**（`INSERT OR IGNORE` 竞争）→ E5 专项，未申请 |
| L2 | **不覆盖真实工具**（全部 mock），`predictor.py` 不参与 |
| L3 | **不覆盖 LangGraph 1.x**（锁定 0.2.76） |
| L4 | 超时线程不可强杀（`protocol.py:71-72`）可能让后台重复产生副作用；E1/E3 仅观测不修复 |
| L5 | **E4 不在范围**（`J-05` 未裁定） |
| L6 | `finish_task` 幂等整改属 R3，不在本申请 |
| L7 | **不验证 SSE / Web 层**（E1-E4 不启动 Flask） |

---

## 15. 申请结论

| 项 | 值 |
|---|---|
| 覆盖场景 | 7 个子场景 |
| 十要素完整性 | **10/10**（含 before 基线、三分类、证据边界、停止条件） |
| 隔离安全性 | **12 类资源 × 5 层检查** |
| 覆盖完整性 | **9/10**（并发未覆盖，已声明 L1） |
| 主仓改动 | **0** |
| 当前执行状态 | **未执行（0 字节）** |
| 当前状态 | **`READY_FOR_USER_REVIEW`** |

**本文件不构成执行授权。用户明确批准 `R2-1`~`R2-5` 后，方可在后续批次执行。**
