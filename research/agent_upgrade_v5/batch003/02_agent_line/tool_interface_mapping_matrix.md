# 工具接口映射矩阵（A003-05）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-05　**权限**：R0/R1（只读）　**状态**：ACCEPTED（文档产出）
**证据等级**：**VERIFIED**（全部字段带真实文件:行号）；映射规则为设计（UNVERIFIED）
**来源**：见 §1 定义清单；隔离侧 `D:\RE.0_v5_stage05_langgraph\stage0_5\`
**未决事项**：12 项 UNKNOWN（§7）；实施需 R2/R3

> **纪律**：不因两个接口名字相似就认定兼容。以下「同名不同构」均为逐行读取的真实事实。

## 1. 定义清单（真实路径 + 行号）

### 主仓 `D:\RE.0\src\agent\tools\`

| 定义 | 位置 | 关键字段 |
|---|---|---|
| `PermissionLevel` | `protocol.py:34-37` | `READ / SAFE_ACTION / DANGEROUS`（**三态**） |
| `ToolError` | `protocol.py:40-42` | `code/message`，**pydantic BaseModel** |
| `ToolResult` | `protocol.py:45-51` | `ok/tool/data/warnings/error/audit_id` |
| `ToolStatus` | `protocol.py:99-105` | 四态 `AVAILABLE/DEGRADED/UNAVAILABLE/NOT_IMPLEMENTED` |
| `V5_ERROR_CODES` | `protocol.py:112-124` | 11 码 |
| `_LEGACY_CODE_MAP` / `map_error_code` | `protocol.py:127-143` | 10 条旧→新映射 |
| `ToolCallRequest` | `protocol.py:151-160` | `tool_id/arguments/task_id/caller/confirm/confirmation_token` |
| `ToolCallResult` | `protocol.py:163-177` | `ok/tool_id/data/error_code/error_message/warnings/audit_id/task_id/caller/duration_ms/status`；`:181-211` 两个 `to/from_tool_result`；**无 `__getitem__`、无 `to_dict()`** |
| `call_with_timeout` | `protocol.py:67-91` | 守护线程 + `worker.join`；`:71-72` 明示无法强杀线程 |
| `ToolSpec` | `registry.py:43-58` | `name/description/permission/arguments_model/handler/requires_confirmation/timeout_s/tags/version/status/status_reason/side_effects/dependencies` |
| `ToolRegistry` | `registry.py:61-126` | `:73-75` DANGEROUS 注册期拒绝；`:106-121` `capability_report()`；`:123-126` `call()` facade |
| `ToolExecutor.execute` | `executor.py:46-125` | `:75-77` unknown_tool、`:79-90` 能力门禁、`:92-96` pydantic 校验、`:98-101` 确认门禁、`:104-111` 超时、`:109-124` 异常全转错误码 |
| `execute_v5` | `executor.py:131-151` | `ToolCallRequest → ToolCallResult`，DEGRADED 追加警告 |
| `UnifiedToolService` | `unified.py:55-136` | `:70-79` 8 别名；`:81-82` `tool_ids()`；`:88-107` `call()`；`:113-126` `_adapt_arguments` |
| 14 个真实工具 | `project_tools.py:136-202` | `run_quality_control` `:170-173`；`run_segmentation` `:180-186`（confirm/900s）；`:204-241` 手工校验 |
| `AuditLogger` | `io/audit.py:15-47` | `output/_agent/audit.jsonl`；`:39-42` `new_audit_id` 随机 |

### 主仓 V5 / 业务层

| 定义 | 位置 |
|---|---|
| `V5Executor.execute` | `src/agent/v5/executor_v5.py:51-147`；工具调用 `:106-109`（`task_id=plan.plan_id`, `confirm=True`）；成功回写 `:115`；失败 `:122-138`；QC 专用评估 `:182-189` |
| `V5Agent` 装配 | `src/agent/v5/agent_core.py:31-45`；`_PLAN_STATUS_TO_TASK` `:159-167`；`_ensure_task` `:169-188`；`_task_event_emitter` `:190-204`（`:201-202` 异常静默）；`_persist_task_state` `:206-221`（`:220-221` 异常静默） |
| `TaskService` | `src/agent/runtime/service.py:20-29`(8 态映射)、`:44`(`_recover_stale`)、`:434-471`(4 个 V5 包装方法) |
| `TaskStore` | `src/agent/context/store.py:243-330`；`add_event` `:311-320` detail 截断 2000 |
| `PlanStep` / `TaskPlan` | `src/agent/planner.py:27-83`；`:67-68` `to_dict=asdict`（含 `steps[].result`） |
| QC | `src/agent/qc.py:4-10,19-21,234-246`；`service.py:229-236,383-428` `_verify()` 独立验证 |
| 别名/规划 | `src/agent/v5/capability_resolver.py:15-24`、`planner_v5.py:89-101,167-177` |

### 隔离侧 `D:\RE.0_v5_stage05_langgraph\stage0_5\`

| 定义 | 位置 |
|---|---|
| `ToolSpec` / `ToolCallRequest` / `ToolError` | `tool_adapter.py:33-40 / 43-49 / 52-56` |
| `IsolatedToolRegistry.call` | `tool_adapter.py:79-114`；幂等前置 `:93-100`；权限门禁 `:90-91` |
| 3 个 mock 工具 | `tool_adapter.py:118-146` |
| `stable_operation_id` | `workflow.py:81-86`（不含 plan_version） |
| `execute` 节点 | `workflow.py:149-200` |
| `evaluate` 重规划 | `workflow.py:202-226` |
| `Ids` / 台账 | `common.py:61-101 / 104-188` |
| `IsolatedTaskAdapter` | `task_adapter.py:31-42,45-126` |

## 2. 现场调用链（VERIFIED）

```
生产：app.py:108-110 → TaskService(registry) → app.py:114-115 → v5_agent_api.py:46-54
      → agent_core.py:37-41 → V5Executor(unified) → executor_v5.py:106
      → UnifiedToolService.call → ToolExecutor → ToolRegistry 真实工具
