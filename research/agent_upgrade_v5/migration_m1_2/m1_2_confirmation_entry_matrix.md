# M1.2 D09 · 确认入口矩阵

**文档编号：** V5-M1.2-D09
**所属工作包：** WP-C
**配套：** D08（架构）、D01（入口清单）、D02（调用图）

---

## 0. 本矩阵回答的问题

> 每一条能到达工具执行层的路径，在改造后**由谁签发 Grant**、**在什么条件下签发**、**拿不到时发生什么**。

**判定基线**：D02 §3 的七条路径 + D01 §4 的三类非 HTTP 入口。

---

## 1. 主矩阵

| # | 路径 | 触发点 | 改造后 Grant 来源 | 签发条件 | 失败行为 | 破坏性 |
|---|---|---|---|---|---|---|
| **E-A** | V5 聊天确认 `/api/v5/chat` | `v5_agent_api.py:94` `action=confirm` | `V5Agent.confirm_and_continue()` | ① `step_id` 命中 `plan.steps` 中 `status=="needs_confirmation"` 的项 ② `plan_version` 与指纹一致 | 403 `GRANT_STEP_MISMATCH` / `GRANT_VERSION_MISMATCH` | 无 |
| **E-B** | V5 任务确认 `/api/tasks/<id>/confirm` | `app.py:519` | `TaskService.confirm()` | ① 任务状态为 `WAITING_FOR_CONFIRMATION` ② plan 中存在 `needs_confirmation` 步骤 | 400「当前状态不能确认」 | 无 |
| **E-C** | V4 v3 确认 `/agent/v3/chat` `confirm=true` | `app.py:426` | `TaskService.confirm()`（经 `find_waiting`） | ① 该 `conversation_id` 存在 `WAITING_FOR_CONFIRMATION` 任务 ② 版本一致 | 400「没有待确认的操作」 | **是**（见 D08 Q9.3） |
| **E-D** | V4 聊天文本 `/agent/chat` | `app.py:254` | **无** | — | 拒绝执行需 Grant 的工具，返回提示文案 | **是**（聊天内分割消失） |
| **E-E** | Skill 层 `run_skill` | `dispatcher.py:76` | 由调用方（`AgentRouter`）透传 | 同 E-C（因为 Skill 由 `/agent/v3/chat` 触发） | 同 E-C | 无 |
| **E-F** | V5Executor 直调 | `executor_v5.py:106` | **移除硬编码**，改为接收 plan 级 Grant | — | 无 Grant → 403 | 无 |
| **E-G** | MCP stdio 三工具 | `server.py:243` | **无**（移除这三个工具） | — | 工具不再暴露 | **是**（MCP 失去写能力） |
| **E-H** | CLI `--confirm` | `project_tools.py:596`、`cli.py:149` | 要求 `--task-id` + `--grant` | 手工传入 | 拒绝 | **是**（CLI 不能直接跑分割） |
| **E-I** | 复合工具内部 `check_mesh` | `unified.py:120` | 不适用（`READ`） | — | — | 无 |

**合计：9 条路径。其中 3 条保留功能（E-A/E-B/E-F），3 条改变行为（E-C/E-D/E-H），1 条移除能力（E-G），1 条不受影响（E-I），1 条随 E-C（E-E）。**

---

## 2. 逐路径详解

### E-A V5 聊天确认

**现状**（`executor_v5.py:79`）：

```python
if step.status == "needs_confirmation" and confirm_step != step.step_id:
    continue
```

**问题**：`confirm_step` 是客户端传的字符串，只要等于 `step_id` 就放行，且后面 `:109` 硬编码 `confirm=True`。

**改造后**：

```
POST /api/v5/chat {action:"confirm", step_id:"segment", fingerprint:"a1b2..."}
  → V5Agent.confirm_and_continue(context, step_id, fingerprint)
       ├─ plan = TaskPlan.from_dict(context.current_plan)
       ├─ step = next(s for s in plan.steps if s.step_id == step_id)
       ├─ if step is None:            → 403 GRANT_STEP_MISMATCH
       ├─ if step.status != "needs_confirmation": → 403
       ├─ expected = fingerprint_of(plan.task_id, step, plan.plan_version)
       ├─ if fingerprint != expected: → 403 GRANT_FINGERPRINT_MISMATCH
       ├─ grant = issue_grant(task_id, step_id, plan.plan_version, step.action)
       └─ V5Executor.execute(plan, context, grant=grant)   ← 不再传 confirm_step
```

**关键变化**：

