# A005-01 RE0ToolAdapter 最终契约（收敛版）

**批次**：`V5-BATCH-20261107-005`｜**任务**：A005-01 Adapter 契约收敛
**权限**：R0 只读核查 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**基线**：`main@83c2897`｜**前序**：`batch004/01_agent_adapter/re0_tool_adapter_contract_v1.md`
**重要**：本文件**只冻结设计契约**，**未实现任何 Adapter 代码**（R3 未授权）

---

## 0. 契约定位（三条不可让渡的边界）

| # | 边界 | 含义 | 违反判定 |
|---|---|---|---|
| **B1** | **Tool Registry / UnifiedToolService 是唯一工具调用入口** | Adapter 不得直接 import `predictor.py`、`qc.py`、`backends/*` 或任何业务函数 | Adapter 出现对业务模块的直接调用即违约 |
| **B2** | **LangGraph 只能经 RE0ToolAdapter 调工具** | 图节点不得持有 `ToolRegistry` / `UnifiedToolService` 实例引用 | 节点内部出现 `registry.call` / `service.call` 即违约 |
| **B3** | **TaskService 是任务事实唯一源；Checkpoint 不取代 Plan Snapshot** | Adapter 不写任务终态；Checkpoint 只存图状态 | Adapter 直接写 `tasks.jsonl` / 直接 `UPDATE tasks SET status` 即违约 |

## 1. 调用链（唯一合法路径）

```
LangGraph 节点 (execute)
  │  只持有 adapter 引用（构造注入，非全局单例）
  ▼
RE0ToolAdapter.call(AdapterRequest)
  │  ① 前置幂等查账（operation_id）
  │  ② 入参归一 + 契约校验
  │  ③ 权限预检（契约级 L0/L1/L2 → 真实 PermissionLevel）
  │  ④ 确认令牌校验（若 requires_confirmation）
  ▼
UnifiedToolService.call(ToolCallRequest)          ← 主仓真实对象
  │  别名路由 (_ALIASES 7 + capability.list)
  ▼
ToolExecutor.execute_v5(request)                  ← 主仓真实执行器
  │  参数模型校验 / 注册期权限 / 超时 / 异常包装 / 审计
  ▼
ToolSpec.handler(**validated)                     ← 真实业务工具（14 个）
  │
  ▼ ToolCallResult(11 字段)
RE0ToolAdapter 结果转换
  │  ⑤ 后置落账（写 operation 台账，仅隔离测试期）
  │  ⑥ 事件发射（→ TaskService.record_event，由调用方决定）
  ▼
AdapterResult(结构化) → LangGraph state 更新
```

**关键事实**：`UnifiedToolService.call` 签名见 `src/agent/tools/unified.py:88`；`ToolExecutor.execute_v5` 见 `src/agent/tools/executor.py:131`；Adapter **必须**经这一条链，不得旁路。

## 2. 请求契约 `AdapterRequest`

| 字段 | 类型 | 必需 | 来源 / 依据 | 说明 |
|---|---|---|---|---|
| `tool_id` | `str` | **必需** | `unified.py:70-78` `_ALIASES` 7 键 + `capability.list` | V5 对外标识，**不得**直接传底层工具名（如 `run_segmentation`）；传原名时 Adapter 应显式报 `TOOL_NOT_FOUND` 或按白名单透传（见 §7 D-02） |
| `operation_id` | `str` | **必需** | 契约新增（主仓无此字段，`src/` Grep 零命中） | 幂等主键，格式 `{graph_thread_id}:{step_id}`，见 A005-03 |
| `task_id` | `str \| None` | 条件必需 | `protocol.py:157` `task_id` | **必须是真实 task 主键**；不得填 `plan_id`（`executor_v5.py:108` 现存漂移，见 A005-07 D-04） |
| `step_id` | `str` | **必需** | 主仓无（`PlanStep.step_id` 存在于 `planner.py`） | 用于事件关联与幂等键派生 |
| `graph_thread_id` | `str` | **必需** | LangGraph `config["configurable"]["thread_id"]` | 仅 Adapter 内部与台账使用，**不透传**给 `UnifiedToolService` |
| `arguments` | `dict[str,Any]` | **必需** | `protocol.py:156` `arguments` | 原样透传，字段校验由目标工具的 `arguments_model` 负责 |
| `confirm` | `bool` | 可选（默认 `False`） | `protocol.py:159` | **不得硬编码 `True`**（`executor_v5.py:108` 现为硬编码，契约要求显式传入，见 D-04） |
| `confirmation_token` | `str \| None` | 条件必需 | `protocol.py:160`（定义但**无校验点**） | 由 A005-05 定义校验协议；**当前主仓不校验，契约要求 Adapter 侧补校验** |
| `caller` | `str` | 可选（默认 `"agent"`） | `protocol.py:158` | 保留透传 |
| `timeout_s` | `float \| None` | 可选 | `executor.py` `spec.timeout_s`；`protocol.py:67 call_with_timeout` | 缺省用工具 `ToolSpec.timeout_s`；Adapter 不再叠加超时（避免双超时） |
| `idempotency_scope` | `Literal["thread","task"]` | 可选（默认 `"thread"`） | 契约新增 | 见 A005-03 §4 |
| `deadline_ms` | `int \| None` | 可选 | 契约新增（可空） | 上游节点整体预算，仅供观测，不参与超时判定 |

