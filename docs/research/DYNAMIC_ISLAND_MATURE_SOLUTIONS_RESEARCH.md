# DYNAMIC_ISLAND_MATURE_SOLUTIONS_RESEARCH · 外部成熟方案调研报告

> RE0-DYNAMIC-ISLAND-RESEARCH-AND-IMPLEMENTATION-001 · Phase 0
> 方法：官网/GitHub/npm 直接访问 + 交叉搜索核验（2026-11-13）。上轮 RE0-DYNAMIC-INTERACTION-LIBRARY-RESEARCH 已核验的 15 项动画/UI 资产在本报告复用其证据，不重复访问。
> 诚实声明：`@codesweep-ai/ui`、`Motionary`、`AnimateKit UI` 三项搜索未命中真实项目，按"未能核实存在"登记；`useAnimations` 上轮访问失败。**未运行任何候选的本地 Demo**（沙箱限制），交互机制判定基于官方文档/源码仓库/README 三方一致。

## 0. 成熟度分级定义

- **S**：生产级成熟方案，稳定使用案例 + 可靠维护
- **A**：活跃开源项目，可直接复用或移植
- **B**：有价值的实验项目，借鉴设计思想或部分源码
- **C**：视觉 Demo 层，缺完整工程能力
- **D**：停止维护 / 许可不合适 / 不适用

## 1. A 组 · Dynamic Island 与动态形态交互（专项核验）

### 1.1 Apple Dynamic Island（交互范式参照）
- 来源：Apple 官方产品行为（多活动并存：最低活动常驻 + 限时活动优先、紧凑/expanded/minimal 三态、live activity 生命周期）
- 许可：设计范式无代码可用 | 成熟度：**S（范式级）**
- 核心思想：①单容器多活动队列与优先级仲裁 ②形态连续变形（尺寸/圆角/内容交叉）③紧凑态低信息密度、展开态高信息密度 ④触达即展开、即点即用快捷操作
- 借鉴价值：**状态组织与优先级仲裁模型**（多任务并发时岛内活动切换策略）——直接采纳

### 1.2 SmoothUI · Dynamic Island　★ A 级（移植源码/思想首选）
- 官网：https://smoothui.dev/docs/components/dynamic-island（2026-10-16 更新，~1.7kB）
- 技术栈：React 19 + Motion 12 + Tailwind 4；仓库 github.com/educlopez/smoothui（181 组件，含 Siri Orb、AI Orb Face——AI 状态表情化参考）
- 许可：MIT `[SINGLE-SOURCE]`（仓库 LICENSE 核验待补，官网无商用限制声明）
- 机制：Apple 风格 spring 形变胶囊；"Expandable notification pill for alerts, music players, and status updates"
- 结论：React 依赖 → 不直接引入；**morph 时序/内容交叉/尺寸驱动方式移植思想**

### 1.3 @uiness/island　★ A- 级（命令式 API 设计金矿）
- npm：MIT，v0.2.0，github.com/Matias-Obezzi/uiness，文档 uiness.vercel.app/docs/island15
- 定位："A Dynamic Island for the web. A pill fixed to the top... morphs with a spring to show statuses, live activities, alerts and confirms. **React, zero dependencies, driven by an imperative API like a toast library**"
- 机制：**测量内容尺寸 → spring morph 到内容尺寸**（内容驱动形态，而非硬编码尺寸表）；imperative API（类 toast：show/confirm）
- 结论：**API 形态直接采纳**（RE.0 岛组件采用命令式 island.set(state)/island.expand() 风格）；其"内容测量驱动形变"思想用于展开态自适应高度

### 1.4 vapiblocks Dynamic Island
- 来源：https://www.vapiblocks.com/components/dynamic-island
- 技术栈：React + AnimatePresence + motion + **useReducer 上下文状态机**
- 成熟度：B 级
- 结论：**useReducer 集中状态机 + AnimatePresence 内容交叉**的实现范式可移植为 RE.0 原生 reducer + WAAPI/类切换

### 1.5 webdevpuneet Dynamic Island Snippet　★ B+ 级（纯原生可运行）
- 来源：https://webdevpuneet.com/ui-snippets/dynamic-island/（Free HTML CSS JS Snippet）
- 机制：**单一黑容器三态 morph**：width/height/border-radius 按状态切换（100×30 compact / 190×34 pill / 272×128 expanded）
- 成熟度：B（snippet 级，无状态机/生命周期工程化）
- 结论：**证明三态形变可以零依赖纯 CSS transition 实现**——RE.0 紧凑/胶囊/展开三态的 CSS 主干参照

