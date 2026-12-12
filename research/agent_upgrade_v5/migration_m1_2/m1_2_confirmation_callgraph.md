# M1.2 D02 · 确认机制调用图

**文档编号：** V5-M1.2-D02
**所属工作包：** WP-A
**基线：** `main@83c28979`
**证据等级：** 全部 `CODE_CONFIRMED`；攻击链的**可利用性**为 `STATICALLY_INFERRED`

---

## 0. 为什么不是「四入口」

M1 提出「四个确认入口 E1~E4」。M1.1 修正为「两套互不相关的机制」，但仍按「入口」计数。

本轮核查得出不同结论：**应该按「授权判定的来源」分类，而不是按「入口」分类。** 因为多个入口共享同一个判定来源，而同一个入口也可能有多个判定来源。

---

## 1. 授权判定的唯一汇合点

全仓所有工具执行最终都收敛到 **两个方法**：

```
                    ┌─────────────────────────────────────┐
                    │  ToolExecutor.execute(              │
                    │      name, arguments, confirm: bool) │
                    │  src/agent/tools/executor.py:46      │
                    └─────────────────────────────────────┘
                                    ▲
                    ┌───────────────┴───────────────┐
                    │                               │
      registry.call(name, args, confirm)     execute_v5(ToolCallRequest)
      src/agent/tools/registry.py:123         src/agent/tools/executor.py:131
      （10 处调用）                             （委托 execute，:141）
```

**而 `execute` 内部只有一道确认门禁**（`executor.py:98-101`）：

```python
if spec.requires_confirmation and not confirm:
    return finish(False, error=ToolError(
        code="confirmation_required",
        message=f"工具 {name} 需要确认；请设置 confirm=True"))
```

**这意味着整个系统的授权真相是：一个布尔值 `confirm`。** 谁把它置为 `True`，谁就完成了一次「授权」。

`confirmation_token` 字段（`protocol.py:160`）在全仓只有 2 处：**声明**（`protocol.py:160`）与**透传**（`unified.py:105`）。**零处读取**。它不是防线，是尚未接线的预留字段。

---

## 2. `confirm=True` 的全部注入点（穷举）

`grep -rn "confirm=True|confirm\s*=\s*True" src/ scripts/` → **5 处赋值**

| # | 位置 | 上下文 | 值来源 | 可信？ |
|---|---|---|---|---|
| A | `chat/agent.py:104` | `_execute_action(action, confirm=True)` | 上文 `:100`：`if lowered in _YES` | **否：用户文本** |
| B | `router/dispatcher.py:101` | `SkillContext(..., confirm=True, ...)` | 上文 `:94`：`confirm_callback(...)` 返回 True | **是（fail-closed）** |
| C | `runtime/service.py:152` | `_run(task_id, confirm=True)` | 上文 `:147`：`start()` 的 `confirm` 形参 | **否：来自 HTTP form** |
| D | `runtime/service.py:168` | `_run(task_id, confirm=True)` | `confirm()` 方法，检查 `status == WAITING_FOR_CONFIRMATION` | **部分：状态可信，`task_id` 可枚举** |
| E | `v5/executor_v5.py:109` | `ToolCallRequest(..., confirm=True)` | **硬编码字面量** | **否：无条件** |

**5 处中 4 处不可信。**

另有 1 处**未赋 True、但等价于放行**的路径：

| # | 位置 | 说明 |
|---|---|---|
| F | `mcp_server/server.py:245` | `registry.call(name, arguments)` — 不传 confirm，默认 `False`，但目标工具 `prepare_report`/`export_report` 的 `requires_confirmation` 就是 `False`，因此**直接通过** |

---

## 3. 七条到达工具层的路径（完整调用图）

### 路径 A — V5 聊天（`/api/v5/chat`）→ 硬编码放行

