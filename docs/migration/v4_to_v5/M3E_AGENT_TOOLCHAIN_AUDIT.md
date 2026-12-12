# M3-E Agent 工具链审计（RE.0 V4→V5 · 只读审计报告）

- 文档编号：`RE0-V5-M3E-AGENT-TOOLCHAIN-AUDIT-001`
- 审计时间：2026-12-11（Asia/Shanghai）
- 分支 / 基线：`feature/v5-ui-morphicons-001` @ `abf0e4d`
- 工作区状态：**改动 201 项未提交**（属此前多轮工作成果，本轮未提交、未回滚、未清理）
- 审计性质：**只读**。除新增审计探针与报告外，本轮未修改任何业务代码；
  修改前的可恢复备份见 `ai_iteration_dental/old_versions/round_r09_m3e_agent_tool/`
- 探针与证据：
  - `ai_iteration_dental/tmp_probe/m3e_agent_probe.py`（工具面/别名/意图/规划静态探针）
  - `ai_iteration_dental/tmp_probe/m3e_tool_exec_probe.py`（真实执行探针）
  - `ai_iteration_dental/reports/m3e_agent_probe.json`
  - `ai_iteration_dental/reports/m3e_tool_exec_probe.json`

> 本报告只写**本轮实测/读码**可证的事实。凡未复跑者一律标注「未验证」，
> 不把历史报告结论当作现状。

---

## 0. 结论摘要（先给真话）

| # | 结论 | 证据等级 |
|---|---|---|
| 1 | 工具系统是**单层注册表 + 单一执行内核**：`ToolRegistry` 只存 `ToolSpec`，执行全部经 `ToolExecutor`。不存在第二套工具系统。 | `[读码]` |
| 2 | 执行内核已具备：pydantic 参数校验、四态能力门禁、服务端票据授权、超时、异常归一、输出契约校验、审计钩子。 | `[读码]` |
| 3 | **规则侧（默认生产路径，`RE0_AGENT_BRAIN=off`）完全不认识新增牙科工具**：缺牙/修复/全链路类提问进不了规划器。 | `[实测]` |
| 4 | `capability_resolver` 无 `dental_case_pipeline` / `missing_tooth_analysis` / `restoration_*` 别名 → 规则规划器**构造不出**这些步骤。 | `[实测]` |
| 5 | `V5Executor._evaluate` 只对 13 个工具做语义评估，其余 16 个落「ok 即成功，摘要只记 keys」兜底 → 牙科工具的真实结论会被降级成无意义摘要。 | `[实测]` |
| 6 | `dental_case_pipeline` 声明 `AVAILABLE`，但在**非 Flask 进程**（pytest / CLI / Agent 直调）里必然 `ModuleNotFoundError: No module named 'missing'`，且被包装成 `CHAIN_FAILED` —— 看起来像病例坏了，实际是导入路径问题。 | `[实测]` |
| 7 | V5 主链调用的工具**不写工具级审计**：`UnifiedToolService` 构造 `ToolExecutor` 时未传 `AuditLogger`。`output/_agent/audit.jsonl` 最后一条记录停在 2026-12-01。 | `[读码]+[实测]` |
| 8 | 任务级可追踪/可恢复是**真实存在**的：`task_events` 逐步骤落库、启动恢复 `recover_on_startup`、票据账本 `GrantAuthority` 可导出。 | `[读码]+[实测]` |
| 9 | `RESTORATION` 意图的直答文本已**过期**：它断言「修复能力尚未接入 / 只是契约预留」，而 `restoration_status/record/plan` 三个工具当前是 `AVAILABLE`（人工记录与方案汇编通道）。 | `[实测]` |
| 10 | 8 项 P0 安全风险不在本报告判定范围内，仍按既有清单**单独跟踪**；本轮不假定其已解决。 | `[约定]` |

**一句话**：工具底座够用且是单一的，缺口在**上层接线**——规则意图/别名/规划/评估四处都没有牙科工具的位置，
加上一个真实可复现的导入缺陷与一处审计缺失。

