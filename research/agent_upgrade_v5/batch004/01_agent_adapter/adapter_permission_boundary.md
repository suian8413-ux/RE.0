# Adapter 权限边界（A004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-01（子件 6/7）｜权限 R0/R1｜状态 **READY_FOR_REVIEW**｜证据等级 VERIFIED（现状）/ 推断（分级映射，标 UNKNOWN）
**目标**：明确 L0/L1/L2 分级与责任，确保 Agent 不能通过 Adapter 绕过权限系统
**执行内容**：只读核查 `protocol.py:34-37`、`registry.py:72-77`、`executor.py:22,64,98-101,118-120`、`project_tools.py:8,128-202`、`tool_adapter.py:37,90-91`、`workflow.py:119-147`
**测试命令**：无｜**证据路径**：`adapter_current_state_audit.md` §3｜**风险**：主仓运行期无等级放行判定｜**未完成**：分级实现需 R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户冻结分级定义

## 1. 真实现状（VERIFIED，不得推测）

| 事实 | 位置 |
|---|---|
| `PermissionLevel` 三态 `READ/SAFE_ACTION/DANGEROUS` | `protocol.py:34-37` |
| **唯一注册期硬门禁**：`DANGEROUS and not allow_dangerous` → ValueError | `registry.py:72-77` |
| `ProjectToolbox` 未传 `allow_dangerous`（默认 False），14 个工具**无 DANGEROUS** → 当前注册不触发该分支 | `project_tools.py:8,128-129` |
| **运行期无按等级放行判定**：`executor.py:22` import PermissionLevel 但未用于门禁；`:64` 仅把 `permission.value` 写进审计字段 | `executor.py:22,64` |
| 运行期唯一门禁是 `requires_confirmation and not confirm` → `confirmation_required` | `executor.py:98-101` |
| `PermissionError` 仅被捕获映射为 `permission_denied` | `executor.py:118-120` |
| `confirmation_token` 全仓仅定义+透传，**无校验点** | `protocol.py:160`、`unified.py:105` |
| 隔离侧二态：`permission=="WRITE" and requires_confirmation and not confirmed` → 抛 `CONFIRMATION_REQUIRED` | `tool_adapter.py:90-91` |
| 隔离侧 interrupt 带 token 校验 | `workflow.py:119-147` |
| **代码内不存在 L0/L1/L2 定义**（全仓 Grep `L0|L1|L2` in `src/` = No matches） | 本次实测 |

⚠ **结论**：L0/L1/L2 是**契约分级**，不是现有代码实现；不得宣称主仓已实现该分级。

## 2. 契约分级定义与映射（推断，UNKNOWN 需用户确认）

| 等级 | 契约语义 | 对应 `PermissionLevel`（**推断**） | 真实注册分布 | 确认要求 |
|---|---|---|---:|---|
| **L0 只读** | 无副作用、可重复执行 | `READ` | 10 个（`project_tools.py:136-178`） | 无需确认 |
| **L1 普通计算** | 产生产物但可控 | `SAFE_ACTION` | 4 个（`:179-202`） | **依 `requires_confirmation`**：`run_segmentation`(`:182`)、`render_sample`(`:190`) = True；`prepare_report`(`:196`)、`export_report`(`:201`) = False |
| **L2 高风险操作确认** | 必须人工确认 | `DANGEROUS` | **0 个**（`:8` 注明不注册） | 必须确认 + token 校验 |

> 若用户确认该映射，则 L2 在当前注册表为**空集**；L2 能力属于未来扩展，Adapter 不得虚构它已存在。隔离侧 `WRITE` 语义更接近「`requires_confirmation=True`」而非 `SAFE_ACTION`，二者**不可一一对应**（`tool_adapter.py:37,140-145`）。

## 3. 责任边界（Adapter 不能绕过什么）

| 责任 | 归属 | Adapter 允许 | Adapter 禁止 |
|---|---|---|---|
| 工具注册与发现 | `ToolRegistry`（`registry.py:61-126`） | 只读查询 `capability_report()`（`:106-121`） | 自行注册工具、伪造能力状态 |
| 参数校验 | `ToolExecutor`（`executor.py:92-96`） | 转换参数名后交由其校验 | 跳过校验直调 handler |
| 权限等级定义 | RE.0 业务层 | 传递 `permission_context` | 自行定义/放宽等级 |
| 用户确认判定 | `executor.py:98-101` + `planner.py:369-376` + LangGraph `interrupt()` | 把用户确认结果映射为 `confirm` 与 token | **把 `confirm` 恒置 True**、跳过确认门禁（`executor_v5.py:106-109` 现状硬编码 True，契约要求校正） |
| `confirmation_token` 校验 | 主仓**缺失**，契约要求 Adapter 补 | Adapter 侧校验（不等于修改主仓） | 声称主仓已校验 |
| 超时与执行 | `executor.py:104-111` | 传 `timeout_s`，不得缩短 900s 分割 | 绕过超时控制 |
| 审计 | `io/audit.py:18-36` | 写 Adapter 侧隔离台账 | 声称 V5 已写 `audit.jsonl`（`agent_core.py:38` 未传 audit_logger，事实为**未写**） |
| 业务状态/QC/产物 | TaskService + `qc.py` + `_verify()` | 只回写结果引用 | 修改任务状态机、QC 语义、FDI 规则 |

## 4. 三条强制规则（指令 §5.1/§5.3）

1. **Agent 不能通过 Adapter 绕过权限系统**：模型输出不得包含 `confirm=true` 决策；确认必须由 `interrupt()` + 用户显式批准产生（`workflow.py:119-147`）
2. **Adapter 不替代 UnifiedToolService**：真实执行必须经 `unified.py:88-107 call()`
3. **RE.0 继续掌握**任务、权限、产物、QC、业务状态；Adapter 只做接口转换与幂等编排

## 5. 权限校验流程（契约设计）

```
AdapterRequest
 → ① 查 tool_id 在 capability_report() 中的 permission/status（不可用 → TOOL_UNAVAILABLE）
 → ② 映射 L0/L1/L2（推断表，需用户确认）
 → ③ L1/L2 检查 requires_confirmation：
      未确认 → CONFIRMATION_REQUIRED（不调用工具）
      已确认 → 校验 confirmation_token（主仓无校验点，由 Adapter 补）
 → ④ 幂等前置查台账（命中直接返回，不调用工具）
 → ⑤ 调用 UnifiedToolService.call(ToolCallRequest)  ← 主仓门禁仍生效
 → ⑥ 结果/异常归一化 + 台账后置记录
```

## 6. 风险与未完成

- 主仓运行期**无分级放行**是真实缺口；契约分级若被写成「已实现」属虚假陈述
- `confirmation_token` 死字段、`executor_v5.py:108` 把 plan_id 塞进 task_id、V5 工具审计缺失 → 均需 R3 整改
- L0/L1/L2 与三态的对应关系为**推断**，必须用户确认后才能冻结为契约正文
- 10 个 READ 工具无 `timeout_s`（`registry.py:51` 默认 None）是否有意 → UNKNOWN
- 全部实施需 R3；本批次仅设计