```
POST /api/v5/chat                          v5_agent_api.py:94
  ├─ data = request.get_json()             :96
  ├─ message 非空校验                       :132
  ├─ action = data.get("action")           :14x  ← 客户端控制
  └─ if action == "confirm":
        agent.confirm_and_continue(context, step_id=data["step_id"])
                                            agent_core.py:146
          └─ self._execute(context, confirm_step=step_id)   :151
               └─ V5Executor.execute(plan, context, confirm_step)
                                            executor_v5.py:6x
                    └─ for step in plan.steps:
                          if step.status == "needs_confirmation"
                             and confirm_step != step.step_id:
                                 continue      ← 唯一的检查（:79）
                          result = self._unified.call(ToolCallRequest(
                              ..., confirm=True))   ← 硬编码（:106-109）
                              │
                              └─ UnifiedToolRegistry.call  unified.py:9x
                                   └─ execute_v5(request)  :102
                                        └─ execute(..., confirm=True)
                                             executor.py:141
                                             └─ :98 门禁放行
```

**判定来源**：`confirm_step` 与 `step.step_id` 的**字符串相等**。

**攻击面**：`step_id` 是固定 5 词表（`planner_v5.py:66,70,82,89,94,103`）：

```
inspect | jaw | segment | qc | export
```

**这五个词是通用英文单词，不看响应也能猜中。** 攻击者只需对 5 个值各发一次 `action=confirm`，必然命中。**这不是「需要知道内部标识」，而是「枚举一个 5 元素集合」。**

M1 文档曾写 `step_1`/`step_3`（需读响应），M1.1 已修正为词表，本轮再次确认：**风险高于 M1 原始描述，M1.1 的修正成立。**

### 路径 B — V5 任务确认（`/api/tasks/<id>/confirm`）→ V4 执行器接管

```
GET /api/tasks                             app.py:636   ← 无认证，返回全部 task_id
  └─ payload() → service.py:256-285
       └─ 含 conversation_id（:274）

POST /api/tasks/<task_id>/confirm           app.py:519
  └─ _get_task_service().confirm(task_id)   :523
       └─ TaskService.confirm               service.py:158
            ├─ if task["status"] != "WAITING_FOR_CONFIRMATION": raise   ← 唯一检查（:160）
            ├─ tasks.update(status="RUNNING")                          :164
            └─ executor.submit(_run(task_id, confirm=True))            :167-168
                 └─ _run_inner(task_id, confirm=True)                  :201
                      └─ execute_plan(plan, registry, confirm=confirm,
                                      resume=True, ...)   ← V4 的！(:221-225)
                           └─ planner.py:333  step_confirm = confirm
                                └─ registry.call(step.action, args,
                                                 confirm=step_confirm)  :337
                                     └─ executor.py:98 放行
```

**这是一次跨执行器的接管**：V5 创建的任务，被 V4 的 `execute_plan` 跑完。

**兼容性已确认**：`agent_core.py:128` `from src.agent.planner import TaskPlan` —— **V5 与 V4 使用同一个 `TaskPlan` 数据结构**。所以 `execute_plan` 不会因格式不符而崩溃，而是**真的执行**。

**`resume=True` 的语义**（`planner.py:265-266` 注释）：
> 跳过已成功步骤，把 `needs_confirmation` 步骤重置为 pending，用于「用户确认后从原任务继续」

配合 `confirm=True`（`:333` `step_confirm = confirm`），结果是：**所有 `needs_confirmation` 步骤被重置并全部放行执行**。

### 路径 C — V4 v3 管道（`/agent/v3/chat`）→ `start(confirm=True)`

```
POST /agent/v3/chat                        app.py:426
  ├─ confirm = request.form.get("confirm") in ("1","true","True")   :442  ← 客户端
  └─ pipeline.answer(message, confirm=confirm, ...)                 :494
       └─ AssistantPipeline.answer                  agent_pipeline.py:105
            └─ self.router.route(query, params, confirm=confirm, defer_plan=True)  :115-117
                 └─ AgentRouter.route                    router.py:1xx
                      ├─ if planned:
                      │    └─ result.status = "planned"
                      └─ if skill:
                           └─ run_skill(..., confirm=confirm,
                                        confirm_callback=self.confirm_callback)  :483
                                └─ dispatcher.py:76-107
       ↓ 回到 answer()
       └─ if result.status == "planned" and task_service is not None:   :128
            └─ task_service.start(plan, ..., confirm=confirm)           :129-131
                 └─ TaskService.start                service.py:137
                      ├─ if confirm:
                      │    ├─ tasks.update(status="RUNNING")   :148  ← 跳过 WAITING
                      │    └─ executor.submit(_run(confirm=True))  :151-152
                      └─ else:
                           └─ self._run(task_id, confirm=False)  :155  ← 同步跑到第一个 SAFE_ACTION
```

