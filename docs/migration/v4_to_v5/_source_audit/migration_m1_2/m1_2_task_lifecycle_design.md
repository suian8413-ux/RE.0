# D14 · 任务生命周期设计

**文档编号**：D14
**所属工作包**：WP-E（任务系统与数据契约修订）
**对应计划书条款**：§8.1（任务生命周期核查）
**证据等级**：除 §11 明确标注者，全部 `CODE_CONFIRMED`
**核验时间**：基线 `HEAD 83c2897`

---

## §0 结论摘要

计划书 §8.1 列出了 11 个必须处理的生命周期问题。核查结果是：

1. **状态词汇有三套，互不一致**。`service._PLAN_TO_TASK`（8 项）、`agent_core._PLAN_STATUS_TO_TASK`（7 项）、`store.TERMINAL`（4 项）。同一个 `pending` 计划，V4 写成 `READY`，V5 写成 `CREATED`。

2. **两个状态是死的**。`READY` 与 `PLANNING` 全仓只有「定义处/检查处」，**零写入路径**。它们出现在状态表里，却永不可能发生。这不是无害的冗余——它让「状态机」看起来比实际完备。

3. **`plan.status = "needs_input"` 在 V4 可达（4 处赋值），但在 V5 的映射表里缺失** → `_PLAN_STATUS_TO_TASK.get("needs_input", "FAILED")` → **需要补充输入的计划被持久化为 FAILED**。同时 `execute_plan` 在 `:268` **无条件** `plan.status = "running"`，**完全不检查 `missing_inputs`** —— 所以「待补充输入」的语义在执行层根本不存在。

4. **失败原因会丢**。`execute_plan(resume=True)` 的复位循环（`:270-276`）对 `failed` 步骤**清空 `step.error` 但保留 `failed` 状态**。随后 `_run_inner` 取 `error = next((step.error for step in plan.steps if step.status == "failed"), "")` → 拿到空串 → 任务的 `error` 字段变空。**用户看到「失败」但不知道原因。**

5. **重启恢复是真实存在且设计正确的**（推翻 M1.1 的「重启后永久卡住」）。`_recover_stale` 三档判定产物完整性，一律标 `INTERRUPTED`，**绝不自动重跑**。但它有一个漏洞：只处理 `("RUNNING", "CREATED", "PLANNING")` 三种状态，且 `INTERRUPTED` 任务**没有任何「重新接管」的入口**——恢复是「标记终止」而非「恢复执行」。

6. **取消的粒度是「步骤之间」，不能中断正在执行的工具**。`should_cancel` 只在 `execute_plan` 的步骤循环顶部检查（`:277`）。一次分割可能跑 15 分钟（`RE0_SEG_TIMEOUT` 默认 900 秒），这 15 分钟内**取消无效**，用户点「取消」后界面显示「将在当前步骤安全点停止」，实际要等到分割结束。

7. **单 worker 全局串行**（`TaskExecutor(max_workers=1)`）。两个用户同时分割，第二个在 `submit` 后排队，但**任务状态已经是 `RUNNING`** → 界面显示「执行中」，实际还没开始跑。这是「假运行」状态。

8. **重试会撞 `output_exists`**。`resume=True` 会重试 `failed` 步骤，若该步骤是部分成功的 `run_segmentation`，目录已非空 → 抛 `output_exists` → 再次失败，且**错误信息与首次不同**，用户会以为是新问题。

---

## §1 状态机全景

### 1.1 三个映射表

**表 A：`service.py:20-29` `_PLAN_TO_TASK`（V4 使用）**

| plan.status | task.status |
|---|---|
| `pending` | `READY` |
| `needs_input` | `WAITING_FOR_INPUT` |
| `running` | `RUNNING` |
| `needs_confirmation` | `WAITING_FOR_CONFIRMATION` |
| `completed` | `COMPLETED` |
| `failed` | `FAILED` |
| `cancelled` | `CANCELLED` |
| `interrupted` | `INTERRUPTED` |

**表 B：`agent_core.py:161-169` `_PLAN_STATUS_TO_TASK`（V5 使用）**

| plan.status | task.status |
|---|---|
| `pending` | **`CREATED`** |
| `needs_input` | **（缺失）** |
| `running` | `RUNNING` |
| `needs_confirmation` | `WAITING_FOR_CONFIRMATION` |
| `completed` | `COMPLETED` |
| `failed` | `FAILED` |
| `cancelled` | `CANCELLED` |
| `interrupted` | `INTERRUPTED` |

**表 C：`store.py:224` `TaskStore.TERMINAL`**

```python
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}
```

### 1.2 差异清单

| 差异 | 表 A | 表 B | 影响 |
|---|---|---|---|
| `pending` 的映射 | `READY` | `CREATED` | 前端需同时处理两个字符串；`_recover_stale` 只认 `CREATED` |
| `needs_input` | 有（`WAITING_FOR_INPUT`） | **无** | V5 落库为 `FAILED`（见 §7.1） |
| 兜底值 | `"FAILED"`（`_run_inner:226`） | `"FAILED"`（`_persist_task_state:211`） | 一致，但都是「未知状态记为失败」 |

### 1.3 全部任务状态（8 个，去重后）

```
CREATED          （V5 创建后立即状态；表 A 无此值）
READY            （表 A 定义，零写入路径 → 死状态）
WAITING_FOR_INPUT（表 A 定义，V4 planner 可达，但 execute_plan 会覆盖）
RUNNING
WAITING_FOR_CONFIRMATION
COMPLETED        ← TERMINAL
FAILED           ← TERMINAL
CANCELLED        ← TERMINAL
INTERRUPTED      ← TERMINAL
PLANNING         （_recover_stale 检查，零写入路径 → 死状态）
```

**实际可写入的状态只有 7 个**：`CREATED`、`RUNNING`、`WAITING_FOR_CONFIRMATION`、`COMPLETED`、`FAILED`、`CANCELLED`、`INTERRUPTED`。

（`WAITING_FOR_INPUT` 严格说是第 8 个，但需确认可达性，见 §7.2。）

### 1.4 计划状态（`planner.py:60`）

```python
status: str = "pending"   # pending/needs_input/running/needs_confirmation/
```

