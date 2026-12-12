# RE0-GLOBAL-ASSISTANT-VOICE-INTEGRATION-001 · M4 统一集成架构设计

> 原则：**纯适配层整合**。Voice System / Agent / Character / Avatar 四大既有系统零重写，
> 只建立全局助手运行时（Assistant Runtime）把它们接到 SPA 外壳。基于 M0-M3 真实审计。
> 日期：2026-11-15。

## 1. 总体架构

```
┌─ SPA 外壳（shell.js mountShell，跨路由存活）──────────────────────────┐
│  rail / topbar / 灵动岛 / charWidget  …  ★ 全局助手容器（新增，body 直挂）│
└──────────────────────────────────────────────────────────────────┘
                                    │
              ┌─────────────────────┴─────────────────────┐
              │      AssistantRuntime（新增模块，单例）        │
              │  ┌──────────┐ ┌──────────┐ ┌────────────┐  │
              │  │ Assistant │ │ Kujira   │ │ Voice      │  │
              │  │ UI 面板    │ │ Adapter  │ │ Adapter    │  │
              │  └────┬─────┘ └────┬─────┘ └─────┬──────┘  │
              │       │            │             │         │
              │  ┌────┴────────────┴─────────────┴──────┐  │
              │  │ Conversation Adapter（复用             │  │
              │  │ createAgentConsole 工厂，非新实现）      │  │
              │  │ + Event Coordinator（状态协调）        │  │
              │  └──────────────────────────────────────┘  │
              └────────────────────────────────────────────┘
        │                     │                        │
        ▼                     ▼                        ▼
  POST /api/v5/chat      voicePlayer 单例         iframe(8797,
  （既有 4B Agent，       （既有 Voice System       embed=1 纯角色
   avatar/voice 钩子       前端面；不复制队列）        Leader/Standby
   内建）                                            画布）
```

## 2. 各适配器职责与依赖（任务书 M4 职责表落实）

| 模块 | 职责 | 依赖（全部既有资产） | 新增代码 |
|---|---|---|---|
| Assistant UI | 悬浮容器（chip⇄面板）、展开/收起/隐藏/恢复、尺寸、键盘、定位 | island 模式（单例守卫/动态 CSS/kill switch）、liquid 令牌 | `js/assistant/assistant_runtime.js` + `css/assistant_panel.css` |
| Conversation Adapter | 真实对话/历史/计划卡/授权/附件/任务轮询 | `createAgentConsole`（agent_console.js:24 工厂，root 无关） | 零（直接复用） |
| Voice Adapter | 播报、打断、状态展示、偏好 | `voicePlayer` 单例（voice_player.js:341 对外接口） | 零复制：init/attachBar/stop/state 调用 |
| Kujira Adapter | 角色渲染、口型、健康自愈、回正 | 8797 渲染器（embed=1 iframe）+ Leader/Standby 协议 + `POST /api/v5/character/avatar/reset` | 零（iframe + 探活） |
| Context Adapter | 当前页面名注入对话上下文、任务播报 | `body[data-page]`、console onTask | 面板内小函数 |
| Event Coordinator | 播放状态→角色 speaking、打断→interrupted、页面切换→重挂所有权 | voicePlayer.state() 轮询、`re0:page-mounted` 事件（新增 2 行 router 派发） | runtime 内协调函数 |

## 3. 关键决策（含理由）

### D1 会话策略：助手复用 `v5_session_re0`（与 character.html 对话台同一会话）
- 统一对话历史（任务书 M5）：助手与角色页对话台共享同一 session，互见历史；
- **消除 voicePlayer 所有权竞合**：character_page.js:296 `voicePlayer.init({getSessionId: () => agent.sessionId})`
  与助手 init 的 sid 完全一致 ⇒ 谁后 init 轮询的都是同一会话，无抢占语义差异；
- avatar 双钩子（notify_chat_input/answered）对两条入口等价触发。

### D2 voicePlayer 所有权：外壳级持有 + 页面切换后重申
- character_page.js:299/settings.html:239 在页面清理时 `voicePlayer.dispose()`（既有行为，不修改）；
- 助手在 shell 挂载时 init，并在每次路由导航完成后（router 派发 `re0:page-mounted` 事件，
  router.js +2 行纯增量）重新 `init({getSessionId: () => 助手sid})` —— init 幂等（voice_player.js:320-330）；
- 同会话决策（D1）使重申成为无操作语义恢复而非抢占。

### D3 口型同步：零新增链路（审计 §8 已全线打通）
- `voice/mouth → ampStart → 渲染器静默 RMS → mouthOpen → BroadcastChannel 快照 → 全部画布`；
- 助手 iframe 参与 Leader/Standby 选举：无 avatar.html 时助手画布自动成为 Leader 消费口型命令，
  多画布时 Standby 跟随快照 —— **这是既有协议的能力，不是新代码**；
- 打断：`voicePlayer.stop()` → 服务端 `mouth_stop → ampStop`（既有三联动）。

### D4 角色状态机：只补一个"接口缺口"，不重写
- thinking/responding 覆盖层已由 chat API 内建钩子驱动（v5_agent_api.py:407/470）；
- **缺口**：前端无法上报 speaking 状态（voice 播放中）。补法（最小增量）：
  - `src/character/avatar/integration.py` 新增导出函数 `avatar_state_override(state)`（沿用文件内
    notify_chat_answered 同款模式，OVERRIDE_SET 白名单校验，永不抛异常）；
  - `src/server/app.py` 新增 `POST /api/v5/character/avatar/state`（沿用 reset/switch 路由同款
    try/except 静默降级模式，~10 行）；
  - 助手 Event Coordinator 在 `voicePlayer.state()==playing` 时上报 speaking（播放中每 15s 重申，
    覆盖层新鲜期自动回落——composer 既有机制）。
