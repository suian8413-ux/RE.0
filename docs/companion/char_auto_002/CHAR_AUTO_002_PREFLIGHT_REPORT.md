# CHAR_AUTO_002_PREFLIGHT_REPORT.md — Phase 0 现场核查

> RE0-CHAR-AUTO-002 · 2026-11-08 · 全部结论经实测核验

## 1. Git 现场

| 项 | 实测值 |
|---|---|
| main HEAD | `6ee87e2`（= CHAR-AUTO-001 文档终态；代码终态 `17cb4e1` 在其父链） |
| dirty | 仅 `docs/notes/v43_flask.log`（既有，未触碰） |
| worktrees | 8 个；imaging 线已推进至 `af42dcf`（领先 main 8 提交，独立开发线，本阶段零触碰） |
| 本阶段工作区 | 新建 `D:\RE.0_char002`，分支 `feature/char-auto-002`（自 main）——遵守 §12.3 不合并 main |

## 2. 内部资产核验（实读源码，非采信旧报告）

| 资产 | 实测位置 | 状态 |
|---|---|---|
| CharacterRuntime（含 resync） | src/character/integration.py | ✅ 在役（app.py 组合根挂接） |
| ICharacterAdapter 6 方法 | src/character/interfaces.py | ✅ |
| PetJsonlAdapter（P3 通道） | src/character/adapters/pet_channel.py | ✅ 在役（46 项测试） |
| 六态映射/变化检测/keepalive/轮转/单写者 | 同上 | ✅ |
| D5 粘性/聚合 | src/character/manager.py | ✅ |
| B005-R02 账本 | src/agent/v5/confirmation.py | ✅（45 项测试） |
| app.py 装配 | src/server/app.py::_attach_character_runtime | ✅（RE0_COMPANION_* 开关） |

## 3. 桌宠真实运行环境（实测）

| 项 | 实测 |
|---|---|
| 进程 | `dsh-pet-standalone-webm-chat` PID 18400（自 2026-11-05 运行中，用户正在使用） |
| 配置文件 | `%APPDATA%\dsh-pet-standalone-webm-chat\config.json` |
| **`agent_link.custom_agents` 字段** | **实际存在，当前为空数组**——§6.1 配置方案 schema 成立 |
| 官方协议 | MerZlin/dsh-pet-indesktop `docs/AGENT_LINK_PROTOCOL.md` + `pet/agent_link/__init__.py`（本地官方源码克隆，6303 行已核验） |
| 自定义 Agent schema | key `^[a-z0-9][a-z0-9_-]{0,31}$`（≠内置 dsh/claude/cursor/opencode）、name 显示名、最多 8 条、文件不存在静默等待、**写入后需重启桌宠生效**、backfill 跳历史（keepalive 兜底已在 P3 实现） |
| 事件目录 | `%APPDATA%\...\agent-events\`（当前不存在——P3 Writer 首写时自建） |

**真实联动边界裁定**：桌宠是用户正在使用的活动桌面进程；启用联动需写入其 config.json 并重启桌宠——属对用户活动桌面的干预。按计划书第十四章 fallback，本阶段生成**一键启用包**（精确配置片段+写入/重启步骤+12 链路验收清单），真实桌宠运行验收标记 `NEEDS_RUNTIME_VERIFICATION`，不伪造通过。

## 4. 已知缺陷/缺口（§2.2 逐项落点）

| # | 问题 | 本阶段处置 |
|---|---|---|
| 1 | custom_agents schema | ✅ 已实证（见 §3） |
| 2 | re0 能否被识别 | 协议层成立；真实识别 NEEDS_RUNTIME |
| 3 | 状态驱动动画 | 协议成立（六态→动作池）；NEEDS_RUNTIME |
| 4 | 气泡消息 | **协议边界**：桌宠官方 custom_agents 通道无自定义消息字段——气泡为桌宠内置文案（状态驱动）。任意文本气泡需改桌宠源码（超范围）→ 文档化 |
| 5 | UI 凭据流测试不足 | 本阶段补 mjs 自动化测试 |
| 6 | 断线恢复 | P3 keepalive/resync 已实现；补真实验收手册 |
| 7 | tool 播报未启用 | **本阶段实现**（结构化 tool 事件） |
| 8 | B005-R03 V4 confirm 直通 | 本阶段调查+迁移方案（§8.4） |
| 9 | 运行路径/进程管理 | 联动为文件通道，无进程耦合；启停顺序文档化 |

## 5. 外部调研方向与实施顺序

调研方向 A-E（见计划书第三章）→ 8 份 research 文档 → 决策矩阵 → POC → 选型。
实施顺序：tool 播报（P2）→ mjs 凭据测试（P5§9.3）→ B005-R03 方案（P4）→ 性能基线（P6）→ 启用包与验收手册（P5§9.1）。