**注意 `:155`**：`confirm=False` 时执行 `self._run(task_id, confirm=False)` —— **同步执行**，直到遇到 `requires_confirmation` 的工具才停下。这意味着即使不确认，判颌/检查等步骤也会立即跑完并写产物。

**路径 C 的两种情形**：

| HTTP `confirm` | 结果 |
|---|---|
| 缺省 / `false` | 同步执行到第一个 SAFE_ACTION → `WAITING_FOR_CONFIRMATION` |
| `true` | 任务创建即 `RUNNING`，后台执行，**不经过等待状态** |

### 路径 D — Skill 层（`confirm_callback`）→ **fail-closed**

```
run_skill(...)                             dispatcher.py:76
  └─ ctx = SkillContext(confirm=confirm)          :87-88
  └─ result = skill.run(ctx)
  └─ if result.status == "needs_confirmation":    :91
        ├─ if confirm_callback is not None:        :93
        │    ├─ approved = confirm_callback(skill, params)   :94
        │    │    └─ AssistantPipeline._confirm      agent_pipeline.py:57
        │    │         ├─ if not sys.stdin.isatty(): return False   ← 拒绝
        │    │         └─ ans = input(...); return ans in ("y","yes")
        │    ├─ if not approved: return cancelled    :95-98
        │    └─ ctx = SkillContext(confirm=True)     :100-101  ← 批准后重跑
        └─ else: return needs_confirmation            :104-107
              └─ SkillContext.confirm 透传：
                   skills/base.py:111  registry.call(name, args, confirm=ctx.confirm)
```

**这是全系统唯一 fail-closed 的授权实现。**

但它有两个问题：

1. **在 Web 服务下恒拒绝**。`sys.stdin.isatty()` 对 `flask run` / gunicorn 进程为 `False`。
2. **可被上层 `confirm` 短路**。`run_skill` 的 `confirm` 参数（来自 HTTP form）会直接进入 `SkillContext`，此时 `skill.run(ctx)` 在**第一次**执行时就已经 `ctx.confirm=True`，`result.status` 不会是 `needs_confirmation`，`confirm_callback` 根本不会被调用。

**所以路径 D 的正确性被路径 C 绕过。**

### 路径 E — V4 聊天文本（`/agent/chat`）→ 文本授权

```
POST /agent/chat                           app.py:254
  └─ agent.respond(message, file_path, file_name)   :289
       └─ ChatAgent.respond                chat/agent.py:9x
            └─ if self.pending_action is not None:      :99
                 ├─ if lowered in _YES:                 :100
                 │    └─ _execute_action(action, confirm=True)   :104
                 │         └─ self._call(tool, args, confirm=confirm)  :849
                 │              └─ registry.call(tool, args, confirm=confirm)  :450
                 │                   └─ executor.py:98 放行
                 └─ if lowered in _NO: cancel
```

`chat/agent.py:24`：
```python
_YES = {"y", "yes", "是", "好", "可以", "执行", "确认", "ok", "嗯"}
```

**9 个字符串中的任意一个都等于一次完整授权。** 这 9 个词在正常对话中的出现频率极高（「好」「可以」「是」）。

### 路径 F — MCP stdio（`server.py`）→ 无确认概念

```
MCP 客户端 → stdio → build_server().run()
  └─ run_jaw_classifier / prepare_sample_report / export_sample_report
       └─ _call_tool(root, name, arguments)        server.py:243
            └─ tb.registry.call(name, arguments)   :245  ← 无 confirm
                 └─ executor.execute(name, args, confirm=False)
                      └─ :98  目标工具 requires_confirmation=False → 放行
```

### 路径 G — 复合工具内部直调（`unified.py`）→ 绕过 `ToolCallRequest`

```
unified.call(ToolCallRequest(model.inspect, include_mesh_check=True))
  └─ _adapt_arguments                      unified.py:113
       └─ if mode == "composite_mesh":
            mesh = self._registry.call("check_mesh",
                                       {"sample_id": args.sample_id})   :120
```

