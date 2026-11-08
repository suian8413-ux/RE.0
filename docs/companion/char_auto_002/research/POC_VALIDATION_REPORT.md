# POC_VALIDATION_REPORT.md — POC 验证报告

> §3.5 要求：有实际复用价值的候选必须做最小 POC。本轮三项 POC，全部有可执行证据。

## POC-1：官方协议写方 → 桌宠读方（协议兼容性）

- **方法**：RE.0 Writer（P3）按官方协议写 re0.jsonl × 桌宠官方源码 CustomAgentMonitor 的解析契约（本地官方克隆逐行核验：六态词表 :898、显式 state 优先 :925、未知词忽略 :929、不建目录 :3137、backfill 跳历史 :3124、utf-8-sig 容忍 :1524、1.5s 轮询 :1921、轮转适配）。
- **证据**：`tests/test_companion_pet_channel.py` 46 项（含真实 TaskStore→Runtime→Adapter→文件端到端与行字段白名单断言）+ `tests/test_char_full_chain.py` 22 项（L11 通道覆盖全程）。
- **结论**：协议兼容 ✅（POC 通过）。

## POC-2：桌宠自定义 Agent 注册 schema（真实配置核验）

- **方法**：实测 `%APPDATA%\dsh-pet-standalone-webm-chat\config.json` —— `agent_link` 与 `custom_agents` 字段实际存在（空数组）；对照官方源码 CustomAgentMonitor（key 正则/上限 8/路径展开/不建目录/静默等待）。
- **结论**：`{"key":"re0","name":"RE.0 工作站"}` 合法可注册 ✅；生效需重启桌宠（官方文档 §4）→ 真实联动收尾步骤进入"一键启用包"（NEEDS_RUNTIME_VERIFICATION）。

## POC-3：tool 播报端到端（本阶段新实现，见实现报告）

- **方法**：V5 executor emit 携带 tool → task_events detail → CharacterRuntime 提取 → CharacterManager 登记当前工具 → CharacterStatus.tool → PetAdapter 输出 `{"...","state":"working","tool":"run_segmentation"}`。
- **证据**：`tests/test_pet_tool_broadcast.py`（新增，8 项：提取/遮蔽回归/多任务归属/合法性）+ 全链路 e2e 扩展断言（working 行含 tool 字段）。
- **结论**：POC 通过 ✅（桌宠收到后按内置模板播报"正在跑命令"属其表现层，真实呈现 NEEDS_RUNTIME）。

## POC-4（负向）：任意文本气泡可达性

- **方法**：核对官方协议字段表与 CustomAgentMonitor 解析逻辑——自定义通道仅消费 ts/agent/state(+tool)；**无 message/text 字段**。
- **结论**：任意文本气泡在官方协议下不可达（NOT_SUPPORTED）——与决策矩阵一致，不伪造能力。

## 未做 POC 的项及原因

- Shimeji/eSheep/VPet 接入桥：上游候选未采用（评分/许可淘汰），无需 POC；
- Live2D 渲染端：DEFERRED 至 P5；
- Named Pipe/WS：两端不支持，无 POC 意义（IPC 对比文档）。