| 项 | 改造前 | 改造后 |
|---|---|---|
| 判定依据 | `step_id` 字符串相等 | 指纹 + 服务端查 `needs_confirmation` 状态 |
| `step_id` 可枚举性 | **5 个词枚举即中** | 枚举无用（还需要指纹） |
| 硬编码 `confirm=True` | 有（`:109`） | **移除** |

**`step_id` 枚举不再有效**，因为攻击者还需要 `fingerprint`，而 `fingerprint` 需要知道 `args` 的规范化结果——虽然可以从 `waiting_confirmation` 响应里拿到（它本来就要给前端），**但这要求攻击者先创建任务并读取响应**，不能盲打。

**这是一次实质性的提升**：D04 A-5 的「5 次盲请求必中」变为「必须读响应」。

**但仍不防**「攻击者自己创建任务 → 自己读指纹 → 自己确认」。**这是 R-2，已被接受。**

### E-B V5 任务确认

**现状**（`service.py:158-169`）：

```python
def confirm(self, task_id):
    task = self._require(task_id)
    if task["status"] != "WAITING_FOR_CONFIRMATION":
        raise ValueError(...)
    self.executor.submit(task_id, lambda: self._run(task_id, confirm=True))
```

**改造后**：

```python
def confirm(self, task_id: str) -> dict:
    task = self._require(task_id)
    if task["status"] != "WAITING_FOR_CONFIRMATION":
        raise ValueError(f"任务当前状态为 {task['status']}，不能确认执行")
    plan = TaskPlan.from_dict(task.get("plan") or {})
    step = next((s for s in plan.steps if s.status == "needs_confirmation"), None)
    if step is None:
        raise ValueError("该任务没有待确认的步骤")
    grant = issue_grant(task_id, step.step_id, plan.plan_version, step.action)
    self.executor.submit(task_id, lambda: self._run(task_id, grant=grant))   # ← 传 grant
    ...
```

**`_run` 签名变化**：`_run(task_id, confirm: bool)` → `_run(task_id, grant: Grant | None)`

**`_run_inner` 的 `execute_plan` 调用变化**：

```python
# 现状 service.py:221-225
plan = execute_plan(plan, self.registry, confirm=confirm, resume=True, ...)

# 改造后
plan = execute_plan(plan, self.registry, grant=grant, resume=True, ...)
```

**`execute_plan` 内部的 `registry.call` → 需改为传递 grant**（`planner.py:337`）。

### E-C V4 v3 确认（最复杂）

见 D08 Q9.2。核心：

```python
# app.py:426 的分支
if confirm:
    task = _get_task_service().find_waiting(conversation_id)   # ← 新增
    if task is None:
        return jsonify({"code": 1, "msg": "没有待确认的操作，请重新描述需求"}), 400
    out = _get_task_service().confirm(task["task_id"])         # ← 内部签发
    return jsonify({"code": 0, **out})
```

**注意**：这条路径**不再调用 `pipeline.answer()`**。因为 `answer()` 会重新规划并创建新任务。

**这是对 `agent_pipeline.py:128-131` 的删除**：`start(confirm=confirm)` 这一分支不再被 `confirm=true` 走到。

**`start()` 本身保留**（用于 `confirm=False` 的首次创建），但**参数 `confirm` 必须移除或强制为 False**。

### E-D V4 聊天

**改造后**：`chat/agent.py:104` 的 `_execute_action(action, confirm=True)` 改为：

```python
if self._requires_grant(tool):
    return self._finish(text, ChatReply(
        "分割属于高风险操作，请在任务面板中确认执行；"
        "我可以在准备好计划后请你确认。", "needs_task_flow"))
return self._finish(text, self._execute_action(action, confirm=False))
```

**`_requires_grant`** 读 `ToolSpec.requires_confirmation or side_effects`。

### E-E Skill

`run_skill` 的 `confirm` 参数改为 `grant`，`SkillContext` 增加 `grant` 字段。

**注意**：`dispatcher.py:91-107` 的 `needs_confirmation` 分支仍然保留（作为**体验层**的二次确认），但它不再决定「能否执行」——**执行与否由 Grant 决定**。

### E-F V5Executor

**必须移除**（`executor_v5.py:106-109`）：

```python
result = self._unified.call(ToolCallRequest(
    tool_id=step.action, arguments=dict(step.args),
    task_id=plan.plan_id, caller="v5_executor",
    confirm=True))     # ← 这一行必须删除
```

改为：

```python
result = self._unified.call(ToolCallRequest(
    tool_id=step.action, arguments=dict(step.args),
    task_id=plan.plan_id, caller="v5_executor",
    grant=grant_for_step))     # ← 由 execute() 接收并透传
```

### E-G MCP

