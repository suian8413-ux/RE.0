# 跨进程恢复证据复核（A003-02）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-02　**权限**：R0/R1　**状态**：ACCEPTED　**等级**：**PARTIALLY_VERIFIED**
**来源**：`W/stage0_5/_isolated/logs/resume_driver.jsonl`(23 行)、`driver.jsonl`、`workflow.jsonl`、`W/stage0_5/evidence/T06_checkpoint_restart.json`、`session.json`、`test_results.json`、`W/stage0_5/{workflow,resume_driver,run_all}.py`
**未决事项**：PID 退出码/存活状态、重试语义、23 PID 精确归因的推断性质

## 1. 指令要求的 10 项核对

| # | 项目 | 实际值 | 等级 | 证据 |
|---|---|---|---|---|
| 1 | 进程 PID | 23 个去重 PID（互不相同）；本轮重启链 3 个：**36056 → 49748 → 8168** | PARTIALLY_VERIFIED | `resume_driver.jsonl:1-23`、`:21-23` |
| 2 | 进程启动时间 | 每条含 `ts`（UTC），如 `:21` `13:36:45.220341Z` | VERIFIED | `resume_driver.py:124-125` `log_event(..., pid=os.getpid())` |
| 3 | **进程退出时间** | **未记录**（无 exit 事件） | **UNKNOWN** | 同上；`driver.jsonl` 有 returncode 但无退出时间戳 |
| 4 | 工作流 thread_id | `graph_57e5b079`（末轮） | VERIFIED | `T06_checkpoint_restart.json:22`、`session.json:2`、`driver.jsonl:21` |
| 5 | Checkpoint ID | **证据文件未记录 checkpoint_id**；仅有 thread_id + SQLite 文件 | **UNKNOWN** | `test_results.json` / `T06` 无该字段 |
| 6 | Task ID | 隔离 `task_root/run_5bc05727/...` 中的真实 task_id 见 `T07_task_sync.json`；T06 场景 adapter=None，**无 TaskService task_id** | NOT_APPLICABLE（T06） | `resume_driver.py:76-77` 未传 adapter |
| 7 | operation_id | `graph_57e5b079:s1_inspect` / `:s2_segment` / `:s3_qc` | VERIFIED | `T06_checkpoint_restart.json:25-29` |
| 8 | 恢复前状态 | crash 前 2 个 operation 已落台账；`workflow.jsonl:52` 记录 `event=crash, phase=after_tool_success` | VERIFIED | `driver.jsonl:22` rc=7 |
| 9 | 恢复后状态 | `final_status=done`；3 个 operation 完成；`ledger_count=3` | VERIFIED | `T06_checkpoint_restart.json:24,30` |
| 10 | 工具调用次数 | 每个 operation_id **恰好 1 次** handler 调用 | VERIFIED | `T06_checkpoint_restart.json:25-29` invocations 字典 |

## 2. 23 个 PID 的归因（指令特别要求：不解释为 23 个并发进程）

`resume_driver.jsonl` 23 行、每行一个 `process_start`，**只记 pid/cmd/ts，不记退出码、结果、轮次标签、退出事件**。按时间戳与 `driver.jsonl` cmd 序列关联推断：

| 轮次 | 行 | PID 数 | cmd 序列 | 归类 |
|---|---|---:|---|---|
| 第 1 轮 `13:33Z`（失败） | `:1-3` | 3 | start / inspect / start | 失败轮 + 重试推断；对应 `driver.jsonl:1-3` rc=1 |
| 第 2 轮 `13:35Z` | `:4-13` | 10 | start, inspect, resume, start, badtoken, start, reject, start, crash, recover | 部分失败轮（T07/T09 仍有 3 条 false） |
| 第 3 轮 `13:36Z`（最终成功） | `:14-23` | 10 | start, inspect, resume, start, badtoken, start, reject, **start(36056)**, **crash(49748)**, **recover(8168)** | 最终证据所属轮 |

