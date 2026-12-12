# RE0ToolAdapter 契约 v1（设计冻结候选）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-01（核心交付）｜权限 R1（设计文档）｜状态 **`READY_FOR_REVIEW`**（交付准备态，非正式项目任务状态，等待用户冻结）｜证据等级：字段依据 VERIFIED（真实代码行号）／整体设计 UNVERIFIED
**目标**：定义 LangGraph 经统一适配层调用 RE.0 真实工具系统的接口契约
**执行内容**：基于 `adapter_current_state_audit.md` 真实代码事实编排请求/响应/异常/权限/幂等语义
**测试命令**：无（不实现、不运行）｜**证据路径**：`01_agent_adapter/` 其余 6 份
**风险**：主仓无 operation_id/运行期权限分级；V5 工具审计缺失｜**未完成**：实施需 R3；冻结需用户
**权限使用**：R1｜**生产数据前后核对**：零变化｜**下一步**：用户冻结或提出修订

> **边界（指令 §5.1）**：LangGraph 不直接承担医学业务逻辑；**RE0ToolAdapter 不替代 UnifiedToolService**；UnifiedToolService 继续承担真实工具注册与执行；RE.0 继续掌握任务、权限、产物、QC 与业务状态。本文件**只冻结设计契约，不实现 Adapter 代码**。

## 1. 分层与调用方向

```
LangGraph execute 节点
   │  AdapterRequest（本契约定义）
   ▼
RE0ToolAdapter（新增，仅转换/编排，不含医学逻辑）
   │  ① 幂等前置查台账  ② 权限映射与确认检查  ③ tool_id/参数转换
   │  ④ 调用 UnifiedToolService.call(ToolCallRequest)  ← 唯一真实执行入口
   │  ⑤ 响应/异常归一化  ⑥ 幂等后置记录  ⑦ 结果回写 TaskService（经现有路径）
   ▼
UnifiedToolService → ToolExecutor → ToolRegistry → 14 个真实工具
```
**禁止**：Adapter 直调 `project_tools` handler；绕过 `ToolRegistry`；自行创建第二任务事实源；把 mock 工具当真实工具。

## 2. 请求字段（AdapterRequest）

| 字段 | 必需 | 类型 | 来源/依据 | 说明 |
|---|---|---|---|---|
| `tool_id` | **必需** | str | `protocol.py:155`；`unified.py:70-79` 别名表 | 经别名映射表转换；**不得**使用隔离侧 `inspect_case/mock_segment/mock_qc` |
| `operation_id` | **必需** | str | `workflow.py:81-86`（候选键，语义见 `operation_id_idempotency_analysis.md`） | `graph_thread_id:step_id`；**不得改成 task_id**（用户 §2.2C）；幂等主键 |
| `task_id` | **必需** | str | `service.py:437-438`；`executor_v5.py:108` 现状填 plan_id | **语义校正**：本契约要求填 TaskService 真实 `task_id`，不沿用 plan_id 漂移 |
| `step_id` | **必需** | str | `planner.py:27-51`；`store.py:311-320` | 关联 `task_events.step_id` |
| `arguments` | **必需** | dict | `protocol.py:156` | 经参数名转换（见 `tool_type_mapping_matrix.md`）；由 `arguments_model` 校验 |
| `caller` | 可选 | str | `protocol.py:158` 默认 `"agent"` | 契约固定 `"langgraph_adapter"` 以便审计追溯 |
| `confirm` | 可选 | bool | `protocol.py:159`；`executor.py:98-101` | 默认 False；**由 Adapter 依据权限等级+用户确认结果决定，不由模型自行置 True** |
| `confirmation_token` | 可选 | str\|None | `protocol.py:160`（主仓**无校验点**） | 契约要求 Adapter 侧校验（见 `adapter_permission_boundary.md`） |
| `timeout_s` | 可选 | float\|None | `registry.py:51`；4/14 工具才设置 | Adapter 可补默认值，但不得缩短既有 900s 分割超时 |
| `permission_context` | **必需** | object | 本契约新增（主仓无） | 携带 L0/L1/L2 判定所需的用户上下文、会话、来源 |
| `user_context` | 可选 | object | 本契约新增 | `conversation_id`、用户确认记录引用 |
| `idempotency_key` | **派生** | str | = `operation_id` | 不新增第二幂等键，避免双主键歧义 |

## 3. 响应字段（AdapterResponse，统一归一化）

