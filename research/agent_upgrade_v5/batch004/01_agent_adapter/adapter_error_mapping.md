# Adapter 错误码映射（A004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-01（子件 5/7）｜权限 R0/R1｜状态 **READY_FOR_REVIEW**｜证据等级 VERIFIED（码表事实）/ 设计 UNVERIFIED
**目标**：定义 10 类异常的结构化映射，禁止把异常包装成普通字符串
**执行内容**：只读 `src/agent/tools/protocol.py:112-143`、`executor.py:75-124`、`project_tools.py` 自定义码、`stage0_5/tool_adapter.py`、`workflow.py`
**测试命令**：无｜**证据路径**：`adapter_current_state_audit.md` §1/§3、`tool_type_mapping_matrix.md` §4
**风险**：3 类异常主仓无对应码；未知 legacy 码原样保留｜**未完成**：扩展码表需 R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户冻结

## 1. 主仓真实码表（VERIFIED）

`V5_ERROR_CODES`（`protocol.py:112-124`）11 码：`TOOL_NOT_FOUND`、`TOOL_UNAVAILABLE`、`TOOL_DEGRADED`、`INVALID_ARGUMENT`、`PERMISSION_DENIED`、`CONFIRMATION_REQUIRED`、`TOOL_TIMEOUT`、`TOOL_EXECUTION_FAILED`、`DEPENDENCY_MISSING`、`RESULT_INVALID`、`TASK_CANCELLED`。

`_LEGACY_CODE_MAP`（`:127-138`）11 条；`map_error_code`（`:141-143`）**未知码原样保留**。执行器实际产出 legacy 码：`executor.py:77,83,88,96,100,111,114,117,120,123`。

**注意**：`project_tools.py` 内 `ToolExecutionError` 自定义码（`invalid_sample_id`、`sample_not_found`、`invalid_input_format`、`tooth_not_found`、`render_env_missing`、`render_timeout`、`render_failed`、`nothing_to_export` 等）**不在映射表内**，会原样进入 `ToolCallResult.error_code`，可能不是 `V5_ERROR_CODES` 成员 → 契约要求 Adapter 登记并归一为 `TOOL_EXECUTION_FAILED` + 保留 `legacy_code` 字段。

## 2. 十类异常映射（契约定义）

| # | 异常类别 | 规范化 `error_code` | 触发来源（真实行号） | `retryable` | 用户操作 | 说明 |
|---|---|---|---|---|---|---|
| 1 | 工具不存在 | `TOOL_NOT_FOUND` | `executor.py:77` `unknown_tool` | False | 查看能力页 | 别名映射失败也归此类 |
| 2 | 工具不可用 | `TOOL_UNAVAILABLE` | `executor.py:83,88`；`ToolStatus.UNAVAILABLE` | 视原因 | 查看能力页 | 区分 `TOOL_DEGRADED`（仍可执行，仅警告 `executor.py:150`） |
| 3 | 参数不合法 | `INVALID_ARGUMENT` | `executor.py:96` `invalid_arguments`；pydantic 校验 `:92-96` | False | 修正输入 | 隔离侧 `INVALID_PARAM` 需归一 |
| 4 | 权限拒绝 | `PERMISSION_DENIED` | `executor.py:118-120` `permission_denied`；`v5_agent_api.py:118` | False | — | 含 `CONFIRMATION_REQUIRED`（`executor.py:100`）单独处理 |
| 5 | 执行超时 | `TOOL_TIMEOUT` | `executor.py:104-111`；`protocol.py:86-87` | **True** | 稍后重试 | **Python 无法强杀线程**（`protocol.py:71-72`）→ 必须标记失败且不重跑 |
| 6 | 工具执行失败 | `TOOL_EXECUTION_FAILED` | `executor.py:114,123`；`tool_adapter.py:106` `TASK_EXECUTION_FAILED` | 视原因 | 查看失败步骤 | 隔离侧 `TASK_EXECUTION_FAILED` 归一为 `TOOL_EXECUTION_FAILED` |
| 7 | 结果结构错误 | `RESULT_INVALID` | 契约新增（主仓仅定义 `protocol.py:112-124`，`src/` 无产出点） | False | 查看失败步骤 | Adapter 校验 `data` 可序列化/必需字段 |
| 8 | 产物不存在 | **`ARTIFACT_MISSING`**（契约新增） | 真实业务：`service.py:383-428 _verify()`、`qc.py:117-123` manifest 缺失即 FAIL | False | 人工处理 | 主仓 11 码无对应；**冻结时确认是否扩展码表** |
| 9 | 重复调用 | **`DUPLICATE_CALL`**（契约新增） | `tool_adapter.py:93-100` 幂等命中 | False | — | 幂等命中是**正常返回**（`duplicate_suppressed=True`），不视为失败；仅当调用方要求"必须新执行"时才报此码 |
| 10 | 恢复冲突 | **`RECOVERY_CONFLICT`**（契约新增） | E1~E4 三方对账不一致（`batch003/02_agent_line/recovery_responsibility_matrix.md`） | False | 人工复核 `NEEDS_REVIEW` | 不得自动选乐观状态 |