V4： service.py:221-225 → planner.py:337-338 registry.call
隔离：workflow.py:161-168 → IsolatedToolRegistry.call（仅 3 个 mock）
```

## 3. 横切关注点对照

| 关注点 | 主仓 | 隔离侧 |
|---|---|---|
| Schema | pydantic `arguments_model`（`executor.py:92-96`）+ `model_json_schema()`（`registry.py:101`）；业务手工校验 `project_tools.py:204-241` | pydantic `args_model`（`tool_adapter.py:86-89`）+ `discover()` schema（`:71-77`） |
| 权限 | 三态枚举；注册期 DANGEROUS 拒绝；**执行期无分级拒绝**，仅 `requires_confirmation` | 二态字符串；执行期 `WRITE + requires_confirmation + !confirmed` → 抛异常 |
| 日志 | `audit.jsonl`（`io/audit.py:16`）+ `task_events`（`store.py:311-320`） | `_isolated/logs/*.jsonl`（`common.py:192-197`），**无 audit_id** |
| 超时 | `call_with_timeout`（`protocol.py:67-91`）、`executor.py:104-111`、分割 900s（`project_tools.py:185`） | **无超时控制** |
| 幂等 | **无 `operation_id`**（全仓 `src` Grep 零命中）；`audit_id` 随机不去重；靠 `succeeded` 步骤跳过 | `operation_id` 台账 + 执行前置去重 |
| 错误码 | V4 旧词（`executor.py:77-123`）→ `V5_ERROR_CODES`（`protocol.py:112-124`），`map_error_code` `:141-143` | `ToolError.code` 5 个（`tool_adapter.py:68,84,89,91,106`）+ `USER_REJECTED`/`INVALID_CONFIRMATION_TOKEN`（`workflow.py:124,136`） |

## 4. 同名结构「不同构」直接证据

| 名字 | 主仓 | 隔离侧 | 后果 |
|---|---|---|---|
| `ToolCallRequest` | `protocol.py:151-160` 6 字段 | `tool_adapter.py:43-49` 5 字段 | 字段名/类型全不同，无法直接传 |
| `ToolSpec` | `registry.py:43-58` | `tool_adapter.py:33-40` | `name` vs `tool_id`、权限类型不同 |
| `ToolError` | `protocol.py:40-42` **BaseModel** | `tool_adapter.py:52-56` **Exception** | `except ToolError` 不通用 |
| `ToolCallResult` | `protocol.py:163-177` **dataclass** | `tool_adapter.py:98-100,112-114` **dict** | `out["duplicate_suppressed"]` 会 `TypeError` |
| 失败语义 | 返回 `ok=False` | 抛异常 | 控制流不兼容 |

## 5. 字段映射矩阵（指令要求的「旧结构 → V5 结构 → 转换规则 → 是否有损 → 风险 → 测试」）

| 旧结构（主仓） | V5/隔离结构 | 转换规则 | 有损 | 风险 | 测试（设计，未运行） |
|---|---|---|---|---|---|
| `tool_id`(`protocol.py:155`) | `tool_id`(`tool_adapter.py:45`) | 别名映射表（3 mock ↔ 8 别名/14 原名） | **是** | 错配触发 `unknown_tool` 或误调真实分割 | 映射表逐项单测 |
| `arguments`(:156) | `args`(:46) | 改名 + 参数级转换（`case_id↔sample_id`、`jaw_type↔jaw`；`dry_run` 无对应） | **是** | pydantic 校验失败 | 每工具参数往返 |
| `task_id`(:157) | `ids.task_id`(`common.py:64`) | 拆出；注意主仓填的是 `plan.plan_id`(`executor_v5.py:108`) | 是 | 语义漂移 | 语义断言 |
| `confirm`(:159) | `confirmed`(:49) | 改名透传 | 值无损 | `confirm=True` 跳过确认门禁 | 门禁用例 |
| `confirmation_token`(:160) | 无（`GraphState.confirm_token` `workflow.py:37,71`） | 主仓置 None | 是 | 主仓**死字段**，全仓无消费者 | 静态核对 |
| 无 | `operation_id`(:47) | 新增幂等台账 | **缺失** | 主仓无去重 → 重复执行真实副作用 | E1~E4 + T08 |
| 无 | `ids.step_id / graph_thread_id / conversation_id / plan_id` | 外置映射 | **缺失** | 工具结果与 Step 无法关联 | 映射表测试 |
| `ok`(:167) | `ok`(:98,112) | `ok=False` 必须转 `raise ToolError` | **语义有损** | 直接返回 dict 会被判 succeeded | 失败注入 |
| `data`(:169) | `result`(:99,113) | 改名；需可 JSON 序列化 | 是 | `common.py:170-171` 台账写依赖 | 序列化用例 |
| `error_code`(:170) | `ToolError.code` | 词表映射 + 抛异常 | **是** | `TOOL_TIMEOUT/TOOL_UNAVAILABLE/TOOL_DEGRADED/PERMISSION_DENIED/RESULT_INVALID/TASK_CANCELLED` 无隔离对应码 | 词表全覆盖测试 |
| `warnings/audit_id/duration_ms/status/caller/task_id`(:172-177) | 无 | 丢弃或塞入 `result` | **是** | DEGRADED 警告、四态、审计链路丢失 | 有损登记 |
| 无 | `duplicate_suppressed`(:99,113) | 由台账生成回填 | **缺失** | `workflow.py:173,180` 强依赖 | 幂等测试 |
| `PermissionLevel` 三态 | `permission: str` 二态 | `READ→READ`、`SAFE_ACTION→WRITE`(待定)、`DANGEROUS→拒绝` | **是** | 映射未定义（UNKNOWN） | 权限矩阵 |
| `timeout_s`(`registry.py:51`) | 无 | 丢弃 | **是** | 隔离侧长耗时工具无保护 | 超时用例（缺失） |
| `handler(parsed: BaseModel)`(`executor.py:108`) | `handler(**dict)`(`tool_adapter.py:104`) | 调用约定不同 | **是** | 不可互换 | 签名核对 |
| `plan_id`/`task_id` 格式 | `service.py:437-438` 含时间戳+随机 | `common.py:74` `task_<uuid8>` 后被真实值覆写 | 是 | 不可互推 | ID 映射测试 |
| plan/status、task/status、step/status 词表 | `GraphState.status`（`workflow.py:73,117,146,151,199,225,227`） | 需显式映射表 | **是** | `needs_confirmation/skipped/cancelled` 无隔离对应 | 状态映射测试 |

## 6. 与 C 线 Adapter 契约的关系（003A-REVIEW 交叉检查项）

本矩阵是 **A 线工具层适配**；`phase0_v2/v431_migration_matrix.md` 各节第 17 项是 **C 线统一 Adapter 契约草案**（Legacy Task/Status/Plan/Artifact/QC/Error 等）。两者共享「错误 envelope 统一」「状态词统一」议题，**不得各自定义互相冲突的映射**。003A-REVIEW 已登记该交叉检查；C003-02（003-B，未授权）冻结时需与本矩阵对齐。

## 7. 12 项 UNKNOWN

1. `operation_id` 若改 `task_id` 派生的最终键格式与主仓台账落点
2. 主仓 `ToolCallRequest`/`Result` 无 `step_id`，隔离侧如何关联
3. `Ids.operation_id` / `with_step` 设计意图（`common.py:68,83-91` 全仓无调用点）
4. `SAFE_ACTION` 与 `ToolStatus` 四态的官方映射
5. 隔离侧 `timeout_s`/`audit_id`/`capability.list`/`warnings` 等保留策略
6. `V5_ERROR_CODES` 与隔离 `ToolError.code` 完整映射表
7. `confirmation_token` 与 `from_tool_result.status` 的消费者
8. `research/agent_upgrade_v5/phase1_2/tool_capability_mapping.md` 是否已有适配约定（本批次未读）
9. 主仓是否存在把 `audit_id`/`error_code` 写入 `task_events` 的其它路径
10. `workflow.py:91 adapter` 形参是否复用为工具适配器（无显式 Protocol）
11. QC FAIL 门禁损失是否可接受（设计决策）
12. 工具数量口径 11（`project_tools.py:3`）/ 13（`app.py:589`）/ 14（注册实测）何者为权威

## 8. 未决事项 / 任务状态

- 未决：全部 UNKNOWN；适配实施需 R2/R3 + G2 契约冻结；别名映射需 C 线确认
- **文档任务：ACCEPTED（文档产出）**；**适配层：NOT_STARTED**；接口事实 **VERIFIED**，映射规则 **UNVERIFIED（设计）**
