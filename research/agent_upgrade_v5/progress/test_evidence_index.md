# 测试证据索引（test_evidence_index）

**最后更新**：2026-11-06 21:10　**批次**：`V5-BATCH-20261106-001`

## 本批次实跑证据（唯一的一手测试结果）

| 证据 ID | 命令 | 结果 | 通过 | 失败 | 跳过 | 环境依赖 | 生产隔离证据 |
|---|---|---|---:|---:|---:|---|---|
| `TE-001` | `D:\RE.0\.venv\Scripts\python.exe tests/test_tool_executor_v5.py` | **27/27 passed** | 27 | 0 | 0 | 纯内存 ToolRegistry 桩；`ToolRegistry(audit_logger=None)` 不写 audit | `TemporaryDirectory()`(`:236,371`) |
| `TE-002` | `... tests/test_v5_agent_core.py` | **10/10 passed** | 10 | 0 | 0 | 每用例合成 root；`V5Agent(..., task_service=None)` 不写 TaskService | `_make_root(td)`(`:36-48`)；10 处 `TemporaryDirectory` |
| `TE-003` | `... tests/test_v431_recovery.py` | **重启恢复回归全部通过：13 项** | 13 checks | 0 | 0 | `_FlakyStore` 模拟 readonly；`_NoCallRegistry` 保证不调工具 | 全程 `TemporaryDirectory()`(`:92`) |

**生产数据前后哈希（隔离证明）**

| 文件 | 运行前 | 运行后 | 判定 |
|---|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | `38ea250927a5` | ✅ 未变 |
| `output/agent/agent_context.db` | `46805f36c421` | `46805f36c421` | ✅ 未变 |

**环境说明**：Windows 11 / Python 3.11.3（`D:\RE.0\.venv\pyvenv.cfg`：`include-system-site-packages=false`）；pytest **未安装**，测试为脚本式 `main()` + `check()`；退出码均为 0。

## 只读核验证据（非测试，但构成基线证据）

| 证据 ID | 动作 | 结果 |
|---|---|---|
| `TE-004` | `sqlite3.connect('file:...?mode=ro&immutable=1', uri=True)` 查 5 表行数 | `chat_messages 0` / `conversations 35` / `files 98` / `task_events 454` / `tasks 38` / `sqlite_sequence 1`；`tasks=38` 与 R0 基线一致 |
| `TE-005` | 4 个关键文件 SHA-256 + mtime | `tasks.jsonl 38ea250927a5` / `agent_context.db 46805f36c421` / `teeth_viewer_web.html c223d521f649` / `predictor.py f8d6fd2997c1` |
| `TE-006` | `git status --short` 前后对比 | 受保护文件无 `M` 标记；本批次仅新增 Markdown |

## 未执行的测试及原因（禁止伪造通过）

| 文件/集合 | 未执行原因 | 依据 |
|---|---|---|
| `test_v42_upload.py` | `FileStore(ROOT)` + `from src.server.app import app` → 写生产 DB 与上传目录 | `phase0_test_baseline.md` §3 |
| `test_task_store.py` | `:84-88 AgentRouter(ROOT)` → 写生产 `tasks.jsonl` + `plans/` | 同上 |
| `test_task_planner.py` | ROOT 全量 → 写 `plans/`（历史已实测污染 3 文件） | 同上 + `r0/R0_data_integrity_report.md:39` |
| `test_intent_routing.py`、`test_router_safety.py`、`test_qc_module.py`、`test_agent_skills.py`、`test_assistant_identity.py`、`test_mcp_status.py` | ROOT 依赖，主工作区运行会读写生产 `output/` | 同上 |
| `evals/**` | 写 `docs/notes/*_results.json`、需 8021 HTTP 服务 | 同上 |
| 其余 17 个纯内存/临时目录算法类测试 | 本批次未逐个运行（可安全运行，但为保持批次范围收敛） | 手册 §3.8 要求先证明隔离；已在 `phase0_test_baseline.md` §3 给出静态隔离证据 |

## 历史证据索引（前序会话，非本批次实测，引用须注明时点）

