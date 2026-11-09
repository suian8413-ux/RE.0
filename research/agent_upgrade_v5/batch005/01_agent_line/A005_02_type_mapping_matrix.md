# A005-02 类型映射矩阵（主仓 ↔ 隔离验证侧）

**批次**：`V5-BATCH-20261107-005`｜**任务**：A005-01 子项
**权限**：R0 只读｜**状态**：`VERIFIED`（逐行读取两侧真实定义）
**核心结论**：**四个同名类型全部「同名不同构」，LangGraph 不能直调 `UnifiedToolService`，必须经 Adapter 转换**

---

## 1. 主仓真实类型（`src/agent/tools/`）

| 类型 | 位置 | 种类 | 字段（精确） |
|---|---|---|---|
| `PermissionLevel` | `protocol.py:34-37` | `str, Enum` | `READ` / `SAFE_ACTION` / `DANGEROUS`（**3 态**） |
| `ToolError` | `protocol.py:40-42` | **pydantic `BaseModel`（数据模型）** | `code: str`、`message: str`（**2 字段**） |
| `ToolResult` | `protocol.py:45-51` | pydantic `BaseModel` | `ok: bool`、`tool: str`、`data: Any`、`warnings: list[str]`、`error: ToolError\|None`、`audit_id: str`（**6 字段**） |
| `ToolStatus` | `protocol.py:99-106` | `str, Enum` | `AVAILABLE` / `DEGRADED` / `UNAVAILABLE` / `NOT_IMPLEMENTED`（**4 态**） |
| `V5_ERROR_CODES` | `protocol.py:112-124` | `set[str]` | 11 码（见 A005-01 §4） |
| `ToolCallRequest` | `protocol.py:151-160` | `@dataclass`（可变） | `tool_id: str`、`arguments: dict`、`task_id: str\|None`、`caller: str="agent"`、`confirm: bool=False`、`confirmation_token: str\|None`（**6 字段**） |
| `ToolCallResult` | `protocol.py:163-177` | `@dataclass` | `ok: bool`、`tool_id: str`、`data: Any`、`error_code: str\|None`、`error_message: str\|None`、`warnings: list[str]`、`audit_id: str`、`task_id: str\|None`、`caller: str`、`duration_ms: float\|None`、`status: str\|None`（**11 字段**） |
| `ToolSpec` | `registry.py:42-57` | `@dataclass` | `name`、`description`、`permission: PermissionLevel`、`arguments_model: type[BaseModel]`、`handler: Any`、`requires_confirmation: bool=False`、`timeout_s: float\|None`、`tags: list[str]`、`version: str="1.0.0"`、`status: ToolStatus=AVAILABLE`、`status_reason: str=""`、`side_effects: list[str]`、`dependencies: list[str]`（**13 字段**） |

## 2. 隔离验证侧真实类型（`D:/RE.0_v5_stage05_langgraph/stage0_5/`）

| 类型 | 位置 | 种类 | 字段（精确） |
|---|---|---|---|
| `ToolSpec` | `tool_adapter.py:33-40` | `@dataclass(frozen=True)`（**不可变**） | `tool_id: str`、`args_model: type[BaseModel]`、`permission: str`（**字符串 `READ`/`WRITE`**）、`requires_confirmation: bool`、`description: str`、`handler: Callable[..., dict]`（**6 字段**） |
| `ToolCallRequest` | `tool_adapter.py:43-49` | `@dataclass` | `tool_id: str`、`args: dict`（**字段名 `args`**）、`operation_id: str`、`ids: Ids`、`confirmed: bool=False`（**5 字段**） |
| `ToolError` | `tool_adapter.py:52-56` | **`Exception` 子类（异常）** | `code: str`、`message: str`（+ 异常语义） |
| `ToolCallResult` | 无类型定义 | **裸 `dict`** | `{"ok": True, "tool_id": ..., "result": ..., "duplicate_suppressed": bool, "operation_id": str}`（**5 键**） |
| `Ids` | `common.py:62-68` | `@dataclass` | `conversation_id`、`task_id`、`graph_thread_id`、`plan_id`、`step_id=""`、`operation_id=""`（**6 字段**） |
| `IsolatedToolRegistry` | `tool_adapter.py:59+` | 类 | 自有 `call(request)`；**与主仓 `ToolRegistry` 无继承/无适配关系** |

