# RE0ToolAdapter 契约

**批次**：`V5-BATCH-20261107-006`｜**开发线**：A 线
**权限**：R0 只读 + R1 文档｜**性质**：契约冻结候选
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 问题陈述

LangGraph 位于隔离仓 `D:\RE.0_v5_stage05_langgraph\`，主仓业务工具位于 `D:\RE.0\src\agent\tools\`。

**四个核心类型同名，但结构完全不同。** 直接传递会在 4 个位置静默出错，其中 2 个不抛异常——这是最危险的一类。

**目标**：给出**逐字段**的双向转换规则，让「隔离侧调主仓工具」只有一条路径、一种写法、一套错误语义。

---

## 2. 四类型逐字段对照（实测）

### 2.1 `ToolCallRequest`

| 字段 | 主仓（`protocol.py:151-160`） | 隔离侧（`tool_adapter.py:43-49`） | 差异 |
|---|---|---|---|
| `tool_id` | `str` | `str` | ✅ 同名同义 |
| 参数载体 | **`arguments: dict`** | **`args: dict`** | ⚠️ **字段名不同** |
| `task_id` | `str \| None = None` | **无**（在 `ids.task_id`） | ⚠️ 位置不同 |
| `caller` | `str = "agent"` | **无** | 隔离侧缺失 |
| 确认标记 | **`confirm: bool = False`** | **`confirmed: bool = False`** | ⚠️ **字段名不同** |
| `confirmation_token` | `str \| None = None` | **无** | 隔离侧无此概念 |
| `operation_id` | **无** | **`str`（必填）** | 主仓缺失 |
| `ids` | **无** | **`Ids`（必填）** | 主仓缺失 |

**主仓 6 字段，隔离侧 5 字段，只有 `tool_id` 一个字段同名同义。**

### 2.2 `ToolSpec`

| 字段 | 主仓（`registry.py:44-57`，13 字段） | 隔离侧（`tool_adapter.py:34-40`，6 字段） |
|---|---|---|
| 工具标识 | **`name: str`** | **`tool_id: str`** | ⚠️ **名字不同** |
| 描述 | `description: str` | `description: str` | ✅ |
| 权限 | **`permission: PermissionLevel`（3 态）** | **`permission: str`（2 态 `READ`/`WRITE`）** | ⚠️ **类型与值域都不同** |
| 参数模型 | **`arguments_model: type[BaseModel]`** | **`args_model: type[BaseModel]`** | ⚠️ 字段名不同 |
| 处理器 | `handler: Any` | `handler: Callable[..., dict]` | 类型标注不同 |
| 需确认 | `requires_confirmation: bool = False` | `requires_confirmation: bool` | 必填性不同 |
| 超时 | `timeout_s: float \| None = None` | **无** | 隔离侧缺失 |
| 标签 | `tags: list[str] = []` | **无** | 隔离侧缺失 |
| 版本 | `version: str = "1.0.0"` | **无** | 隔离侧缺失 |
| 状态 | `status: ToolStatus` | **无** | 隔离侧缺失 |
| 状态原因 | `status_reason: str = ""` | **无** | 隔离侧缺失 |
| 副作用 | `side_effects: list[str] = []` | **无** | 隔离侧缺失 |
| 依赖 | `dependencies: list[str] = []` | **无** | 隔离侧缺失 |

**13 vs 6。隔离侧缺 7 个字段，其中 `status` 与 `side_effects` 是权限判定的输入。**

### 2.3 `ToolError`：**值语义 vs 异常语义**

| 项 | 主仓 | 隔离侧 |
|---|---|---|
| 基类 | **`pydantic.BaseModel`** | **`Exception`** |
| 使用方式 | 作为 `ToolResult.error` 的**值**返回 | 必须 `raise` / `except` |
| 字段 | `code: str`、`message: str` | 同名同义 |

**这是四类型中最根本的差异。** 主仓的 `ToolError` **可以安静地待在一个对象里**；隔离侧的 `ToolError` **必须炸出来**。

**后果**：若把主仓的 `ToolError` 实例直接传给隔离侧代码，隔离侧 `except IsoToolError` **永远捕不到**——因为没有异常被 raise。错误会被当成"正常返回但带了 error 字段"，**静默降级**。

**这正是「同名不同构」最危险的地方**：不报错，只是行为错了。

### 2.4 `ToolCallResult`：**隔离侧不存在**

| 项 | 主仓（`protocol.py:163-177`） | 隔离侧 |
|---|---|---|
| 类型 | `@dataclass`，11 字段 | **无此类型** |
| handler 返回 | `ToolResult`（Pydantic） | **裸 `dict`** |

主仓 11 字段：
`ok`、`tool_id`、`data`、`error_code`、`error_message`、`warnings`、`audit_id`、`task_id`、`caller`、`duration_ms`、`status`

**隔离侧没有对等物。** 因此 Adapter **必须自己定义**一个隔离侧结果类型，否则 `duration_ms`、`audit_id`、`status` 三个信息在跨界时丢失。

---

## 3. 五个陷阱（每一个都会静默出错）

| ID | 陷阱 | 触发条件 | 症状 | 是否抛异常 |
|---|---|---|---|---|
| **T1** | `arguments` vs `args` | 用 `ToolCallRequest(**iso_dict)` 构造 | `TypeError: unexpected keyword` | ✅ 会抛（较好） |
| **T2** | `confirm` vs `confirmed` | 位置传参或忘改 | **确认门禁失效**，危险操作直接执行 | ❌ **静默** |
| **T3** | `ToolError` 值语义 | 主仓错误对象传给隔离侧 | `except` 捕不到，错误被当成功 | ❌ **静默** |
| **T4** | `SAFE_ACTION` → `"WRITE"` | 权限映射 | 反向映射回 `SAFE_ACTION` 时**过宽/过窄** | ❌ **静默** |
| **T5** | `ToolSpec.name` vs `tool_id` | 用 `spec.name` 查隔离侧注册表 | `KeyError` 或查不到 | ✅ 会抛 |

**T2 与 T3 是最危险的**：不抛异常，只是让安全门禁失效/错误被吞掉。

### 3.1 一个真实的 T2 前置事实

`src/agent/v5/executor_v5.py:106-109` 已经硬编码了 `confirm=True`：

```python
task_id=plan.plan_id, confirm=True
```

**这意味着当前所有 V5 任务执行都跳过了确认门禁**（`B005-R02`）。若 Adapter 再把 `confirm` 错映成 `confirmed`，**两道门同时敞开**，且都没有任何报错。

---

## 4. 一个字段重复问题（隔离侧内部瑕疵）

`Ids`（`common.py:62-68`）已含 `operation_id`：

```python
@dataclass(frozen=True)
class Ids:
    conversation_id: str
    task_id: str
    graph_thread_id: str
    plan_id: str
    step_id: str = ""
    operation_id: str = ""
