# AGENT_DESKTOP_INTEGRATION_RESEARCH.md — 方向 B：Agent↔桌面联动模式调研

## 联动模式盘点（业界实际做法）

| 模式 | 代表 | 对 RE.0 的适配 |
|---|---|---|
| ① 桌宠内置 Agent 协议（本地事件文件） | dsh-pet（custom_agents：六态 JSONL tail，1.5s 轮询） | ✅ **官方、文档化、零代码接入**——RE.0 已实现写方（P3） |
| ② Agent hooks 注入 | Claude Code hooks → 桌宠落地脚本写 agent-events/claude.jsonl | 同一协议的另一写方形态；RE.0 不需要（自有事件源） |
| ③ Transcript/DB 直读 | 桌宠 CursorMonitor/OpenCodeMonitor | 需改桌宠代码；RE.0 无此必要（有结构化事件） |
| ④ 服务端推送（WS/SSE）→ 前端角色 | Open-LLM-VTuber（WS 到 Web/桌面客户端，Live2D 渲染） | 架构参考；RE.0 P5 若做 Live2D 渲染端可复用此模式 |
| ⑤ 进程内插件（WPF/Node 宿主） | VPet 插件、DSH 插件 | 异构栈/许可问题，不采用 |

## 多 Agent 状态展示业界实践

- dsh-pet：多 Agent 各自独立 JSONL 文件（`<agent>.jsonl`），**互不串线**（文件即隔离边界）；同一 Agent 内部多会话由桌宠聚合（任一忙=忙）。
- Claude Code 生态：每 Agent 独立 hooks 文件，同上。
- RE.0 多会话隔离已由 CharacterManager `_waiting` 集合 + 文件粒度双层保证（Phase 6 e2e L9 实证）。

## 用户交互反馈（气泡/点击）

- 桌宠内置文案：状态驱动的气泡（"正在跑命令/干完活啦/需要你看一眼～"），**无自定义消息字段**——RE.0 任意文本气泡在官方协议下不可达（边界，见 PREFLIGHT §4.4）。
- 点击交互：桌宠 quick_launch（默认浏览器）→ RE.0 workbench 深链（P4 备选，配置片段见启用包）。
- 高风险授权：**必须留在 RE.0 服务端**（B005-R02 凭据体系）；桌宠气泡的"需要你看一眼"仅导航提示——两侧协议红线一致。

## 结论

模式 ① 即 RE.0 已实现的官方路径；外部成熟项目仅提供**架构同构性佐证**（Open-LLM-VTuber）与**多 Agent 隔离范例**（文件粒度）。无新组件需要引入。