**不经过 `execute_v5`，不携带 `task_id`/`caller`/`confirm`，不产生 `ToolCallResult` 审计字段。**

当前目标 `check_mesh` 是 `READ` 工具（`project_tools.py:156-160`），**风险为低**。但这是**结构性问题**：复合工具可以无审计地调用任意底层工具，只要未来有人在这里加一个 `write` 工具。

---

## 4. 授权语义汇总

| 路径 | 判定来源 | 伪造难度 | 是否需要读响应 | 严重度 |
|---|---|---|---|---|
| A V5 confirm | `step_id` 字符串相等 | **5 次枚举** | 否 | **P0** |
| B V5→V4 确认 | `task_id` + 状态 | 2 次 GET | 否 | **P0** |
| C v3 confirm | form 字段 | 1 个字段 | 否 | **P0** |
| D Skill callback | `sys.stdin.isatty()` | 不可伪造 | — | 安全（但不可用） |
| E 聊天文本 | 9 个词之一 | 1 句话 | 否 | **P0** |
| F MCP | 无 | 本机权限 | 否 | P2 |
| G 复合工具 | 无 | 内部触发 | 否 | P3（当前） |

**五条 P0 路径的共同点：没有一条需要读服务端响应。** 攻击者可以在完全不观察系统行为的情况下，用固定的输入序列完成授权。

---

## 5. `confirmation_token` 的现状

| 项 | 事实 | 证据 |
|---|---|---|
| 声明位置 | `protocol.py:160` `confirmation_token: str | None = None` | `CODE_CONFIRMED` |
| 透传位置 | `unified.py:105` `confirmation_token=request.confirmation_token` | `CODE_CONFIRMED` |
| **读取位置** | **0 处** | `grep -rn "confirmation_token" src/ scripts/` → 仅上述 2 行 |
| 生成位置 | 无 | — |
| 校验位置 | 无 | — |
| 消费位置 | 无 | — |

**结论**：该字段当前是**纯声明**。M1 的整章票据设计（HMAC、jti、单次消费、七项校验）**完全没有落地**，且没有任何代码路径会读取它。

**这对 WP-C 的含义**：票据机制不是「改造现有实现」，而是**从零新增**，且必须同时改造 10 处 `registry.call` 调用（因为它们不经过 `ToolCallRequest`）。

---

## 6. 未验证项

| # | 项 | 状态 | 需要的验证方式 |
|---|---|---|---|
| 1 | `sys.stdin.isatty()` 在目标部署形态（`python run.py` / gunicorn / 双击 bat）下实际返回什么 | `STATICALLY_INFERRED`（推定为 False） | 隔离环境启动后打印一次 |
| 2 | `router.route` 在 `defer_plan=True` 时返回 `"planned"` 的触发条件是否覆盖「分割这个文件」这类常见表述 | `NOT_VERIFIED` | 需读 `planner_v5`/`classify` 的意图表并做样例测试 |
| 3 | `execute_plan` 对 V5 plan 的 `step.action` 别名能否正确解析 | `STATICALLY_INFERRED`（疑似可以，因 V4 与 V5 共用 `TaskPlan`，但 action 别名可能不同） | 需比对 `planner_v5.py` 的 action 与 `registry` 的工具名 |
| 4 | `run.py:200` / `app.py:1339` 的 `app.run(host="0.0.0.0")` 是否 `debug=True` | `NOT_VERIFIED` | 需读这两行完整参数 |
| 5 | `integrated/` 是否有生产实际使用的反代或鉴权层 | `NOT_VERIFIED` | 需运维确认 |

**第 3 项是路径 B 能否成立的关键**：如果 V5 的 `step.action` 使用了注册表里不存在的别名，`execute_plan` 会在第一步 `unknown_tool` 失败，那么路径 B 的后果是「任务被错误标为失败」而非「工具被未授权执行」。**这两种后果都必须防，但严重度不同。** D04 将其列为待验证项而非已确认漏洞。

---

## 7. 一句话结论

**系统的授权真相是一个布尔值；这个布尔值有 5 个注入点、其中 4 个可被 HTTP 请求体直接控制；唯一 fail-closed 的实现位于一条会被上层短路的路径上。**