> **合计 12 字段**：7 必需 / 3 条件必需或可选 / 2 契约新增。

## 3. 响应契约 `AdapterResult`

| 字段 | 类型 | 必需 | 来源 | 说明 |
|---|---|---|---|---|
| `success` | `bool` | **必需** | `ToolCallResult.ok`（`protocol.py:167`） | 直接映射 |
| `tool_id` | `str` | **必需** | `ToolCallResult.tool_id`（`:168`） | 回填 V5 别名（`unified.py:110` 已做 `out.tool_id = tool_id`） |
| `result` | `Any \| None` | **必需** | `ToolCallResult.data`（`:169`） | 工具原始返回，Adapter 不二次加工业务语义 |
| `error` | `AdapterError \| None` | 条件必需 | `error_code` + `error_message`（`:170-171`） | 结构化，见 §5 |
| `error_code` | `str \| None` | 条件必需 | `V5_ERROR_CODES` 11 码（`protocol.py:112-124`）+ 3 扩展（待裁定） | 见 A005-07 D-03 |
| `retryable` | `bool` | **必需**（Adapter 派生） | 由错误码推导，见 A005-03 §5 | 契约新增 |
| `operation_id` | `str` | **必需**（回显） | 请求回显 | 供台账对账 |
| `duration_ms` | `float \| None` | 可选 | `ToolCallResult.duration_ms`（`:176`） | 直接映射 |
| `artifact_refs` | `list[str]` | 可选（默认 `[]`） | 契约新增；从 `result.manifest_path` 等提取 | **不推断**：仅当工具返回明确路径字段时填充 |
| `warnings` | `list[str]` | 可选（默认 `[]`） | `ToolCallResult.warnings`（`:172`） | 直接映射 |
| `audit_id` | `str` | 可选（默认 `""`） | `ToolCallResult.audit_id`（`:173`） | **当前为空**（V5 未传 `audit_logger`，`agent_core.py:38`） |
| `tool_status` | `str \| None` | 可选 | `ToolCallResult.status`（`:177`） | `ToolStatus` 四态之一 |
| `duplicate_suppressed` | `bool` | 必需（默认 `False`） | 契约新增 | 幂等命中时 `True` |

> **合计 12 字段**：8 必需 / 4 可选。

## 4. 异常契约（10 类）

| # | 异常 | `error_code` | `retryable` | 触发条件 | 主仓现状依据 |
|---|---|---|---|---|---|
| 1 | 工具不存在 | `TOOL_NOT_FOUND` | 否 | `tool_id` 不在 `_ALIASES` 且不在注册表 | `protocol.py:113`；`executor.py` 未知工具分支 |
| 2 | 工具不可用 | `TOOL_UNAVAILABLE` | 否 | `ToolSpec.status = UNAVAILABLE` | `protocol.py:104` |
| 3 | 工具降级 | `TOOL_DEGRADED` | 否 | `ToolSpec.status = DEGRADED`（附 `status_reason`） | `protocol.py:103` |
| 4 | 参数不合法 | `INVALID_ARGUMENT` | 否 | `arguments_model.model_validate` 失败 | `protocol.py:116`；`executor.py:46` |
| 5 | 权限拒绝 | `PERMISSION_DENIED` | 否 | 注册期 DANGEROUS 拒绝 / Adapter 权限预检失败 | `executor.py:120`；`registry.py:72-77` |
| 6 | 需确认 | `CONFIRMATION_REQUIRED` | 否（需人） | `requires_confirmation and not confirm` | `executor.py:98-101` |
| 7 | 执行超时 | `TOOL_TIMEOUT` | **是** | `call_with_timeout` 超时 | `protocol.py:63,67` |
| 8 | 执行失败 | `TOOL_EXECUTION_FAILED` | 条件（见 §5） | handler 抛异常 | `protocol.py:54` `ToolExecutionError` |
| 9 | 结果结构错误 | `RESULT_INVALID` | 否 | 返回值无法反序列化 / 必需字段缺失 | `protocol.py:121` |
| 10 | 任务已取消 | `TASK_CANCELLED` | 否 | 执行期任务转 `CANCELLED` | `protocol.py:122` |

