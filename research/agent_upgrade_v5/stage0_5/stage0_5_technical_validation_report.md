# 阶段 0.5 LangGraph 隔离验证报告

**批次**：`V5-BATCH-20261106-002`　**日期**：2026-11-06　**依据**：G0 审查决策 §五（P0-R4 授权）
**结论**：**10 项验证全部通过，124 项断言 / 0 失败；生产数据哈希前后不变；未触碰任何禁止项。**
**状态**：`NEEDS_REVIEW` —— 提交用户审查；本报告**不构成**将验证结果接入生产服务的授权。

---

## 一、执行结果总览

| 项 | 结果 |
|---|---|
| 验证套件 | 10（T01~T10） |
| 断言总数 | **124 passed / 0 failed** |
| 子进程重启 | **23 个独立 PID**（真实进程重启，非同进程恢复） |
| 生产数据哈希 | 运行前 = 运行后（`agent_context.db 46805f36c421…`、`tasks.jsonl 38ea250927a5…`） |
| 受保护文件 | `teeth_viewer_web.html c223d521f649`、`predictor.py f8d6fd2997c1` 均未变 |
| 真实分割工具 | **0 次调用**（全部为 `mock_segment` 模拟工具） |
| 生产服务接入 | **无**（验证代码仅存在于隔离 worktree） |
| 最终退出码 | 0 |

命令：`D:\RE.0_v5_stage05_langgraph\.venv_stage05\Scripts\python.exe stage0_5/run_all.py`
完整输出：`evidence/run_all_console.log`；机器可读汇总：`evidence/test_results.json`

---

## 二、隔离环境（授权范围 1~3）

| 项 | 真实值 |
|---|---|
| 独立 worktree | `D:\RE.0_v5_stage05_langgraph` @ 分支 `feature/v5-stage0.5-langgraph`（自 `main@83c2897` 切出） |
| 独立 venv | `D:\RE.0_v5_stage05_langgraph\.venv_stage05`，Python **3.11.3**，`include-system-site-packages=false`；`sys.prefix` 已断言含 worktree 名 |
| 依赖锁定 | `requirements-stage05.lock`（29 个包，纯净重建后生成） |
| 核心版本 | `langgraph==0.2.76`、`langchain-core==0.3.29`、`langgraph-checkpoint==2.1.2`、`langgraph-checkpoint-sqlite==2.0.1`、`pydantic==2.14.3` |
| 隔离数据根 | `stage0_5/_isolated/`：`checkpoints.sqlite`（LangGraph Checkpoint）、`operation_ledger.sqlite`（工具幂等台账）、`task_root/run_<hex>/output/agent/agent_context.db`（RE.0 TaskService）、`logs/*.jsonl` |
| 隔离硬校验 | `common.assert_isolated()` 强制路径含 `RE.0_v5_stage05_langgraph` 且不等于生产目录 |
| 生产路径 | 仅用于 `production_hashes()` 只读 SHA-256 核对，**无写入** |
| 测试数据库 | 全部隔离；`IsolatedTaskAdapter(fresh=True)` 每次用独立子目录，保证可复现 |

**安装过程如实记录**：首次 `pip install`（默认 PyPI）耗时 7 分 26 秒未完成依赖解析，主动停止；改用腾讯镜像 `https://mirrors.cloud.tencent.com/pypi/simple/` + 指定版本 + `--no-cache-dir`，50 秒完成。随后发现首次解析残留了无关包，遂删除并**重建纯净 venv** 后重装，`requirements-stage05.lock` 为纯净环境的 `pip freeze` 输出。

---

## 三、10 项验证逐项结果