---

## 1. 审计方法

1. `git status / log / diff` 确认基线，确认此前新增页面与 UI gate 产物仍在（见 §7）。
2. 逐文件读真实实现，**不按文件名推断**：`registry → executor → unified → planner → executor_v5 → agent_core → authorization → brain/*`。
3. 写只读探针在真实进程里构建 29 个工具的注册表，实测别名覆盖、意图分类、规划结果、评估器覆盖面。
4. 在隔离进程里**真实执行**只读医学工具，记录成功/失败与耗时。
5. 用 SQLite 只读连接核对任务/事件落库事实。

---

## 2. Agent 架构与真实执行流程

### 2.1 分层（自上而下，全部为真实代码路径）

```
HTTP  POST /api/v5/chat
  └─ src/server/v5_agent_api.py:361 v5_chat()
       ├─ 会话/附件/长度校验（371-399）
       ├─ 动作分流：confirm / replan / reject / 默认 handle（429-462）
       └─ V5Agent.handle(...) / confirm_and_continue(...) / replan_and_execute(...)

V5Agent  src/agent/v5/agent_core.py:36
  ├─ 直答类意图：IDENTITY/CHITCHAT/CAPABILITY/KNOWLEDGE/RESTORATION（154-175）
  ├─ 中央决策（可选）：RE0_AGENT_BRAIN != off → V5Brain.decide_initial（177-194）
  │     └─ 护栏：分割意图缺 run_segmentation / 未执行就 deliver → 回退规则规划器（188-207）
  ├─ 规则规划：V5Planner.build_plan(intent, context)（216-226）
  ├─ 执行：V5Executor.execute(plan, context, ...)（320-380 _execute_plan_flow）
  ├─ 需确认：GrantAuthority.issue → 返回 confirmation.public_view()（394-428）
  └─ 汇总：_summarize(plan, report)（763-819）

V5Executor  src/agent/v5/executor_v5.py:116
  ├─ 逐步骤：取消检查 / 已成功跳过 / 需确认暂停 / 依赖检查（138-178）
  ├─ 参数真相化护栏：空路径→manifest 解析；非法枚举→auto（197-221）
  ├─ UnifiedToolService.call(ToolCallRequest(tool_id=step.action, ...))（222-226）
  └─ _evaluate(step, result)：工具语义级成功判定（322-525）

UnifiedToolService  src/agent/tools/unified.py:52
  ├─ 7 个 V5 别名 → 底层 V4 工具名（70-79）
  ├─ capability.list → side registry（59-64, 90-93）
  └─ 其余 tool_id 直接交主注册表执行器（94-98）

ToolExecutor  src/agent/tools/executor.py:93 execute()
  ├─ 工具存在性（101-105）→ 能力四态门禁（128-139）
  ├─ pydantic 参数校验（141-145）
  ├─ requires_confirmation → 票据校验+一次性消费（150-188）
  ├─ handler 执行（超时线程 / 直接）（190-195）
  ├─ ToolExecutionError/FileNotFound/Permission/其它 → 统一错误码（196-211）
  └─ output_schema 结构校验（212-222）
```

### 2.2 工具体系的事实

| 事实 | 位置 |
|---|---|
| 唯一注册表类，只存 `ToolSpec`，危险工具拒绝注册 | `registry.py:118-135` |
| `ToolSpec` 契约字段：权限 / 参数模型 / 需确认 / 超时 / 版本 / 四态 / 副作用 / 依赖 / 输出 schema / 幂等性 / 审计元数据 | `registry.py:47-115` |
| `specs()` 冻结契约（VLM Router / prompt 消费） | `registry.py:145-161` |
| `capability_report()` 四态能力面 | `registry.py:163-178` |
| `contracts_complete()` 契约完备性自检（**只强制 medical_imaging 域**） | `registry.py:188-209` |
| 执行职责在 `ToolExecutor`，`registry.call()` 只是兼容门面 | `registry.py:211-222`、`executor.py:93` |
| V5 统一请求/结果 envelope 与旧 `ToolResult` 双向映射 | `protocol.py:151-214` |
| V5 生产装配（V4 工具 + 影像 + 缺牙 + 修复 + 全链路 + 预留） | `v5_registry.py:33-54` |

