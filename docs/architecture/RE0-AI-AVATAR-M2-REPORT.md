# RE0-AI-AVATAR-M2 · 统一角色控制系统报告

- 任务：RE0-AI-AVATAR-SYSTEM-END-TO-END-IMPLEMENTATION-001 · 阶段 M2
- 日期：2026-11-14
- 裁定：**M2 完成**（计划 §6 全部交付项落地；66/66 检查通过，复跑稳定）

---

## 1. 交付物（全部为**纯新增**文件，未修改 src/character 任何既有源码）

```
src/character/avatar/
├── __init__.py                 模块总出口（数据流文档）
├── protocol.py                 ACP v1.0 统一角色协议
├── emotions.py                 情绪引擎（可恢复，与状态正交）
├── scheduler.py                动作调度器（优先级/打断/去重/冷却）
├── composer.py                 Character 状态 + 情绪 + 调度 → ACP
├── manifest.py                 能力描述文件加载/校验/协商查询
├── manifests/
│   └── ruic2d_p01_kujira.json  Kujira 实际能力 + 许可门（training_allowed=false）
├── bridge_map.py               ACP → RuiC-2D 桥命令（唯一知 RuiC-2D 实现的层）
├── adapter.py                  AvatarCharacterAdapter（实现现有 ICharacterAdapter）
├── outbox.py                   线程安全发件箱
└── transport.py                发件箱 → 桥 HTTP 泵（独立线程，组合根启动）
tests/test_avatar_system.py     66 项检查（含实桥集成段）
```

## 2. 架构要点

1. **复用现有 Character 状态机（C3 落实）**：`CharacterManager`（10 态）仍是权威状态源；
   ACP 的 11 态中 responding/speaking/interrupted 作为**对话级覆盖层**（20s 新鲜期，过期回落权威状态——防"角色永远在说话"）。
2. **适配器零 I/O**（interfaces.py 硬性契约落实）：AvatarCharacterAdapter 只做
   事件 → ACP → 桥命令 的纯格式化，投递进线程安全发件箱；HTTP 传输由独立 BridgeTransport 泵承担。
   未来更换渲染引擎 = 换 renderer/transport，适配器协议面不变。
3. **能力协商（计划 §10.3）**：模型/前端请求 manifest 外的动作（如 wave）→
   BridgeRenderer 查 manifest → 相近动作降级（head_tilt→tilt）或丢弃 + 协商日志（M6 审计用）；
   协议层不硬编码任何 Kujira 动作名。
4. **情绪×状态兼容钳制（计划 §6.3）**：error/warning + happy → concerned；
   success + sad → concerned。
5. **命令经济性**：composer 每次状态变化产出完整 ACP，BridgeRenderer 与上次渲染差分，
   只下发变化通道；调度器对重复提交做去重窗（0.8s）+ 冷却（1.2s）双重抑制。

## 3. 测试证据（66 项，两轮全绿）

| 组 | 覆盖 |
| --- | --- |
| 协议（9） | 合法/非法载荷、未知状态/情绪、优先级越界、过期事件、error+happy 钳制、不透明动作名 |
| 情绪（7） | 默认 neutral、非法拒绝、到期自动回落、覆盖、重置 |
| 调度（9） | 接受、去重窗、同优先级 busy、高优先级打断、到期清空、冷却、冷却后恢复、手动清空 |
| manifest（7） | 随包加载、动作/情绪/状态映射、typical_ms、许可门（禁训练/禁商业）、非法结构拒绝 |
| 组装（8） | 状态映射、情绪→表情、钳制、调度优先、覆盖层新鲜/过期、输出恒合法 |
| 适配器（15） | ICharacterAdapter issubclass、能力初始化、合法/非法注入、真实 CharacterManager 事件流（task_started→step_needs_confirmation→task_finished→task_failed）、ACP 直通（合法/非法/过期）、垃圾输入 fuzz 永不抛 |
| 桥映射（4） | 表情+动作翻译、差分去重、能力协商降级 |
| **实桥（6）** | 探活（license 回读）、ACP 经泵真实下发（act hop）、模型播放中、**真实表情 playerSmile=1 回读**、resetAll、传输统计（5 条全成、无降级） |

实桥性能点：act 命令端到端 **9.6ms**（RE.0 Python → 桥 → 页面 → Player），满足计划 M7 目标
（非模型事件链路 P95<150ms）的量级预期。

## 4. 与计划逐条对照（§6）

| 计划要求 | 状态 |
| --- | --- |
| §6.1 角色状态机（11 态，真实事件触发） | ✅ 权威态=现有 CharacterManager；对话覆盖层仅 responding/speaking/interrupted |
| §6.2 状态优先级 + 禁止抖动/循环 | ✅ 调度器 PRIORITY 0-4 + 去重 + 冷却 + busy 拒绝 |
| §6.3 情绪系统（8 种，可恢复，与状态分离） | ✅ EmotionEngine + 兼容钳制 |
| §6.4 动作调度器（10 项能力） | ✅ 优先级/时长/去重/中断/互斥/恢复/冷却/默认待机/无效降级 |
| §6.4 模型不得直发脚本 | ✅ 唯一入口 ACP 校验（validate_acp + manifest 协商） |
| §6.5 角色能力描述文件 | ✅ character_manifest.json（含 license 门） |

## 5. 对 M3 的接口

- 4B 决策的注入点已就绪：`adapter.interact(make_acp(...))`（ACP 直通，带过期/非法拒绝）；
  或便捷入口 `interact({"type":"emotion"/"motion"/"state_override"})`。
- M3 待做：启动 4B 服务（run.py）→ 角色决策提示词/契约（复用 V5 决策契约范式）→
  事件触发（对话生命周期 + phase_hint + CharacterManager 事件）→ 8 场景闭环留证。

## 6. 边界遵守

- 未修改：src/character 既有文件、Agent Runtime、灵动岛、保护文件四件套、RuiC-2D 原始工程。
- 未提交：所有新文件停留在工作区，等待用户审核后按 M5 分支策略提交。
- 许可门已写入 manifest：4B 仅作驱动端；贴图/渲染帧禁训练；禁单独分发。