| 套件 | 手册对应 | 断言 | 关键真实证据 |
|---|---|---:|---|
| **T01 环境隔离** | §4.1 | 6 | 独立 venv/分支/隔离根断言；版本锁定；生产哈希基线登记于 `evidence/T01_environment.json` |
| **T02 LangChain 模型接入** | §4.2 | 15 | `IsolatedChatModel`（`BaseChatModel` 子类，无网络/无 Key/无权重）8 项：实例化、普通文本、结构化输出（`JsonOutputParser` 解析出 `intent=segmentation`）、超时（`TimeoutError`）、服务异常（`ConnectionError`）、错误返回结构、4 条多轮消息角色保序、5000 字符超长上下文识别并收敛到 2000 |
| **T03 StateGraph 最小流程** | §4.3 | 18 | `START → understand → make_plan → validate → execute → evaluate → END`；节点注册、State 类型、输入输出、条件边（拒绝→END，0 次工具调用）、状态更新、错误处理 |
| **T04 Tool Registry 适配** | §4.4 | 14 | 3 个模拟工具的 Schema/发现/参数校验（`INVALID_PARAM`）/权限（`CONFIRMATION_REQUIRED`）/调用/返回/异常转换（`TOOL_NOT_FOUND`、`TASK_EXECUTION_FAILED`）；静态+运行时证明工作流仅经 `registry.call(req)`，源码**无** `predictor`/`predict_single` 引用 |
| **T05 人工确认** | §4.5 | 20 | 跨进程 `interrupt()`：中断后 `ledger` 0 行（不执行工具）；**独立 inspect 进程**读 `get_state()` 仍见 `next=validate` 且 `interrupt_count≥1`（刷新后仍显示等待确认）；正确 token 确认→`status=done` + 3 条工具记录；错误 token→`INVALID_CONFIRMATION_TOKEN` 且 0 工具；用户拒绝→`USER_REJECTED` 且 0 工具；interrupt payload 含 plan/task_id/expected_token 可追溯 |
| **T06 Checkpoint 重启恢复** | §4.6 | 13 | **真实进程重启链**：`start`(进程A) → `crash`(进程B，工具成功后 `os._exit(7)`，模拟"工具成功但 checkpoint 未写完") → `recover`(进程C，同 `thread_id=graph_57e5b079`，`invoke(None, config)`)；终态 `done`；3 个 operation 的 `invocations` **各恰好 1 次**（无重复调用工具）；`ledger_count=3`；≥3 个独立 PID |
| **T07 TaskService 同步** | §4.7 | 20 | 使用 worktree 副本中**真实** `TaskService`/`ChatStore`/`TaskStore`，root 指向隔离目录；六类 ID 分离；`NODE_WRITE_MATRIX` 明确每节点是否写；事件序列含 `plan_created`/`step_started`/`step_succeeded`/`task_finished`；终态 `COMPLETED`；`chat_messages=2` 且与 Task Event 分离；**单事实源**（无第二 TaskStore） |
| **T08 幂等** | §4.8 | 5 | 稳定 `operation_id = graph_thread_id:step_id`（**不含 plan_version**）；执行前查台账，命中即返回既有结果而**不重跑 handler**；重复请求 3 次仅 1 次 `invocation`；崩溃恢复后已成功操作未重复执行 |
| **T09 动态重规划** | §4.9 | 9 | 3 步 Plan，令 `s2_segment` 以 `FORCE_FAIL` 失败：错误被识别、`plan_version 1→2`、已成功步骤 `s1_inspect` 保留且仅 1 次调用、生成 `retry_1_s2_segment` 剩余步骤、失败原因（含 args）写入日志可追踪、重规划不重复打断用户确认、最终 `done` |
| **T10 门禁** | §4.10 | 4 | 各套件无失败项、生产哈希不变、依赖锁定存在、断言总数充足 |

### 最小工作流结构（真实代码 `workflow.py`）

```
START → understand → make_plan → validate ─(approved)→ execute → evaluate ─→ END
                                   └─(拒绝/错误确认)──────────────→ END
                                                evaluate ─(失败可重规划)→ execute
```

- `validate` 节点内使用 `langgraph.types.interrupt()`，以 `Command(resume={approved, token})` 恢复
- `checkpointer = SqliteSaver.from_conn_string(checkpoints.sqlite)`（`langgraph-checkpoint-sqlite`）
- 节点名 `make_plan` 而非 `plan`：LangGraph 0.2.76 **禁止节点名与 State key 同名**（`ValueError: 'plan' is already being used as a state key`），见 §五失败处理

---

## 四、三条不可破坏边界验证

| 边界 | 验证方式 | 结论 |
|---|---|---|
| LangGraph **不取代** TaskService | T07 用真实 `TaskService.create_task/record_event/update_task_plan/finish_task`；Graph State 只承载编排中间量，任务状态唯一写向 `tasks` 表 | ✅ 成立 |
| Checkpoint **不取代** Plan Snapshot | Checkpoint 存于 `checkpoints.sqlite`（LangGraph 内部状态）；Plan 版本与任务关联由 TaskService `tasks.plan_json` + `plan_id/plan_version` 承载；二者不互相读写 | ✅ 成立（但 `plan_snapshots` 历史版本表仍不存在，见遗留风险） |
| 模型 **不绕过** Tool Registry | 模型仅用于 `understand` 文本理解；所有工具调用集中在 `execute` 节点经 `registry.call()`；T04 静态+运行时双重证明 | ✅ 成立 |

---

## 五、失败处理记录（手册 §2.5，保留现场，未跳过任何测试）

