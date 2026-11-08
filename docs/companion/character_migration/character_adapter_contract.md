# Character Adapter 契约（迁移版）

> RE0-CHARACTER-MIGRATION-001 · 交付文档 4/8

## 1. ICharacterAdapter 接口（interfaces.py，6 方法 ABC）

```python
initialize(profile: CharacterProfile) -> CharacterCapabilities
update_state(status: CharacterStatus) -> None
notify(message: str, level: str = "info") -> None
interact() -> dict | None
probe() -> CharacterCapabilities          # 可重复调用、无副作用
shutdown() -> None                         # 幂等
```

硬约束：任何方法不得抛异常；不得写数据库、发网络请求、起线程。

## 2. Adapter 生命周期（integration.py · CharacterRuntime）

```
attach_character_runtime(task_store, adapters=[...])
  ├─ 逐个 initialize(profile)；失败者跳过（角色表现层永不成为事件门槛）
  ├─ runtime.attach(store)：注册 post-commit 监听器
  │     · 同 store 重复 attach → 幂等跳过
  │     · 换 store 重挂 → 先摘旧监听器（审查 F7 修复）
  └─ 运行期：_on_event → manager.consume → _broadcast(逐个 update_state，
        单个 Adapter 异常只计 errors，不外溢、不影响其他 Adapter)
runtime.shutdown()
  ├─ detach（摘监听器，幂等）
  └─ 逐个 adapter.shutdown()（异常吞掉）
```

## 3. 内置 Adapter

| Adapter | probe | 行为 | 状态 |
|---|---|---|---|
| WorkbenchCharacterAdapter | AVAILABLE(can_render=True, can_animate=False) | snapshot() 纯 dict：state/label(中文)/task_id/task_status/is_degraded/nav/notifications(max5)/character_id/display_name；nav 默认 `/v5/pages/workbench.html?task=<task_id>`；零 HTML/JS/DOM | IMPLEMENTED + TESTED（消费端：未来前端面板，P3/P4） |
| DesktopCompanionAdapter | NONE / NOT_IMPLEMENTED（**永不 AVAILABLE**：检测到目标也不声明可渲染） | 全方法 no-op；探测源=构造参数或环境变量 `RE0_DESKTOP_COMPANION_PATH`；6 种探测协议属 DESIGNED only | 占位 + TESTED（真实桌宠连接属 P3/P4，本迁移确认不存在任何连接代码） |

## 4. 单向与降级保证

1. Adapter 无任何写库/网络/线程路径（C1/C2 守卫固化）。
2. Runtime `_on_event`/`_broadcast` 全 try/except：毒 Adapter 实测（I-8）errors=2、状态机与事件流零影响。
3. Runtime 整体不可用 → 组合根降级（app.py `_character_runtime=None`），服务照常。
4. Adapter 数量增长只影响广播耗时（同步广播，TaskStore 通知的同步时延耦合已在 store.py docstring 登记为 F8 约束）。

## 5. 未来扩展点（不在本迁移范围）

- 桌宠真实现：实现 ICharacterAdapter 的桌宠出口（JSONL Writer / 六态映射）——P3，对接桌宠官方 AGENT_LINK_PROTOCOL。
- 前端快照消费：GET 端点暴露 runtime.snapshot()——P3/P4（审查 F4 已登记：本迁移刻意不新增 HTTP 端点）。
- Adapter 可用性门控（probe→AVAILABLE 才广播）——与桌面探测协议一并属 P3。