| 报告 | 内容 | 时点 |
|---|---|---|
| `a1u3_impl/A1U3_phase1_delivery_report.md:63` | `312/312` 等测试结论 | 2026-11-06 阶段 1 |
| `r0/R0_test_reconciliation_report.md:20-41` | 36 文件「330 用例」统计、6 个 worktree 失败、P2-TEST-01 | 2026-11-06 11:00 |
| `phase0/phase0_review_report.md:40` | `10/10`、`312/312` 等 | 2026-11-05 |
| `research/agent_upgrade_v431/browser_e2e_report.md` | 浏览器 10 步一次性脚本 + 截图 | V4.3.1 |

⚠ 历史数字口径与本批次 `def test_` 186 / `check()` 299 **不同**，不可直接比较。

## 证据缺口（供 D-04/D-05 补齐）

1. 无统一收集器 → 无法一条命令全量回归
2. 无 V5 蓝图 9 个 handler 的 HTTP 层测试
3. 无 API 契约测试（本批次发现的 5 个缺失端点、SSE 协议冲突均无测试拦截）
4. 无前端测试框架 / 浏览器 e2e 入 CI
5. 无 3D Viewer 行为 golden 测试（共享模块提取前置条件）
6. 无端到端真实业务用例（I0 不得用 Mock 冒充）

---

## 批次 `V5-BATCH-20261106-002`：阶段 0.5 一手测试证据

**命令**：`D:\RE.0_v5_stage05_langgraph\.venv_stage05\Scripts\python.exe stage0_5/run_all.py`
**结果**：**124 passed / 0 failed**，退出码 0；控制台日志 `stage0_5/evidence/run_all_console.log`；机器可读 `stage0_5/evidence/test_results.json`

| 证据 ID | 套件 | 通过 | 失败 | 关键证据 |
|---|---|---:|---:|---|
| `S05-TE-01` | T01 环境隔离 | 6 | 0 | 独立 venv/分支/隔离根；版本锁定 |
| `S05-TE-02` | T02 LangChain 模型接入 | 15 | 0 | 8 项含结构化输出/超时/异常/多轮/长上下文 |
| `S05-TE-03` | T03 StateGraph | 18 | 0 | 5 节点 + 条件边 + 状态更新 + 错误处理 |
| `S05-TE-04` | T04 Tool Registry | 14 | 0 | Schema/发现/校验/权限/异常转换；禁绕过证明 |
| `S05-TE-05` | T05 人工确认 | 20 | 0 | 跨进程 interrupt；刷新后仍显示等待确认；错误 token/拒绝均 0 工具 |
| `S05-TE-06` | T06 Checkpoint 重启 | 13 | 0 | **23 个独立 PID**；`crash` 退出码 7 → `recover` `status=done`；3 个 operation 各 1 次调用 |
| `S05-TE-07` | T07 TaskService 同步 | 20 | 0 | 真实 TaskService 隔离落库；六类 ID；事件序列；单事实源 |
| `S05-TE-08` | T08 幂等 | 5 | 0 | 重复 3 次请求仅 1 次 handler 调用 |
| `S05-TE-09` | T09 动态重规划 | 9 | 0 | `plan_version 1→2`；成功步骤保留且不重复；失败原因含 args 可追溯 |
| `S05-TE-10` | T10 门禁 | 4 | 0 | 全套件无失败 + 生产哈希不变 + 依赖锁定 |

**隔离证明（生产数据 SHA-256 前后完全一致）**：

| 文件 | 运行前 | 运行后 |
|---|---|---|
| `D:\RE.0\output\agent\agent_context.db` | `46805f36c421cd7a…` | `46805f36c421cd7a…` |
| `D:\RE.0\output\agent\tasks.jsonl` | `38ea250927a58e1c…` | `38ea250927a58e1c…` |

受保护文件复核：`teeth_viewer_web.html c223d521f649`、`predictor.py f8d6fd2997c1`，均未变。

**失败处理证据（手册 §2.5）**：3 轮执行 49/15 → 109/3 → 124/0，根因与修复见 `stage0_5_technical_validation_report.md` §五；未跳过测试、未删断言、未改测试预期。

**证据文件清单**：`stage0_5/evidence/` 下 `T01~T10.json`、`test_results.json`、`session.json`、`run_all_console.log`；隔离日志 `stage0_5/_isolated/logs/*.jsonl`（保留未清理）。

**证据边界**：上述全部为**隔离环境模拟测试**，不得据此宣称真实分割/QC/医学业务闭环；主仓未安装 langgraph/langchain，结论不代表生产环境可运行。