| 轮次 | 结果 | 根因分类 | 根因 | 修复 | 回归 |
|---|---|---|---|---|---|
| 1 | 49 passed / 15 failed | ① 接口不兼容 ② 环境依赖错误 | ① 节点名 `plan` 与 State key `plan` 冲突；② `reset_isolated()` 用 `Path.unlink()` 删 SQLite 被沙箱 safe-delete 拦截，导致子进程 `start` 退出码 1 | ① 节点重命名 `make_plan`（3 处 + 断言）；② 隔离重置改为 `DELETE FROM` 清空表，不删文件，靠新 `thread_id` 隔离 | 109 passed / 3 failed |
| 2 | 109 passed / 3 failed | ① 数据格式错误 ② 断言前提错误（**未放宽断言**） | ① `task_adapter` 用 `s["action"]`，而工作流步骤键为 `tool`；② 失败日志未记录触发参数，导致 `FORCE_FAIL` 不可追溯 | ① 改为 `s.get("action") or s.get("tool")`；② **改进实现**：`tool_failed` 日志补 `args/operation_id/tool`，使失败原因真正可追溯；另加 `fresh=True` 独立 task_root 保证可复现 | 124 passed / 0 failed |
| 3 | **124 passed / 0 failed** | — | — | — | 全线重跑 10 套件 |

**纪律声明**：未跳过任何测试、未删除断言、未修改测试预期来伪造通过；第 2 轮「原失败原因可追踪」的修复是**增强实现的日志证据**，断言本身保持不变。完整现场保留在 `stage0_5/_isolated/logs/` 与 `evidence/run_all_console.log` 前两轮输出（第 3 轮覆盖）以及本报告记录中。

---

## 六、隔离与合规证明

| 禁止项（指令 §五） | 证据 |
|---|---|
| 访问或修改生产 SQLite | `production_hashes()` 只读 `read_bytes()`；`test_results.json` 前后哈希完全一致；`IsolatedTaskAdapter.db_path` 断言含 worktree 名 |
| 写入生产 JSONL | 同上，`38ea250927a5…` 前后一致 |
| 修改生产 `plans/` | 验证代码无 `planner.save_plan` 调用；`plans/` 198 个未变（批次 001 基线） |
| 调用真实分割工具 | 工具为 `mock_inspect/mock_segment/mock_qc`，`workflow.py` 源码 Grep 无 `predict_single`/`predictor`；`mock_segment` 结果标 `source=isolated_mock_no_real_inference` |
| 修改 `predictor.py` | 哈希 `f8d6fd2997c1` 未变 |
| 修改 `teeth_viewer_web.html` | 哈希 `c223d521f649` 未变 |
| 接入生产服务 | 验证代码仅在 `D:\RE.0_v5_stage05_langgraph\stage0_5\`；主仓只新增 Markdown 报告与证据 JSON，**无 Python 代码进入 `src/`**；未启动 Flask |

主仓 `git status` 新增仅为 `research/agent_upgrade_v5/phase0_v2/`、`progress/`、`stage0_5/` 文档目录。

---

## 七、交付物清单（手册 §4.10 / 指令 §五末段）

| # | 交付 | 位置 |
|---|---|---|
| 1 | 依赖锁定 | `stage0_5/requirements-stage05.lock`（29 包，纯净 venv） |
| 2 | 最小工作流代码 | 隔离 worktree `stage0_5/workflow.py`（271 行） |
| 3 | 工具适配代码 | `stage0_5/tool_adapter.py`（146 行） |
| 4 | Checkpoint 代码 | `stage0_5/resume_driver.py`（126 行）+ `workflow.py` 中 `SqliteSaver` |
| 5 | 测试代码 | `stage0_5/run_all.py`（478 行）+ `common.py`/`mock_model.py`/`task_adapter.py`/`probe_api.py` |
| 6 | 完整日志 | `stage0_5/_isolated/logs/*.jsonl`（driver/workflow/tool_registry/task_sync/run_all） |
| 7 | 测试结果 | `stage0_5/evidence/test_results.json` + `T01~T10.json` + `run_all_console.log` |
| 8 | 技术验证报告 | 本文件 |
| 9 | 架构适配建议 | `stage0_5_architecture_adaptation.md` |
| 10 | 环境说明/清理规则/遗留风险 | `stage0_5_environment_and_risks.md` |
| 11 | 代码清单与哈希 | `code_manifest.md` |

---

## 八、结论与门禁建议

**G0.5 / G7 前置验证：通过（待用户审查）**。技术路线 LangGraph + LangChain + RE.0 自有业务层在隔离环境中可行，10 项关键能力均有真实运行证据。

但**不得据此直接启动 A1 正式集成**，前置条件仍为：
1. 用户审查通过本验证报告
2. **G2 契约冻结**（`api_contract_implementation_matrix.md` 的 7 项待决策需用户裁定，尤其 SSE 阻断项）
3. `plan_snapshots` 历史版本持久化方案确定（本验证证明 Checkpoint 可承担恢复，但**不能**替代业务层 Plan 版本历史）
4. 生产 DB 写入的独立授权流程生效（P0-R1）

**建议下一步**：A 线在隔离环境补做「LangGraph Checkpoint ↔ TaskService 状态对账」的异常注入测试（如 checkpoint 成功但 TaskService 写失败、反之），再进入正式集成设计；B/C/D 线按 G2 契约冻结并行推进。