**移除三个执行工具**（`server.py:309-316` 的 `exec_tools` 元组），保留 8 个只读工具。

**理由**：MCP 没有 task 上下文，无法使用 Grant；而这三个工具会写文件。**保留它们等于保留一条无授权写路径。**

**代价**：MCP 客户端失去「跑判颌」「生成报告」能力。**可接受**：这些操作应通过 HTTP API 走任务流程。

### E-H CLI

`project_tools.py --confirm` 与 `cli.py --confirm` 改为必须提供 `--task-id` 与 `--grant`。

**实际上**：CLI 是本机操作，威胁模型较低。**可选方案**：保留 `--confirm` 但**强制要求 `--i-understand`**，并在审计中标注 `caller="cli_unsafe"`。

**建议**：**移除 CLI 的 `--confirm`**，改为「CLI 只能执行 READ 工具」。理由：如果保留，它就是 D08 §4.1 表格里「必须拒绝」之外的第四个开口。

### E-I 复合工具

`unified.py:120` 的 `check_mesh` 是 `READ`，不需要 Grant。

**但建议顺手改为经 `execute_v5`**（D04 A-11），让审计完整。**零风险的小改动。**

---

## 3. Grant 签发点清单（唯一产地）

改造后，`issue_grant` 只能出现在：

| # | 文件 | 函数 | 触发条件 |
|---|---|---|---|
| 1 | `src/agent/runtime/service.py` | `TaskService.confirm()` | 任务状态 = `WAITING_FOR_CONFIRMATION` |
| 2 | `src/agent/v5/agent_core.py` | `V5Agent.confirm_and_continue()` | 步骤状态 = `needs_confirmation` + 指纹匹配 |

**验收断言**：

```bash
grep -rn "issue_grant" src/ | wc -l    # 必须为 2（+1 处定义在 confirm_gate.py）
```

**任何第三处出现都视为设计被破坏。**

---

## 4. 入口 × 工具类型 可达矩阵

| 入口 | `READ` 工具 | `SAFE_ACTION` 无 side_effects | `SAFE_ACTION` 有 `write:*` |
|---|---|---|---|
| E-A V5 confirm | ✅ 直接 | ✅ 需 Grant | ✅ 需 Grant |
| E-B task confirm | ✅ 直接 | ✅ 需 Grant | ✅ 需 Grant |
| E-C v3 confirm | ✅ 直接 | ✅ 需 Grant | ✅ 需 Grant |
| E-D 聊天 | ✅ 直接 | ❌ 拒绝 | ❌ 拒绝 |
| E-E Skill | ✅ 直接 | ✅ 需 Grant | ✅ 需 Grant |
| E-F V5Executor | ✅ 直接 | ✅ 需 Grant | ✅ 需 Grant |
| E-G MCP | ✅ 直接 | ❌ 移除 | ❌ 移除 |
| E-H CLI | ✅ 直接 | ❌ 拒绝 | ❌ 拒绝 |

**「需 Grant」的含义**：能拿到就执行，拿不到 403。**不是永久禁止。**

---

## 5. 与 D02「七条路径」的映射

| D02 路径 | 本矩阵 | 变化 |
|---|---|---|
| A V5 聊天 → 硬编码 | E-A + E-F | 硬编码移除，改为指纹 + Grant |
| B V5→V4 确认 | E-B | 保留，内部签发 Grant |
| C v3 confirm | E-C | 改为 find_waiting，不再创建即执行 |
| D Skill callback | E-E | 保留为体验层，执行权移交 Grant |
| E 聊天文本 | E-D | **移除授权语义** |
| F MCP | E-G | **移除执行工具** |
| G 复合工具 | E-I | 保留，建议改经 execute_v5 |

**七条路径全部有归宿，无遗漏。**

---

## 6. 一个必须承认的不对称

| | 改造前 | 改造后 |
|---|---|---|
| 攻击者想做一次分割 | 1 个请求（`/agent/chat` 说「好」） | **2 个请求**（创建任务 → 读指纹 → 确认） |
| 攻击者想执行任意 14 个工具 | 1 次确认即可 | **每个步骤需单独确认** |
| 攻击者想用他人的确认 | 可能（枚举 task_id） | **不可**（Grant 绑 task_id） |
| 攻击者想在自己机器外发起 | 可以（`0.0.0.0`） | **仍然可以** |

**最后一行是 D08 §7 R-2 的核心**：Grant 增加了步骤，没有增加门槛。

---

## 7. 一句话结论

**九条路径里，三条保留、三条改行为、一条移除、一条不受影响、一条随行——没有一条被「加个 if」处理，全部收敛到两个签发点和一处校验点。**