**三大扩展码（待用户裁定，见 A005-07 D-03）**

| 扩展码 | 语义 | 现有真实语义位置 | 若无规范码的后果 |
|---|---|---|---|
| `ARTIFACT_MISSING` | 产物校验失败（工具成功但产物不存在/为空） | `service.py:383-428` `_artifact_state()`；`qc.py:117-123` | 会被误映射为 `RESULT_INVALID`，丢失「产物层」归因 |
| `DUPLICATE_CALL` | 幂等命中（重复调用被抑制） | 主仓无；隔离侧 `record_operation` 返回 `is_new=False` | 只能靠 `duplicate_suppressed=True` 表达，语义偏弱 |
| `RECOVERY_CONFLICT` | 恢复期发现两侧状态冲突 | `S05-R01/R02`；`service.py:44 _recover_stale` | 冲突会被压成 `TOOL_EXECUTION_FAILED`，不可对账 |

### 4.1 现有 `_LEGACY_CODE_MAP` 的三处有损映射（实测）

`protocol.py:127-138`：

| 旧码 | 现映射 | 问题 | 建议 |
|---|---|---|---|
| `not_found` | → `TOOL_EXECUTION_FAILED` | **丢失「文件/产物不存在」语义**；`FileNotFoundError` 来自 `executor.py:116-118` | 改为 `ARTIFACT_MISSING`（若 D-03 通过） |
| `not_implemented` | → `TOOL_EXECUTION_FAILED` | **语义错误**：未实现 ≠ 执行失败，应为能力态 | 改为 `TOOL_UNAVAILABLE` + `status=NOT_IMPLEMENTED` |
| `permission_denied` | → `PERMISSION_DENIED` | ⚠ **语义混淆**：`executor.py:119-121` 捕获的是 Python **文件系统 `PermissionError`**，不是 `PermissionLevel` 拒绝。二者被映射为同一码 | 契约层拆分：`PERMISSION_DENIED`（权限体系拒绝）vs `FS_PERMISSION_DENIED`（OS 拒绝）。**是否新增 = D-03 扩展** |

> 三项均为**只读代码结论**，本批次**未修改 `protocol.py`**。

## 5. 重试语义（`retryable` 判定表）

| 错误码 | `retryable` | 理由 | 重试前提 |
|---|---|---|---|
| `TOOL_TIMEOUT` | **是** | 瞬时资源竞争 | 必须换新 `operation_id`（避免幂等误命中半成品） |
| `TOOL_EXECUTION_FAILED` | **条件** | 需区分业务失败 vs 环境失败 | 仅当 `error_message` 不含业务语义（如「未检出牙位」）时允许；**由上层节点判定，不由 Adapter 自动重试** |
| `TOOL_UNAVAILABLE` / `TOOL_DEGRADED` | 否 | 环境/能力缺失 | 需人工修复依赖 |
| `INVALID_ARGUMENT` / `TOOL_NOT_FOUND` / `PERMISSION_DENIED` / `CONFIRMATION_REQUIRED` | 否 | 契约/权限问题 | 必须改请求或补确认 |
| `RESULT_INVALID` / `ARTIFACT_MISSING` | 否 | 实现缺陷 | 需修工具 |
| `TASK_CANCELLED` | 否 | 用户意图 | 需用户重新发起 |
| `DUPLICATE_CALL` | 否（**返回既有结果**） | 幂等生效 | 直接复用台账结果 |
| `RECOVERY_CONFLICT` | 否 | 需协调 | 走恢复协调流程 |

**硬规则**：Adapter **不得自动重试**。重试决策属于 LangGraph 节点 + 用户策略，Adapter 只提供 `retryable` 信号。

## 6. 状态与取消映射

