# 授权确认请求超时分析与修复

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001` 后续缺陷修复
日期：2026-11-10
现象：上传病例、生成分割计划后点击「授权并继续」，页面等待一段时间后提示「请求超时」。

---

## 1. 根因

### 1.1 前端超时短于真实分割耗时

调用链：

```
agent_console.js authorize()
  → api.chat({ action: 'confirm' })
    → api_client.request(timeout = CHAT_TIMEOUT = 40s)
      → POST /api/v5/chat
        → V5Agent.confirm_and_continue()
          → V5Executor.execute()
            → UnifiedToolService.call('run_segmentation')
            → UnifiedToolService.call('run_quality_control')
```

- 前端 `CHAT_TIMEOUT` 固定 40 秒，适用于普通对话；确认请求却复用了这个值。
- 服务端确认接口是同步执行：要等分割 + QC 全部结束才返回 JSON。
- 分割工具自身超时为 `RE0_SEG_TIMEOUT`，默认 **900 秒**（`src/agent/tools/project_tools.py`）。
- 从隔离环境任务事件实测，分割耗时存在明显长尾：

| 任务 | 分割耗时 |
|---|---|
| task_20261110_083056 | 67s |
| task_20261110_115113 | 98s |
| task_20261110_195608 | 106s |
| task_20261109_234453 | 28s |
| task_20261110_004959 | 8s |

超过 40 秒的病例必然触发前端 `AbortController.abort()`，抛出 `TIMEOUT`，页面显示「请求超时」。

### 1.2 前端中断不会停止服务端执行

`fetch` 被 abort 只断开浏览器连接；Flask 请求线程仍在继续执行分割。实际状态是：

- 页面：报超时；
- 服务端：任务可能仍在 RUNNING，甚至已经完成；
- 用户：无法判断任务是否真的失败。

### 1.3 等待期间没有真实进度

`confirm_and_continue()` 旧实现只在执行全部结束后调用 `_persist_task_state()` 回写计划。等待期间 `/api/tasks/<id>` 仍返回 `WAITING_FOR_CONFIRMATION`，步骤也不会变成 running，用户只能看到「授权中…」静止不动。

---

## 2. 修复内容

### 2.1 确认请求超时与后端工具预算对齐

文件：`src/ui/v5/js/api_client.js`

- 新增 `CONFIRM_TIMEOUT = 25 * 60 * 1000`（25 分钟）。
- `api.chat()` 增加 `timeout` 参数，默认仍为 40 秒普通对话。
- 只有 `authorize()` 传入 25 分钟；普通聊天、上传、统计等不变。

25 分钟覆盖：分割 900s + QC 300s + 渲染余量；不会把普通对话变成长时间挂起。

### 2.2 等待期间并行轮询任务进度

文件：`src/ui/v5/js/agent_console.js`

- `authorize()` 在发起确认请求前调用 `startPolling(state.taskId)`，确认请求与任务轮询并行。
- 等待期间发送按钮禁用，避免同一会话并发写入。
- 确认条显示「步骤正在执行，可能需要数分钟；进度会实时更新，完成后自动展示结果。」
- 结果卡去重：`lastResultKey = task_id + status`，确认响应与轮询同时到达终态时只渲染一张结果卡。
- 成功/失败提示按真实 `plan.status` / `task_status` 区分，不再把失败任务提示为「任务已完成」。
- 执行中即使 5 分钟凭据倒计时归零，也不显示「凭据已过期」（票据已消费、任务仍在跑），只在非执行状态显示过期。

### 2.3 服务端执行中同步计划快照

文件：`src/agent/v5/agent_core.py`

`confirm_and_continue()` 新增：

1. 消费凭据后立即把任务状态推进为 `RUNNING`，记录 `task_confirmed` 事件；
2. 包装执行器 `on_event`：每个 `step_started / step_succeeded / step_failed` 后调用
   `TaskService.update_task_plan(task_id, plan.to_dict(), status="RUNNING")`。

这样 `/api/tasks/<id>` 在分割执行中就能返回：

```json
{
  "status": "RUNNING",
  "plan": { "steps": [
    { "step_id": "segment", "status": "running" },
    { "step_id": "qc", "status": "pending" }
  ]}
}
```

前端 `updateSteps()` 会即时更新步骤徽标与进度条。

未修改分割算法、模型、QC 规则、授权账本与任务产物生成逻辑。

---

## 3. 验证

### 3.1 超过旧 40 秒阈值的真实浏览器测试

方法：Playwright 拦截 `/api/v5/chat`，对 `action=confirm` 的请求延迟 45 秒后再放行。

| 检查点 | 结果 |
|---|---|
| 42 秒时按钮 | 仍为「授权中…」，disabled=true |
| 42 秒时 toast | 无「请求超时」 |
| 42 秒时提示 | 「步骤正在执行，可能需要数分钟…」 |
| 任务轮询 | 等待与执行期间共 21 次 `/api/tasks/<id>` 请求 |
| 最终结果卡 | 1 张（无重复） |
| 最终提示 | 「任务未完成，请查看失败原因」（测试用 cube 无牙，属真实失败） |
| 控制台错误 | 0 |
| 总耗时 | 47.2s（含 45s 人为延迟） |

旧代码在 40 秒时就会 abort；本次实测证明 42 秒仍在正常等待。

### 3.2 执行中进度快照

用 fake TaskService 在分割 handler 内读取当前快照：

```
during segmentation: {'status': 'RUNNING',
                     'steps': [('segment', 'running'), ('qc', 'pending')]}