注释在此处**断行**，未列出完整枚举。实际赋值点（`grep 'plan\.status = '`）：

| 行号 | 赋值 | 场景 |
|---|---|---|
| `planner.py:165` | `needs_input` | 计划器识别缺参 |
| `planner.py:209` | `needs_input` | 同上 |
| `planner.py:227` | `needs_input` / `pending` | 按 `missing_inputs` 分支 |
| `planner.py:240` | `needs_input` / `pending` | 同上 |
| `planner.py:268` | `running` | **`execute_plan` 入口，无条件** |
| `planner.py:287` | `cancelled` | `should_cancel` 命中 |
| `planner.py:373` | `needs_confirmation` | 遇到需确认步骤 |
| `planner.py:379` | `failed` | 步骤失败 |
| `planner.py:385` | `failed` | 步骤抛异常 |
| `planner.py:389` | `completed` / `failed` | 收尾判定 |
| `agent_core.py:92` | `running` | V5 规划后 |
| `agent_core.py:259-263` | `completed`/`failed`/`needs_confirmation` | `_sync_plan` |

**关键事实**：`planner.py:268` 的 `plan.status = "running"` 在 `execute_plan` **最开头**、**无条件执行**，且**不检查 `plan.missing_inputs`**。

**后果**：任何进入 `execute_plan` 的 `needs_input` 计划，会立刻变成 `running`，然后**带着缺失参数执行全部步骤**。缺失参数由工具层报错（例如 `SampleArgs.sample_id` 为空 → `invalid_sample_id`），而不是在执行前被拦下。

---

## §2 正常路径

### 2.1 V4：`TaskService.start()`

`service.py:137-156`：

```python
def start(self, plan, *, conversation_id="", file_id="", confirm=False):
    task_id = f"task_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    plan.file_id = file_id or plan.file_id
    self.tasks.create(
        task_id=task_id, conversation_id=conversation_id, file_id=file_id,
        goal=plan.goal, kind=plan.kind, status="CREATED",
        plan=plan.to_dict(), plan_version=plan.plan_version,
        worker_id=self.worker_id)
    if confirm:
        self.tasks.update(task_id, status="RUNNING")
        self.tasks.add_event(task_id, "task_confirmed", detail="创建时已确认，进入后台执行")
        self.executor.submit(task_id, lambda: self._run(task_id, confirm=True))
    else:
        # 同步执行到第一个 SAFE_ACTION（判颌/检查很快），随后等待确认。
        self._run(task_id, confirm=False)
    return self.payload(task_id)
```

**两个分支的差异**：

| 分支 | 执行方式 | 阻塞调用方 | 初始 task.status |
|---|---|---|---|
| `confirm=True` | `executor.submit` 异步 | 否 | `RUNNING` |
| `confirm=False` | 直接调 `_run` **同步** | **是**（在 HTTP 请求线程内） | `CREATED`（`_run_inner` 内立刻改 `RUNNING`） |

**`confirm=False` 的同步执行是一个必须点明的设计**：注释说「同步执行到第一个 SAFE_ACTION（判颌/检查很快）」。这意味着 **`/agent/v3/chat` 的请求会在服务端同步跑完判颌与检查步骤**，只有遇到 `run_segmentation` 才停下返回「等待确认」。

**风险**：如果计划里**没有**需要确认的步骤（例如纯 `get_sample_info` + `run_quality_control`），`_run` 会**同步跑完全部步骤**才返回。这段时间（QC 可能几秒到几十秒）HTTP 连接是挂着的。

**这条与 D04 A-2 是同一件事的两个面**：A-2 是「`confirm=True` 可从外部注入」，这里是「`confirm=False` 时同步阻塞」。修复 A-2 时必须同时决定：`/agent/v3/chat` 的默认路径是同步还是异步。

### 2.2 V4：`confirm()`

`service.py:158-169`：

```python
def confirm(self, task_id):
    task = self._require(task_id)
    if task["status"] != "WAITING_FOR_CONFIRMATION":
        raise ValueError(f"任务当前状态为 {task['status']}，不能确认执行")
    self.executor.clear_cancel(task_id)
    self.tasks.update(task_id, status="RUNNING")
    self.tasks.add_event(task_id, "task_confirmed", detail="用户按 task_id 确认执行")
    self.executor.submit(task_id, lambda: self._run(task_id, confirm=True))
    return self.payload(task_id)
```

**这是全仓状态检查最严格的一处**：`!=` 即拒绝，不给任何宽松余地。✅

**`clear_cancel` 的作用**：若此前点过取消（`_cancelled` 集合里有该 id），确认时清除，避免「刚确认就立刻被取消」。

**一个时序陷阱**：`clear_cancel` 在 `update(RUNNING)` **之前**。若在两者之间另一个线程调用 `cancel()`，会 `_cancelled.add` 后立即被 `clear_cancel` 的语义覆盖？不 —— `clear_cancel` 已经执行过了，`cancel` 后加的标记会保留，`_run` 会看到 `should_cancel=True` 直接退出。**行为正确**（取消优先）。

### 2.3 V5：`create_task()` → `_ensure_task()` → `_persist_task_state()`

`service.py:434-445`：

```python
def create_task(self, plan, *, conversation_id="", file_id=""):
    """创建 V5 任务记录（CREATED + task_created 事件），不启动执行。"""
    task_id = f"task_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    plan.file_id = file_id or plan.file_id
    self.tasks.create(task_id=task_id, ..., status="CREATED", ...)
    return self.payload(task_id)
```

**V5 不走 `executor.submit`**。V5 的执行是**在 HTTP 请求内同步完成的**（`/v5/chat` → `agent_core` → `V5Executor.execute`）。

**这是 V4 与 V5 最重要的架构差异**：

| 维度 | V4 | V5 |
|---|---|---|
| 执行载体 | `TaskExecutor` 线程池（1 worker） | HTTP 请求线程 |
| 长任务 | 异步，可轮询 | **同步，HTTP 会超时** |
| 确认后继续 | `executor.submit` | 新的一次 HTTP 请求 |
| 取消 | `executor.cancel` | **无入口** |

