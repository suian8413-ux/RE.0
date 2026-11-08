# CHAR_AUTO_002_IMPLEMENTATION_REPORT.md — 实施报告（Phase 2-4 工程落地）

> 分支 feature/char-auto-002（自 main@6ee87e2）；全部改动清单如下

## 1. 代码变更清单

| 文件 | 变更 | 内容 |
|---|---|---|
| src/character/models.py | +5 行 | CharacterStatus 增加 `tool: str = ""`（展示用途，默认空，向后兼容） |
| src/character/manager.py | +18 行 | `_tool` 登记（step_started 携带 tool 时设置，仅 EXECUTING 保留，其余状态清空）；current()/snapshot() 透出 |
| src/character/integration.py | +22 行 | `_extract_tool`：step_started 的 detail 工具标识启发式提取（中文 reason 不命中） |
| src/character/adapters/pet_channel.py | +20 行 | working 行 tool 字段（白名单扩展）；(state,tool) 双元变化检测；OMIT_TOOL 开关；keepalive 携带 tool |
| tests/test_pet_tool_broadcast.py | 新增 9 项 | Manager 生命周期/中文 reason 不误匹配/Adapter 行字段/OMIT_TOOL/真实事件流端到端 |
| tests/test_ui_credential_flow.mjs | 新增 10 项 | UI 凭据流静态守卫（node 运行） |
| scripts/bench_pet_channel.py | 新增 | 性能基线（可复现） |

**新增第三方依赖：0**（全部标准库 + 既有 node/psutil）。

## 2. tool 播报测试（9 项全绿）

M1 step_started 登记 / M2 succeeded 保持 / M3 终态清空 / M4 新任务 THINKING 清空 / R1 中文 reason 不误匹配 / A1 working 行带 tool / A2 attention 行无 tool / O1 OMIT_TOOL / E1 真实事件流端到端。

**修复记录**：测试 event_id 用 `id(p)` 生成导致对象回收后 id 复用→去重键碰撞（D5-12 同款教训）→改 itertools.count。

## 3. Agent 注册与生命周期（§6.1-6.2）——复用确认

- 注册：P3 Writer 已实现"先建后写"（目录/文件自建，桌宠静默等待）；
- 启动初始状态：attach(resync=True) 重演活跃任务 → 初始行落盘（Phase 6 e2e L10 实证）；
- 退出排空：stop() 先排空队列再写退出行（17cb4e1 时序加固）；
- 本阶段零新增生命周期代码（复用 100%）。

## 4. 多 Agent（§6.5）

文件粒度隔离（官方机制）+ Manager `_waiting` 聚合（e2e L9）。跨 Agent 真实隔离 = NEEDS_RUNTIME（桌宠文件边界，协议层已证）。

## 5. 气泡（§6.4/7.2-7.3）

协议边界文档化：确认提醒/错误/完成/进度 ✅（进度=本阶段 tool 播报）；普通消息 ❌（NOT_SUPPORTED）。优先级/防频闪由桌宠三层节流承担。

## 6. 通信可靠性（§8.1）与断线恢复（§8.2）

复用既有实现，回归全绿（P3 套件 46 + e2e L10/L12）；启用包提供"桌宠关闭/重启/RE.0 重启"真实验收步骤（§9.2 对应）。

## 7. 安全（§8.3）

协议行白名单不变（ts/agent/state[/tool≤64 小写字符集]）；detail 启发式仅命中 `[a-z][a-z0-9_.]{0,63}`（错误文本/路径/中文不命中，且误匹配后果=展示词）；无授权票据/患者数据/绝对路径出口。详见 SECURITY_REPORT。
