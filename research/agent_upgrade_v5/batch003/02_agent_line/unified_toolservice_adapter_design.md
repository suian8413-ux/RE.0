# UnifiedToolService 适配设计（A003-05）

**批次**：`V5-BATCH-20261107-003` / 实际日期 2026-11-06（F-08）
**任务**：A003-05　**主责**：A 线（C 线提供业务需求）　**权限**：**R0/R1（只读检查真实接口 + 编写设计）**
**对应风险**：`S05-R04`、`S05-R08`、`S05-R11`、`B003-OBS-02`
**文档任务状态**：ACCEPTED（文档产出）　**被设计对象状态**：**候选设计，未实现、未验证、未验收**
**证据等级**：接口事实 VERIFIED（逐行读取真实文件，见 `tool_interface_mapping_matrix.md`）；适配设计 UNVERIFIED
**来源**：`src/agent/tools/{protocol,registry,executor,unified,project_tools}.py`、`src/agent/v5/{executor_v5,agent_core,planner_v5,capability_resolver}.py`、`src/agent/runtime/service.py`、`src/agent/qc.py`、`src/agent/io/audit.py`、`D:\RE.0_v5_stage05_langgraph\stage0_5\{tool_adapter,workflow,common,task_adapter}.py`
**未决事项**：12 项 UNKNOWN（见 §5）；适配实施需 R2/R3；不得把本设计当成已实现

> **边界**：本批次**只读检查真实接口并编写适配设计，不修改工具层代码**（用户授权）。未安装依赖、未运行代码、未合并阶段 0.5 验证代码。

## 1. 核心判定：LangGraph **不能**直接调用 `UnifiedToolService`

**证据：两套同名结构不同构**（`tool_interface_mapping_matrix.md` §4）

| 结构 | 主仓 | 隔离侧 | 不兼容 |
|---|---|---|---|
| `ToolCallRequest` | `@dataclass`，`tool_id/arguments/task_id/caller/confirm/confirmation_token`（`protocol.py:151-160`） | `@dataclass`，`tool_id/args/operation_id/ids/confirmed`（`tool_adapter.py:43-49`） | 字段名/数量/类型全不同 |
| `ToolSpec` | `name/permission: PermissionLevel/arguments_model/...`（`registry.py:43-58`） | `tool_id/args_model/permission: str/...`（`tool_adapter.py:33-40`） | 权限类型三态 vs 二态 |
| `ToolError` | `BaseModel` 数据类（`protocol.py:40-42`） | `Exception` 子类（`tool_adapter.py:52-56`） | **同名不同基类**；`workflow.py:186` 的 `except ToolError` 捕获不到主仓类型 |
| `ToolCallResult` | dataclass，无 `__getitem__`/`to_dict()`（`protocol.py:163-211`） | `dict {ok,tool_id,result,duplicate_suppressed,operation_id}`（`tool_adapter.py:98-100,112-114`） | `workflow.py:173,180` 的 `out["..."]` 会 `TypeError` |
| 失败语义 | **返回值** `ok=False` + `error_code`（`executor.py:57-73,75-125`） | **抛异常** `raise ToolError`（`tool_adapter.py:84,89,91,106`） | 值语义 vs 异常语义 |
| tool_id 命名空间 | 8 个 V5 别名（`unified.py:70-82`）+ 14 个主注册表原名（`project_tools.py:136-202`） | 3 个 mock：`inspect_case/mock_segment/mock_qc`（`tool_adapter.py:140-145`） | 语义不等价；直接接入会调用**真实分割** |
| 幂等 | 无 `operation_id`；`audit_id` 每次新生成（`io/audit.py:39-42`） | 执行前置台账去重（`tool_adapter.py:93-100`） | 主仓无去重能力 |

**装配风险**：`UnifiedToolService(registry)`（`unified.py:55-59`）需要真实 `ToolRegistry`；生产装配 `V5Agent` 会带 `ProjectToolbox` 的 14 个真实工具（`agent_core.py:37-38,48-50`）。直接接入会让 LangGraph 执行真实 `run_segmentation`，违反隔离硬约束（`tool_adapter.py:2-4`、用户严格禁止第 2 条）。

