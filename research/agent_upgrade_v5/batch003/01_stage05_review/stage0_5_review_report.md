# 阶段 0.5 原始证据复核报告（A003-02）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-02　**主责**：A 线（D 协助）　**权限**：R0/R1　**状态**：ACCEPTED（文档产出）
**总体证据等级**：**PARTIALLY_VERIFIED**　**执行方式**：只读复核，**未重跑任何验证、未运行测试代码、未写入隔离环境任何文件**
**来源**：`D:\RE.0_v5_stage05_langgraph\stage0_5\`（代码 8 个 .py、evidence 13 文件、`_isolated\logs\` 16 jsonl 481 行）、`D:\RE.0\research\agent_upgrade_v5\stage0_5\`、批次 001/002 报告
**未决事项**：恒真断言 `B003-OBS-01`、前两轮证据缺失（用户已接受）、5 项 UNKNOWN 保持

## 1. 五步复核结果

| 步骤 | 结果 | 等级 | 交付 |
|---|---|---|---|
| ① 确认隔离环境 | worktree/分支/HEAD/venv 3.11.3/lock 29 包/8 个 .py/evidence 13/`_isolated` 全部存在，未清理 | VERIFIED | 本文件 §2 |
| ② 核对依赖 | lock 29 行；`langgraph==0.2.76`、`langchain-core==0.3.29`、`langgraph-checkpoint-sqlite==2.0.1`、`pydantic==2.14.3` 与报告一致 | VERIFIED（文件层） | 本文件 §2 |
| ③ 核对 124 断言 | 计数与执行可复核；**发现 1 条恒真断言、2 处宽松门禁** | **PARTIALLY_VERIFIED** | `assertion_evidence_matrix.md` |
| ④ 核对失败三轮 | 49/15→109/3→124/0 数字与根因文字完全闭合；前两轮控制台/T*.json 已覆盖 | **PARTIALLY_VERIFIED** | `failed_rounds_reconciliation.md` |
| ⑤ 核对跨进程恢复 | thread_id/crash rc/final_status/invocations/ledger VERIFIED；**23 PID 为累积日志数，本轮重启链实为 3 个** | **PARTIALLY_VERIFIED** | `process_recovery_evidence_review.md` |
| ⑥ 核对生产保护 | before==after 数值 VERIFIED；「全程零改动」仅两点快照 + 2 文件 | **PARTIALLY_VERIFIED** | `production_integrity_evidence_review.md` |

## 2. 隔离环境与依赖（只读实测）

| 项 | 实测 | 来源 |
|---|---|---|
| worktree | `D:\RE.0_v5_stage05_langgraph`，分支 `feature/v5-stage0.5-langgraph`，HEAD `83c2897` | `git -C ... branch/rev-parse` |
| venv | `.venv_stage05\Scripts\python.exe` → Python 3.11.3 | 实测 |
| lock | 29 行 / 29 包；4 个关键版本全部匹配 | `stage0_5/requirements-stage05.lock` |
| 代码 | 8 个 `.py`；行数与 SHA-256(12) 与 `code_manifest.md:9-16` **逐项一致** | `common.py 235/1304c2510c03`、`run_all.py 478/760ee993dd4f`、`workflow.py 271/d55527b15245` 等 |
| evidence | 13 文件；`md5sum` 比对主仓 `stage0_5/evidence/` 与 W **逐文件字节级一致** | 实测 |
| logs | 16 个 jsonl 共 481 行；**主仓 `stage0_5/` 下无 `_isolated/logs/` 副本** | 实测 |
| 未核验 | **lock 与「实际已安装包版本」是否一致**：本批次不安装、不在隔离 venv 执行 pip list（避免任何写/执行），标 UNVERIFIED | 见 `stage0_5_remaining_unknowns.md` |

## 3. 核心结论：124/124 的证据等级

**判定：PARTIALLY_VERIFIED，不自动 VERIFIED**（指令 §8.3「报告自述不能自动成为 VERIFIED」）。

**可复核的事实（VERIFIED）**：
- 总数算式：`6+15+18+14+20+13+5+9+20 = 120`（9 套件）+ `4`（T10 门禁）= **124**；`run_all.py:403-413,446-454,461`、`test_results.json:6`、`T10_gate.json:9`、`run_all_console.log:11` 四方吻合
- `Checks.check()`（`common.py:206-210`）确实 `bool(cond)` 记录；`eq()`（`:212-213`）确实 `==` 比较；套件异常经 `run_all.py:427-431` 计入 failed（第 1/2 轮 jsonl 有实证）
- 静态调用点 131 − 6 个未执行 try 分支 − 1 个未触发兜底 = 124，闭合；无注释掉的断言、无 `skip/xfail`
- 终轮 jsonl 124 条 `event=check` 且 `ok` 全 true

**限制证据强度的事实（新增观察 `B003-OBS-01`，P2/OPEN）**：
| 问题 | 位置 | 影响 |
|---|---|---|
| **恒真断言** `c.check(True, "确认请求可追溯…")` | `run_all.py:259`（收录于 `T05_interrupt.json:25`） | 不验证任何 payload 内容，虚增 1 条；该结论实际 **UNKNOWN** |
| 门禁阈值 `total_passed >= 90` | `run_all.py:452`（`T10_gate.json:9` 实际 120） | 门禁未逐条验证 124，仅宽松下界 |
| PID 阈值 `len(set(pids)) >= 3` 读累积日志 | `run_all.py:292-300` | 23 个 PID 中 13 个来自失败轮/非本轮，断言被稀释 |
| `Checks.result()` 的 `checks` 只装 passed | `common.py:215-218` | failed>0 时 `len(checks)` 会少算，不能当断言总数 |
| 日志解析 `except json.JSONDecodeError: pass` | `run_all.py:298-299` | 唯一真吞异常，但仅日志解析层，481 行均可解析，未影响结果 |

**「三轮间未修改测试预期掩盖实现错误」= PARTIALLY_VERIFIED**：
- 强证据：第 2 轮 `workflow.jsonl:28` 的 `tool_failed` 无 `args` → 第 3 轮 `:59` 补 `args/operation_id/tool`，而断言文本 `run_all.py:352` **未变**（证明是增强实现日志，不是放宽断言）；`run_all.py` mtime `21:34:57` 未在第 2 轮修复期改变
- 不可考：`stage0_5/` 在 git 中**未跟踪**（`?? stage0_5/`）、无中间版本备份 → 第 1 轮对 `run_all.py` 断言的具体改动逐行不可复核 → **UNKNOWN**

## 4. 阶段 0.5 审查结论（提交用户）

| 结论项 | 等级 |
|---|---|
| 10 套件执行过且最终无失败 | VERIFIED |
| 124 项断言计数与执行记录闭合 | VERIFIED |
| **「124 项断言全部有效通过」** | **PARTIALLY_VERIFIED** |
| LangGraph/Interrupt/Checkpoint/TaskService 同步/幂等/重规划**技术可行性** | VERIFIED（T03~T09 有对应证据） |
| **「23 个独立 PID 的真实进程重启」表述** | **UNVERIFIED / 易误导**（本轮重启链 3 个 PID） |
| 生产数据全程零改动 | PARTIALLY_VERIFIED |
| 阶段 0.5 等于 G7 通过 | **否**（G7 仍 IN_PROGRESS，SSE 阻断项未关闭） |
| P0-R4 是否可关闭 | **否**，仍需用户审查（保持 IN_PROGRESS） |

## 5. 建议（不实施，供用户决策）

1. 补齐前两轮证据归档（尤其把 `_isolated/logs/` 复制到主仓）—— **需 R2 或单独授权**，本批次未做
2. 恒真断言 `run_all.py:259` 与门禁阈值 `>=90`/`>=3` 的说明或整改 —— **需 R2**，未做
3. 三轮代码版本化留痕（当前 git 未跟踪）—— 需 R2，未做
4. 生产哈希证据统一时区基准、扩展到 plans/ 与其它受保护文件 —— 需 R2，未做
5. 技术验证报告 `:15` 的「23 个独立 PID」表述建议加注 —— 本批次**不修改历史原始文档**，仅在此登记

## 6. 未决事项 / 任务状态

- 未决：`B003-OBS-01`、前两轮证据缺失（用户接受 PARTIALLY_VERIFIED）、5 项 UNKNOWN、P0-R4 用户审查
- 任务状态：**A003-02 ACCEPTED（文档产出）**；隔离环境零写入