### 1.6 dynamic-island-js（anaclumos）
- npm：MIT v0.2.1，**Last publish 4 years ago**
- 成熟度：**D 级（停止维护）**——不采用

### 1.7 Fluidkit 家族（名称冲突严重，逐个甄别）
- **@fluidkit/core**：`import "@fluidkit/core/style.css"` 一次性引入 glass/springs/transitions CSS + createDrag/createLayout/createLift/installPress/springs helpers——**vanilla CSS 类 + JS helper 模式**，B+ 级参考（玻璃材质参数体系）；成熟度/许可 `[未核实]`
- **runvendo/fluidkit**：React；LiquidTabs（液态指示器：droplet 惯性滑动、squash、tail re-merge）+ LiquidMetal shader——B 级思想参考；0.0.x 破坏性变更频繁
- **@dilukangelo/fluidkit**：canvas 流体渲染（metaball）——C 级（视觉实验）
- **fluidkit**：React peer deps（motion/react/react-dom）——C 级
- 结论：同名包混乱，**只借鉴思想（液态 indicator 动画细节、玻璃参数），不引入任何包**

### 1.8 dynisland（Rust 桌面级）
- crates.io MIT 0.1.3，github.com/cr3eperall/dynisland——Linux 桌面灵动岛
- 架构：插件化 activity 模块系统
- 成熟度：B（平台不同）——借鉴 **activity 模块化注册**思想

## 2. B 组 · Agent 状态可视化与活动面板

| 项目 | 事实 | 许可 | 成熟度 | 借鉴点 |
|---|---|---|---|---|
| **agentle-ui** | npm MIT v0.6.0（4 个月前），"headless hooks for AI-native presentation"，组件：thought-visualizer / action-card / markdown-stabilizer；0 issues/PR（社区验证弱） | MIT | B | **thought-visualizer（思考可视化）/ action-card（行动卡）** 的信息组织 |
| **@dgesteves/agent-ui-kit** | npm MIT v0.4.3，demo agent-ui-kit-demo.vercel.app | MIT | B | agent UI 组件分类法 |
| **assistant-ui** | github 13k★ MIT，React/ReactNative/Ink chat primitives，极活跃 | MIT | A（但 React） | 会话/线程/工具调用 UI 语义模型 |
| @codesweep-ai/ui | **搜索未命中——未能核实存在** | — | — | 如实登记，不编造 |
| agent_dashboard | 泛称，未定位到唯一权威项目 | — | — | 以 assistant-ui/agentle-ui 替代 |
| NudaUI Indicators | 上轮已核验：Status rings / Signal / Typing presence / Live | — | B | **状态指示器命名法与形态**（岛内紧凑态） |
| Cult UI Dynamic Island | 上轮已核验：MIT，6.9k★，154 组件 | MIT | A | 岛的尺寸 spring 切换实现（React） |
| SmoothUI AI Orb Face / Siri Orb | 2026-11 更新；表情承载 AI 状态（gaze/blink/saccade） | MIT? `[未核实]` | B | 思考态的"生命感"表达参考（RE.0 用 Morphicons/CSS 点阵替代） |

## 3. C 组 · 动画技术（上轮已核验，结论复用）

| 技术 | 许可/体积 | 对岛的适用性 |
|---|---|---|
| **原生 CSS transition（width/height/border-radius 按状态表）** | 0 依赖 | **紧凑↔胶囊↔展开三态主干**（webdevpuneet 证明可行） |
| **JS spring（自研）** | 0 依赖 | RE.0 已有三处同构 spring（NavPill 320/26、morphicons spring-B、rail_fx）——**岛复用同一参数语言，零新依赖** |
| **WAAPI** | 0 依赖 | 内容交叉淡入/进度环描边 |
| Motion（vanilla） | MIT 3.2KB | 备选——评估后不引入（自研 spring 已覆盖，避免双物理体系） |
| GSAP | 免费 ~70KB | 不引入（体积/原则） |
| View Transitions API | 原生 | 页面级转场已有圆幕；岛内不需要 |
| Lottie/dotLottie | MIT ~80-250KB | 不引入 |
| Rive | runtime 开源 ~100KB wasm | 不引入（状态机思想借鉴） |
| FLIP | 手写 | 展开态内容高度自适应（fallback） |

## 4. D 组 · 桌面级交互参照（Apple DI / macOS 通知中心 / 控制中心）