```

而 `ToolCallRequest` 又单独有一个 `operation_id` 字段：

```python
@dataclass
class ToolCallRequest:
    tool_id: str
    args: dict[str, Any]
    operation_id: str        # ← 与 ids.operation_id 重复
    ids: Ids
    confirmed: bool = False
```

**后果**：两者可能不一致。若幂等台账用 `req.operation_id` 记账，而图状态用 `ids.operation_id` 恢复，**恢复时查不到账** → 重复执行。

**处置建议（登记，不在本批次改）**：

| 选项 | 做法 |
|---|---|
| **A** | `operation_id` 降级为 property，永远返回 `ids.operation_id`（消除双源） |
| **B** | 加构造校验：`assert operation_id == ids.operation_id` |
| **C** | 保持现状，在 Adapter 中**强制以 `ids.operation_id` 为准** |

**A 线建议 A**，但这是隔离仓改动，需单独授权。**本批次登记为 `B006-R03`（P2）。**

---

## 5. 双向转换规则

### 5.1 隔离侧 → 主仓（出站）

```python
def to_main_request(r: IsoToolCallRequest,
                    spec: MainToolSpec) -> MainToolCallRequest:
    return MainToolCallRequest(
        tool_id=r.tool_id,
        arguments=dict(r.args),          # T1: args → arguments
        task_id=r.ids.task_id,           # 从 ids 取，不从 r 取（r 没有）
        caller="langgraph",              # 固定标识来源
        confirm=bool(r.confirmed),       # T2: confirmed → confirm
        confirmation_token=None,         # 隔离侧无，由主仓门禁决定放行/拒绝
    )
