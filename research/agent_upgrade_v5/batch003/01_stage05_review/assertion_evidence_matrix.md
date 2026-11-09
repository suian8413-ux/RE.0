# 124 项断言逐项证据矩阵（A003-02）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-02　**权限**：R0/R1　**状态**：ACCEPTED　**总体等级**：VERIFIED（计数/执行）/ **PARTIALLY_VERIFIED（有效性）**
**来源**：`W/stage0_5/evidence/T01~T10.json`、`W/stage0_5/run_all.py`、`W/stage0_5/common.py:200-218`、`W/stage0_5/_isolated/logs/*.jsonl`
**未决事项**：`B003-OBS-01` 恒真断言；第 1 轮测试代码改动不可考

## 1. 字段口径

| 字段 | 含义 |
|---|---|
| assertion_id | 套件内序号 |
| test_name | 断言 label（来自 `Checks.check/eq`） |
| test_file | `run_all.py` 行号 |
| expected / actual | `eq()` label 内含 `actual=/expected=`；`check()` 为布尔 |
| pass | `ok` 字段 |
| evidence_file | `W/stage0_5/evidence/<套件>.json` + `_isolated/logs/<套件>.jsonl` |
| verification | 独立核验结果 |

> `Checks.result()`（`common.py:215-218`）把通过项放 `checks`、失败项放 `failures`；故 `len(checks) == passed` 仅因本轮 `failed=0`。**不得用 checks 长度当断言总数**。

## 2. 套件级矩阵

| 套件 | assertion_id | 断言数 | test_file（run_all.py 行） | evidence_file | pass | verification |
|---|---|---:|---|---|---|---|
| T01_environment | T01-01~06 | 6 | 57,58,59,63,67,68 | `T01_environment.json:3-4,13` | 6/6 | VERIFIED |
| T02_langchain_model | T02-01~15 | 15 | 79,80,83,87,88,92*,94,98*,100,104,105,113,114,115,120,121,123 | `T02_langchain_model.json:3-4,11-12` | 15/15 | VERIFIED（*: 92/98 为 try 分支 False 哨兵，未执行；94/100 为 except 分支，证明异常真实触发） |
| T03_stategraph | T03-01~18 | 18 | 134(×5),135,142(×5),143,144,145,146,156,157,159 | `T03_stategraph.json:3-4` | 18/18 | VERIFIED |
| T04_tool_registry | T04-01~14 | 14 | 168,169,172,173,178*,180,186*,188,193,194,195,199*,201,206*,208,211,212,214 | `T04_tool_registry.json:3-4,10-11,15-16` | 14/14 | VERIFIED（*: 4 个 try 分支哨兵未执行，except 分支证明异常触发） |
| T05_interrupt | T05-01~20 | 20 | 222,223,225,226,229,230,232,234,238,239,240,241,246,247,249,250,255,256,257,**259** | `T05_interrupt.json:3-4,25` | 20/20 | **PARTIALLY_VERIFIED**（T05-20 为恒真断言，见 §3） |
| T06_checkpoint_restart | T06-01~13 | 13 | 267,271,273,276,277,279,280,281,283,284,286,288,**300** | `T06_checkpoint_restart.json:3-4` | 13/13 | **PARTIALLY_VERIFIED**（T06-13 读累积日志，见 §3） |
| T08_idempotency | T08-01~05 | 5 | 313,322,323,325,326 | `T08_idempotency.json:3-4` | 5/5 | VERIFIED |
| T09_replanning | T09-01~09 | 9 | 339,340,341,342,343,344,348,349,352 | `T09_replanning.json:3-4` | 9/9 | VERIFIED（第 2 轮 `:10` 曾 false，第 3 轮通过且断言文本未变） |
| T07_task_sync | T07-01~20 | 20 | 364,368,370,373(×4),382,383,385,387,390~398 | `T07_task_sync.json:3-4` | 20/20 | VERIFIED |
| T10_gate | T10-01~04 | 4 | 447,449,451,**452** | `T10_gate.json:3-4,9` | 4/4 | **PARTIALLY_VERIFIED**（T10-04 阈值 90 < 实际 120） |

**总数**：`6+15+18+14+20+13+5+9+20 = 120` + `4` = **124**；`test_results.json:6-7`、`run_all_console.log:11`、`run_all.py:461` 交叉印证。

## 3. 六类风险检查（指令 A003-02 第三步）

| 检查项 | 结论 | 证据 |
|---|---|---|
| 每个断言是否确实执行 | ✅ 是（终轮 124 条 `event=check` 全 `ok=true`） | `_isolated/logs/T*.jsonl` 终轮分簇；静态调用点 131−6(未执行 try 分支)−1(未触发兜底)=124 |
| 是否存在跳过 | ❌ 无 | `Grep` `^\s*#.*c\.(check\|eq)` 与 `TODO\|skip\|xfail` 无匹配 |
| 是否存在测试被禁用 | ❌ 无 | `SUITES`（`run_all.py:403-413`）含全部 9 套件，无注释 |
| **是否存在异常被吞掉** | ⚠ 1 处（不影响断言） | `run_all.py:298-299` `except json.JSONDecodeError: pass`（PID 日志解析）；481 行均可解析。套件级兜底 `run_all.py:427-431` 把异常计入 failed，**不吞** |
| **是否存在测试预期被放宽** | ⚠ **2 处** | `run_all.py:452` 门禁 `>=90`（实际 120）；`run_all.py:300` `>=3`（累积日志 23）。第 2 轮修复的「失败原因可追溯」断言文本 `run_all.py:352` **未改**，改的是实现日志（`workflow.jsonl:28`→`:59`） |
| **是否存在「修改测试掩盖实现错误」** | **PARTIALLY_VERIFIED（不能证明全程无）** | 第 2 轮有实现层强证据 + `run_all.py` mtime `21:34:57` 未变；但 `stage0_5/` git 未跟踪（`?? stage0_5/`）、无中间版本 → **第 1 轮断言改动逐行不可考 → UNKNOWN** |

## 4. 恒真断言与新观察项

| ID | 内容 | 证据 | 影响 |
|---|---|---|---|
| **`B003-OBS-01`**（新登记，P2/OPEN，责任 D 线） | `run_all.py:259` `c.check(True, "确认请求可追溯（interrupt payload 含 plan/task_id/token）")` 硬编码 True，不验证 payload | 收录于 `T05_interrupt.json:25`；`driver.jsonl:4-5` 的 start/inspect stdout 片段也未含该 payload 字段 | 「确认请求可追溯」这一结论实际 **UNKNOWN**；124 项中 1 条无验证力 |

> 该观察项**不修改历史代码、不重跑测试**（用户裁定 F-04 / 严格禁止 R2）。仅在 v3 风险登记与本报告登记。

## 5. 主仓与 W 证据同源性

`md5sum` 比对 `W/stage0_5/evidence/` 13 个文件与主仓 `research/agent_upgrade_v5/stage0_5/evidence/` **逐文件字节级一致** → 主仓报告引用的证据未被改写（VERIFIED）。但 `_isolated/logs/` 未在主仓归档 → 失败明细仅存 W（PARTIALLY_VERIFIED）。

## 6. 未决事项 / 任务状态

- 未决：`B003-OBS-01` 处置（需 R2）、第 1 轮测试代码改动不可考、lock 与实际安装版本一致性未核验
- 任务状态：**A003-02 子项 ACCEPTED（文档产出）**；未运行任何测试
