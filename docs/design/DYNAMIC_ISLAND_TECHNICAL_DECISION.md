# DYNAMIC_ISLAND_TECHNICAL_DECISION · 灵动岛技术选型决策

> RE0-DYNAMIC-ISLAND-RESEARCH-AND-IMPLEMENTATION-001 · Phase 2
> 输入：《DYNAMIC_ISLAND_MATURE_SOLUTIONS_RESEARCH.md》（20 候选）《DYNAMIC_ISLAND_INTERNAL_ASSET_AUDIT.md》（内部源码审计）

## 1. 最终技术组合（全部零新增依赖）

| 层 | 选择 | 来源 | 理由 |
|---|---|---|---|
| 状态机 | **原生 JS 单例 reducer**（集中 isState/actions） | vapiblocks useReducer 范式 + Apple DI 活动仲裁 | 无框架可用的集中式状态机；岛为单实例，reducer 足够 |
| 状态映射 | **纯函数适配器** `mapCharacterSnapshotToIslandState()` | 内部审计 §4 映射表 | 唯一真实来源 = /api/v5/character；不生成状态 |
| 数据通道 | **复用 `subscribeCharacter` 共享轮询**（2s，多订阅者） | RE.0 既有 | 零重复轮询；天然降级（轮询即通道）；SSE 留给任务详情页 |
| 形变主干 | **CSS 状态尺寸表**（width/height/border-radius 按态过渡，--dur-3/--ease-liquid） + **内容测量自适应展开高**（可选 FLIP fallback） | webdevpuneet 骨架 + @uiness 内容测量思想 | 纯 CSS 三态已被验证可行；无 GL/无重依赖 |
| 弹性物理 | **自研 spring(320/26)**（与 NavPill/morphicons/rail_fx 同参语言） | 内部既有 | 单一物理体系；零新依赖 |
| 内容过渡 | **WAAPI/crossfade**（旧内容淡出 150ms + 新内容淡入） | AnimatePresence 思想原生复刻 | 无需库 |
| 图标/状态点 | **CSS 点阵/描边动画 + Morphicons（确认按钮等复用）** | 内部 | 不引 Lottie/Rive |
| 命令式 API | **`island.set(patch) / island.expand() / island.collapse()`** | @uiness/island 思想 | 供 shell/未来扩展调用；测试友好 |
| 可访问性 | 键盘 Tab/Enter/Esc、ARIA（role=status, aria-live=polite）、reduced-motion 全降级、状态不只靠颜色（文字+图标） | Apple HIG + B+C 既有守卫 | 任务书 §8.3 全覆盖 |

## 2. 放弃的技术与理由

| 放弃 | 理由 |
|---|---|
| Motion (vanilla 3.2KB) | 自研 spring 已同构覆盖；避免双物理体系与模块加载管理 |
| GSAP / Anime.js | 体积/原则；岛动效复杂度不需要时间线引擎 |
| React 生态组件（SmoothUI/Cult UI/@uiness/assistant-ui/agentle-ui） | RE.0 原生 SPA 禁 React；仅移植思想（已在上表标注） |
| Lottie/Rive/Lordicon | 体积/运行时成本/医疗语义图标覆盖不足 |
| SSE 直连岛 | 轮询快照已含全局态；SSE 属任务详情粒度，双通道增加重连/去重复杂度 |
| 后端新增"岛专用端点" | 现有 /api/v5/character 足够——禁止为岛改后端 |

## 3. 架构（正式实现蓝图）

```
Agent Runtime / TaskStore（唯一事实源，不修改）
        │ 既有
/api/v5/character（snapshot + events[80] + phase_hint）
        │ 既有 subscribeCharacter 共享轮询（2s）
+----------------------------------------------+
│ agent_island.js（新增，单文件模块 ~400 行）      │
│  1) adapter: mapSnapshotToIsland() 纯函数      │
│  2) reducer: 集中态 {phase, expanded, task…}   │
│  3) island API: set/expand/collapse/destroy    │
│  4) DOM: 单容器三态尺寸表 + 内容区渲染           │
│  5) 生命周期: 单RAF/hidden暂停/reduced-motion/  │
│     pointer守卫/destroy（复用 rail_fx 模式）     │
+----------------------------------------------+
        │ 最小接入
shell.js mountShell()：island.mount()（1 行）+ island.css（新增文件）
```

- 新增文件：`src/ui/v5/js/agent_island.js`、`src/ui/v5/css/island.css`
- 触碰现有文件：`shell.js`（+2 行 import/挂载）、`index.html` 及各页面（无需——岛由 shell 动态插入 DOM）
- 快捷操作：展开卡「查看任务」跳 Agent Workspace（锚到 character 页会话）；「确认」复用既有确认流入口；不显示 token

## 4. 运行成本与风险

| 项 | 评估 |
|---|---|
| 体积 | +~14KB（js+css，未 gzip） |
| 运行时 | 空闲态零 RAF（纯 CSS 呼吸）；活动态单 RAF（进度/流光）；hidden 暂停 |
| Three.js 共存 | 岛在顶栏 DOM 层，viewer 页自动简化（reduced 内容模式） |
| 重复订阅 | 共享轮询单通道；岛卸载 unsubscribe |
| 回退 | `git revert` 单提交；岛挂载可特性开关（`RE0_ISLAND=0` 环境读入?——用 localStorage 开关 `re0.island.off`） |
| 风险 | 顶栏中央与现有页面标题可能重叠 → 岛置于 topbar 右侧区（避开标题/按钮），实施时以真实布局校准 |
| 扩展 | reducer 活动队列已支持多活动（Apple DI 仲裁），当前单活动实现，多任务并发留接口 |

## 5. 选型自检（任务书 §4 前置条件）

- ✅ 基于外部调研（20 候选核验）与内部源码审计（真实端点/词表）
- ✅ 优先复用（轮询/token/spring/Morphicons/守卫模式 100% 内部）
- ✅ 零新依赖、零 React、零构建链、零后端改动
- ✅ 回退方案明确（单提交 revert + localStorage 开关）
- ✅ 满足进入 Phase 3（原型）条件
