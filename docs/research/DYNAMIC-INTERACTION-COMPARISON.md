# RE0-DYNAMIC-INTERACTION-COMPARISON-001 · 候选项目对比表

> 配套《DYNAMIC-INTERACTION-LIBRARY-RESEARCH.md》。许可列含义：✅=可直接采纳（MIT 类）、⚠️=有限制（Commons Clause / Custom / 未核实）、❌=不可直接采纳。

## 一、综合动态 UI 库总表

| 项目 | 技术栈 | 动效依赖 | 规模 | 许可证 | 维护 | 代表效果 | 原生 JS 可复刻度 | RE.0 适配难度 | 推荐等级 | 技术分级 |
|---|---|---|---|---|---|---|---|---|---|---|
| React Bits | React（JS/TS×CSS/TW 四变体） | GSAP/Motion/OGL 部分 | 216 | ⚠️ MIT+Commons Clause（禁转售组件） | 活跃 | Magnet Lines、Pixel Trail、Radar、Count Up | ★★★★☆（CSS 变体近直译） | 中 | 设计参考 + 少量移植 | A（重写）/C（复用） |
| Magic UI | React+TS+Tailwind | Motion | 150+ | ✅ MIT | 活跃（23.1k★） | Magnetic、Border Beam、Animated Beam、Number Ticker、Orbiting | ★★★★☆ | 低-中 | 交互模式目录首选 | A/C |
| Motion Primitives | React+Tailwind | Motion | ~30 | ✅ MIT（仓库核实） | 活跃 | Text Reveal、stagger 编排 | ★★★★☆ | 低 | 编排范式 | A |
| Animate UI | React | Motion + Radix/Base UI | primitives+components+icons | ✅ MIT（仓库核实） | 活跃 | 无头组件+动效一体（Accordion/Dialog/Drawer） | ★★★☆☆ | 中 | 分层思想 | A |
| Aceternity UI | Next.js+Tailwind | Motion/WebGL | 200+ | ⚠️ CUSTOM（组件免费层+付费模板） | 活跃 | Liquid Glass、Morphing Hero、着色器背景 | ★★☆☆☆ | 中-高 | 仅 Liquid Glass 思路 | A（单点）/C |
| Hover.dev | React+Tailwind | Motion | 分类极全 | ⚠️ `[未核实]` | 活跃 | Dock、Wet Paint Button、Kanban、3D | ★★★☆☆ | 中 | 模式目录 | A（参照） |
| Cult UI | React+shadcn | Motion | 154 | ✅ MIT | 活跃（6.9k★） | **Dynamic Island**、**Fluted Glass**、Globe | ★★★★☆ | 低 | Agent 状态岛方案来源 | A/C |
| Eldora UI | React+TS+Tailwind | Motion | 150+ | ⚠️ `[未核实]` | 活跃（2.0k★，BETA） | OTP 动效、Testimonials | ★★★☆☆ | 中 | 参照 | A（参照） |
| Inspira UI | **Vue/Nuxt**+Tailwind | Motion | 150+ | ⚠️ `[未核实]` | 活跃（4.9k★） | Morphing Tabs、Progressive Blur | ★★★☆☆ | 中 | 仅两单点 | A（单点） |
| NudaUI | 模式目录 | — | 600+ 模式 | ⚠️ `[未核实]` | 未知 | Buttons-Magnetic/Liquid/Border Beam、Indicators-Status rings/Typing presence、Sidebars & Docks、AI-Chat UI-Streaming dots | ★★★★★（命名法+分类法） | 低 | 模式百科与命名法来源 | A |
| Motion (引擎) | **vanilla JS**+React/Vue | 自身 | — | ✅ MIT | 极活跃（19h 前发版） | spring/手势/layout/scroll/**three 集成**；mini 3.2KB | 原生 | 低 | **B 级依赖首选** | B |
| GSAP (引擎) | vanilla JS | 自身 | — | ✅ 全插件免费（Webflow） | 活跃 | Flip、MorphSVG、DrawSVG、SplitText、ScrollTrigger；~70KB | 原生 | 中 | 重型场景 | B |

## 二、动态图标库总表

| 项目 | 实现机制 | 规模 | 许可证 | 交互状态切换 | 连续状态动画 | 体积/运行时 | RE.0 结论 | 分级 |
|---|---|---|---|---|---|---|---|---|
| **Morphicons（已集成）** | SVG 路径重采样形变 + spring + WC | 自有词表 | 内部资产 | ✓（morphTo） | 弱（需配 CSS） | 0（已内置） | **核心保留** | A |
| Lucide | 静态 SVG 源（形变就绪） | 2051 | ✅ MIT | — | — | 0（tree-shake） | 现行图标源 ✓ | A |
| Phosphor | 静态 SVG ×6 家族（duotone 可做双色动效） | 9072 | ✅ MIT | — | — | 0 | 备选来源 | A |
| Lucide Animated (pqoqubbw) | framer-motion 三态微交互 | ~90+ | ⚠️ 条款有出入 `[DISPUTED]` | ✓ 三态 | — | — | **手绘复刻清单**（菜单↔关闭等） | A（复刻） |
| Lordicon | Lottie + `<lord-icon>` WC | 48100（9700 免费） | ⚠️ 按图标许可 `[SINGLE-SOURCE]` | ✓（states） | ✓ | dotLottie 运行时 | 医疗语义覆盖度低，不引入 | C |
| useAnimations | Lottie 图标集 | ~120 | ⚠️ 访问失败 `[未核实]` | ✓ | ✓ | lottie-web | 不评估 | — |
| LottieFiles/dotLottie | JSON/wasm 动画 | 800k+ 资源 | 播放器 ✅ MIT | 有限 | ✓ | ~250KB / ~80KB | 特殊示意图动画备选 | B/C |
| Rive | 状态机 + wasm | 编辑器产出 | runtime ✅ 开源 | ✓✓（状态机） | ✓ | ~100KB wasm | 范式理想、成本高 | C（观察） |
| SVGator | SaaS 编辑器 → 纯 SVG | — | 免费层+订阅 | 部分 | ✓ | 0（产物为 SVG） | 一次性资产生成工具 | A（产物） |

## 三、动画引擎关键维度对比

| 维度 | CSS/WAAPI/SMIL（原生） | Motion | GSAP | Anime.js v4 | AutoAnimate | Lottie | Rive |
|---|---|---|---|---|---|---|---|
| 新增依赖 | 无 | `motion`（mini 3.2KB） | ~70KB+ | 5.6KB 起模块化 | ~2KB | ~250KB/80KB | ~100KB wasm |
| 物理弹簧 | 近似（cubic-bezier/WAAPI） | ✓✓（原生 spring 模型，带速度） | ✓（插件/手写） | ✓ | ✗ | ✗（预制） | ✓✓（状态机） |
| FLIP/layout | 手写 | ✓ | ✓ Flip 插件 | ✗ | ✓（列表） | ✗ | ✗ |
| SVG 形变 | ✗（需自研采样） | 部分 | ✓ MorphSVG | ✓ | ✗ | 预制 | 编辑器 |
| 线条绘制 | ✓（dashoffset） | ✓ | ✓ DrawSVG | ✓ | ✗ | 预制 | 编辑器 |
| 滚动绑定 | ✓✓ scroll-driven（新版浏览器） | ✓（优先 ScrollTimeline） | ✓ ScrollTrigger | ✓ | ✗ | ✗ | ✗ |
| 手势惯性 | 手写 | ✓✓ | ✓ Draggable+Inertia | ✓ Draggable | ✗ | ✗ | 状态机 |
| Three.js 共存 | ✓（transform 层） | ✓（官方 three 支持） | ✓ | ✓ | ✓ | ✓ | ⚠️ 双上下文 |
| 与现有 SPA 风险 | 无 | 低（按需 lazy） | 中（体积/全局调度） | 低 | 低 | 中（json 资产管理） | 中-高 |
| RE.0 评级 | **A 级主力** | B 级首选 | B 级按需插件 | B 级备选 | B 级可选 | B/C | C 观察 |

## 四、结论速览

1. **A 级可覆盖 90% 需求**：磁吸、Dock、手风琴、灵动岛、边框流光、玻璃、Agent 状态、图表提示均可用现有 token + CSS/WAAPI/Morphicons 实现，零新依赖。
2. **唯一值得认真评估的依赖是 Motion（vanilla 包）**：统一弹簧物理、layout/FLIP、按需 3.2KB。GSAP 仅当需要 Flip/MorphSVG 高级能力时按需引入。
3. **许可红线**：React Bits（Commons Clause）与 Aceternity（Custom）只可"重写实现、不得复制源码再分发"；Magic UI/Cult UI/Phosphor/Lucide/Motion 为 MIT 可放心借鉴与改写。
4. **图标体系维持现状**：Lucide 生成管线 + Morphicons 形变 + CSS 状态动画，不引入 Lottie/Rive/Lordicon。