## 2. 七问结论（指令 A003-05 要求）

| # | 问题 | 结论 | 关键证据 |
|---|---|---|---|
| 1 | LangGraph 能否直接调用 `UnifiedToolService`？ | **不能**。签名、返回类型、异常契约、工具命名空间、幂等契约全不兼容 | 上表；`workflow.py:161-180` vs `unified.py:88-107` |
| 2 | 是否需要 Adapter？ | **需要**，且是**新增工具适配层**；现有 `IsolatedTaskAdapter` 只覆盖 TaskService 同步（`task_adapter.py:60-111`），不覆盖工具调用 | `workflow.py:91` 的 `adapter` 形参是任务同步适配器；`resume_driver.py:76-77` 未传 adapter |
| 3 | 工具权限在哪里检查？ | 主仓：注册期 DANGEROUS 拒绝（`registry.py:73-75`）+ 执行期**仅** `requires_confirmation`（`executor.py:98-101`），`permission` 只进审计/报表（`executor.py:64-65`、`registry.py:99,115`）；**主仓无执行期 READ/WRITE 分级拒绝**。隔离侧：`permission=="WRITE" and requires_confirmation and not confirmed` → 抛异常（`tool_adapter.py:90-91`） | 见上 |
| 4 | `operation_id` 是否应改用 `task_id`？ | **不建议**。维持 `f"{graph_thread_id}:{step_id}"`：`task_id` 含时间戳+随机（`service.py:437-438`）、由 `create_task` 生成后回填（`task_adapter.py:71-81` 只覆写 task_id，graph_thread_id 不变）、checkpoint 锚点是 `graph_thread_id`（`workflow.py:265-267`）。且台账已把 `task_id`/`step_id` 作为附带列存储（`common.py:109-116,161-178`），无需改派生规则 | `run_all.py:347-348` 验证重规划后仍去重 |
| 5 | 工具结果如何回写 TaskService？ | **主仓存在间接路径、无独立接口**：`executor_v5.py:115` `step.result = result.data` → `agent_core.py:214-215` `update_task_plan(plan.to_dict())`（`TaskPlan.to_dict` 含 `steps[].result`，`planner.py:67-68`）→ `store.py:274-276` 落 `plan_json`；但 `service.py:434-471` 四个方法**都不接受 tool result 参数**，`record_event.detail` 是字符串且不含结果数据（`agent_core.py:197-200`）；`audit_id/error_code/duration_ms/status/warnings` 无落库路径。**隔离侧工具结果完全不写 TaskService**（只写独立 `operation_ledger.sqlite`） | 同上 |
| 6 | 工具失败如何进入工作流恢复？ | 主仓：异常全被 `executor.py:109-124` 吞成错误码值 → `step_failed`（`executor_v5.py:133-134`）、失败即停（`:137-138`）、仅 3 类码触发 `replan_hint`（`:153-161`）、上层显式重规划（`agent_core.py:121-144`）、重启标 INTERRUPTED（`service.py:46-86`）。隔离侧：抛 `ToolError` → 图内 `evaluate` 自动重规划（`workflow.py:202-226`）+ checkpoint 恢复 + 台账去重。**两侧事件词表不统一** | 见上 |
| 7 | QC 是普通工具还是独立业务验证阶段？ | **双重定位 + 另有独立验证阶段**：① 普通注册工具 `run_quality_control`（`project_tools.py:170-173`，READ/SampleArgs）；② 业务上有专用 Evaluator（`executor_v5.py:182-189`，`FAIL` → 步骤失败）、QC 依赖分割产物（`planner_v5.py:96-101`）；③ `TaskService._verify()`（`service.py:229-236,383-428`）**直接读文件系统、不经 ToolRegistry**，可把 COMPLETED 否决为 FAILED。**适配层必须显式保留 QC FAIL 门禁**，否则隔离侧 `workflow.py:168-174` 只看 `ok` 会把 FAIL 记成 succeeded | `qc.py:4-10,234-246` |

## 3. 适配层设计（候选，未实现）

### 3.1 位置与职责