**V5 没有取消入口**。`/v5/chat` 没有 `cancel` 参数，`agent_core` 没有 `cancel` 方法，`V5Executor.execute` 的 `should_cancel` 参数**永远是 `None`**（`agent_core` 调用时未传）。

**核验**：`grep -n "should_cancel" src/agent/v5/*.py` → 只在 `executor_v5.py:59` 的签名里出现，**无调用方传值**。

**这是计划书 §8.1「取消」项的结论**：V5 侧取消**完全未实现**，不是「实现不完善」。

### 2.4 `_persist_task_state` 的双重写入

`agent_core.py:206-220`：

```python
status = self._PLAN_STATUS_TO_TASK.get(plan.status, "FAILED")
error = next((s.error for s in plan.steps if s.status == "failed"), "")
self._service.update_task_plan(task_id, plan.to_dict(), status=status, error=error)
if plan.status in ("completed", "failed", "cancelled", "interrupted"):
    self._service.finish_task(task_id, status, error=error, plan_dict=plan.to_dict())
```

**终态时写两次**（`update_task_plan` + `finish_task`）。二者都调 `tasks.update`，第二次覆盖第一次，**结果一致但产生两条 UPDATE** → `updated_at` 被刷新两次。

**副作用**：`_recover_stale` 的「旧库任务超过 30 分钟无更新才标记」判断依赖 `updated_at`。双重写入会让时间戳滞后几毫秒，**无实际影响**。但若将来引入「乐观锁 / version 字段」，双重写会破坏语义。**记为 P3 清理项。**

---

## §3 失败路径

### 3.1 V4：失败即停 + 异常兜底

`_run`（`service.py:186-200`）：

```python
def _run(self, task_id, confirm):
    """执行入口：任何异常都必须落库为 FAILED，绝不让任务假 RUNNING。"""
    try:
        self._run_inner(task_id, confirm)
    except Exception as exc:
        traceback.print_exc()
        try:
            self.tasks.update(task_id, status="FAILED",
                              error=f"{type(exc).__name__}: {exc}")
            self.tasks.add_event(task_id, "task_failed", status="FAILED", detail=str(exc))
        except Exception:
            traceback.print_exc()
```

**这段是设计良好的样板**：外层兜底保证「不假 RUNNING」，内层兜底保证「落库失败不掩盖原异常」。✅

`_run_inner` 的失败处理（`service.py:224-241`）：

```python
status = _PLAN_TO_TASK.get(plan.status, "FAILED")
error = next((step.error for step in plan.steps if step.status == "failed"), "")
verification = None
if status == "COMPLETED":
    verification = self._verify(plan)
    if verification and not verification.get("ok"):
        status = "FAILED"
        error = "manifest 核验失败：" + "；".join(
            check["detail"] for check in verification["checks"] if not check["ok"])
self.tasks.update(task_id, status=status, plan=plan.to_dict(), error=error)
```

**`_verify` 的二次核验是一条独立防线**：即使 `execute_plan` 判 `completed`，`_verify` 还要检查 manifest 与产物一致性；不一致则**反转成 `FAILED`**。

**这是全系统唯一的「不信执行器自报成功」机制**。V5 **没有**等价机制（`V5Executor` 的 `_evaluate` 是唯一判定，`agent_core` 不再复核）。

**记入 D19**：`S-P?-?` 应把 `_verify` 复用到 V5。

### 3.2 `error` 提取的精度问题

`next((step.error for step in plan.steps if step.status == "failed"), "")`：

- 只取**第一个** failed 步骤的 error
- 若多个步骤 failed（理论上失败即停，只会有一个；但 `resume=True` 重试后可能有历史 failed）
- 若 error 是空串（见 §7.3），**任务 error 也为空**

### 3.3 V5：失败即停

`executor_v5.py:140-146`：

```python
else:
    step.status = "failed"
    step.error = verdict["reason"]
    report.failures.append({...})
    report.steps.append({...})
    emit({"type": "step_failed", "step": step.step_id, "reason": verdict["reason"]})
    if verdict.get("replan_hint"):
        report.replan_hint = verdict["replan_hint"]
    report.status = "failed"
    return report   # 失败即停（后续步骤留待重规划）
```

**注意 `step.error` 被设了** `verdict["reason"]`，但 `_sync_plan`（`agent_core.py:251-257`）会**用 `rec.get("reason", "")` 覆盖**：

```python
if rec["status"] == "failed":
    step.error = rec.get("reason", "")
```

`rec` 是 `report.steps` 的元素。看 `executor_v5.py:137-140`，`report.steps.append` 里有 `"reason": verdict["reason"]`。**值相同**，所以覆盖无害。✅

但 `rec` 里还有 `error_code`、`tool_id`，**未被同步**。见 §7.4。

---

## §4 取消

### 4.1 V4 三个分支

`service.py:171-183`：

```python
def cancel(self, task_id):
    task = self._require(task_id)
    if task["status"] in TaskStore.TERMINAL:
        return self.payload(task_id)          # 分支 1：终态，静默返回
    if self.executor.is_running(task_id):
        self.executor.cancel(task_id)
        self.tasks.add_event(task_id, "cancel_requested",
                             detail="将在当前步骤安全点停止")
    else:
        self.executor.cancel(task_id)
        self.tasks.update(task_id, status="CANCELLED")
        self.tasks.add_event(task_id, "task_cancelled", status="CANCELLED",
                             detail="未执行，直接取消")
    return self.payload(task_id)
```

| 分支 | 条件 | 行为 | 状态何时变 CANCELLED |
|---|---|---|---|
| 1 | 已终态 | 静默返回，**不报错** | 已经是终态 |
| 2 | 正在执行 | 只加标记 + 事件 | **执行器在安全点自行设置** |
| 3 | 未在执行 | 加标记 + 直接改状态 | 立即 |

**分支 1 的语义值得商榷**：对已 `COMPLETED` 的任务点「取消」，返回 200 且 payload 显示 `COMPLETED`。前端若只看 `code==0` 会以为取消成功。**应该是幂等成功还是 409？** 记入 D18。

**分支 2 的状态更新依赖执行器**。核查 `execute_plan:277-284`：