final status: COMPLETED
final steps: [('segment', 'succeeded'), ('qc', 'succeeded')]
events: ['step_needs_confirmation', 'task_confirmed',
         'step_started', 'step_succeeded',
         'step_started', 'step_succeeded']
```

### 3.3 授权安全回归

| 测试 | 结果 |
|---|---|
| `tests/test_b005_r02_confirmation.py` | 45/45 PASS |
| `tests/test_v5_agent_core.py` | 16/16 PASS |

覆盖：伪造凭据、重放、跨会话/跨计划、过期、一次确认只放行一步、replan 重新落门、终态任务拒绝确认。

### 3.4 真实 UI 确认流

隔离环境用真实 STL 上传、生成计划、点击授权：

- 确认请求正常返回，结果卡 1 张；
- 失败提示为「任务未完成，请查看失败原因」；
- 无控制台错误。

测试环境把 `RE0_DATA_ROOT` 指向 `.runtime/liquid_test`，分割工具按项目根校验输出目录后返回失败；这是隔离数据根的限制，不影响主服务工作流。

---

## 4. 修改文件

| 文件 | 修改 |
|---|---|
| `src/ui/v5/js/api_client.js` | 新增 `CONFIRM_TIMEOUT`；`chat()` 支持 `timeout` |
| `src/ui/v5/js/agent_console.js` | 确认请求 25 分钟；并行轮询；忙碌态；结果去重；真实成功/失败提示；执行中不显示凭据过期 |
| `src/agent/v5/agent_core.py` | 确认时推进 RUNNING；步骤事件后同步计划快照 |

---

## 5. 剩余风险与后续建议

1. **确认请求仍是长连接**：最多 25 分钟。若用户关闭页面，服务端继续执行，任务中心仍可查看；但 HTTP 连接会断开。
2. **彻底方案是异步编排**：确认接口立即返回 `202 + task_id`，执行放后台，前端只轮询/订阅事件。该方案需要为「多确认步骤」补一个新凭据下发通道，否则第二步确认的 token 无法返回前端；本轮未改，以免破坏 B005-R02 的一次性凭据语义。
3. **分割本身耗时未降低**：模型推理时间由硬件与输入决定，本轮只消除假超时并补齐进度可见性。
4. 主服务 `:8000` 需要重启一次以加载 `agent_core.py` 修改；纯前端 JS 修改刷新页面即可生效。
