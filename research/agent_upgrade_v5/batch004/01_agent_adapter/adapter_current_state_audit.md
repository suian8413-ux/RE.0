# A004-01 · 真实工具系统现状审计

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-01（子件 1/7）｜权限 R0（只读代码核查）｜状态 **VERIFIED**｜证据等级 **VERIFIED**
**目标**：核查真实代码而非历史文档，给出文件路径与符号位置
**执行内容**：逐行读取主仓 `src/agent/tools/*`、`src/agent/v5/*`、`src/agent/runtime/service.py`、`src/agent/context/store.py`、`src/agent/qc.py`、`src/agent/io/audit.py`，及隔离 worktree `stage0_5/*.py`；全仓 Grep `operation_id`/`timeout`/权限/审计
**测试命令**：无（未运行代码/测试）｜**证据路径**：本文件；`batch003/02_agent_line/tool_interface_mapping_matrix.md`（Batch 003 结论，本次已复核行号仍有效）
**风险**：主仓无 operation_id；V5 工具级审计缺失；同名类型不同构｜**未完成**：Adapter 实施（R3 未授权）
**权限使用**：R0｜**生产数据前后核对**：五项基线零变化（`pre004_baseline_report.md` §1）｜**下一步**：契约 v1

## 1. 主仓真实类型（带行号）

| 符号 | 位置 | 精确事实 |
|---|---|---|
| `PermissionLevel` | `src/agent/tools/protocol.py:34-37` | 三态 `READ/SAFE_ACTION/DANGEROUS` |
| `ToolError` | `protocol.py:40-42` | **pydantic BaseModel**（`code/message`），非异常 |
| `ToolResult` | `protocol.py:45-51` | BaseModel，`audit_id` 必填 |
| `ToolCallRequest` | `protocol.py:151-160` | dataclass 6 字段：`tool_id/arguments/task_id/caller/confirm/confirmation_token` |
| `ToolCallResult` | `protocol.py:163-177` | dataclass 11 字段，**无 `__getitem__`、无 `to_dict()`** |
| `V5_ERROR_CODES` | `protocol.py:112-124` | 11 码；`_LEGACY_CODE_MAP` `:127-138`；`map_error_code` `:141-143` 未知码原样保留 |
| `call_with_timeout` | `protocol.py:67-91` | 守护线程+`join`，`:71-72` 明示不杀线程 |
| `ToolSpec` | `src/agent/tools/registry.py:43-58` | 11 字段，`permission: PermissionLevel`、`arguments_model`、`timeout_s` |
| `ToolRegistry` | `registry.py:61-126` | `:72-77` **唯一注册期硬门禁**：DANGEROUS 且未 `allow_dangerous` → ValueError |
| `ToolExecutor.execute` | `src/agent/tools/executor.py:46-125` | **失败不抛异常**，返回 `ToolResult(ok=False, error=...)`；`:98-101` 确认门禁；`:104-111` 超时 |
| `execute_v5` | `executor.py:131-151` | `ToolCallRequest→ToolCallResult`，DEGRADED 仅补警告 |
| `UnifiedToolService.call` | `src/agent/tools/unified.py:88-107` | 签名 `(request: ToolCallRequest) -> ToolCallResult`；`_ALIASES` `:70-79` 7 条，`tool_ids()` 共 8 |
| V5 装配 | `src/agent/v5/executor_v5.py:106-109` | `ToolCallRequest(task_id=plan.plan_id, confirm=True)` —— **task_id 实际承载 plan_id** |
| V5 审计 | `src/agent/v5/agent_core.py:38` | `UnifiedToolService(self._registry)` **未传 audit_logger** → `unified.py:58-59` 为 None → `executor.py:60` 不落 `audit.jsonl` |
| 任务状态回写 | `agent_core.py:206-221` → `service.py:447-471` → `store.py:311-322` | `task_events` 落库 |

## 2. 14 个真实工具（`src/agent/tools/project_tools.py:134-202`）

| 类别 | 工具与权限 | 关键约束 |
|---|---|---|
| READ ×10 | `list_samples/get_sample_info/get_metrics/get_render_summary/detect_jaw/check_mesh/explain_fdi/search_docs/run_quality_control/query_task_history` | `timeout_s=None`（**10 个无超时保护**，`registry.py:51` 默认） |
| SAFE_ACTION ×4 | `run_segmentation`(`:179-186`)、`render_sample`(`:187-191`)、`prepare_report`(`:192-197`)、`export_report`(`:198-202`) | 分割 `requires_confirmation=True`、900s(`:185`)；渲染 600s；报告 300s；导出 120s |
| DANGEROUS ×0 | `project_tools.py:8` 注明不注册 | 注册期门禁当前**不触发** |