实测注册面：**29 个工具**，其中 `medical_imaging` 域 7 个 + 缺牙 1 + 修复 3 + 全链路 1 + 预留 2
（`cbct_reader`/`dental_restoration`，均 `NOT_IMPLEMENTED`）。

### 2.3 工具是如何被「发现」的（两条真实通道）

**通道 A：模型选工具（brain）**
- 目录来自 `registry.capability_report()` + `registry.specs()`，经
  `brain/prompts.py:107 build_tool_catalog` → `format_catalog` 渲染进 prompt
  （账面 29 条全部可见，含状态与「需确认」标记）。
- 模型输出 JSON 决策，`brain/contract.validate_decision` 做**目录/状态**校验
  （`contract.py:91-197`），非 AVAILABLE 一律判无效。
- Runtime 再做 pydantic 参数校验与去重（`brain/engine.py:199-241`），非法步骤丢弃并记 notes。
- 该通道**只在 `RE0_AGENT_BRAIN=auto|on` 且 VLM 服务可用时生效**；默认 `off`（`engine.py:84-95`）。

**通道 B：规则选工具（默认路径）**
- 意图：`intent.py:185 classify`（正则驱动的 15 类意图）。
- 动作别名 → 真实工具：`capability_resolver.py:15-35 _ACTION_ALIASES`（17 条）。
- 规划：`planner_v5.py:127 build_plan` 按意图分支生成 `PlanStep`，
  `_step()` 用别名解析出 `tool_id` 与「是否需确认」（`415-425`）。
- **这条通道的覆盖面 = `_ACTION_ALIASES` 的覆盖面**。实测：`dental_case_pipeline`、
  `missing_tooth_analysis`、`restoration_status/record/plan` 全**不在**别名表内，
  对应意图也不存在 → 规则侧**永远无法生成这些步骤**。

---

## 3. 七个问题的逐条回答

### 3.1 Agent 如何发现和选择工具？
- 模型侧：读 `capability_report()` 渲染的目录（全部 29 条，带四态）。
- 规则侧：只能通过 `_ACTION_ALIASES` 的 17 个别名间接触达 13 个工具。
- 结论：**发现能力在模型侧，选择能力在规则侧**；两边工具面不一致是当前最大的结构缺口。

### 3.2 工具如何注册、调用和执行？
- 注册：`ProjectToolbox(...).registry` 为基础，`v5_registry.build_v5_registry` 依次
  `register_imaging_tools / missing / restoration / chain / reserved`，重复注册跳过。
- 调用：`registry.call()`（V4 门面）或 `UnifiedToolService.call()`（V5）→ 同一 `ToolExecutor`。
- 执行：`spec.handler(parsed_args)`，可选 `timeout_s` 守护线程；异常按类型归一成
  `ToolError.code`，输出若声明 `output_schema` 则做结构校验，不符即失败。

### 3.3 如何把页面现有功能封装成 Agent 可调用工具？
- **已经封装完了**：`collect_imaging_result`、`missing_tooth_analysis`、`restoration_*`、
  `dental_case_pipeline` 都是真实工具，且都委托既有领域模块（不复制算法）。
- 缺的不是封装，而是**接线**：意图、别名、评估、汇总四处。

### 3.4 如何把工具执行结果返回 Agent？
- 工具返回 `dict` → `ToolExecutor` 包成 `ToolResult` → `ToolCallResult`（含 ok/error_code/
  warnings/audit_id/duration_ms/status）。
- `V5Executor._evaluate` 把原始结果压缩成 `summary`/`artifacts` 写入步骤记录与 `ExecutionReport`。
- `V5Agent._summarize` 把各步骤 summary 渲染成中文答复；brain 开启时另有观察回灌。
- **缺口**：未在 `_evaluate` 里显式建模的工具，只会得到 `{"keys": [...]}` 摘要 → 结论丢失。