- **常驻与隐藏**：DI 常驻但低存在感（黑色低调胶囊）；RE.0 对应 = 顶栏中央常驻、空闲态最小宽度、无光晕
- **展开收缩**：点击展开/再点收缩/Esc 收缩；展开态信息分组（live activity 卡片）
- **信息密度管理**：紧凑态只显示"活动名 + 关键数值"；展开态显示步骤/工具/最近事件/操作按钮
- **多活动仲裁**：进行中活动 > 等待用户活动（提升为最高优先级，DI 对未读确认会持续提醒）> 已完成活动短暂展示后退出
- **注意力管理**：状态变化用形态/色彩微变，不闪烁、不遮挡内容；等待确认态允许更强提示（脉冲）

## 5. 成熟度总表与推荐组合

| # | 候选 | 许可 | 分级 | 直接使用 | 移植源码 | 借鉴思想 |
|---|---|---|---|---|---|---|
| 1 | Apple Dynamic Island 范式 | — | S | ✗ | ✗ | ✓✓ 状态仲裁/三态/注意力 |
| 2 | SmoothUI Dynamic Island | MIT? | A | ✗(React) | 部分 | ✓✓ morph 时序 |
| 3 | @uiness/island | MIT | A- | ✗(React) | 部分 | ✓✓ 命令式 API+内容测量 |
| 4 | Cult UI Dynamic Island | MIT | A | ✗(React) | 部分 | ✓ 尺寸 spring 切换 |
| 5 | Motion | MIT | S | ✗(不引依赖) | ✗ | ✓（已同构） |
| 6 | webdevpuneet snippet | 自由 | B | ✓(思想+CSS 骨架) | ✓ | ✓✓ 纯 CSS 三态 |
| 7 | vapiblocks DI | — | B | ✗ | ✗ | ✓ reducer 状态机 |
| 8 | @fluidkit/core | 未核实 | B | ✗ | ✗ | ✓ 玻璃参数 |
| 9 | agentle-ui | MIT | B | ✗(React hooks) | ✗ | ✓ thought-visualizer |
| 10 | assistant-ui | MIT | A | ✗(React) | ✗ | ✓ 语义模型 |
| 11 | NudaUI | 未核实 | B | ✗ | ✗ | ✓ 指示器命名 |
| 12 | GSAP | 免费 | A | ✗ | ✗ | ✓（不采用） |
| 13 | Anime.js v4 | MIT | A | ✗ | ✗ | ✓（不采用） |
| 14 | Lottie/dotLottie | MIT | B/C | ✗ | ✗ | ✗ |
| 15 | Rive | 开源 runtime | C | ✗ | ✗ | ✓ 状态机思想 |
| 16 | dynamic-island-js | MIT | D | ✗ | ✗ | ✗（停更 4 年） |
| 17 | dynisland | MIT | B | ✗(Rust) | ✗ | ✓ activity 模块化 |
| 18 | AutoAnimate | MIT | A | ✗ | ✗ | —（岛内列表可选） |
| 19 | Magic UI | MIT | A | ✗ | ✗ | —（上轮结论） |
| 20 | Aceternity Liquid Glass | CUSTOM | C | ✗ | ✗ | ✓ 玻璃配方 |

## 6. 最终推荐组合（Phase 2 正式选型的输入）

**"内部资产为主 + 四方思想融合"组合**：

1. **状态仲裁与三态模型** ← Apple DI 范式 + vapiblocks reducer（映射到 RE.0 state_vocab/PLAN_TO_TASK_V5）
2. **命令式组件 API** ← @uiness/island（`island.set(...) / island.expand() / island.toast` 风格）
3. **形变主干** ← webdevpuneet 纯 CSS 状态尺寸表 + 自研 spring（320/26 与全站统一）+ 内容测量自适应展开高度（@uiness 思想）
4. **信息组织** ← agentle-ui thought-visualizer + NudaUI indicators + assistant-ui 语义（状态/步骤/工具/事件/确认五区）
5. **可访问性与生命周期** ← 复用 B+C rail_fx 既有守卫体系（pointer:fine/reduced-motion/hidden/destroy）

**零新依赖**：全部用 RE.0 现有原生体系（CSS + WAAPI + 自研 spring + Morphicons）实现。

## 7. 未核实/失败清单

- `@codesweep-ai/ui`、`Motionary`、`AnimateKit UI`：搜索未命中，未能核实存在
- `useAnimations`：上轮访问失败
- SmoothUI / @fluidkit/core / agentle-ui 仓库 LICENSE 文件级核验未完成（官网/npm 标注 MIT，标记 `[SINGLE-SOURCE]`）
- 所有候选未运行本地 Demo（沙箱限制）