```

**注意 `confirmation_token=None` 的后果**：主仓 `executor.py:98-101` 的确认门禁若检查 token，则会拒绝所有来自 LangGraph 的 SAFE_ACTION 调用。

**这是正确行为**：LangGraph 不能凭空持有用户确认令牌。若要执行需确认的工具，必须由用户在前端确认后，把 token 通过合法路径传入——这是 `CT-1` 协议要解决的（`A005_05`）。

### 5.2 主仓 → 隔离侧（入站）

```python
def to_iso_request(r: MainToolCallRequest,
                   ids: Ids) -> IsoToolCallRequest:
    return IsoToolCallRequest(
        tool_id=r.tool_id,
        args=dict(r.arguments),          # T1
        operation_id=ids.operation_id,   # §4：以 ids 为准
        ids=ids,
        confirmed=bool(r.confirm),       # T2
    )
```

### 5.3 错误转换

```python
def main_error_to_iso(err: MainToolError) -> NoReturn:
    """主仓值语义 → 隔离侧异常语义（T3）。"""
    raise IsoToolError(code=err.code, message=err.message)

def iso_error_to_main(exc: IsoToolError) -> MainToolError:
    return MainToolError(code=exc.code, message=exc.message)
```

**关键规则**：**任何返回给隔离侧的主仓结果，若 `ok == False`，必须 raise，不得返回。**

```python
def to_iso_result(r: MainToolCallResult) -> IsoToolCallResult:
    if not r.ok:
        raise IsoToolError(code=r.error_code or "UNKNOWN", 
                           message=r.error_message or "工具执行失败")
    return IsoToolCallResult(...)
