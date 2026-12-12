# A005R-03 E3b 结果三分类规范

**批次**：`V5-BATCH-20261107-005R`｜**任务**：A005R-03
**权限**：R1 文档｜**本文件只定义分类规则，不执行**
**修订对象**：Batch005 `A005_09 §4` E3b 的单层 PASS/FAIL
**核心问题**：E3b 的「复现缺陷」是**预期产出**，不是测试失败；二者混用会导致「为了让测试通过而改断言」
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 为什么需要三分类

Batch005 的 E3b 设计：

> handler 返回后 `os._exit(9)`；**核心**：若实现无「预写意图」，必然重复执行 → 该结果**如实记录为 FAIL**，证明缺口；有 W1 则 0 重跑

这段话在逻辑上是诚实的，但**一旦落到报告里就会歧义**：

- 「E3b = FAIL」——读者会理解为「测试写错了 / 环境坏了 / 需要重跑」
- 而实际含义是「**成功复现了一个真实缺陷**」

**这正是最容易被"修好"的对象**：看到 FAIL，本能反应是调断言、放宽预期、或者跳过。三分类的作用是**从命名上切断这个反应**。

---

## 2. 三分类定义

| 状态 | 定义 | 是缺陷吗 | 需要 R3 吗 | 是否算有效产出 |
|---|---|---|---|---|
| `PASS` | **已有机制**阻止了重复执行（handler 恰好 1 次） | 否 | 否 | 是 |
| `DEFECT_REPRODUCED` | **成功复现**了重复执行窗口（handler ≥ 2 次），且证据链完整 | **是** | **是**（后续单独申请） | **是（高价值）** |
| `TEST_INVALID` | 注入点未命中、或证据不足，**无法判断**是否重复执行 | 未知 | 否（先修测试） | 否（需重做） |

**关键约束**：
- `DEFECT_REPRODUCED` **不得**被改写为 `FAIL`；
- `FAIL` 这个状态词在 E3b 中**被取消**，不再使用；
- `TEST_INVALID` 才是「测试本身有问题」，与缺陷无关。

---

## 3. 判定决策树（先判 TEST_INVALID，再判 PASS/DEFECT）

```
① 注入点是否真的命中？
   ├─ 否（崩溃发生在 handler 之前 / 之后很远）→ TEST_INVALID
   └─ 是 ↓

② 崩溃位置是否在「handler 成功返回后 且 record_operation 落账前」？
   ├─ 否 → TEST_INVALID（注入了错误的窗口，测的不是 I3）
   └─ 是 ↓

③ 崩溃前 handler 是否确实成功？
   ├─ 否（handler 抛异常）→ TEST_INVALID（测的不是 I3）
   └─ 是（有返回值/副作用证据）↓

④ 恢复后 handler 总调用次数？
   ├─ == 1 → PASS
   └─ >= 2 → ⑤

⑤ 重复调用是否由本次恢复引起（而非测试代码自己多调了一次）？
   ├─ 否 → TEST_INVALID（测试自身缺陷）
   └─ 是 → DEFECT_REPRODUCED
```

**决策树的意义**：把「先确认测试有效，再判定结论」写死，防止拿一个注入偏了的测试去宣告「缺陷已复现」——后者会造成虚假的 R3 工作量。

---

## 4. 必录八项（缺一即 TEST_INVALID）

| # | 字段 | 采集方式 | 缺失后果 |
|---|---|---|---|
| 1 | `operation_id` | 从 `AdapterRequest`/台账插入语句取值 | 无法对账 → 测试不可复现 |
| 2 | `handler_call_count` | handler 内计数器（写文件，不用内存） | 无法判定 → 核心字段 |
| 3 | `handler_result` | handler 返回值 + 关键副作用（如写出的文件） | 无法确认「成功」→ 决策树 ③ 失效 |
| 4 | `crash_site` | 崩溃点标记（`os._exit` 前写 marker 文件） | 无法确认窗口 → 决策树 ② 失效 |
| 5 | `ledger_state` | 崩溃后 + 恢复后各读一次 `operation_ledger` 全表 dump | 无法判定是否命中幂等 |
| 6 | `checkpoint_state` | 崩溃后 + 恢复后各 `graph.get_state(config)` | 无法判定图位置 |
| 7 | `task_state` | 崩溃后 + 恢复后各读 `tasks` 表该 `task_id` 行 | 无法判定业务状态 |
| 8 | `handler_reinvoked_after_recovery` | 恢复进程的 handler 计数器增量 | 等价于字段 2 的差分，但需独立记录 |

