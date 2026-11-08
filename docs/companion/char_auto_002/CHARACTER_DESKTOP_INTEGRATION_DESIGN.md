# CHARACTER_DESKTOP_INTEGRATION_DESIGN.md — 联动集成设计（Phase 2-4 落地蓝图）

> 复用原则：本设计**只新增两个小件**（tool 播报、启用包），其余全部复用 CHAR-AUTO-001 交付。

## 1. 端到端数据流（最终态）

```
V5Agent/TaskService（业务事实源）
  → TaskStore.add_event（唯一咽喉点，post-commit 监听器）
  → CharacterRuntime._on_event（tool 启发式提取：step_started.detail ≈ 工具标识）
  → CharacterManager（D5 粘性/聚合 + _tool 登记，仅 EXECUTING 保留）
  → CharacterStatus（+tool 字段）
  → CompanionPetAdapter（六态映射 + (state,tool) 双元变化检测）
  → _JsonlWriter（ts/agent/state[/tool] 白名单行；1.5s tail 供桌宠）
  → 桌宠（动作池/内置气泡/音效——其表现层，非 RE.0 范围）
```

## 2. tool 播报（本阶段核心新增）

- 登记：`step_started` 且 payload.tool 为工具标识形态（`^[a-z][a-z0-9_.]{0,63}$`）→ `manager._tool`（截断 64）；
- 清空：状态离开 EXECUTING（新任务 THINKING/终态/等待/错误全部清空，防污染）；
- 输出：working 行附加 `"tool":"run_segmentation"`；`RE0_COMPANION_OMIT_TOOL=1` 关闭；
- 桌宠呈现：按其内置 persona 模板播报"正在跑命令/正在读取"等（表现层）；
- 边界：detail 启发式仅影响展示词（误匹配后果=展示，非授权语义）；V5 对 step_failed 只发 reason，无 tool——失败播报由 error 态气泡承担（协议无 message 字段，见气泡边界）。

## 3. 消息气泡边界（§6.4 的现实落点）

| 消息类型 | 可达性 | 承载方式 |
|---|---|---|
| 确认提醒 | ✅ | WAITING_CONFIRMATION→attention 常驻气泡（桌宠内置文案，无确认动词） |
| 错误反馈 | ✅ | error 气泡+音效 |
| 成功反馈 | ✅ | busy→idle 边沿完成通知 |
| 工作进度 | ✅（本阶段启用） | working 行 tool 字段 → 桌宠模板播报 |
| 普通消息/重要通知 | ❌ | 协议无字段；登记上游功能建议；不以 debug 日志冒充 |

消息关联字段（来源/时间戳/类型/去重/生命周期）由三层承担：事件层（dedup_key/seq）、写方（变化检测）、桌宠（2s 节流）——RE.0 侧协议行保持最小白名单，隐私红线不变。

## 4. 多 Agent 隔离

文件粒度隔离（`agent-events/re0.jsonl` vs 其他 agent 各自文件）+ Manager 内部 `_waiting` 集合聚合（同 Agent 多会话）。跨 Agent 零共享状态（桌宠以文件为 Agent 身份边界，源码核验）。e2e L9 已验证会话级隔离；跨 Agent 隔离由桌宠文件机制保证（真实验证 NEEDS_RUNTIME）。

## 5. 生命周期（复用）

启动：组合根 `_attach_character_runtime` → attach(resync=True) 重演活跃任务 → 初始状态落盘。退出：runtime.shutdown → adapter.shutdown → 排空队列 → sleeping 行。断线：桌宠关闭=读方消失（无影响）；RE.0 重启=resync 恢复；文件不可用=channel 离线+退避。全部 CHAR-AUTO-001 既有实现，本轮仅回归。

## 6. 用户交互（§7.4）

点击→深链：桌宠 quick_launch 机制可配置目标 URL（`http://127.0.0.1:8000/v5/pages/workbench.html`）——属桌宠配置项，写入"一键启用包"由用户选择启用；RE.0 侧零改动。高风险授权仍 100% 走 B005-R02 服务端账本（workbench 页面），桌宠永不为授权面。