| 字段 | 必需 | 类型 | 来源 | 说明 |
|---|---|---|---|---|
| `success` | **必需** | bool | 由 `ToolCallResult.ok`(`protocol.py:167`) | 统一为 bool，不用 `ok` 别名 |
| `result` | 可选 | Any | `ToolCallResult.data` | 必须可 JSON 序列化；含真实产物引用 |
| `error` | 可选 | object\|None | `ToolCallResult.error_*` | 结构化，见 `adapter_error_mapping.md`；**禁止普通字符串** |
| `error_code` | 可选 | str\|None | `V5_ERROR_CODES` 11 码 | 未知 legacy 码经 `map_error_code` 原样保留，但须登记 |
| `retryable` | **必需** | bool | 本契约新增 | 由错误码映射表判定（超时/依赖缺失 = True；参数/权限 = False） |
| `operation_id` | **必需** | str | 请求透传 | 用于台账与 Task/Step 关联 |
| `duration_ms` | 可选 | float | `protocol.py:175` | 真实测量，不得填 0 伪装 |
| `artifact_refs` | 可选 | list[str] | 本契约新增 | 只放后端返回的 `/output/...` 引用；**前端不得拼本地路径** |
| `warnings` | 可选 | list[str] | `protocol.py:172` | DEGRADED 警告、`no_annotation` 等必须保留 |
| `duplicate_suppressed` | **派生** | bool | `tool_adapter.py:93-100` | 幂等命中置 True，且不重跑工具 |

## 4. 异常类别（10 类，结构化，见 `adapter_error_mapping.md`）

`TOOL_NOT_FOUND` / `TOOL_UNAVAILABLE` / `INVALID_ARGUMENT` / `PERMISSION_DENIED` / `TOOL_TIMEOUT` / `TOOL_EXECUTION_FAILED` / `RESULT_INVALID` / `ARTIFACT_MISSING` / `DUPLICATE_CALL` / `RECOVERY_CONFLICT`。
后 3 类中 `ARTIFACT_MISSING`/`DUPLICATE_CALL`/`RECOVERY_CONFLICT` 为**契约新增**（主仓 11 码无对应），须在冻结时确认是否扩展 `V5_ERROR_CODES`（**本批次不修改代码**）。

## 5. 权限边界（见 `adapter_permission_boundary.md`）

| 等级 | 语义 | 现有三态映射（推断，UNKNOWN 需用户确认） | 确认要求 |
|---|---|---|---|
| L0 只读 | 无副作用 | `READ` | 无需确认 |
| L1 普通计算 | 有产物但可控 | `SAFE_ACTION` | **依 `requires_confirmation`**（`run_segmentation`/`render_sample` = True） |
| L2 高风险 | 需人工确认 | `DANGEROUS`（当前注册 0 个） | 必须确认 + token |

**Agent 不得通过 Adapter 绕过权限系统**：Adapter 不得把 `confirm` 恒置 True；不得跳过 `executor.py:98-101` 门禁；不得自行注册工具。

## 6. 幂等与 operation_id（见 `operation_id_idempotency_analysis.md`）

维持 `graph_thread_id:step_id`，不含 plan_version；执行前置查台账；失败**不写台账**（允许重试）；重规划生成新 step_id；同任务多工具调用由 step_id 区分；跨进程恢复靠共享隔离 SQLite 台账。

## 7. 三条不可破坏边界（复核）

1. LangGraph **不取代** TaskService（任务状态唯一事实源）
2. Checkpoint **不取代** Plan Snapshot
3. 模型/工作流 **不绕过** Tool Registry

## 8. 不改变的业务语义（指令 §3.2）

`UnifiedToolService` 的注册/执行/失败返回语义不改；14 个工具的参数/权限/超时不改；`run_segmentation` 的 `requires_confirmation=True` 与 900s 不改；QC 四态、`_verify()` 产物验收、FDI 白名单、产物命名/目录语义全部保持（见 `04_migration/` 保护清单）。

## 9. 验收标准自检（指令 §5.5）

| 条件 | 结论 |
|---|---|
| 每个接口字段有来源或明确设计依据 | ✅ §2/§3 每字段带真实行号或标注「契约新增」 |
| 主仓与隔离侧同名类型逐项对照 | ✅ `tool_type_mapping_matrix.md` |
| 请求/响应/异常语义无明显冲突 | ✅ 失败语义统一为「值 → 结构化 error + 可选抛 AdapterError」；见映射矩阵 |
| 权限检查责任明确 | ✅ `adapter_permission_boundary.md` |
| operation_id 唯一性与幂等策略明确 | ✅ 六维分析 |
| 不改变 UnifiedToolService 业务语义 | ✅ §8 |
| 没有虚构真实工具能力 | ✅ 明确 14 个真实工具与 3 个 mock 的隔离 |
| 标记 `READY_FOR_REVIEW` 等待用户冻结 | ✅ 本页眉 |

**状态：`READY_FOR_REVIEW`（不是 ACCEPTED、不是 IMPLEMENTED）**。未实现任何 Adapter 代码。