> `project_tools.py:3` docstring 写「共 11 个」与 `:134-202` 实际 14 个不一致（代码内矛盾，登记 UNKNOWN）。`inspect_case`/`auto_jaw` 在 `src/` **无匹配**：判颌注册工具是 `detect_jaw`(`:152-155`)，自动判颌内部函数是 `jaw_classifier.py:284 resolve_auto_jaw`。

## 3. 六条链路（复核结论）

| 链路 | 现状 |
|---|---|
| 执行 | `service.py:221-225`→`planner.py:337-338`→`registry.py:126`→`executor.py:46-125`；V5 走 `executor_v5.py:106`→`unified.py:88` |
| 权限 | **运行期无按等级放行判定**：`executor.py:22` import PermissionLevel 但未用于门禁；`:64` 仅写审计字段；`:118-120` 仅捕获 Python `PermissionError` |
| 确认 | `executor.py:98-101`；`planner.py:369-376` 转 `needs_confirmation`；`confirmation_token` 全仓**仅定义+透传，无校验点** |
| 超时 | `protocol.py:67-91`→`executor.py:104-111`；仅 4/14 工具有 `timeout_s`；隔离侧工具链**完全无超时** |
| 幂等 | **主仓 `src/` 全仓 Grep `operation_id` = No matches**；唯一每调用标识是 `executor.py:49` 的 `audit_id`（`io/audit.py:39-42` 随机，不去重）；计划级仅 `planner.py:271-277` 跳过 succeeded 步骤 |
| 审计 | `io/audit.py:18-36` 写 `output/_agent/audit.jsonl`；V5 路径不写（见 §1） |

## 4. 隔离侧（`D:\RE.0_v5_stage05_langgraph\stage0_5\`）

| 符号 | 位置 | 事实 |
|---|---|---|
| `ToolSpec` | `tool_adapter.py:33-40` | frozen 6 字段，`permission: str`（READ/WRITE 二态） |
| `ToolCallRequest` | `tool_adapter.py:43-49` | 5 字段 `tool_id/args/operation_id/ids/confirmed` |
| `ToolError` | `tool_adapter.py:52-56` | **Exception 子类** |
| `ToolCallResult` | — | **不存在**（返回裸 dict `{ok,tool_id,result,duplicate_suppressed,operation_id}` `:98-100,112-114`） |
| 幂等 | `tool_adapter.py:93-100` | **handler 前置** `lookup_operation`，命中即返回不重跑 |
| `stable_operation_id` | `workflow.py:81-86` | `f"{graph_thread_id}:{step_id}"`，**不含 plan_version** |
| 3 个 mock | `tool_adapter.py:138-146` | `inspect_case/mock_segment/mock_qc`，**严禁标记为真实工具** |

## 5. 关键结论

1. **LangGraph 不能直调 `UnifiedToolService`**：请求/响应/异常类型、失败语义（值 vs 异常）、tool_id 命名空间、幂等契约全不兼容
2. **RE0ToolAdapter 必须是独立适配层**，且只能转换，不能替代 `UnifiedToolService` 的注册/权限/执行职责
3. **主仓运行期权限分级缺失**是契约设计必须面对的真实缺口（不能假装有 L0/L1/L2 实现）
4. **主仓无 operation_id**，Adapter 必须自带幂等台账或调用方提供（见 `operation_id_idempotency_analysis.md`）
5. QC 双重定位：工具 `run_quality_control`(`project_tools.py:169-173`) + `service.py:383-428 _verify()` **不经工具层**的产物验收；Adapter 不得抹平

## 6. 未决事项

`inspect_case` 主仓对应实现、`auto_jaw` 命名、L0/L1/L2 正式定义、V5 审计旁路补偿、`RESULT_INVALID/TASK_CANCELLED/TOOL_DEGRADED` 产出方、10 个 READ 工具无超时是否有意、ToolStatus 四态无真实数据来源 —— 全部 UNKNOWN，见 `adapter_open_issues.md`。
