# CHAR_AUTO_002_E2E_REPORT.md — 端到端与真实运行验收（Phase 5）

## 1. 工程侧端到端（已执行，全绿）

- 全链路 e2e 22 断言（tests/test_char_full_chain.py）在本分支复跑 PASS（含新增 tool 播报链路：working 行携带 run_segmentation）；
- tool 播报专项 9 项（test_pet_tool_broadcast.py，真实 TaskStore→Runtime→Adapter→文件）PASS；
- UI 凭据流守卫 10 项（node tests/test_ui_credential_flow.mjs）PASS；
- 本分支全量 15 套件回归 PASS（见 REGRESSION_REPORT）。

## 2. 真实桌宠运行验收（12 链路）——`NEEDS_RUNTIME_VERIFICATION`

真实联动需要两个本阶段不可代做的用户动作：① 写入桌宠 config.json（用户活动进程，退出时可能回写配置，外部写入存在竞态）；② 重启桌宠使其加载 custom_agents。因此 12 链路的真实运行结果**不伪造**，标记 NEEDS_RUNTIME_VERIFICATION，并交付《一键启用包》：

### 启用包（用户执行，约 2 分钟）

1. 关闭桌宠（托盘右键退出——确保配置落盘不被运行中进程覆盖）；
2. 编辑 `%APPDATA%\dsh-pet-standalone-webm-chat\config.json`，在 `agent_link.custom_agents` 数组加入：
   ```json
   {"key": "re0", "name": "RE.0 工作站"}
   ```
   （key 合规性已对照官方源码正则核验：`^[a-z0-9][a-z0-9_-]{0,31}$`，与内置四键不冲突）
3. 启动桌宠 → 右键菜单「Agent 联动」→ 勾选「RE.0 工作站」；
4. 启动 RE.0（`python run.py`，保持 RE0_COMPANION_DISABLE 未设置）；
5. 在 V5 工作台跑一次分割任务，对照下表验收。

### 12 链路验收清单（对照任务书 §9.1）

| # | 场景 | 预期桌宠表现 | 依据 |
|---|---|---|---|
| 1 | RE.0 启动 | 出现「RE.0 工作站」联动开关；联动开启后桌宠收到初始状态行（resync） | attach/resync 实测 |
| 2 | IDLE | 待机动画 | idle 行 |
| 3 | 发送消息 | thinking（写代码类动作池） | thinking 行 |
| 4 | 执行任务 | working + 内置播报（tool 播报启用后含工具名） | working 行+tool |
| 5 | 等待用户输入 | attention 气泡 | attention 行 |
| 6 | 请求授权 | attention 常驻气泡「需要你看一眼～」（无确认按钮——授权仍在工作台） | 协议红线 |
| 7 | 用户完成授权 | 桌宠回到 working（EXEUCTING 行） | 凭据流实测 |
| 8 | 执行成功 | busy→idle「干完活啦」+完成音效 | idle 边沿 |
| 9 | 执行失败 | error 气泡+音效 | error 行 |
| 10 | 多 Agent | re0 文件独立，不串线 | 官方文件隔离 |
| 11 | 重启 | 桌宠重启→keepalive 10 分钟内恢复；RE.0 重启→resync 即时恢复 | 实测（工程侧） |
| 12 | 通信异常 | RE.0 侧 errors/离线计数，任务不受影响；恢复后状态重申 | 实测（工程侧） |

### 验收记录表（用户填写）

执行后请记录：每链路 ✓/✗、状态延迟体感（≤3s?）、气泡文案截图、异常场景复现步骤。任一 ✗ → 反馈至 Character 线定位。

## 3. UI 凭据流（§9.3）——工程侧已补测试

`node tests/test_ui_credential_flow.mjs` 10 项全绿：请求体 confirmation_token、凭据落定双类型识别、fail-closed UX、服务端唯一权威、error 型暴露、executor 无硬编码回归。**与桌宠授权交互的边界重申**：桌宠 attention 气泡不含确认按钮；医学工作台内授权走同一 B005-R02 服务端账本。

## 4. P3 tool 播报（§9.4）——已实现

工具开始/成功/失败语义经六态承载（working/working/idle·error）；消息过滤=字段白名单+工具名正则白名单；频率限制=变化检测+桌宠 2s 节流；原始工具日志永不外发（隐私红线）。