**为什么字段 2 与字段 8 都要**：字段 2 是累计次数；字段 8 是「恢复阶段新增次数」。若只有累计次数，无法区分「崩溃前调了 2 次」和「崩溃前 1 次 + 恢复后 1 次」——**这两种情况的结论完全不同**（前者是测试自身问题，后者是真缺陷）。

---

## 5. 证据包结构（每场景）

```
evidence/e3b/
├── before.json              # 注入前：DB 哈希、表行数、台账空表
├── marker_crash_site.txt    # os._exit 前写入的最后一句话
├── handler_calls.jsonl      # 每次调用追加一行（pid, ts, args_digest, result）
├── ledger_after_crash.csv   # 崩溃后立刻 dump
├── ledger_after_recovery.csv
├── checkpoint_after_crash.txt
├── checkpoint_after_recovery.txt
├── task_after_crash.txt
├── task_after_recovery.txt
├── result.json              # 最终分类 + 八项字段 + 判定路径
└── console.log
```

`result.json` 必含 `classification_path` 字段，记录走了决策树哪条分支（如 `"①Y→②Y→③Y→④N(2)→⑤Y"`），使分类**可被独立复核**。

---

## 6. 发现重复执行后的处置（硬规则）

| # | 规则 | 原因 |
|---|---|---|
| 1 | **不修复代码** | R3 未授权；且修复会破坏现场 |
| 2 | **不重跑直到通过** | 重跑等于把缺陷洗掉 |
| 3 | **保留完整现场** | `fi_data/` 全目录不清理，含 WAL/SHM 文件 |
| 4 | **作为真实缺陷登记** | 编号 `B005-R03` 更新为「已复现」，附证据路径 |
| 5 | **后续单独申请 R3 修复** | 修复方案（W1 预写意图）需独立评审 |
| 6 | **不在本批次讨论修法** | 避免「边测边改」污染结论 |

**特别说明**：若 E3b 结果为 `DEFECT_REPRODUCED`，本批次**不视为失败**，而视为**达成核心目标**——因为 E3b 存在的意义就是确认这个窗口是否真实存在。

---

## 7. 三种结果对风险登记的影响

| 结果 | `B005-R03` 状态变化 | 后续动作 |
|---|---|---|
| `PASS` | `OPEN` → `MITIGATED`（有机制但未经并发验证） | 仍需 E5 并发专项 |
| `DEFECT_REPRODUCED` | `OPEN` → **`CONFIRMED`**（新增状态词，表示已复现） | 申请 R3 修 W1；修复后需重跑 E3b |
| `TEST_INVALID` | **不变**（`OPEN`） | 修测试后重跑，不计入统计 |

> `CONFIRMED` 是本批次新增的风险状态词，语义为「缺陷已被真实复现且证据完整」，区别于 `OPEN`（怀疑存在）与 `CLOSED`（已修复并验证）。

---

## 8. 与其他场景的分类差异（防止混用）

| 场景 | 状态词集合 | 说明 |
|---|---|---|
| E1 | `PASS` / `FAIL` / `TEST_INVALID` | 常规断言型 |
| E2-A | `PASS` / `FAIL` / `TEST_INVALID` | 常规断言型 |
| E2-B1/B2 | `PASS` / `FAIL` / `TEST_INVALID` | 常规断言型 |
| E3a | `PASS` / `FAIL` / `TEST_INVALID` | 常规断言型 |
| **E3b** | **`PASS` / `DEFECT_REPRODUCED` / `TEST_INVALID`** | **三分类专属** |
| E4 | `PASS` / `FAIL` / `TEST_INVALID` / **`BLOCKED_BY_J05`** | 依赖 `J-05` 裁定 |

**E4 的第四态**：若 `J-05` 未裁定就执行 E4，结果为 `BLOCKED_BY_J05`，**不得**记为 `PASS` 或 `FAIL`。

---

## 9. 状态

| 项 | 状态 |
|---|---|
| 三分类是否已冻结 | **否**，待用户确认 |
| 是否取消 E3b 的 `FAIL` | **建议取消** |
| 是否新增 `CONFIRMED` 风险态 | **建议新增** |
| 是否已执行 | **否**（0 字节） |
| 当前 | `READY_FOR_USER_REVIEW` |
