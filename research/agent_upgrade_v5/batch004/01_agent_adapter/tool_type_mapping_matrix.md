# 工具类型映射矩阵（A004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-01（子件 3/7）｜权限 R0/R1｜状态 **READY_FOR_REVIEW**｜证据等级 **VERIFIED**（事实）/ UNVERIFIED（转换规则设计）
**目标**：主仓与隔离侧同名类型逐项对照，给出转换规则与有损风险
**执行内容**：逐行读取 `src/agent/tools/{protocol,registry,executor,unified,project_tools}.py` 与 `stage0_5/{tool_adapter,workflow,common}.py`
**测试命令**：无｜**证据路径**：`adapter_current_state_audit.md`、`batch003/02_agent_line/tool_interface_mapping_matrix.md`
**风险**：有损转换较多｜**未完成**：实施需 R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户冻结

## 1. 同名不同构对照（本批次复核，行号仍有效）

| 名字 | 主仓真实定义 | 隔离侧真实定义 | 不兼容后果 |
|---|---|---|---|
| `ToolCallRequest` | `protocol.py:151-160` dataclass 6 字段 | `tool_adapter.py:43-49` dataclass 5 字段 | `arguments↔args`、主仓无 `operation_id/ids`、隔离无 `task_id/caller/confirm/confirmation_token` |
| `ToolSpec` | `registry.py:43-58` 11 字段、`permission: PermissionLevel` | `tool_adapter.py:33-40` frozen 6 字段、`permission: str` | `name↔tool_id`、`arguments_model↔args_model`、三态↔二态 |
| `ToolError` | `protocol.py:40-42` **BaseModel** | `tool_adapter.py:52-56` **Exception** | 同名不同基类；`except ToolError` 不通用 |
| `ToolCallResult` | `protocol.py:163-177` dataclass 11 字段 | **不存在**；`tool_adapter.py:98-100,112-114` 返回裸 dict | `out["duplicate_suppressed"]` 类下标访问会 `TypeError` |
| `ToolStatus` | `protocol.py:99-105` 四态枚举 | 无；`tool_adapter.py:37` 仅 READ/WRITE 字符串 | 能力四态丢失 |
| `V5_ERROR_CODES` | `protocol.py:112-124` 11 码 + `:127-143` 映射 | 无码表；字面量散落 `tool_adapter.py:68,84,89,91,106` | 码名不一致 |
| `PermissionLevel` | `protocol.py:34-37` 三态 | 二态字符串 `READ/WRITE`（`tool_adapter.py:37,90`） | 无法一一对应 |
| QC 四态 | `src/agent/qc.py:19-21` `PASS/WARNING/FAIL/NOT_EVALUATED` | `ToolStatus` 四态同名不同义 | 语义混淆风险 |

## 2. 请求字段转换（AdapterRequest → ToolCallRequest）

| 旧/隔离字段 | V5/主仓字段 | 转换规则 | 有损 | 风险 | 测试（设计，未运行） |
|---|---|---|---|---|---|
| `tool_id`（隔离 3 mock） | `tool_id`（14 真实 + 8 别名） | **别名映射表**：`inspect_case→get_sample_info|check_mesh`（待定）、`mock_segment→run_segmentation`、`mock_qc→run_quality_control` | **是** | 错配触发 `unknown_tool` 或误调真实分割 | 映射逐项单测 |
| `args` | `arguments` | 改名 + 参数级转换（`case_id↔sample_id`、`jaw_type↔jaw`、`dry_run` 无对应） | **是** | `arguments_model` pydantic 校验失败（`executor.py:92-96`） | 每工具参数往返 |
| `ids.task_id` | `task_id` | 拆出；**不沿用** `executor_v5.py:108` 的 plan_id 漂移 | 是 | 语义漂移 | 语义断言 |
| `confirmed` | `confirm` | 改名；**不得恒置 True** | 值无损 | 跳过 `executor.py:98-101` 门禁 | 确认门禁用例 |
| — | `caller` | 固定 `"langgraph_adapter"` | 新增 | 审计可追溯 | 审计字段断言 |
| — | `confirmation_token` | 主仓无校验点（`protocol.py:160` 定义、`unified.py:105` 透传）；契约要求 Adapter 侧校验 | 是 | 死字段 | token 校验用例 |
| `operation_id` | **无对应** | 外挂 Adapter 幂等台账；同时写入 `task_events.detail` 需 G2 定 | **缺失** | 主仓无调用级去重 → 重复执行真实副作用 | E1~E4 + 幂等测试 |
| `ids.step_id / graph_thread_id / conversation_id / plan_id` | **无对应** | 外置映射（`graph_thread_map` 候选） | **缺失** | 工具结果与 Step 无法关联 | 映射测试 |