### 3.5 如何支持多个医学工具连续调用？
- 机制已具备：`PlanStep.depends_on` + 依赖未满足即跳过（`executor_v5.py:168-178`）、
  失败即停并由上层重规划、`_backfill_sample_id` 把分割真值回填给后续步骤（`301-316`）。
- 实测缺口：规则规划器没有牙科步骤，所以「缺牙 + 修复 + 导出」这类多工具链只能靠 brain。
- `dental_case_pipeline` 本身是**一次调用聚合四阶段**（缺牙→跨度→修复几何→碰撞）的替代路径，
  适合作为对外的低频入口；细粒度多工具链仍应逐步补齐别名与步骤。

### 3.6 如何保证执行过程可追踪、可恢复、可审计？
- 可追踪：`TaskService` 逐步骤写 `task_events`（实测 204 个任务 / 2047 条事件；
  `step_started`/`step_succeeded` 均落库）。
- 可恢复：`recover_on_startup`（`recovery.py:172`）扫描未终态任务并给出
  `needs_reconfirmation / interrupted / awaiting_input`；票据不落盘（重启即失效，需重新确认）。
- 可审计：`GrantAuthority` 进程内审计账本（`audit_log()`）+ 工具级 `AuditLogger` JSONL。
- **缺口**：V5 路径未接 `AuditLogger`（`unified.py:58` 传 `None`），工具级审计只剩任务事件。

### 3.7 如何避免绕过现有安全门禁？
- 结论：只要**只经 `UnifiedToolService.call()` / `ToolExecutor.execute()`**，就必然经过：
  参数校验 → 四态门禁 → 票据授权（`requires_confirmation` 工具）→ 路径守卫（工具内部
  `safe_join/ensure_within`）→ 输出契约。本轮试点不需要、也不得新增任何执行入口。
- 明确禁止：直接 `spec.handler(...)`、直接调领域函数并把它当「工具结果」、给客户端可自行
  构造的确认标记。

---

## 4. 医学功能与 Agent 的集成缺口（G1–G9）

| 编号 | 缺口 | 证据 | 风险 |
|---|---|---|---|
| **G1** | 规则侧无牙科分析意图：`缺牙` 类提问落到 `model_inspect`（有样本）或 `clarification`（无样本） | 探针 `intents`：`"检查这个病例有没有缺牙" → model_inspect`；`"病例 00OMSZGW_upper 有没有缺牙" → clarification` | 用户显式要求的能力被答成别的或反问 |
| **G2** | `_ACTION_ALIASES` 缺 4 个牙科工具 → 规划器造不出步骤 | 探针 `tools_without_action_alias` 含 `dental_case_pipeline`/`missing_tooth_analysis`/`restoration_*`；`resolve_action("missing"/"pipeline"/"restoration")` 全 `NOT_IMPLEMENTED` | 能力面板说 AVAILABLE、实际不可达 |
| **G3** | `_evaluate` 无牙科分支 → 真实结论被降级为 `{"keys":[...]}` | 探针 `evaluator_fallback_tools` 16 项含全部牙科工具 | 结果不可解释，等于「黑箱 ok」 |
| **G4** | `dental_case_pipeline` 在非 Flask 进程必然导入失败 | 探针：`ok:false, error_code:"CHAIN_FAILED", "ModuleNotFoundError: No module named 'missing'"`，耗时 6.6ms | 状态谎报 AVAILABLE；故障被误归因到病例数据 |
| **G5** | V5 工具调用无工具级审计 | `unified.py:58` `ToolExecutor(registry.get, audit_logger)` 未传 logger；`output/_agent/audit.jsonl` 末条 2026-12-01 | 审计链断在任务事件层，缺「谁用什么参数调了哪个工具」 |
| **G6** | `RESTORATION` 直答文本过期（断言修复能力未接入） | `agent_core.py:166-175` + 探针 `restoration_status/record/plan = AVAILABLE` | 对用户谎报能力边界（诚实性回退） |
| **G7** | 牙科工具 `status` 未显式声明（依赖 `ToolSpec.status` 默认 AVAILABLE） | `chain_tools.py:147-160`、`missing_tools.py:175-191`、`restoration_tools.py:134-168` 均无 `status=` | 违反「新工具必须显式声明状态」契约，掩盖 G4 这类假 AVAILABLE |
| **G8** | `restoration_record/plan` 为「需确认」工具却未声明 `output_schema` | `contracts_complete()` 全量输出中 3 条相关告警 | 契约不完备（当前自检只强制 medical_imaging 域，故未被拦住） |
| **G9** | `dental_case_pipeline` 的 jaw 兜底会把缺 manifest 的病例静默当「下颌」 | `chain_tools.py:72-76`：`jaw = manifest.jaw or "lower"` | 医学结论可能整体错颌位而无人知晓 |

