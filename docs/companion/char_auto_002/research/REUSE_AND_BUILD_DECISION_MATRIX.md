# REUSE_AND_BUILD_DECISION_MATRIX.md — 复用/自研决策矩阵

> 按 §3.4 四选一格式；"内部现有能力为什么不足/外部方案为何不适合/成本/维护/重复架构"五问逐条留档。

| 功能模块 | 决策 | 内部现有能力 | 外部候选 | 成本 | 维护责任 | 重复架构风险 |
|---|---|---|---|---|---|---|
| 桌宠载体（窗口/动画/气泡/托盘） | **DIRECT_ADOPTION**（现有 dsh-pet） | 无（RE.0 不做桌面渲染） | Shimeji/eSheep/VPet 均无 Agent 协议；VPet GPL 淘汰 | 0（用户已装） | 桌宠上游（MIT，活跃） | 无（单载体） |
| Agent→桌宠事件通道 | **REUSE**（P3 JsonlWriter） | 已实现且 487 回归覆盖 | Named Pipe/WS 需改桌宠端，全拒（IPC 对比） | 0 | Character 线 | 无 |
| 六态映射/变化检测/keepalive/轮转/单写者/优雅退出 | **REUSE** | 已实现 | 无对应物 | 0 | 同上 | 无 |
| Agent 注册/resync 重启恢复 | **REUSE**（CharacterRuntime.attach/resync） | 已实现 | — | 0 | 同上 | 无 |
| **tool 工作过程播报** | **BUILD_IN_HOUSE** | 不足：状态机无 tool 字段（detail 文本承载且 reason 可遮蔽，R1-4） | 桌宠协议原生支持 tool 字段，但 RE.0 侧无结构化来源；无外部库可替（这是 RE.0 内部数据流问题） | ~40 行 + 测试 | Character 线 | 无（补齐既有协议字段） |
| 任意文本气泡 | **NOT_SUPPORTED（登记）** | — | 桌宠协议无消息字段；改桌宠=超范围 | — | 上游功能建议 | （若强行做=双通道重复架构）不引入 |
| UI 凭据流自动化测试 | **BUILD_IN_HOUSE**（mjs） | 无 JS 测试（审查指出缺口） | 前端测试框架（vitest 等）→ 引入=新依赖+构建链，收益仅 1 文件 | ~60 行 mjs | RE.0 测试 | 无 |
| B005-R03（V4 confirm 直通） | **迁移方案文档化**（不在本阶段改代码） | V5 账本可复用为蓝本 | — | V4 UI 冻结约束下需 UI+服务端联动改 | 待用户裁定 | 方案避免双账本（复用 ConfirmationLedger） |
| Live2D 原创角色渲染 | **DEFERRED**（P5） | 无渲染端 | Open-LLM-VTuber 基座可参考 | 高（模型+许可+新客户端） | P5 立项时定 | 现阶段零 |

## 决策汇总

- **REUSE/DIRECT_ADOPTION：8 项**（全部既有 Character 能力 + 现有桌宠）——"不得无理由重写"原则 100% 遵守；
- **BUILD_IN_HOUSE：2 项**（tool 播报、mjs 测试）——均为真实缺口、体量小、零新依赖；
- **NOT_SUPPORTED/DEFERRED/方案化：3 项**——协议边界、P5 备选、B005-R03。