```python
if should_cancel is not None and should_cancel():
    for rest in plan.steps[index:]:
        if rest.status in ("pending", "running"):
            rest.status = "skipped"
            rest.error = "任务已取消"
    plan.status = "cancelled"
    _emit(on_event, step, "task_cancelled", "用户取消")
    return plan
```

→ `_run_inner` 拿到 `plan.status == "cancelled"` → `_PLAN_TO_TASK` → `CANCELLED` ✅

**但 `_run_inner` 的 `_verify` 只在 `status == "COMPLETED"` 时调用**，取消路径不核验产物。**这是正确的**（取消不该要求产物完整）。

### 4.2 取消粒度的精确边界

`should_cancel` 的检查点**只有一处**：`execute_plan` 的步骤循环顶部（`:277`）。

**这意味着**：

| 阶段 | 可取消？ | 说明 |
|---|---|---|
| 步骤之间 | ✅ | 循环顶部检查 |
| `run_segmentation` 执行中 | ❌ | 同步阻塞，最长 900 秒（`RE0_SEG_TIMEOUT`） |
| `render_sample` 执行中 | ❌ | `timeout_s=600` |
| `prepare_report` 执行中 | ❌ | `timeout_s=300` |
| `export_report` 执行中 | ❌ | `timeout_s=120` |
| `_verify` 执行中 | ❌ | 不在循环内 |

**最坏情况**：用户点取消，等 15 分钟分割跑完才生效。

**事件文案是诚实的**：「将在当前步骤安全点停止」。但它没说「当前步骤可能是 15 分钟」。

**这是否可接受？** 对本地单用户工具，能接受。但必须在 UI 上明示，且**取消后不能立刻显示「已取消」**（否则用户以为停了）。**记入 D19 的前端 Step。**

### 4.3 V5 完全没有取消

已核验：`should_cancel` 在 V5 侧**无调用方传值**。

后果：V5 的分割一旦开始（HTTP 请求内同步），**唯一的中断方式是关掉浏览器**——而后端仍在跑（Flask 默认线程模型不会因客户端断开而中断处理函数）。

**这是 M2 必须解决的**，否则「用户确认后执行」这条主链路没有兜底。**记入 D18 与 D19。**

---

## §5 重启恢复

### 5.1 `_recover_stale` 的三档判定

`service.py:46-86`：

```python
def _recover_stale(self, minutes=30):
    cutoff = ...now - 30min...
    for task in self.tasks.list(limit=500):
        if task.get("status") not in ("RUNNING", "CREATED", "PLANNING"):
            continue
        worker = str(task.get("worker_id") or "")
        if worker == self.worker_id:
            continue
        if not worker and str(task.get("updated_at", "")) >= cutoff:
            continue
        artifact = self._artifact_state(task)
        if artifact.get("manifest_ok"):
            detail = ("服务重启导致任务中断；检测到完整 manifest 与产物，"
                      "未自动重跑，需人工确认结果是否可用。")
        elif artifact.get("exists"):
            detail = ("服务重启导致任务中断；输出目录存在但产物不完整，"
                      "未自动重跑，需人工处理。")
        else:
            detail = ("服务重启导致任务中断；未检测到输出产物，"
                      "未自动重跑，需人工处理。")
        plan = task.get("plan") or {}
        for step in plan.get("steps", []):
            if step.get("status") == "running":
                step["status"] = "interrupted"
                step["error"] = "服务重启中断"
        plan["status"] = "interrupted"
        self.tasks.update(task["task_id"], status="INTERRUPTED", plan=plan,
                          error=detail + "（" + artifact.get("summary", "") + "）")
        self.tasks.add_event(task["task_id"], "task_interrupted",
                             status="INTERRUPTED",
                             detail=json.dumps(artifact, ensure_ascii=False))
```

### 5.2 设计评价

| 项 | 评价 | 理由 |
|---|---|---|
| 是否自动重跑 | ✅ **不重跑** | 避免重复副作用（分割可能耗时 15 分钟且已部分落盘） |
| 是否区分产物状态 | ✅ 三档 | 「完整/不完整/无」决定用户后续动作 |
| 是否保留 running 步骤信息 | ✅ 改成 `interrupted` | 不丢失「跑到哪了」 |
| 是否写事件 | ✅ `task_interrupted` | 可审计 |
| worker_id 识别 | ✅ | 不同进程立即处理，同进程跳过 |
| 旧库保守策略 | ✅ 30 分钟阈值 | 避免误伤另一进程正在跑的任务 |
| 是否提供「恢复执行」入口 | ❌ **无** | 见 §5.3 |

**这是全仓设计质量最高的一段代码之一**，与 D03 对 `guard.py` 的评价同级。M1.1 报告中「服务重启后任务永久卡住」的结论**不成立**——任务会被标成 `INTERRUPTED`（终态），用户能看到，不会卡在「执行中」。

### 5.3 但「恢复」的语义是「标记终止」，不是「恢复执行」

`INTERRUPTED` 在 `TASK_TERMINAL` 里（`store.py:224`）。因此：

- `cancel(INTERRUPTED)` → 分支 1，静默返回
- `confirm(INTERRUPTED)` → `!= WAITING_FOR_CONFIRMATION` → **抛 ValueError**
- **没有任何 API 能把 INTERRUPTED 任务重新跑起来**

用户的唯一选择：**重新发起一次对话**。而重发会创建新任务、新计划、新 `unique_output_dir`。

**后果链**：
1. 中断时若 `output/<a>_v431_<t1>` 已有部分产物 → 用户重发 → `unique_output_dir` 生成 `_v431_<t2>`（不同秒）→ **旧产物永久孤立**
2. 若同秒重发 → `exists()` 为真 → 生成 `_v431_<t1>_1` → 同样孤立
3. 磁盘上堆积 `_v431_*` 目录，**无任何清理机制**

**这是「任务恢复」与「产物生命周期」的耦合缺陷**。M2 是否需要「从 INTERRUPTED 续跑」？**建议不做**（复杂且风险高），但必须：
- 在 UI 上明确告知「任务已中断，产物可能不完整，请重新发起」
- 提供「查看已生成产物」的入口（否则用户不知道磁盘上有什么）