---

## 5. 现状盘点：新增页面与 UI gate 是否完整保留

| 项 | 状态 | 证据 |
|---|---|---|
| 医学功能页面 | **在**：`missing.html` / `restoration.html` / `pipeline.html` / `dental_visualization.html` + 对应 `*_feature.js` | `src/ui/v5/pages`、`src/ui/v5/js` 实际列目录 |
| 导航计数/IA guard | **在**：`tests/test_v5_ia_navigation.mjs`（32 pass，历史失败 IA-13） | `ui_gate_latest.json` |
| 可重复 UI gate | **在**：`ai_iteration_dental/gates/eval_ui_gate.py`（隔离端口 + 无头 Chrome + node 守卫对比基线） | 脚本存在，末次报告 `ui_gate_latest.json` = PASS |
| 历史失败基线 | 已登记：`IA-13`、`DI-2`、`P1/P3/P5` | `eval_ui_gate.py:33-39` |
| 之前轮次改动 | **未提交但完整保留**（201 项）；本轮不做提交/清理 | `git status` |

> 说明：`app.py` 等文件的 git diff 显示整文件变更（819/768 行等），经
> `git diff --ignore-all-space` 复核，属**行尾（CRLF/LF）差异**导致的噪音，
> 真实语义改动集中在少数 hunk。后续提交时需单独处理，避免把换行符噪音混进评审。

---

## 6. 本轮未验证 / 不得默认为通过

| 项 | 原因 |
|---|---|
| brain 通道（`RE0_AGENT_BRAIN=auto/on`）在真实 4B 服务下的牙科工具选择 | 需启动 GPU/VLM 服务，本轮未启用（不调用高风险下载/推理接口） |
| 真实患者影像的医学正确性 | 无医学评价标准；本仓库 `dental_semantics` 恒 `NOT_VERIFIED` |
| 8 项 P0 安全风险 | 属既有独立清单，本轮未复验、未假定解决 |
| 主仓 `D:/RE.0` 之外的 worktree / 其他开发线 | 本轮零触碰 |
| 真实分割/需确认工具的端到端执行 | 本轮试点刻意选只读工具，未触发任何不可逆副作用 |

---

## 7. 给下一阶段的直接输入

1. **先修 G4+G9**（工具能跑、结论不静默错颌位），否则任何接线测试都是假的。
2. **试点选 `dental_case_pipeline`**：READ / `idempotency=pure` / 无副作用 / 无需票据，
   可完全离线复现，且一次调用覆盖「缺牙 → 跨度 → 修复几何 → 碰撞」四段真实算法。
3. 接线只碰四处：`intent`（新意图）→ `capability_resolver`（别名）→ `planner_v5`（步骤）→
   `executor_v5._evaluate` + `agent_core._summarize`（结论呈现）。**不新增执行入口、不改授权内核**。
4. G5（审计缺失）与 G6（过期直答）必须在试点同一轮修掉：前者是「可审计」的硬要求，
   后者是「不谎报能力」的硬要求。
5. G7/G8 属契约卫生，建议单独一轮（M3-E2）统一补，不夹带进试点。

集成清单与实施方案见 `M3E_MEDICAL_TOOL_INTEGRATION_PLAN.md`。