## 3. 同名不同构逐项对照（核心表）

| 类型 | 主仓 | 隔离侧 | 冲突性质 | 能否直接互传 |
|---|---|---|---|---|
| **`ToolCallRequest`** | 6 字段，`arguments`，无 `operation_id`，有 `confirmation_token` | 5 字段，`args`，有 `operation_id`+`ids`，无 `confirmation_token` | **字段名不同 + 字段集交叉 + 无共同父类** | ❌ **不能** |
| **`ToolSpec`** | 13 字段，`name`，`permission: PermissionLevel`（3 值枚举） | 6 字段，`tool_id`，`permission: str`（`READ`/`WRITE` 2 值字符串） | **主键名不同（`name` vs `tool_id`）+ 权限值域不同（3 vs 2）** | ❌ **不能** |
| **`ToolError`** | pydantic **数据模型**（`code`+`message`），返回在 `ToolResult.error` 内 | **`Exception` 子类**，靠 `raise` 传递 | **值语义 vs 异常语义**；捕获方式完全不同 | ❌ **不能** |
| **`ToolCallResult`** | `@dataclass` 11 字段，属性访问 `r.ok` | **裸 dict**，键访问 `r["ok"]` | **属性 vs 下标**；无 `__getitem__` | ❌ **不能** |
| `PermissionLevel` | 3 态枚举 | 无对应（只有字符串 `READ`/`WRITE`） | 值域不同（`SAFE_ACTION` 无对应；`WRITE` 无主仓对应） | ❌ |
| `ToolStatus` | 4 态枚举 | 无 | 隔离侧无能力状态概念 | — |

### 关键陷阱（实测）

| # | 陷阱 | 证据 | 后果 |
|---|---|---|---|
| **T1** | 隔离侧 `ToolError` 是异常，主仓是数据模型 | `tool_adapter.py:52` vs `protocol.py:40` | `except ToolError` 在主仓上下文**捕不到**（主仓从不 raise 该类型）；主仓 `result.error` 在隔离侧会被当 `None` |
| **T2** | 隔离侧结果用 `r["ok"]`，主仓用 `r.ok` | 无 `__getitem__` 定义 | 混用直接 `TypeError`/`KeyError` |
| **T3** | 隔离侧 `ToolSpec.permission` 是 `"WRITE"`，主仓无 `WRITE` 值 | `tool_adapter.py:37` vs `protocol.py:34-37` | 直接构造主仓 `PermissionLevel("WRITE")` → `ValueError` |
| **T4** | 隔离侧 `Ids.create()` 的 `task_id` 与 `graph_thread_id` **同 token 派生** | `common.py:72-81`（`task_{token}` / `graph_{token}`） | 隔离测试中二者 1:1，**掩盖**了生产中二者独立生成的事实 |
| **T5** | 主仓无 `operation_id` 字段 | `src/` 全仓 Grep 零命中 | 幂等完全依赖 Adapter 外部台账，主仓不自知 |

## 4. Adapter 转换规则（双向）

### 4.1 请求方向：`AdapterRequest` → `ToolCallRequest`

| Adapter 字段 | → 主仓字段 | 转换规则 | 有损？ |
|---|---|---|---|
| `tool_id` | `tool_id` | 白名单校验后原样 | 否 |
| `arguments` | `arguments` | 原样（校验由目标 `arguments_model` 做） | 否 |
| `task_id` | `task_id` | 原样（**必须是真实 task 主键**） | 否 |
| `confirm` | `confirm` | 原样（**禁止硬编码 True**） | 否 |
| `confirmation_token` | `confirmation_token` | 原样（Adapter 已先行校验） | 否 |
| `caller` | `caller` | 原样 | 否 |
| `operation_id` | — | **不传**（主仓无字段），仅 Adapter 台账用 | 主仓不可见（**设计如此**） |
| `step_id` / `graph_thread_id` | — | **不传** | 同上 |
| `timeout_s` | — | **不传**（`timeout_s` 属于 `ToolSpec`，非请求字段） | 需通过工具自身 `spec.timeout_s` |
| `idempotency_scope` / `deadline_ms` | — | **不传** | 仅 Adapter 内部 |

