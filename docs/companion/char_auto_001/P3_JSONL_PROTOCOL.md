# P3_JSONL_PROTOCOL.md — RE.0 → 桌宠 单向事件通道协议（Phase 5）

> CHAR-AUTO-001 · 交付 5/8 · 协议 v1.0

## 1. 通道定义

```
RE.0 CharacterRuntime（adapter 广播）
   → CompanionPetAdapter（六态映射 + 变化检测）
   → _JsonlWriter（独立线程 / 轮转 / keepalive / 单写者锁）
   → <events_dir>/re0.jsonl
   → 桌宠 CustomAgentMonitor（只读 tail 1.5s，官方 AGENT_LINK_PROTOCOL）
```

- **单向**：RE.0 → 桌宠；桌宠无任何回写/调用/确认能力（其源码 CustomAgentMonitor 已核验为纯只读）。
- **文件位置**（桌宠官方协议 §2.1）：`%APPDATA%\dsh-pet-standalone-webm-chat\agent-events\re0.jsonl`；RE.0 负责创建目录与文件（桌宠不建目录）。
- **环境开关**：`RE0_COMPANION_EVENTS_DIR`（重定向，测试用）、`RE0_COMPANION_DISABLE=1`（停用）、`RE0_COMPANION_KEEPALIVE_S`（重申周期）。

## 2. 行格式（唯一合法形态）

```json
{"ts":1762540800.123,"agent":"re0","state":"working"}
```

- 字段白名单：`ts`（epoch 浮点秒）/ `agent`（固定 "re0"）/ `state`（六态词）。**无任何附加字段**（task_id/内部 ID/正文禁止——隐私红线）。
- `tool` 字段暂不启用：V5 事件流中工具名藏在 detail 文本（reason 优先会遮蔽），结构化需 1-2 行 emit 改造（P1 R1-4）；启用前桌宠无"过程播报"气泡，功能降级非缺陷。

## 3. 状态映射（CharacterState 10 态 → 桌宠六态）

| RE.0 状态 | 桌宠 state | 备注 |
|---|---|---|
| IDLE | idle | |
| LISTENING / THINKING / PLANNING | thinking | PLANNING 当前不可达（不伪造） |
| EXECUTING | working | |
| WAITING_CONFIRMATION | attention | 仅提示气泡，**非确认入口** |
| WARNING | attention | 中断/取消≠成功（禁止映射 idle） |
| COMPLETED | idle | busy→idle 边沿由桌宠自动发完成通知 |
| ERROR | error | |
| OFFLINE | （不落常规行） | 优雅退出时 shutdown 落一行 `sleeping`；异常退出不写（残留态由重启 resync/keepalive 纠正） |

## 4. 时序与可靠性语义

| 机制 | 规则 |
|---|---|
| 变化检测 | 连续相同状态不落盘（官方写方注意事项 #2） |
| keepalive 重申 | 状态无变化期间默认每 600s 重申一行（桌宠 backfill 跳过历史内容 → 重启恢复兜底；对官方去重建议的有意偏离，理由见 P1 契约 §4） |
| 轮转 | >1MB → `re0.jsonl.1`（保留一代；读方自动适配） |
| 单写者 | `re0.writer.lock`（msvcrt/fcntl 非阻塞独占）；第二实例 → 通道离线不写 |
| 优雅退出 | shutdown：排空队列 → 落 `sleeping` → 停线程（≤2s）；顺序保证 sleeping 在全部状态行之后 |
| 异常 | 全链静默降级：目录/锁/写失败 → errors 计数，绝不阻塞 Character/Agent |
| OFFLINE | 停止 keepalive（不重申陈旧状态） |

## 5. 与桌宠的启用关系（NEEDS_RUNTIME_VERIFICATION）

本通道按官方协议写入默认路径；桌宠侧启用需**用户手工**在桌宠 config.json `agent_link.custom_agents` 声明 `{"key":"re0","name":"RE.0 工作站"}` 并开启联动——本任务书未授权修改桌宠配置，真实桌宠联动表现（动画/气泡节奏）留待用户配置后冒烟验证。协议/运行时/接口层已完成并经 46 项测试（含端到端文件内容断言）。
