# CHARACTER_TECHNOLOGY_LANDSCAPE.md — 桌面角色技术全景

> RE0-CHAR-AUTO-002 Phase 1 · 调研日期 2026-11-08 · 方向 A-E 总览（细节见各专项文档）

## 1. 核心结论（先内部后外部原则的验证结果）

**RE.0 已选定的桌宠载体（MerZlin/dsh-pet-indesktop，MIT）覆盖了本计划全部展示层需求**：
自定义 Agent 官方协议、六态动作池（106 段含工作状态类）、状态气泡（内置文案）、
多实例、托盘、开机自启、点击/拖拽交互、鼠标穿透、全屏避让。
**不需要引入第二个桌宠框架，不需要新动画引擎，不需要更换通信方式。**

外部方案的真实价值定位：
- Live2D/Cubism 生态 → **未来 P5 原创角色的备选渲染路线**（许可与模型成本已核，见许可证审计），非本阶段；
- Open-LLM-VTuber → 架构参考（Python 后端 + Web/桌面前端 + 角色渲染分离），其"渲染端与 Agent 端解耦"与 RE.0 Character System 同构；
- VPet/Shimeji/eSheep → 娱乐向桌宠，无 Agent 事件协议，接入需自建桥接且（VPet）许可证不相容。

## 2. 方向索引

| 方向 | 文档 | 结论摘要 |
|---|---|---|
| A 桌宠框架 | DESKTOP_PET_PRODUCT_RESEARCH.md | 现有桌宠 DIRECT_ADOPTION；候选 4 个对比 |
| B Agent 联动 | AGENT_DESKTOP_INTEGRATION_RESEARCH.md | 桌宠内置 agent_link 协议为正道；外部项目作架构参考 |
| C IPC | IPC_TECHNOLOGY_COMPARISON.md | 维持 JSONL（官方协议/零耦合）；Named Pipe 更快但需改桌宠侧，拒绝 |
| D 动画表情 | ANIMATION_SYSTEM_RESEARCH.md | 桌宠动作池即状态驱动动画；Live2D 备选路线评估 |
| E 生命周期 | （并入 A/B/C 各文档 + 实现报告） | RE.0 侧能力完备；桌宠侧 dead-writer 为对上游的功能建议 |
| 许可证 | DEPENDENCY_LICENSE_AUDIT.md | 全部新增依赖 = 0；Vet GPL-3 不可引入；Live2D 阈值模式登记 |

## 3. 决策总表（详见 REUSE_AND_BUILD_DECISION_MATRIX.md）

| 功能 | 决策 |
|---|---|
| 桌宠载体/动画/气泡 | **DIRECT_ADOPTION**（现有桌宠既有能力） |
| Agent→桌宠事件通道 | **REUSE**（CHAR-AUTO-001 P3 JSONL Writer，官方协议） |
| Agent 注册/生命周期/resync | **REUSE**（CharacterRuntime） |
| tool 播报（工作过程） | **BUILD_IN_HOUSE**（唯一真实缺口：状态机 tool 字段结构化，约 30 行） |
| 任意文本气泡 | **NOT_SUPPORTED（协议边界）**——桌宠官方通道无消息字段，文档化 |
| B005-R03 V4 确认直通 | **迁移方案文档化**（V4 UI 冻结约束下不做破坏性修改） |
| Live2D 原创角色渲染 | **DEFERRED（P5 备选）** |

## 4. 调研来源

- 联网检索（2026-11-08）：eSheep/shimeji/OpenPets/Live2D SDK 许可/Open-LLM-VTuber/VPet（GPL-3）/IPC 性能对比——各专项文档附来源链接。
- 本地官方源码核验：MerZlin/dsh-pet-indesktop 克隆（pet/agent_link/__init__.py 6303 行、协议文档、config schema）——**POC 级证据**（非仅 README）。