**记入 D18 与 D19。**

### 5.4 `_recover_stale` 的三个漏洞

**漏洞 1：状态检查列表包含死状态**

`("RUNNING", "CREATED", "PLANNING")`：
- `CREATED` ✅ 真实（`start`/`create_task` 的初始状态）
- `RUNNING` ✅ 真实
- `PLANNING` ❌ **零写入路径**

**漏洞 2：`READY` 不在列表**

如 §1.3 所述，`READY` 零写入路径，因此**当前无实际影响**。但若将来有代码写出 `READY`（例如修 `pending` 映射），重启恢复会**静默漏掉**。

**漏洞 3：`WAITING_FOR_CONFIRMATION` 不在列表 —— 这是正确的**

等待用户确认的任务重启后应保持等待状态。✅

**结论**：漏洞 1、2 都是「状态词汇表不一致」的症状，不是独立缺陷。**统一状态表可一并解决。**

---

## §6 单 worker 串行瓶颈

### 6.1 事实

`service.py:42`：

```python
self.executor = executor or TaskExecutor(max_workers=1)
```

`executor.py:15-16`：

```python
from concurrent.futures import ThreadPoolExecutor
...
self._pool = ThreadPoolExecutor(max_workers=1)   # 实际定义处需核验具体行号
```

**全局 1 个 worker**。

### 6.2 「假运行」窗口

`start(confirm=True)` 的时序：

```
① tasks.create(status="CREATED")
② tasks.update(status="RUNNING")          ← 状态已变 RUNNING
③ executor.submit(task_id, _run)
④ return payload                          ← 用户看到 RUNNING
```

若 worker 正忙，`_run` 在队列里等待，但**状态已经是 `RUNNING`**。

**后果**：用户看到「执行中」，进度条不动，没有队列位置提示。若前面有一个 15 分钟的分割，第二个用户要等 15 分钟且**完全不知道在排队**。

### 6.3 是否需要多 worker

**不建议 M2 改**。理由：

1. `run_segmentation` 是 GPU/CPU 密集，多 worker 会争抢导致**都变慢**（`project_tools.py:183-184` 的注释已说明「CPU/GPU 争用下可能超过 5 分钟」）
2. 多个分割同时写 `output/` 无冲突（目录名带时间戳），但**显存会 OOM**
3. 单用户本地工具，串行是合理默认

**但必须补两件事**：
- **队列可见性**：payload 里暴露 `queue_position`（需要 `TaskExecutor` 增加计数）
- **状态真实性**：`submit` 前保持 `CREATED`/`QUEUED`，`_run` 真正开始时才改 `RUNNING`

**记入 D18 与 D19。** 注意这需要新增一个 `QUEUED` 状态 → **又一套状态词汇**。这是「状态表统一」的第二个理由。

---

## §7 状态一致性缺陷汇总

### 7.1 `needs_input` 在 V5 被记为 FAILED

**机制**：

```python
# agent_core.py:211
status = self._PLAN_STATUS_TO_TASK.get(plan.status, "FAILED")
```

`_PLAN_STATUS_TO_TASK`（`:161-169`）**没有 `needs_input` 键** → `.get` 返回兜底 `"FAILED"`。

**可达性**：V5 的 `planner_v5` 抛 `PlanningError` 而非产出 `needs_input` 计划（`agent_core._clarify` 走另一分支）。因此**当前不可达**。

**但为什么这是缺陷**：
1. 表 B 与表 A 不一致，是**声明的缺陷**，不是路径的缺陷
2. 若将来 V5 复用 V4 的 `planner`（`agent_core.py:128` 已经 `from src.agent.planner import TaskPlan`，说明耦合存在），立刻可达
3. 兜底 `"FAILED"` 会**静默吞掉**任何未映射的状态，包括未来新增的

**修复**：表 B 补 `"needs_input": "WAITING_FOR_INPUT"`，且兜底从 `"FAILED"` 改为**显式抛错或记 `UNKNOWN`**。

### 7.2 `execute_plan` 抹掉 `needs_input`

**机制**：`planner.py:268` `plan.status = "running"` 无条件执行。

**后果**：即使任务层正确记为 `WAITING_FOR_INPUT`，一旦 `_run` 被调用，`plan.status` 立刻变 `running`，`_run_inner` 收尾时 `_PLAN_TO_TASK.get("running")` 不可能返回 `WAITING_FOR_INPUT`。

**所以 `WAITING_FOR_INPUT` 实际也不可达。** 真实可写状态是 **6 个**（`CREATED`/`RUNNING`/`WAITING_FOR_CONFIRMATION`/`COMPLETED`/`FAILED`/`CANCELLED`/`INTERRUPTED` = 7 个）。

**修复方案二选一**：
- **A**：`execute_plan` 开头加 `if plan.missing_inputs: plan.status = "needs_input"; return plan`
- **B**：承认「缺参在执行期由工具报错」，删掉 `needs_input` 状态

**推荐 A**（改动 2 行，语义正确）。但注意 `execute_plan` 是 V4 共享代码，**改它影响 V4**。**记入 D18 待裁定。**

### 7.3 `resume=True` 清空 failed 步骤的 error

**机制**（`planner.py:270-276`）：

```python
if resume:
    for step in plan.steps:
        if step.status in ("succeeded", "skipped"):
            continue
        if step.status == "needs_confirmation":
            step.status = "pending"
        step.error = ""          # ← 对 failed 步骤也执行
```

- `succeeded`/`skipped` → `continue`，error 保留
- `needs_confirmation` → 改 `pending`，清 error（**合理**）
- `failed` → **保持 failed，清 error（不合理）**

**后果**：`_run_inner` 收尾时 `error = next((step.error for step in plan.steps if step.status == "failed"), "")` → **空串** → 任务 `error` 字段空。

**触发条件**：任何走 `resume=True` 的执行 —— 也就是 **`_run_inner` 的全部调用**（`service.py:221-225` 硬编码 `resume=True`）。

**所以这个缺陷在每次任务执行时都在发生**，只是第一次执行时没有 failed 步骤，所以看不出来。**一旦重试，失败原因就丢。**