### 4.2 响应方向：`ToolCallResult` → `AdapterResult`

| 主仓字段 | → Adapter 字段 | 转换规则 | 有损？ |
|---|---|---|---|
| `ok` | `success` | 直接 | 否 |
| `tool_id` | `tool_id` | 直接（已是 V5 别名） | 否 |
| `data` | `result` | 直接（不二次加工） | 否 |
| `error_code` + `error_message` | `error`（`AdapterError`） | 组装 `{code, message}` | 否 |
| `error_code` | `error_code` | 直接（11 码 + 3 扩展） | 否 |
| `error_code` | `retryable` | **派生**（查 A005-01 §5 表） | 派生字段 |
| `warnings` | `warnings` | 直接 | 否 |
| `audit_id` | `audit_id` | 直接（**当前恒为 `""`**） | 事实缺失，非转换损失 |
| `duration_ms` | `duration_ms` | 直接 | 否 |
| `status` | `tool_status` | 直接 | 否 |
| `task_id` / `caller` | — | 丢弃（请求侧已有） | 无害 |
| — | `operation_id` | 请求回显 | 契约新增 |
| — | `artifact_refs` | **有条件提取**：仅当 `data` 含明确路径键（如 `manifest_path`/`output_dir`）时填充；**不做路径猜测** | 可能漏（保守） |
| — | `duplicate_suppressed` | 台账命中时 `True` | 契约新增 |

### 4.3 异常方向

| 主仓表现 | Adapter 处理 |
|---|---|
| `ToolCallResult(ok=False, error_code=...)`（**主仓失败是返回值，不抛异常**） | 转 `AdapterResult(success=False, error=...)`；**不转异常**，让图节点用返回值判定 |
| `ToolExecutionError`（`protocol.py:54`，handler 内部抛出） | `ToolExecutor` 已捕获→包成 `TOOL_EXECUTION_FAILED` 返回值；Adapter 不再重复处理 |
| `ToolTimeout`（`protocol.py:63`） | 已由 `call_with_timeout` 转 `TOOL_TIMEOUT` |
| `ValueError`（如 `PermissionLevel("WRITE")`） | **Adapter 自身缺陷**，应 `raise`（不吞），便于测试暴露 |

> **设计原则**：**主仓失败 = 值语义；Adapter 失败 = 异常语义**。二者严格分离，禁止用 `try/except` 吞掉 `AdapterResult.success=False`。

## 5. 统一入口结论（回答指令 §三-1/2/3）

| 问题 | 结论 |
|---|---|
| LangGraph 能否直接调用 `UnifiedToolService`？ | **不能**。四类型同名不同构（§3 表），且 LangGraph `ToolNode` 期望的 tool 是「可调用对象 + JSON Schema」，主仓 `ToolSpec.handler` 是裸 `Any` 且校验在 `ToolExecutor` 内 → 需包装 |
| 是否必须 Adapter？ | **必须**。`RE0ToolAdapter` 是唯一合法桥 |
| Adapter 是否改变业务语义？ | **否**。只做字段搬运 + 权限预检 + 令牌校验 + 幂等台账 |
| 是否绕过 Tool Registry？ | **不得**。B1 边界：Adapter 必须调 `UnifiedToolService.call()`（`unified.py:88`），不得直调 handler |

## 6. UNKNOWN

| # | UNKNOWN | 影响 |
|---|---|---|
| 1 | `inspect_case` 的 V5 别名对应（主仓无该名，候选 `get_sample_info`/`check_mesh`） | 白名单 D-02 决策依赖 |
| 2 | 隔离侧 `ToolSpec.handler` 返回 `dict`，主仓 handler 返回类型是否一致（未逐个核实 14 个工具返回类型） | `RESULT_INVALID` 判定边界 |
| 3 | `_adapt_arguments` 的 `composite_mesh` 复合调用是否产生**两次**底层工具调用（影响幂等计数） | 幂等断言口径 |
| 4 | 主仓 `ToolResult`（6 字段）与 `ToolCallResult`（11 字段）并存，`UNIFIED` 层是否有路径返回前者 | 响应映射完整性 |
