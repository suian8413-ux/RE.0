# 阶段 0.5 三轮失败修复时间线复核（A003-02）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-02　**权限**：R0/R1　**状态**：ACCEPTED　**等级**：**PARTIALLY_VERIFIED**（用户 F-04 裁定接受）
**来源**：`W/stage0_5/_isolated/logs/driver.jsonl`、`T*.jsonl`、`workflow.jsonl`、`run_all.jsonl`、`W/stage0_5/evidence/run_all_console.log`、主仓 `stage0_5_technical_validation_report.md:83-91`
**未决事项**：前两轮控制台/T*.json 不可复核；三轮中间代码版本不可考

> **执行边界**：本文件为**只读复核**，未重跑任何失败轮次、未运行测试代码、未覆盖/清理任何失败证据（用户裁定第 5 条）。

## 1. 三轮精确算式（按 UTC 分钟分簇 `event=check`）

| 轮次 | 时间 (UTC / GMT+8) | check 总数 | `ok:false` | passed | 与报告 §五 对照 |
|---|---|---:|---:|---:|---|
| 1 | `13:33:02Z` / 21:33:02 | 64 | 15 | **49** | `stage0_5_technical_validation_report.md:87`「49 passed / 15 failed」✅ |
| 2 | `13:35:07Z` / 21:35:07 | 112 | 3 | **109** | `:88`「109 passed / 3 failed」✅ |
| 3 | `13:36:32Z` / 21:36:32 | 124 | 0 | **124** | `:89`「124 passed / 0 failed」✅ |

三轮启动 PID：`run_all.jsonl:1-3` = 50576 / 1604 / 19580。门禁 label 逐轮：`T10_gate.jsonl:4`「（47）」false、`:8`「（106）」true、`:12`「（120）」true。

## 2. 失败修复时间线（指令表格）

| 轮次 | 初始失败 | 根因 | 修改内容 | 回归结果 |
|---|---|---|---|---|
| 1 | 15 项：`T03_stategraph.jsonl:1` `ValueError: 'plan' is already being used as a state key`；`T05_interrupt.jsonl:1-8`（start rc=1、inspect rc=1、KeyError 'state' 等）；`T06_checkpoint_restart.jsonl:1-2`；`T07_task_sync.jsonl:8`；`T09_replanning.jsonl:1`；`T10_gate.jsonl:1,4` | ① 节点名 `plan` 与 State key 冲突（LangGraph 0.2.76）；② `reset_isolated()` 用 `Path.unlink()` 删 SQLite 被沙箱 safe-delete 拦截（`driver.jsonl:1,3` stderr） | ① 节点重命名 `make_plan`（`workflow.py:241-242,247-248`）；② 隔离重置改 `DELETE FROM` 清空表（`common.py:40-46`） | 109 passed / 3 failed |
| 2 | 3 项：`T07_task_sync.jsonl:16` `KeyError: 'action'`；`T09_replanning.jsonl:10`「原失败原因可追踪」false；`T10_gate.jsonl:5` | ① `task_adapter.py:60` 用 `s["action"]` 而步骤键为 `tool`；② `workflow.jsonl:28` 的 `tool_failed` 日志无 `args/operation_id/tool` | ① 改 `s.get("action") or s.get("tool","")`（`task_adapter.py:65`）；② **增强实现日志** `workflow.py:193-195`（`workflow.jsonl:59` 已含 `args/operation_id/tool`）；另加 `fresh=True` 独立 task_root | **124 passed / 0 failed** |
| 3 | 0 | — | — | 全部 10 套件通过，退出码 0 |

**关键判定**：第 2 轮「原失败原因可追踪」的修复是**改进实现日志**而非放宽断言 —— `run_all.py:352` 断言文本三轮未变，`run_all.py` mtime `21:34:57` 落在第 1、2 轮之间、第 2 轮修复期未改动；`workflow.jsonl:28`(无 args) → `:59`(有 args) 为实现层物证。**等级 VERIFIED**。

## 3. 失败证据保留清单（不删除、不覆盖、不抹去）

### 仍在（VERIFIED）

| 证据 | 路径 | 内容 |
|---|---|---|
| rc=1 记录 ×3 | `_isolated/logs/driver.jsonl:1-3` | `start`(13:33:05.594303Z, safe-delete OSError)、`inspect`(13:33:07.828456Z, FileNotFoundError session.json)、`start`(13:33:10.293772Z) |
| rc=7 记录 ×2 | `driver.jsonl:12,22` | 两次 crash（`workflow.py:185 os._exit(7)`） |
| `ok:false` check ×18 | `T03/T05/T06/T07/T09/T10_*.jsonl` | 15(轮1) + 3(轮2)，含 label 与 actual/expected |
| 第 2 轮现场 | `workflow.jsonl:28` | `tool_failed` 仅 `step/error`、无 `args` |
| 三轮门禁 | `T10_gate.jsonl:1,4,5,8,12` | 各轮状态 |
| 三轮启动 | `run_all.jsonl:1-3` | 时间 + `production_hashes` |
| 文字记录 | `stage0_5_technical_validation_report.md:83-91` | 根因/修复/纪律声明（`:91` 承认 console 前两轮被覆盖） |
| 代码物证 | `workflow.py:241-248`、`common.py:40-46`、`task_adapter.py:65`、`workflow.py:193-195` | 最终实现含全部修复 |

### 已丢失 / 不可复核（UNVERIFIED）

| 证据 | 原因 |
|---|---|
| 第 1、2 轮 `run_all_console.log` 输出 | `tee` 覆盖；现文件 12 行 / 414 B，仅第 3 轮 |
| 第 1、2 轮 `T01~T10.json` / `test_results.json` / `session.json` | `run_all.py:436,454,470` + `common.py:224` `write_text` 每轮覆盖；`resume_driver.py:69` 每次 start 覆盖 session |
| 前两轮 `production_hashes_after` | `run_all.jsonl` 只有 start 事件，无 end |
| 三轮中间版本代码 | `stage0_5/` git 未跟踪（`?? stage0_5/`）、`git log --all -- stage0_5/` 为空、无备份 |
| **主仓 logs 归档** | 主仓 `stage0_5/` 只有 `evidence/`、3 个 md、`.lock`；`stage0_5_environment_and_risks.md:40` 要求「清理前必须先归档 evidence/ 与 logs/」**尚未做到** |

## 4. 用户 F-04 裁定落地

| 要求 | 本文件执行 |
|---|---|
| 接受 `PARTIALLY_VERIFIED` | ✅ 三轮失败整体定为 PARTIALLY_VERIFIED；数字与根因文字 VERIFIED，现场完整性 PARTIALLY_VERIFIED |
| 不授权重跑前两轮失败测试 | ✅ 未运行任何测试代码、未调用 `run_all.py`/`resume_driver.py` |
| 不覆盖、不清理剩余失败证据 | ✅ 隔离环境零写入；`git status` 与文件 mtime 未变 |
| 不得把失败轮次从总记录中抹去 | ✅ 本时间线完整保留三轮，含 15/3/0 失败明细 |

## 5. 未决事项 / 任务状态

- 未决：归档 `_isolated/logs/` 到主仓需 R2/单独授权；第 1 轮测试代码改动逐行不可考；前两轮 after 哈希不可考
- 任务状态：**A003-02 子项 ACCEPTED（文档产出）**