### 7.4 V5 `_sync_plan` 丢弃三个字段

`agent_core.py:251-261` 只同步 `status` 和 `error`。`report.steps[i]` 中的 `tool_id`、`duration_ms`、`summary`、`error_code` **全部丢弃**。

**后果**：
- 前端无法显示「哪一步用了多久」
- 前端无法显示「分割出多少颗牙」（`summary.tooth_count`）
- 失败时无法显示 `error_code`（只有中文 reason）

**这与 D15 §2.7 是同一件事**，此处从「任务状态」角度登记。

### 7.5 QC 状态与 Task 状态的一致性

| 场景 | QC 结论 | 步骤状态 | 计划状态 | 任务状态 |
|---|---|---|---|---|
| QC PASS | PASS | succeeded | completed | COMPLETED |
| QC WARNING | WARNING | succeeded（`_evaluate` 只要非 FAIL 即 ok） | completed | COMPLETED |
| QC FAIL | FAIL | **failed** | failed | FAILED |
| QC 部分 NOT_EVALUATED | 取决于 `min` | 见下 | | |

**关键问题：QC FAIL 让整个任务 FAILED，是否合理？**

`run_full_qc` 的 `overall = min(...)`，`NOT_EVALUATED` 在 `_OVERALL_ORDER` 里的优先级需核验。若 `NOT_EVALUATED` 比 `FAIL` 低（更差），则「无法评估」会被当成「失败」。

**从 `qc.py:117-123` 看**：`manifest is None` 时 `manifest` 检查 FAIL，`tooth_count` 检查 **NOT_EVALUATED**，`finalize()` 的 overall 由最差项决定。

**这意味着**：即使修复了 D15 的 sample_id 回填，只要 manifest 真的缺失，QC 仍然 FAIL，任务仍然 FAILED。**这是正确行为**（产物不完整就该报失败）。

**但「分割成功 + QC 失败」的用户体验是**：任务失败，但产物在磁盘上。用户会困惑。

**建议**：任务状态用 `COMPLETED`，QC 结论作为 `result.qc` 附加信息；或者引入 `COMPLETED_WITH_WARNINGS`。**这是产品决策，记入 D18。**

### 7.6 分割成功但 QC 失败的具体形状

**当前**：`executor_v5.py:145` 失败即停 → `export` 不执行 → 用户拿不到报告。

**这是否正确？** 从「不谎报成功」的角度正确，从「产物已可用」的角度不合理。

**M2 的处理**：
- 保持「失败即停」（正确性优先）
- 但**必须让用户能看到已生成的产物**（通过 `/v5/files/*` 或产物列表）
- 前端文案必须明确：「分割已完成，但质量检查未通过，报告未生成」

**记入 D19 前端 Step。**

---

## §8 重复执行与产物覆盖

### 8.1 三种重复执行路径

| 路径 | 触发 | 是否重跑已成功步骤 | 产物目录 |
|---|---|---|---|
| `resume=True` 重试 | 用户点确认后继续 / 失败后重试 | 跳过 `succeeded`/`skipped` | 同一目录 |
| 重新发起对话 | 用户重说一遍 | 全部重跑 | **新目录**（`unique_output_dir`） |
| V4 前端「确认执行」按钮 | 重发原查询 + `confirm:true`（D08 Q9） | 取决于 `find_waiting` | 同一目录 |

### 8.2 `resume=True` 重试撞 `output_exists`

**场景**：
1. `run_segmentation` 开始，`output_dir.mkdir()` 成功
2. `predict_single` 跑到一半抛异常（显存 OOM / 模型文件损坏）
3. 工具抛异常 → `step.status = "failed"`
4. 用户点重试（或 `start(confirm=True)` 再次触发）
5. `resume=True` → failed 步骤**不跳过** → 再次调用 `run_segmentation`
6. `segmentation.py:154`：`if output_dir.exists() and any(output_dir.iterdir()): if not req.overwrite: raise FileExistsError("output_exists：输出目录非空")`
7. **第二次失败，错误信息变成「输出目录非空」**

**用户感知**：第一次失败是「显存不足」，第二次变成「目录非空」—— **完全无关的新错误**。

**这是「重试后产物覆盖」问题的真实形状**，且比想象中更严重：不是「覆盖旧产物」，而是「**重试必然失败且错误信息误导**」。

**修复方案三选一**（记入 D18）：

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| A | `resume` 时对 failed 的 `run_segmentation` 传 `overwrite=True` | 简单 | 会删掉部分产物，若失败原因未解决则白删 |
| B | `resume` 时把 failed 的 `run_segmentation` 改为**新的 `output_dir`** | 保留旧产物供分析 | 目录堆积，且 sample_id 变化 |
| C | 保持现状，但**识别 `output_exists` 并给出可操作提示** | 最小改动 | 未真正解决 |

**推荐 A + C 组合**：`resume` 时传 `overwrite=True`（因为用户已明确要重试），且错误信息里说明「将清理旧产物」。**但 `overwrite=True` 的清理范围是 `FDI_PATTERN.match(name) or manifest.json or manifest.json.tmp`（`segmentation.py:160-170`）** —— 只删牙文件和 manifest，**不删 `agent/` 下的 metrics/renders**。

**这就产生「部分产物残留」**：旧 metrics 指向旧的牙位，新 manifest 指向新的牙位 → **QC 的 `manifest` 与 `metrics` 不一致**。

**这是 A 方案的真实风险**，必须在 D19 的 Step 里显式处理（要么连 `agent/` 一起删，要么 `prepare_report` 强制重建）。

### 8.3 「部分产物已生成」的完整清单

| 失败点 | 已生成 | 缺失 | 当前状态 |
|---|---|---|---|
| `mkdir` 前 | 无 | 全部 | FAILED |
| `mkdir` 后、`predict_single` 前 | 空目录 | 全部 | FAILED |
| `predict_single` 中 | 部分 `tooth_*.stl` | 其余牙 | FAILED |
| `predict_single` 后、manifest 前 | 全部 `tooth_*` | manifest | FAILED |
| manifest 写入中 | `manifest.json.tmp` | `manifest.json` | FAILED |
| `_prepare_report` 中 | manifest + 部分 metrics | 部分 renders | FAILED（工具已返回成功？） |