```

**理由**：隔离侧只会 `except IsoToolError`。若把失败包装成"正常结果"，隔离侧会当作成功继续走，后续用 `data=None` 做计算，产生**更难排查的二次错误**。

### 5.4 权限映射（有损，取更严）

| 主仓 → 隔离侧 | | 隔离侧 → 主仓 | |
|---|---|---|---|
| `READ` | `"READ"` | `"READ"` | `READ` |
| `SAFE_ACTION` | `"WRITE"` | `"WRITE"` | **`SAFE_ACTION`** |
| `DANGEROUS` | **拒绝**（不注册） | 其他任意值 | **拒绝**（不映射） |

**`DANGEROUS` 的处理**：主仓 `registry.py:72-77` 在注册期就拒绝 `DANGEROUS`。因此实际到不了映射层。若出现，说明有人在绕过注册，**必须 `raise`**。

**`WRITE` → `SAFE_ACTION` 的有损性**：主仓没有"WRITE"这一档。若隔离侧有工具实际是纯写操作（如"删除产物"），映射到 `SAFE_ACTION` 后需要额外确认门禁——**这是偏严的，可接受**。反之若映射到 `READ` 则过宽，**禁止**。

---

## 6. 三条边界（不可破坏）

| 边界 | 内容 | 校验方式 |
|---|---|---|
| **B1** | Tool Registry / UnifiedToolService 是**唯一**工具调用入口 | grep：隔离侧不得直接 `import src.agent.tools.project_tools` |
| **B2** | LangGraph 只能经 **RE0ToolAdapter** 调工具 | grep：隔离侧 `stage0_5/**` 不得出现 `UnifiedToolService` |
| **B3** | TaskService 是任务事实唯一源，**Checkpoint 不取代 Plan Snapshot** | 断言：恢复流程必须读 `tasks.plan_json`，不得只读 Checkpoint |

**B3 的具体检查**：`/api/v5/plans/<plan_id>` 返回的 `plan_version` 必须来自 `tasks.plan_version`，不得来自 Checkpoint 的 `metadata`。

---

## 7. Adapter 的公开接口

```python
class RE0ToolAdapter:
    """隔离侧调主仓工具的唯一入口。"""

    def __init__(self, registry: UnifiedToolService, ids_factory: Callable[[], Ids]) -> None: ...

    def list_specs(self) -> list[IsoToolSpec]:
        """导出隔离侧可用的工具清单（过滤 DANGEROUS）。"""

    def call(self, req: IsoToolCallRequest) -> IsoToolCallResult:
        """执行一次工具调用。失败一律 raise IsoToolError。"""

    def capability_report(self) -> dict:
        """能力自述，供 /api/v5/capabilities 使用。"""
```

### 7.1 `call()` 的 8 步流程

| 步 | 动作 | 失败行为 |
|---|---|---|
| 1 | 校验 `req.operation_id == req.ids.operation_id` | `raise CONTRACT_VIOLATION` |
| 2 | 查幂等台账：`operation_id` 已有记录？ | 已存在 → 返回**历史结果**（不重跑） |
| 3 | 查 spec 存在？ | 不存在 → `raise TOOL_NOT_FOUND` |
| 4 | 权限预检：`READ` 直接过；`WRITE` 需 `confirmed` | 未确认 → `raise CONFIRMATION_REQUIRED` |
| 5 | 参数校验：`spec.args_model(**req.args)` | 失败 → `raise INVALID_ARGUMENTS` |
| 6 | 预写意图台账（`status=pending`） | 失败 → **中止**，不执行 handler |
| 7 | 执行 handler | 异常 → 更新台账 `failed`，`raise TOOL_EXECUTION_FAILED` |
| 8 | 落账 `succeeded` + 返回结果 | 落账失败 → **不吞**，`raise LEDGER_WRITE_FAILED` |

**第 6 步是幂等 I3 窗口的解法**（`B005-R03`）：先写意图再执行，崩溃后恢复能查到"执行过但结果未知"，而不是"从未执行"。

**第 8 步不吞异常**：若落账失败却返回成功，下次恢复会重跑——这正是 I3 窗口。

---

## 8. 验收用例（设计，`NOT_RUN`）

| # | 用例 | 期望 |
|---|---|---|
| A01 | `args`/`arguments` 转换 | 正确映射，无 `TypeError` |
| A02 | `confirmed=False` + WRITE 工具 | `raise CONFIRMATION_REQUIRED` |
| A03 | 主仓返回 `ok=False` | 隔离侧 `except` 捕到 `IsoToolError` |
| A04 | `DANGEROUS` 工具 | `list_specs()` **不含**，`call()` 抛错 |
| A05 | `SAFE_ACTION` 往返映射 | 去 `"WRITE"` 回 `SAFE_ACTION`（有损但确定） |
| A06 | `spec.name` vs `tool_id` | Adapter 只用 `spec.name`（主仓侧） |
| A07 | 相同 `operation_id` 调两次 | 第二次**不执行 handler**，返回历史结果 |
| A08 | 台账预写后崩溃 | 恢复时能查到 `pending` 记录，**不重跑** |
| A09 | `operation_id != ids.operation_id` | `raise CONTRACT_VIOLATION` |
| A10 | handler 抛任意异常 | 转 `TOOL_EXECUTION_FAILED`，**不泄漏原始栈给调用方** |

**A04/A07/A08 是安全与幂等的核心，必须在第一批实现。**

---

## 9. 需 A 线实施的文件

| 文件 | 内容 | 估行 |
|---|---|---|
| `src/agent/tools/iso_adapter.py`（新增） | `RE0ToolAdapter` + 四类型转换 | ~220 |
| `src/agent/tools/iso_types.py`（新增） | 隔离侧类型镜像（`IsoToolCallRequest` 等） | ~90 |
| `src/agent/runtime/idempotency.py`（新增） | 幂等台账（`operation_id` 主键） | ~80 |

**3 个新增文件，零修改现有文件。**

> **注意**：隔离侧类型镜像意味着**又一套同名类型**。这是不得已——因为不能改隔离仓。缓解方式：`iso_types.py` 里只放**数据**，不放逻辑，且每个类顶部注释指明「仅为跨仓传输，勿在此加逻辑」。

---

## 10. 状态

| 项 | 值 |
|---|---|
| 契约状态 | `READY_FOR_USER_REVIEW` |
| 已修改代码 | **0** |
| 已执行用例 | **0**（10 条全 `NOT_RUN`） |
| 新增缺陷登记 | `B006-R03`（`operation_id` 双源，P2） |
| 依赖用户裁定 | `confirmation_token` 如何合法传递给 LangGraph（`D-06` 未裁） |
| 前置风险 | `executor_v5.py:108` 的 `confirm=True` 使 T2 的后果加倍 |
