# Phase 1.2-A：七类消费者兼容清单（tool_registry_consumer_inventory.md）

实测定位（grep 全仓，排除测试），全部消费者以 `registry.call(name, arguments[, confirm])` 与 `registry.specs()` 两个入口访问：

| # | 消费者 | 位置 | 调用方式 | 依赖 ToolResult | 依赖 specs() | Phase 1.2 影响 | 回归验证 |
|---|---|---|---|---|---|---|---|
| 1 | ChatAgent._call | `chat/agent.py:450` | `registry.call(tool, arguments, confirm=confirm)` | 是（`:449` 类型标注、`:535/:539/:857` 消费 ok/error） | 否（经 VLMRouter 间接） | **零改动**：facade 签名/envelope 不变 | test_agent_chat.py（rule+vlm） |
| 2 | planner.execute_plan | `planner.py:337-339` | `registry.call(step.action, args, confirm=...)` 后读 `.ok` | 是 | 否 | 零改动 | test_task_planner.py |
| 3 | AgentRouter._route_sample | `router.py:142/237` | `tool_registry.call(name, {"sample_id": ...})` | 是 | 否 | 零改动 | test_agent_router.py |
| 4 | VLMRouter（specs 消费） | `app.py:225`、`cli.py:95` | `VLMRouter(client, registry.specs())`；`vlm/prompts.py` 消费字段 | 否 | **是（冻结契约）** | specs() 字段集合逐字不变（测试断言） | test_agent_chat vlm 模式 |
| 5 | Skills 框架 | `skills/base.py:111` | `ctx.registry.call(name, args, confirm=ctx.confirm)` | 是 | 否 | 零改动 | test_agent_skills.py |
| 6 | MCP server | `mcp_server/server.py:245` | `tb.registry.call(name, arguments)` | 是 | 否 | 零改动 | test_mcp_server.py |
| 7 | CLI / 其他 | `cli.py:95/134`、`project_tools.py:601/605` | `specs()` 打印 / `registry.call` | 是 | 是 | 零改动 | 手动/含于上述 |

## 结论

- 全部消费者仅使用 `call()`（签名 `name, arguments, confirm` → ToolResult）与 `specs()`（六字段 dict 列表）两个稳定面。
- Phase 1.2 对这两个面**零语义改动**：执行逻辑下沉 ToolExecutor（同一异常捕获顺序、同一错误码、同一审计字段），`registry.call()` 变为兼容 facade。
- `ToolRegistry.__init__` 签名不变（`audit_logger, allow_dangerous`），`register/get/names/specs/call` 全部保留。
- 新增面（`capability_report()` / `protocol.py` / `executor.py` / `unified.py`）纯增量，旧消费者不可见。