**注意最后一行**：`_prepare_report` 在 `try/except` 里（`project_tools.py:441-453`），失败只记 `report_error`，**不影响工具成功**。所以此时 `payload.status == "success"`，任务继续。

→ 后续 `qc` 步骤若跑，会发现 `agent/metrics.json` 缺失 → `run_output_qc` 的 `agent/metrics.json` 检查 FAIL → QC FAIL。

**这是「分割成功但 QC 失败」的另一条路径**，与 D15 的空 sample_id 无关，**修复回填后依然存在**。

**记入 D18**：是否为 `report_error` 引入降级状态。

---

## §9 设计修订建议

### 9.1 状态表统一（P0 优先级）

**目标**：全仓一张任务状态表，一处定义，多处引用。

```python
# src/agent/runtime/task_status.py（新增，约 40 行）
"""全仓唯一任务状态定义。禁止在其他模块重复定义状态字符串。"""

CREATED = "CREATED"
QUEUED = "QUEUED"                     # 新增：排队中（真实反映 worker 等待）
RUNNING = "RUNNING"
WAITING_FOR_CONFIRMATION = "WAITING_FOR_CONFIRMATION"
COMPLETED = "COMPLETED"
FAILED = "FAILED"
CANCELLED = "CANCELLED"
INTERRUPTED = "INTERRUPTED"

TERMINAL = frozenset({COMPLETED, FAILED, CANCELLED, INTERRUPTED})
ACTIVE = frozenset({CREATED, QUEUED, RUNNING, WAITING_FOR_CONFIRMATION})

PLAN_TO_TASK = {
    "pending": CREATED,
    "needs_input": CREATED,           # 显式声明为「待补充输入，尚未开始执行」
    "running": RUNNING,
    "needs_confirmation": WAITING_FOR_CONFIRMATION,
    "completed": COMPLETED,
    "failed": FAILED,
    "cancelled": CANCELLED,
    "interrupted": INTERRUPTED,
}

def from_plan_status(status: str) -> str | None:
    """未映射的状态返回 None，由调用方决定如何处理（禁止静默兜底为 FAILED）。"""
    return PLAN_TO_TASK.get(status)
```

**验收断言**：

```bash
# 1. 状态字符串只在 task_status.py 出现
grep -rn '"\(CREATED\|QUEUED\|RUNNING\|WAITING_FOR_CONFIRMATION\|COMPLETED\|FAILED\|CANCELLED\|INTERRUPTED\)"' \
     src/ --include=*.py | grep -v task_status.py | wc -l
# 预期 0（或仅测试文件）

# 2. 两张映射表被删除
grep -rn "_PLAN_TO_TASK\|_PLAN_STATUS_TO_TASK" src/ --include=*.py | wc -l
# 预期 0
```

**成本**：新增 1 文件 40 行，改 `service.py`（删 10 行表 + 改 2 处引用）、`agent_core.py`（删 9 行表 + 改 1 处）。

**⚠️ 这是 V4 与 V5 共享代码改动**，与「V4 冻结」冲突。**必须由用户裁定**（D18）。

### 9.2 `resume` 的 error 清空修复（P1，3 行）

```python
if resume:
    for step in plan.steps:
        if step.status in ("succeeded", "skipped"):
            continue
        if step.status == "needs_confirmation":
            step.status = "pending"
            step.error = ""          # ← 移到 if 内
```

**验证**：SM 组/TM 组各加一条用例 —— 重试后 `task.error` 非空。

### 9.3 `needs_input` 短路（P1，2 行）

```python
def execute_plan(plan, ...):
    if plan.missing_inputs and plan.status == "needs_input":
        return plan                   # 不执行，保持 needs_input
    plan.status = "running"
```

**注意**：这会改变 V4 行为（V4 现在会带着缺失参数硬跑）。**需用户裁定。**

### 9.4 V5 取消入口（P1，新增 ~30 行）

最小实现：

1. `WorkspaceContext` 增加 `cancel_requested: bool = False`
2. `/v5/chat` 增加 `action: "cancel"` 分支 → 置位
3. `agent_core` 调 `V5Executor.execute` 时传 `should_cancel=lambda: context.cancel_requested`
4. `V5Executor` 的检查点**已有**（`:68-74`），无需改

**问题**：V5 执行在 HTTP 请求内同步，取消请求需要**另一个 HTTP 请求**才能到达 → 需要 `conversation_id` → `context` 的解引用。**需确认 `context` 的生命周期与并发安全**（§11 U-2）。

**这是 M2 范围内的必要工作**，否则「取消」在 V5 侧完全缺失。

### 9.5 队列可见性（P2）

`TaskExecutor` 增加 `position(task_id) -> int`，`payload` 暴露 `queue_position`。

配合 `QUEUED` 状态：`submit` 后置 `QUEUED`，`_wrapped` 开始时置 `RUNNING`。

**改动点**：`executor.py`（+12 行）、`service.py`（submit 前后各 1 行）、`payload`（+1 字段）。

---

## §10 验收用例（TM 组，14 条）

> **⚠️ 编号权威声明**：本节 TM-01~TM-10 **替代** D10 §6 的同号用例，TM-11~TM-14 为**新增**。
>
> D10 §6 的 10 条是在 WP-C 阶段（尚未核查 `_recover_stale`、取消粒度、`resume` 语义）写的。本节在完成 §1~§9 的核查后**重新定义**了同号用例（例如 D10 的 TM-03「执行中取消 → `CANCELLED`」未区分「立即」与「延迟」，本节 TM-05 拆为两次读状态；D10 的 TM-05~07 只断言「detail 含某文案」，本节 TM-07~09 断言具体的三档判定）。
>
> **两者不可并存**：D10 §6 的同号用例作废，以本表为准。D19 与 D21 对 TM 组的引用均指向本表。
>
> **总数变化**：D10 的 TM 组为 10 条，本节为 **14 条**（+4）。因此 M2 的验收断言总数从「D07 36 + D10 66 = 102」修正为「**D07 36 + D10 的 66 条中 TM 组替换为 14 条 = 106 条**」。