**23 = 3 + 10 + 10，是三轮累积日志数，不是并发进程数、也不是单次重启链规模。** 构成第 3 轮 T06「start→crash→recover」真实重启链的是 **3 个 PID：36056 → 49748 → 8168**（`resume_driver.jsonl:21-23`）。

**归因限制（PARTIALLY_VERIFIED 的原因）**：
- 「已退出」：日志无 exit/returncode，`driver.jsonl:12/:22` 的 rc=7 只能按时间关联推断 → 所有 PID 存活状态与退出码 **UNKNOWN**
- 「重试」：日志无轮次/重试标识，第 1 轮 3 次调用是否算重试只能按序列推断
- `run_all.py` 主进程 PID（50576/1604/19580，`run_all.jsonl:1-3`）**不计入** `distinct_pids`（`run_all.py:293` 只读 `resume_driver.jsonl`）
- 若某日志行无 `pid`，`run_all.py:295-299` 会追加 `None` 并计入 `set(pids)`；本次 23 行均有 pid，未触发

## 3. 与历史报告表述的差异（不修改历史原文）

| 位置 | 原表述 | 复核结论 |
|---|---|---|
| `stage0_5_technical_validation_report.md:15` | 「**23 个独立 PID**（真实进程重启，非同进程恢复）」 | 数值可复核，但 `run_all.py:292-300` 从**全量累积日志**读取、断言仅 `>=3`；23 中 13 个来自失败轮/非本轮。**该表述放大了本轮重启链规模 → UNVERIFIED / 易误导** |
| `T06_checkpoint_restart.json:31` | `distinct_pids: 23` | 是累积计数，不是本轮链规模 |

处置：仅在 v3 台账与本文件登记差异，**不修改批次 002 历史原始文档**；是否给原报告加注由用户决定。

## 4. crash 实现与恢复路径（代码级实证）

| 项 | 位置 |
|---|---|
| `crash_mode` 判定 | `resume_driver.py:60` |
| 注入 `crash_after_tool` | `resume_driver.py:77` |
| crash 与 resume 共用 `Command(resume=...)` | `resume_driver.py:100-107` |
| recover 用 `invoke(None, config)` 从 checkpoint 继续 | `resume_driver.py:109-116`；`config` 来自 `:73` `config_for(session["thread_id"])` |
| `os._exit(7)` **在 workflow.py 而非 resume_driver.py** | `workflow.py:185`（注释 `:181-184`「工具成功但 checkpoint 未写完即进程终止」） |
| 崩溃现场日志 | `workflow.jsonl:21`（第 2 轮 `graph_5fdfa592:s2_segment`）、`:52`（第 3 轮 `graph_57e5b079:s2_segment`） |
| 幂等保障 | `tool_adapter.py:93-100` 执行前置查台账；`workflow.py:81-86` `stable_operation_id` 不含 plan_version |

## 5. 五项 UNKNOWN 中第 4 项的处置（遵守用户 §10.2）

`stage0_5_environment_and_risks.md:74` 原文「23 个独立 PID 中部分来自失败轮次，去重后的最小必要进程数 → UNKNOWN」。

本复核**新增可判定事实**：本轮 T06 重启链最小必要进程数 = **3**（36056/49748/8168），23 的构成 = 3+10+10。但因①归因为时间戳关联推断、②退出码/存活状态仍不可考、③「精确归因」要求超出日志能力，**原 UNKNOWN 条目保持 UNKNOWN，不擅自改成已解决**（用户裁定 A003-01 第 9 条 / §10.2）。新增事实以 PARTIALLY_VERIFIED 登记。

## 6. 未决事项 / 任务状态

- 未决：Checkpoint ID 未在证据中记录；PID 退出时间/退出码/存活状态 UNKNOWN；原报告 23 PID 表述是否加注待用户决定
- 任务状态：**A003-02 子项 ACCEPTED（文档产出）**；未运行任何测试