## 3. legacy → V5 完整映射（含本契约补充）

| legacy | V5 | 依据 |
|---|---|---|
| `unknown_tool` | `TOOL_NOT_FOUND` | `protocol.py:128` |
| `tool_not_available` / `unavailable` | `TOOL_UNAVAILABLE` | `:129,136` |
| `invalid_arguments` | `INVALID_ARGUMENT` | `:130` |
| `confirmation_required` | `CONFIRMATION_REQUIRED` | `:131` |
| `timeout` / `render_timeout` | `TOOL_TIMEOUT` | `:132`；`project_tools.py:479` 自定义码 |
| `tool_error` / `not_found` / `not_implemented` | `TOOL_EXECUTION_FAILED` | `:133,135,138`（注意 `not_implemented` **不是** UNAVAILABLE） |
| `permission_denied` | `PERMISSION_DENIED` | `:134` |
| `INVALID_PARAM`（隔离） | `INVALID_ARGUMENT` | `tool_adapter.py:89` |
| `TASK_EXECUTION_FAILED`（隔离） | `TOOL_EXECUTION_FAILED` | `tool_adapter.py:106` |
| `INVALID_CONFIRMATION_TOKEN` / `USER_REJECTED`（`workflow.py:124,136`） | `CONFIRMATION_REQUIRED` + `detail.reason` | 保留原始原因 |
| 其它 `project_tools.py` 自定义码 | `TOOL_EXECUTION_FAILED` + `detail.legacy_code` | 契约补充，**不改主仓代码** |

## 4. 结构化 error 对象（禁止字符串）

```text
AdapterError {
  error_code: str            # 上表规范化码
  error_message: str         # 用户可读，禁止统一"任务失败"
  detail: {
    legacy_code: str|None,   # 原始码，供排查
    tool_id: str,
    operation_id: str,
    task_id: str, step_id: str,
    retryable: bool,
    caused_by: str           # 异常链摘要，不含医学影像内容
  }
}
```
`protocol.py:56` 已要求「用户可读信息不得统一显示任务失败；调试 detail 不含医学影像内容」，本契约沿用。

## 5. 失败语义统一

主仓 `executor.py:46-125` 失败**返回值不抛异常**；隔离 `workflow.py:186` 期望 `except ToolError`。Adapter 规定：`ok=False` → 构造 `AdapterError` 并抛出（供 LangGraph 捕获），同时 `AdapterResponse` 保留 `success=False` 值形式。**不得**把异常信息塞进普通字符串字段。

## 6. 风险与未完成

- 3 个新增码（`ARTIFACT_MISSING`/`DUPLICATE_CALL`/`RECOVERY_CONFLICT`）需用户确认是否扩展 `V5_ERROR_CODES`；**本批次不修改 `protocol.py`**
- `RESULT_INVALID`/`TASK_CANCELLED`/`TOOL_DEGRADED` 主仓无产出点，Adapter 若产出须登记（UNKNOWN）
- 超时线程无法强杀，重试可能导致后台线程重复产生副作用 → 需 E1~E4 验证
- 全部实施需 R3