- listening 不上报（聚焦抖动无意义，idle 期间角色自然微动作）。

### D5 全局容器挂载点：shell.js `mountAgentIsland()` 调用点旁（395-399）
- 外壳单次挂载跨路由存活（shell.js:281-284 守卫）；router 只替换 `main`；
- 模板照抄灵动岛 `mountAgentIsland`：`window.__re0Assistant` 单例守卫 + 动态注入 CSS +
  `document.body.appendChild` + localStorage kill switch（`re0.assistant.off` 先例）；
- **绝不放进 pages/*.html 的 main**（router.js:44-47 旧文档安全带会剥离）。

### D6 z-index 与视觉契约
- 面板 950（charWidget 990 之下、内容 900 之上；modal 1100 / toast 1300 仍覆盖面板）；
- 紧凑态（chip）**零 backdrop-filter**；展开态才 blur；`contain: layout paint`；
- `body[data-page="viewer"]` 免 blur（island.css:196 WebGL 先例）；
- 全部用 tokens.css 令牌，零第二套配色；`prefers-reduced-motion` 全关动效。

### D7 定位与尺寸
- 默认右下（bottom-right；charWidget 左下、灵动岛右上，三者互不遮挡）；
- 尺寸两档（S 340×520 / M 400×600）+ 记忆于 localStorage；
- viewer 页可一键隐藏（chip 保留）。

### D8 门户页（index.html）不挂
- 门户页无外壳（不调 mountShell），不属于"主要业务页面"；助手覆盖全部 pages/*.html 业务页。

## 4. 改动清单（所有权边界）

### 新增（本任务所有权）
| 文件 | 内容 |
|---|---|
| `src/ui/v5/js/assistant/assistant_runtime.js` | 助手运行时（面板/适配器/协调器） |
| `src/ui/v5/css/assistant_panel.css` | 面板样式（液态玻璃契约） |
| `tests/test_assistant_api.py` | 新路由契约测试（如 D4 落地） |
| `docs/architecture/RE0-GLOBAL-ASSISTANT-*.md` | 审计/设计/最终报告 |

### 增量补丁（既有文件，纯追加）
| 文件 | 改动 | 规模 |
|---|---|---|
| `src/ui/v5/js/shell.js` | mountShell 内 +1 导入 +1 调用（try/catch 包裹，失败不影响外壳） | ~4 行 |
| `src/ui/v5/js/router.js` | navigate 完成后派发 `re0:page-mounted` 事件 | ~2 行 |
| `src/character/avatar/integration.py` | +`avatar_state_override` 导出函数 | ~15 行 |
| `src/server/app.py` | +1 条 state 路由（沿用同款降级模式） | ~10 行 |

### 明确不动（其他线未提交资产 / 生产资产）
- `src/voice/**`（Voice System 全部）
- `src/character/avatar/{adapter,brain,protocol,composer,bridge_map,transport,speech,...}.py`（协议与桥）
- `src/character/{manager,interfaces,models,state_mapper}.py`（状态机）
- `src/agent/**`（Agent Runtime 与 4B Brain）
- `src/ui/v5/js/{agent_console,voice_player,character_client,agent_island}.js`（复用不修改）
- `character.html / character_page.js / settings.html`（KUJIRA-001 线未提交成果）
- 灵动岛实现（`agent_island.js / island.css`，保护规则：不提前重构）

## 5. 生命周期与状态机

**助手生命周期**：shell 挂载 → 创建容器+iframe（角色初始化一次）→ 各页导航不销毁 →
`re0:page-mounted` 时重申 voicePlayer 所有权 + 注入页面上下文 → 面板关闭仅收起（iframe 保活）→
隐藏模式仅 chip 隐藏（角色画布保活可选）。

**助手角色状态**（区分来源，全部真实）：
| 状态 | 来源 | 触发 |
|---|---|---|
| idle | 默认 | 无事件 |
| thinking | 服务端钩子（既有） | notify_chat_input |
| responding | 服务端钩子（既有） | notify_chat_answered（20s 回落） |
| speaking | 助手协调器（新增） | voicePlayer.state()==playing |
| executing / waiting_confirmation / success / error | 任务事件（既有状态机） | CharacterManager 消费 TaskService 事件 |

**任务播报（M9）**：面板 console 已有计划卡/任务结果卡/授权条（复用）；主动播报增量：
订阅 `/api/v5/character` 快照（subscribeCharacter 共享轮询）→ 检出 WAITING_CONFIRMATION/终态
迁移 → 面板内文字提示；voice 仅在「auto_read 开 ∧ 无播放中 ∧ 距上次播报 ≥60s ∧ 状态为
等待确认或错误」时以助手会话 `voicePlayer.speak()` 播报一句（天然复用打断与队列）。

## 6. 降级矩阵

| 依赖 | 不可用时行为 |
|---|---|
| Provider :8020 | voicePlayer 轮询降频 15s（既有），文字对话不受影响 |
| 渲染器 :8797 | iframe 显示兜底 glyph，口型静默降级（既有 mouth_segment ok:false） |
| 4B Brain :8010 | chat 走确定性直答（brain.enabled() 既有降级） |
| 语音被禁 | RE0_VOICE_DISABLE 路由静默（既有） |
| localStorage 异常 | try/catch 内存态（先例齐备） |

## 7. 验收映射（M10 十八步测试对应）

任务书 M10 全部 18 步均可由真实链路覆盖；Mock 仅用于离线契约单测（tests/），
E2E 一律真服务（Flask 新端口 + Provider 8020 + 渲染器 8797 + Brain 8010）。