| LangGraph 节点侧 | Adapter 行为 | TaskService 侧（由调用方写） |
|---|---|---|
| 节点开始 | 不变 | `RUNNING`（若未置） |
| 工具返回成功 | `success=True` | 由节点发 `step_succeeded` 事件 |
| 工具返回需确认 | `CONFIRMATION_REQUIRED` | `WAITING_FOR_CONFIRMATION` |
| 工具超时 | `TOOL_TIMEOUT` | 不发终态；节点决定重试/失败 |
| 用户取消（节点感知） | **不调用工具**，直接返回 `TASK_CANCELLED` | `CANCELLED` |
| 恢复期发现冲突 | `RECOVERY_CONFLICT` | 由恢复协调层决定（**不由 Adapter 决定**） |

**取消传播**：Adapter **不订阅**取消信号；取消判定在节点入口（检查 `task.status == CANCELLED` 后不发起调用）。理由：Adapter 无状态、无任务所有权。

## 7. 六项未决决策的处理结果

指令要求「逐项处理六项未决决策」但不「擅自替用户决定业务规则」。以下为 **A 线结论 + 需用户裁定的部分**：

| 决策 | 原编号 | A 线结论 | 是否需用户裁定 |
|---|---|---|---|
| **D-01 L0/L1/L2 分级定义** | `A004-U01` | **建议映射**：L0 = `READ`；L1 = `SAFE_ACTION`；L2 = `DANGEROUS`。**但代码内 `src/` Grep `L0\|L1\|L2` = 零命中**，`PermissionLevel` 只有三态。故 L0/L1/L2 只能作为**契约叙述层**，不得声称是代码事实 | **是**（是否接受该映射；若接受则 L2 当前为**空集**——14 工具中 0 个 DANGEROUS） |
| **D-02 底层工具名透传** | 新增 | **建议**：Adapter 只接受 `_ALIASES` 7 键 + `capability.list` + 显式白名单（`inspect_case` 类未覆盖工具）。非白名单一律 `TOOL_NOT_FOUND`，**不做名称猜测** | **是**（白名单是否包含 14 工具原名） |
| **D-03 三个扩展错误码** | `A004-U02` | **建议新增** `ARTIFACT_MISSING` / `DUPLICATE_CALL` / `RECOVERY_CONFLICT`；当前 `V5_ERROR_CODES` 11 码无对应。**本批次不改 `protocol.py`** | **是** |
| **D-04 `task_id` 语义校正** | `A004-U04` | 契约要求填**真实 task 主键**。现存 `executor_v5.py:106-109` 传的是 `plan_id` 且 `confirm=True` 硬编码 → 属**实现缺陷**，需 R3 整改 | **是**（是否批准后续 R3 整改） |
| **D-05 `task_events` 是否加 `operation_id` 列** | `A004-U05` | **建议加**（用于三方对账）。当前 `store.py:65-73,311-320` 无该列 → 需 DDL 变更（R3/R4） | **是** |
| **D-06 `confirmation_token` 校验位置** | `A004-U06` | **建议 Adapter 侧强制校验**（主仓 `protocol.py:160` 定义、`unified.py:105` 透传、**全仓无校验点**）。协议见 A005-05 | **是** |

## 8. 与 `UnifiedToolService` 的一致性声明

| 检查 | 结论 |
|---|---|
| 是否改变 `UnifiedToolService` 业务语义 | **否**（契约是外层包装，`call()` 签名与 `ToolCallResult` 结构不变） |
| 是否新增工具能力 | **否**（只映射已注册的 14 个工具 + `capability.list`） |
| 是否绕过参数校验 | **否**（`arguments_model.model_validate` 仍在 `ToolExecutor` 内执行） |
| 是否绕过超时 | **否**（复用 `call_with_timeout`） |
| 是否绕过审计 | **否**，但需**修复** `audit_logger` 未传问题（见 A005-06） |
| 是否绕过权限 | **否**，但需**补**运行期分级（见 A005-04，主仓当前缺失） |

## 9. 本契约的三分法（供 A005-07 汇总）

- **可冻结（稳定契约）**：字段名/类型/必需性、调用链唯一路径、三条边界 B1/B2/B3、10 类异常语义、`retryable` 判定表、取消传播规则、状态映射
- **需用户裁定**：D-01 ~ D-06 共 6 项
- **需真实测试才能确认**：幂等是否真成立（E1/E2/E4）、超时边界、高并发 `SqliteSaver` 行为、`artifact_refs` 提取规则对真实产物的适配度

---

**契约状态：`READY_FOR_REVIEW`**（不自行冻结；冻结权在用户）
**本文件不含任何已实现代码；Adapter 实现状态 = `NOT_STARTED`。**