```
LangGraph execute 节点
   └─ RE0ToolAdapter（新增，位于 A 线隔离/正式目录，不属于主仓 src/ 现有文件）
        ├─ 入向：隔离 ToolCallRequest → 主仓 ToolCallRequest
        ├─ 幂等：operation_id 台账（前置查 + 后置记），不可省
        ├─ 调用：UnifiedToolService.call()（真实工具）或 mock（隔离）
        ├─ 出向：ToolCallResult → 隔离 dict（含 duplicate_suppressed / operation_id）
        └─ 异常：ok=False → 词表映射 → raise ToolError（供 workflow except 捕获）
```

### 3.2 必须转换的字段

| 方向 | 转换 |
|---|---|
| 入向 | `args→arguments`、`confirmed→confirm`、`ids.task_id→task_id`(需语义校正，主仓该字段被填 `plan.plan_id`，`executor_v5.py:108`)、`caller` 填常量、`confirmation_token` 置 None、`tool_id` 经别名映射表、`operation_id`/`ids.*` 外挂台账 |
| 出向 | `data→result`、`error_code/error_message` → **抛 `ToolError`**（词表映射：`INVALID_ARGUMENT→INVALID_PARAM`、`TOOL_EXECUTION_FAILED→TASK_EXECUTION_FAILED`、`TOOL_TIMEOUT` 等 6 码无隔离对应需新增）、回填 `duplicate_suppressed`/`operation_id`、其余 `audit_id/warnings/duration_ms/status/caller/task_id` 丢弃或塞入 `result`（**有损**） |

### 3.3 三条不可破坏边界（保持）

1. LangGraph 不取代 TaskService（任务状态唯一事实源）
2. Checkpoint 不取代 Plan Snapshot
3. **模型/工作流不绕过 Tool Registry** —— 适配层必须调用 `UnifiedToolService.call()`，不得直调 `project_tools` handler

### 3.4 有损点登记（不得隐藏）

- `PermissionLevel.SAFE_ACTION` 无隔离对应；主仓执行期不检查权限，隔离侧检查并可能拒绝
- 隔离侧无 `timeout_s`、无 `audit_id`、无四态 `ToolStatus`、无 `warnings/duration_ms/status/caller`
- QC FAIL 门禁若不显式保留会丢失业务语义
- `confirmation_token` 主仓为**死字段**（全仓未见读取，`unified.py:105` 仅透传）

## 4. 与 C 线业务需求的对齐（交叉检查项）

| C 线真实需求（`v431_migration_matrix.md`） | 适配层需满足 |
|---|---|
| `LEG-SEG-001` 快速分割保留 `/segment` 接口与产物格式 | 适配层不得改变 `run_segmentation` 的输入/输出/产物语义 |
| `LEG-QC-001` QC 四态 + 区分算法结果/QC/人工复核/验收 | 保留 `executor_v5.py:182-189` 的 FAIL 门禁；不改 `qc.py` |
| `LEG-FDI-001` FDI 11–17/21–27/31–37/41–47，18/28/38/48 不在支持范围 | 适配层不触碰牙位规则（用户 §11.2） |
| `LEG-EXPORT-001` 原样迁移 | 不修改 `export_report` 契约 |
| 快速分割与 Agent 分割共用同一专业工具层（手册 §8.4） | 适配层是**唯一**工具入口，不得产生第二套分割链 |

## 5. 12 项 UNKNOWN（详见 `tool_interface_mapping_matrix.md` §7）

`operation_id` 若改 task_id 派生的最终键、主仓 `step_id` 落点、`Ids.operation_id` 设计意图、`SAFE_ACTION` 映射、隔离侧能力缺失、词表完整映射、`confirmation_token` 消费者、`phase1_2/tool_capability_mapping.md` 是否已有约定、`audit_id` 其它落库路径、`workflow.py:91 adapter` 形参复用、QC FAIL 语义损失是否可接受、工具数量口径 11/13/14。

## 6. 未决事项 / 任务状态

- 未决：适配层命名/落点需 G2 契约冻结；别名映射表需 C 线确认；全部实施需 R2/R3；**阶段 0.5 验证代码不得合并**
- **文档任务：ACCEPTED（文档产出）**；**适配层：NOT_STARTED（设计 ≠ 实现 ≠ 验证 ≠ 验收）**