补充 D10 §6 的 10 条，新增 4 条覆盖本轮新发现。

| 编号 | 场景 | 构造 | 断言 |
|---|---|---|---|
| TM-01 | 创建即等待确认 | `start(confirm=False)` + 含 `run_segmentation` 的计划 | `status == "WAITING_FOR_CONFIRMATION"`；`executor.is_running == False` |
| TM-02 | 确认后异步执行 | `confirm(task_id)` | `status == "RUNNING"`；**且 `executor.is_running == True`** |
| TM-03 | 非等待态不可确认 | 对 `RUNNING` 任务调 `confirm` | 抛 `ValueError`，**且未提交新的执行** |
| TM-04 | 未运行时取消立即生效 | 对 `WAITING_FOR_CONFIRMATION` 调 `cancel` | `status == "CANCELLED"`；事件含 `task_cancelled` |
| TM-05 | 运行中取消延迟生效 | 分割执行中调 `cancel` | **立即**状态仍 `RUNNING`；事件含 `cancel_requested`；**步骤结束后**变 `CANCELLED` |
| TM-06 | 终态取消静默 | 对 `COMPLETED` 调 `cancel` | 返回 200，`status` 仍 `COMPLETED`（记录当前行为作为基线） |
| TM-07 | 重启恢复：完整产物 | 造 `RUNNING` 任务 + 完整 manifest/产物 → 新 `TaskService` | `status == "INTERRUPTED"`；`error` 含「检测到完整 manifest」 |
| TM-08 | 重启恢复：不完整产物 | 同上，但产物缺牙 | `error` 含「产物不完整」 |
| TM-09 | 重启恢复：无产物 | 同上，目录不存在 | `error` 含「未检测到输出产物」 |
| TM-10 | 重启不重跑 | 同 TM-07 | **断言工具调用次数为 0**（`SpyTool` 计数） |
| TM-11 | 重试保留失败原因 | 步骤失败 → 再次 `_run(resume=True)` | **`task.error` 非空且等于首次失败原因**（验证 §9.2） |
| TM-12 | `needs_input` 不被记成 FAILED | 构造 `plan.status="needs_input"` 调 `_persist_task_state` | `status != "FAILED"`（验证 §7.1） |
| TM-13 | 未映射状态不静默失败 | 构造 `plan.status="unknown_xyz"` | 抛异常或记 `UNKNOWN`，**不是 FAILED**（验证 §9.1 的 `from_plan_status` 返回 None） |
| TM-14 | 单 worker 队列可见 | 提交 2 个任务，第 2 个 `status` | 第 2 个为 `QUEUED`（若实现 §9.5）或 `RUNNING`（当前行为，作为基线） |

**TM-11、TM-12、TM-13 是新增的「必须失败」用例**：在修改前它们会失败（error 为空 / status 为 FAILED / status 为 FAILED），修改后通过。

**TM-05 的断言细节**：必须**分两次读状态**——`cancel` 返回后立刻读（应为 `RUNNING`），等分割结束再读（应为 `CANCELLED`）。只读一次无法区分「立即取消」与「延迟取消」。

---

## §11 未验证项

| 编号 | 内容 | 等级 | 影响 |
|---|---|---|---|
| U-1 | ~~`TaskExecutor.__init__` 的 `max_workers` 实际值~~ | ~~`STATICALLY_INFERRED`~~ → **本轮已核验** | `executor.py:18` `def __init__(self, max_workers: int = 1)`，且 `service.py:42` 显式传 `max_workers=1` | **§6 结论成立**（默认值与实参双重确认） |
| U-2 | `WorkspaceContext` 的并发安全与生命周期 | `NOT_VERIFIED` | 需读 `v5_agent_api.py` 的 context 缓存机制，本轮未读 | 影响 §9.4 的可行性 |
| U-3 | `_OVERALL_ORDER` 中 `NOT_EVALUATED` 的优先级 | `STATICALLY_INFERRED` | 未读 `qc.py` 的常量定义 | 影响 §7.5「QC 部分无法评估」时的 overall |
| U-4 | `_verify` 的完整检查项 | `STATICALLY_INFERRED` | 只读到 `_artifact_state` 与调用点，未读 `_verify` 全文 | 影响 §3.1「V4 有独立复核」的强度评估 |
| U-5 | V5 是否真的无 `should_cancel` 传值 | `CODE_CONFIRMED`（高置信） | `grep -n "should_cancel" src/agent/v5/*.py` 只命中签名 | 已在 §2.3 陈述 |

**U-1 必须在下轮核验**，因为它是 §6 全部结论的前提。核验成本极低（读 6 行）。

---

## §12 待裁定项

| 编号 | 事项 | 建议 | 影响面 |
|---|---|---|---|
| D14-01 | 是否统一任务状态表（需改 V4 共享代码） | **建议统一**，否则 V5 侧永远有第二套词汇 | `service.py`、`agent_core.py`、`store.py` |
| D14-02 | 是否新增 `QUEUED` 状态 | 建议新增（真实反映 worker 等待） | 前端需处理新状态 |
| D14-03 | `needs_input` 是短路（§9.3）还是删除该状态 | 建议短路（保持语义） | 改 V4 `execute_plan` |
| D14-04 | QC FAIL 是否应让任务 FAILED（§7.5） | 建议保持 FAILED，但 UI 必须区分「产物可用」与「产物不可用」 | 前端 + D18 |
| D14-05 | 重试时 `run_segmentation` 是否传 `overwrite=True`（§8.2） | 建议传，但需同时清理 `agent/` 目录 | `planner.py` 或 `executor_v5.py` |
| D14-06 | 是否为 `INTERRUPTED` 提供「续跑」入口（§5.3） | **建议不提供**，只提供「查看产物」 | 前端 |
| D14-07 | 终态任务 `cancel` 是否应返回 409（§4.1） | 建议保持幂等 200（前端简单） | `app.py` |
| D14-08 | `_verify` 是否复用到 V5（§3.1） | **建议复用**（V5 现在无独立复核） | `agent_core` |

---

**文档结束。本文件全部代码引用均基于基线 `HEAD 83c2897`，未修改任何生产源码，未连接任何数据库。**