## 3. 响应字段转换（ToolCallResult → AdapterResponse）

| 主仓 | Adapter | 规则 | 有损 | 风险 |
|---|---|---|---|---|
| `ok` | `success` | 直接 | 否 | — |
| `ok=False` + `error_code/error_message` | `error` 结构化对象或抛 `AdapterError` | **值语义 → 异常语义归一化** | **语义有损** | 直接返回 dict 会被图判为 succeeded |
| `data` | `result` | 改名；须可 JSON 序列化 | 是 | 台账写入依赖序列化 |
| `error_code` | `error_code` + `retryable` | 经 `map_error_code` + 重试表 | **是** | 未知 legacy 码原样保留（`protocol.py:141-143`），须登记 |
| `warnings` | `warnings` | 保留（DEGRADED、`no_annotation`） | 否 | 丢失会掩盖降级信息 |
| `audit_id` | 写入 `artifact_refs`? 不；单独 `audit_ref`（可选） | 保留供追溯 | 是 | V5 路径 `audit_id=""`（`agent_core.py:38` 未传 audit_logger） |
| `duration_ms` | `duration_ms` | 直接 | 否 | 不得填 0 |
| `status` | 可选 `tool_status` | 四态 | 是 | 当前 14 工具全默认 AVAILABLE（`registry.py:55`），无真实降级数据 |
| `caller`/`task_id`/`tool_id` | 丢弃或并入 `error.detail` | — | 是 | 有损登记 |
| — | `duplicate_suppressed` | 由 Adapter 台账回填 | **缺失** | `workflow.py:173,180` 强依赖 |
| — | `artifact_refs` | 从 `data` 提取 `/output/...` 引用 | 新增 | 前端不得拼本地路径 |

## 4. 失败语义统一（关键设计）

主仓 `executor.py:46-125` **所有失败返回值、不抛异常**；隔离 `workflow.py:186` `except ToolError` 期望异常。契约规定：
- Adapter 内部统一把 `ok=False` 转成 **`AdapterError` 结构化异常**（携带 `error_code/retryable/operation_id`），供 LangGraph 节点捕获
- 同时 `AdapterResponse` 保留 `success=False` 值形式，供不需要异常的调用方
- **不得**把所有异常包装成普通字符串（指令 §5.3）

## 5. 工具命名空间映射（禁止误解）

| 隔离 mock | 主仓真实工具 | 说明 |
|---|---|---|
| `inspect_case` | 候选 `get_sample_info` / `check_mesh` | **UNKNOWN**，不可直接认定 |
| `mock_segment` | `run_segmentation` | 真实分割需 GPU/权重，**隔离测试绝不调用** |
| `mock_qc` | `run_quality_control` | 真实 QC 四态，`FAIL` 门禁不得丢 |

主仓 14 工具权限/超时/确认见 `adapter_current_state_audit.md` §2；`detect_jaw` 是判颌注册工具，`resolve_auto_jaw`（`jaw_classifier.py:284`）是内部函数，**不是工具**。

## 6. UNKNOWN / 未完成

`inspect_case` 对应实现、`SAFE_ACTION` 与 L1 的正式对应、`confirmation_token` 消费者、`RESULT_INVALID/TASK_CANCELLED` 产出方、10 个 READ 工具无超时是否有意、ToolStatus 四态真实数据来源、工具数量口径 11/13/14（docstring `:3`=11、`app.py:589`=13、注册实测 14）。全部见 `adapter_open_issues.md`。
