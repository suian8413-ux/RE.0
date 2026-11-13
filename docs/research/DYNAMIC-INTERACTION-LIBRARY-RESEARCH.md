# RE0-DYNAMIC-INTERACTION-LIBRARY-RESEARCH-001 · 组件库调研报告

> 任务：RE.0 V5 动态交互组件库广泛调研、交互学习与概念设计（只研究、只设计、不实施）
> 调研执行：2026-11-13　|　方法：直接访问官网 / GitHub 仓库 / 文档页，逐项核验技术栈、许可证、维护状态
> 约束基线：RE.0 为**原生 JavaScript SPA**（HTML+CSS+JS，禁 React 迁移、禁大型构建链）；已集成 Morphicons Web Component

---

## 0. 调研方法与核验声明

- **访问方式**：WebFetch 直接抓取官网首页/文档页，WebSearch 交叉核验许可证与维护状态。未运行各项目本地 Demo（沙箱限制），交互机制从官方文档、源码仓库与 Demo 页源码分析得出——此项限制已在每张卡片标注。
- **许可证核验**：凡下表标注 `MIT` / `MIT+CommonsClause` / `CUSTOM` 的，均有对应来源链接；标注 `[未核实]` 的表示官网/仓库未明示或访问失败，**不得据其做商用决策**。
- **维护状态**：以官网 changelog / npm last publish / GitHub 星标与 issue 活跃度为线索，均标注 `[CONFIRMED]`（双源）或 `[SINGLE-SOURCE]`。
- **访问失败项**：useAnimations（useanimations.lusaxweb.com 抓取返回空）——未核实其许可与现状，如实登记。

### 已有资产基线（本地审计，见 §5）

RE.0 现状已具备：Morphicons Web Component（SVG 路径采样形变 + spring 物理 smooth/snappy/bouncy + canvas/mask adapter + 失败降级静态 SVG）、NavPillController 弹簧选中胶囊、页面圆幕转场协议（page_transition.js）、统一 Motion Token（tokens.css `--dur-1~5`/`--ease`/spring easing）。**任何新方案必须叠加在这套体系上，不得替换。**

---

## 1. A 组 · 综合动态 UI 组件（12 项）

### 1.1 React Bits　★ 推荐指数 A（设计参考 + 少量原生移植）

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://reactbits.dev / https://github.com/DavidHDev/react-bits |
| 许可证 | **MIT + Commons Clause**（可商用、可改造自用；不得转售/再分发组件本身）`[CONFIRMED]`（官网 Introduction 页明示） |
| 技术栈 | React；每组件提供 JS/TS × CSS/Tailwind 四种变体；部分组件依赖 GSAP / Motion / OGL(Three.js 封装) |
| 规模/维护 | 216 个动效组件与背景；活跃维护 `[CONFIRMED]` |
| 代表性效果 | Magnet Lines（磁吸网格）、Pixel Trail、Blob Cursor、Radar、GradientWaves、Count Up、Spotlight Card |
| 实现机制 | Canvas 2D / OGL(WebGL) 背景类占多数；文本与微交互类大量为 CSS+JS 小工具 |
| RE.0 适配难度 | 中——组件本体不可直接用（React），但**交互模式可 1:1 原生重写**：其 CSS 变体代码几乎可直接移植 |
| 风险 | Commons Clause 禁止再分发组件源码——移植重写时需重写实现而非复制源码；OGL/WebGL 背景与医学工作站气质不符，不推荐 |
| 分级 | **A 级（重写交互模式）/ C 级（直接复用组件）** |

### 1.2 Magic UI　★ 推荐指数 B（交互模式目录价值最高）

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://magicui.design / https://github.com/magicuidesign/magicui（23.1k stars） |
| 许可证 | **MIT**（组件库本体；Pro 模板付费 $199）`[CONFIRMED]`（官网 FAQ 明示 "MIT licensed, no attribution required"） |
| 技术栈 | React + TypeScript + Tailwind CSS + **Motion**；shadcn/ui 伴侣库，CLI 安装 |
| 规模/维护 | 150+ 组件；活跃 `[CONFIRMED]` |
| 代表性效果 | Border Beam（边框流光）、Animated Beam（节点连线）、Magnetic（磁吸包裹器）、Marquee、Dot Pattern/Flickering Grid 背景、Number Ticker、Orbiting Circles |
| 实现机制 | 高度依赖 framer-motion 的 spring/layout 动画；Border Beam 类为 CSS conic-gradient + offset-path 的 React 封装——**这类几乎全部可纯 CSS 复刻** |
| RE.0 适配难度 | 低-中——其动效原理文档化程度高，磁吸/边框流光/轨道环均有明确 CSS 实现 |
| 分级 | **A 级（多数效果的 CSS/JS 复刻）/ C 级（直接复用）** |

### 1.3 Motion Primitives　★ 推荐指数 B

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://motion-primitives.com / https://github.com/ibelick/motion-primitives |
| 许可证 | MIT（仓库 LICENSE）`[SINGLE-SOURCE]`（官网首页未标注，仓库核实） |
| 技术栈 | React + Tailwind + **Motion (framer-motion)** |
| 代表性效果 | Text Reveal 按词滚入、Fade In 分组 stagger、数卡、按钮弹性按压 |
| 实现机制 | 典型 "stagger + spring" 组合；动效编排模式（父容器 staggerChildren → 子项依次进入）是可复用的编排范式 |
| RE.0 适配难度 | 低——stagger 编排可用 CSS `animation-delay` 或 WAAPI 完整复刻 |
| 分级 | **A 级（编排范式移植）** |

### 1.4 Animate UI　★ 推荐指数 B

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://animate-ui.com / https://github.com/imskyleen/animate-ui |
| 许可证 | MIT（仓库）`[SINGLE-SOURCE]` |
| 技术栈 | React；三线结构 **Primitives（Radix/Base UI/React Aria 的动画版）+ Components + Icons** |
| 代表性效果 | 带完整可访问性的 Animated Accordion / Dialog / Drawer / Dropdown Menu / Tabs——**交互语义 + 动效一体**是其最大特色 |
| 实现机制 | 在 Radix 等无头组件外包装 motion 进出场（AnimatePresence 模式） |
| RE.0 适配难度 | 中——RE.0 无 Radix，但"无头组件 + 动效层"的分层思想可直接借鉴：现有面板/抽屉补齐进出场 token |
| 分级 | **A 级（分层思想 + 进出场规范移植）** |

### 1.5 Aceternity UI　★ 推荐指数 C（视觉激进，个别效果值得借鉴）

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://ui.aceternity.com / https://github.com/aceternity/ui |
| 许可证 | **CUSTOM**（免费组件层可复制使用；Pro 模板付费；禁止转售）`[CONFIRMED]`（官网 pricing） |
| 技术栈 | Next.js + Tailwind + Motion；部分组件含 WebGL/着色器 |
| 规模/维护 | 200+ 组件/blocks/模板；活跃 `[CONFIRMED]` |
| 代表性效果 | **Liquid Glass**（官方同名组件！）、Morphing Hero、Background Cubes Grid、Ribbon Gradient Shader |
| RE.0 适配难度 | 中-高——多数组件视觉浓度过高，与医学工作站"清晰稳定"原则冲突；Liquid Glass 组件的**边缘高光 + 折射实现思路**值得研究（backdrop-filter + 内描边渐变 + 位移贴图思路） |
| 分级 | **A 级（Liquid Glass 思路重写）/ C 级（其余）** |

### 1.6 Hover.dev　★ 推荐指数 B

| 维度 | 内容 |
|---|---|
| 官网 | https://www.hover.dev |
| 许可证 | `[未核实]`（官网未在首页明示组件许可；复制粘贴模式） |
| 技术栈 | React + TailwindCSS + Motion；30,000+ 用户（自述） |
| 代表性效果 | 分类极全：Navbars & Menus、Dock、Wet Paint Button、Kanban Boards、3D、Loaders、Toggles |
| RE.0 适配难度 | 中——组件分类目录是很好的"交互模式目录"参照；实现细节需逐个看源码（复制粘贴模式未公开统一仓库结构） |
| 分级 | **A 级（模式参照）** |

### 1.7 Cult UI　★ 推荐指数 B+（Dynamic Island / Fluted Glass 直击需求）

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://www.cult-ui.com / https://github.com/nolly-studio/cult-ui（6.9k stars） |
| 许可证 | **MIT**（官网明示 "Free and MIT licensed"）`[CONFIRMED]` |
| 技术栈 | React + shadcn + Motion |
| 规模/维护 | 154 组件（含 58 新增）；活跃 `[CONFIRMED]` |
| 代表性效果 | **Dynamic Island**（灵动岛——直接对应 RE.0 Agent 状态常驻胶囊需求！）、**Fluted Glass**（条纹玻璃）、Globe、Kanban board、Mac Screen |
| 实现机制 | Dynamic Island：尺寸/内容 spring 切换容器（width/height 自动动画 + AnimatePresence 内容切换）——可用 CSS grid-template 过渡或 WAAPI height/spring 复刻 |
| 分级 | **A 级（Dynamic Island 模式）/ C 级（直接复用）** |

### 1.8 Eldora UI　★ 推荐指数 B-（Magic UI 同源变体）

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://www.eldoraui.site / https://github.com/karthikmudunuri/eldoraui（2.0k stars，BETA） |
| 许可证 | `[未核实]`（官网未明示；shadcn registry 模式，同类项目惯例 MIT，但不得据此商用） |
| 技术栈 | React + TS + Tailwind + Motion；150+ 组件 |
| 代表性效果 | Animated Frameworks 卡片、Fancy Testimonials Slider、Clerk OTP 输入动效 |
| 分级 | **A 级（模式参照）** |

### 1.9 Inspira UI　★ 推荐指数 C（Vue 生态，仅模式参考）

| 维度 | 内容 |
|---|---|
| 官网 | https://inspira-ui.com（Vue & Nuxt 原生；4.9k stars） |
| 许可证 | `[未核实]`（官网首页未标注） |
| 技术栈 | **Vue/Nuxt** + Tailwind + Motion；150+ 组件 |
| 代表性效果 | Morphing Tabs（形态变化标签页——对 RE.0 二级导航有参考价值）、Flip Words、Progressive Blur（渐进模糊——Liquid Glass 辅助手段） |
| 分级 | **A 级（Morphing Tabs / Progressive Blur 模式）**；React 侧同类效果更丰富，优先级降低 |

### 1.10 NudaUI　★ 推荐指数 B（非组件库，交互模式百科）

| 维度 | 内容 |
|---|---|
| 仓库 | https://github.com/sgomez-dev/NudaUI |
| 许可证 | `[未核实]`（README 未在抓取中明示） |
| 技术栈 | 语义为"动效模式目录"：Loaders 15 / Buttons 15（**Magnetic、Liquid、Border Beam、Swipe-to-confirm、Hold-to-confirm**）/ Micro-interactions 8 / Indicators 11（**Status rings、Signal、Typing presence——直接对应 Agent/系统状态**）/ Command Palette 10 / Sidebars & Docks 10（**Collapse、macOS dock、Hover-reveal、Glass floating**）/ AI-Chat UI 10（**Streaming dots、Thinking shimmer——对应 Agent 状态**）/ Charts 10 等，总量 600+ 模式 |
| 实现机制 | 目录型索引（每个模式指向实现参考） |
| 分级 | **A 级（模式目录与命名法直接采纳）** |

### 1.11 Motion（原 Framer Motion）　★ 引擎推荐指数 A-（B 级依赖首选）

| 维度 | 内容 |
|---|---|
| 官网 / 仓库 | https://motion.dev / https://github.com/motiondivision/motion |
| 许可证 | **MIT** `[CONFIRMED]`（npm license 字段 + 官网） |
| 技术栈 | **支持 vanilla JS（`motion` 包，`animate()`/`spring` 等）**；React/Vue 包装层可选 |
| 体积 | mini `animate` **3.2kb 起**，LazyMotion 按需加载 `[CONFIRMED]`（官网 performance 页） |
| 维护 | 极活跃：14.12.0（2026-11-10，19 小时前发布）`[CONFIRMED]` |
| 核心能力 | 物理弹簧（stiffness/damping/mass，带速度传递）、layout 动画、手势（press/hover/drag 带惯性）、scroll 绑定（优先用浏览器 ScrollTimeline 硬件加速）、**3D：可驱动 Three.js mesh/material/uniform**、exit 动画 |
| RE.0 适配难度 | 低——vanilla 包与现有 SPA 兼容；其弹簧模型与现有 NavPillController/Morphicons spring 同构 |
| 风险 | 与 Three.js 页面共存良好（官方 3D 支持）；需注意与现有 spring 实现统一参数语言，避免两套物理 |
| 分级 | **B 级（唯一值得认真考虑的新依赖）** |

### 1.12 GSAP　★ 引擎推荐指数 B+（能力最强，本任务定位为参照系）

| 维度 | 内容 |
|---|---|
| 官网 | https://gsap.com（现 Webflow 旗下） |
| 许可证 | **2024-09 起全部插件免费**（官网横幅 "GSAP is now free for everyone, thanks to Webflow's support"）`[CONFIRMED]` |
| 核心能力 | ScrollTrigger、**MorphSVG**、DrawSVG（线条绘制）、SplitText、Flip（共享元素转场）、Draggable/Inertia、CustomEase；时间线编排业界最强 |
| 体积 | 核心 ~70KB（gzip 前），插件另计 |
| RE.0 适配难度 | 中——原生 JS 完全兼容；体积与"轻量"原则有张力；MorphSVG 对 SVG 形变能力强于自研采样方案，但 RE.0 已有 Morphicons 形变管线（任务书禁止替换） |
| 分级 | **B 级（若需 Flip 共享元素转场 / DrawSVG 线画，按需引入单插件）** |

---

## 2. B 组 · 导航与菜单交互方向（附真实实例）

| 方向 | 机制 | 已核验的真实实例/来源 | RE.0 适配 |
|---|---|---|---|
| Gooey Navigation | ① SVG filter：`feGaussianBlur` + `feColorMatrix` 对元素进行黏液融合；② CSS trick：子元素 `blur(Npx)` + 父容器 `contrast(20)` | Lucas Bebber 的 SVG Goo 效果 CodePen（getdevdone 博客收录引用）；77cod-ing.github.io/Project28 纯 HTML/CSS/JS 教程 Demo；leroy.africa GSAP 版 | A 级。⚠️ contrast(20) 方案会破坏子元素色彩（需同色导航），SVG filter 方案更可控；`will-change: filter` 有 GPU 成本，医学工作站建议只用于选中指示器而非整条导航 |
| Magnetic Navigation | 鼠标进入热区 → 目标元素按距离向量偏移（`transform: translate(dx*k, dy*k)`）+ 弹簧回位 | Magic UI `<Magnetic>` 包裹器（spring 回位）；React Bits Magnet Lines；NudaUI Buttons-Magnetic | A 级。现有 NavPillController 的弹簧可直接复用做回位物理 |
| Animated Sidebar / 分组展开 | grid-template-rows `0fr→1fr` 过渡或 max-height 步进 + stagger 子项进入 | Animate UI Accordion（Radix 动画版）；Hover.dev Accordions 分类；Tailwind Plus vanilla JS blocks | A 级。`grid-template-rows: 0fr→1fr` 是 2024+ 纯 CSS 手风琴最优解，无 JS 高度测量 |
| Floating / Glass Navigation | backdrop-filter + 内描边高光 + 悬浮投影；鼠标位置 CSS 变量驱动光斑 | codingstella.com Apple Liquid Navigation 教程（纯 HTML/CSS/JS，含 active tab slider + 明暗切换）；Aceternity Liquid Glass 组件 | A 级。RE.0 已有玻璃材质 token |
| Dock Navigation | 图标缩放按鼠标距离衰减（`scale = f(distance)`），兄弟元素联动放大；可选反弹 | macOS dock 教程普遍为原生 JS；NudaUI Sidebars & Docks（macOS dock、FAB dock、Hover-reveal、Glass floating）；Hover.dev | A 级。计算量极小（每帧 ~10 次 transform），与 Three.js 共存安全 |
| Expanding / Collapse Navigation | 宽度过渡 + 文字 opacity 阶梯延迟 | NudaUI Collapse / Hover-reveal / Vertical rail | A 级 |
| Morphing Menu | 汉堡 ↔ 关闭 等图标形态切换 | pqoqubbw/lucide-animated（menu→x 等）；RE.0 Morphicons 已具备该能力 | A 级（已有能力） |
| Sliding Active Indicator | 单一指示元素按目标位置弹簧滑动 | **RE.0 NavPillController 即此类**；Inspira Morphing Tabs | 已实现 ✓ |
| Dynamic Island | 单一胶囊容器弹性改尺寸 + 内容交叉过渡 | Cult UI Dynamic Island 组件（MIT）；NudaUI Indicators | A 级。适合 RE.0 Agent 状态常驻条 |
| Command Palette | ⌘K 面板：模糊搜索 + 分组 + 键盘导航 | **@data-slot/command**（headless vanilla，无框架）；**cmdk-zero**（cmdk 的 vanilla web-component 移植，零依赖）；cmdk-wc（web component）；vanilla-k；Tailwind Plus vanilla blocks | A 级（自研）或 B 级（引 cmdk-zero，~数 KB） |
| Nested Accordion | 多级手风琴 + 缩进层级动画 | Animate UI Accordion；Hover.dev | A 级 |

## 3. C 组 · 动态图标与形态变化（10 项）

| # | 项目 | 机制 | 许可 | RE.0 结论 |
|---|---|---|---|---|
| 1 | **Morphicons（已集成）** | Web Component + SVG 路径重采样形变 + spring + canvas/mask adapter + 降级 | 内部资产 | **保留为核心**，禁止替换（任务书） |
| 2 | Lordicon | Lottie 渲染的动效图标（web component `<lord-icon>`），states：intro/hover/morph/loop；**39263 收费 + 9700 免费** | 免费图标各自许可 `[SINGLE-SOURCE]` | C 级参考——Lottie 文件体积与"系统图标"语义不符；医疗术语图标覆盖度未知 |
| 3 | useAnimations | Lottie 图标集 | `[访问失败][未核实]` | 不评估 |
| 4 | Generative Icons | 程序生成图标（如图案参数化） | — | 无成熟可集成项目；列为观察项 |
| 5 | LottieFiles / dotLottie | lottie-web（~250KB）或 dotlottie-wasm（更小、wasm）；800k+ 动画资源 | 播放器 MIT | B 级——仅当需要设计师级复杂动效（如缺牙分析示意图动画）时考虑 dotLottie web component |
| 6 | Rive | 编辑器 + **状态机** runtime（wasm），runtime 开源无版税 | runtime 开源 `[CONFIRMED]`（官网 "Open-source runtimes, no royalties"） | B/C 级——状态机模型对 Agent 状态动画是理想范式，但引入 wasm 运行时成本高；当前 Agent 状态可由 CSS/SVG 覆盖，列为后续观察 |
| 7 | SVGator | SaaS SVG 动画编辑器，导出 SMIL/CSS/JS/Lottie | 免费层 + 订阅 `[CONFIRMED]`（官网 pricing 结构） | 工具类——若需一次性生成图标动画资产可用其免费层，运行产物是纯 SVG（A 级产物） |
| 8 | Lucide Animated (pqoqubbw/icons) | Lucide 图标的 **framer-motion** 动画版（menu→x、chevron、check 等微交互），另发布 Svelte/Vue/Angular 移植 | README Terms：项目可用不可转售教程；第三方（allshadcn）标注 MIT——**存在出入，按保守口径处理** `[DISPUTED]` | 模式参考 + **手绘复刻**：其"idle→hover→state"三态微交互清单是最佳设计清单 |
| 9 | Phosphor Icons | 9072 图标 × 6 风格家族（含 duotone），@phosphor-icons/web | **MIT** `[CONFIRMED]` | 图标来源备选；RE.0 已有 Lucide 生成管线（icons.js + gen-icons.mjs），不更换 |
| 10 | Lucide | 2051 图标，v1.71.0 活跃维护 | MIT | **已是 RE.0 现行图标源** ✓ |

**形态变化能力结论**：RE.0 需要的「菜单↔关闭、展开↔收起、状态切换」形变全部落在现有 Morphicons 能力圈内；缺口是**连续状态动画**（Agent 思考/运行中的持续动效）——由 CSS animation（轨道环/脉冲）补齐，无需新图标系统。

## 4. D 组 · 动画引擎与轻量工具对比

| 引擎 | 体积 | 许可 | 原生 JS | SPA 兼容 | Three.js 共存 | 适用场景 | 评级 |
|---|---|---|---|---|---|---|---|
| **原生 CSS Animation/Transition** | 0 | — | ✓ | ✓ | ✓ | hover/按压/展开/玻璃/脉冲；`grid-rows 0fr→1fr` 手风琴；scroll-driven animations（Chrome 115+，Firefox 129+ 已支持，Safari 26 支持） | **A 级主力** |
| **Web Animations API (WAAPI)** | 0 | — | ✓ | ✓ | ✓ | 命令式进出场、`element.animate()` 弹簧近似（keyframes + easing）、可与 CSS 动画并发 | **A 级主力**（现有圆幕/NavPill 即 RAF+WAAPI 思路） |
| **SVG SMIL** | 0 | — | ✓ | ✓（弃用风险低但停滞） | ✓ | 线条绘制（stroke-dashoffset 动画）、图标自持动画；⚠️ 无法响应交互状态切换 | A 级（仅装饰性自持动画） |
| **Motion** | mini 3.2KB 起 | MIT | ✓（独立 `motion` 包） | ✓ | ✓（官方 three 支持） | 弹簧物理统一、layout/FLIP、手势惯性 | **B 级首选**（如需新依赖） |
| GSAP | ~70KB+插件 | 免费（全插件） | ✓ | ✓ | ✓ | 时间线编排、MorphSVG、DrawSVG、Flip、ScrollTrigger | B 级（按需单插件） |
| Anime.js v4 | 模块化：Timer 5.6KB + Animation 5.2KB + Draggable 6.4KB + Scroll 4.3KB；另有 **3KB WAAPI 版 animate** | MIT | ✓ | ✓ | ✓ | 轻量时间线、SVG 形变（v4 内建）；21 天前更新活跃 | B 级备选 |
| AutoAnimate | ~2KB | MIT | 框架无关（文档以 React/Vue 为主） | ✓ | ✓ | 列表增删自动动画（一行接入）——RE.0 任务列表/会话列表可用 | B 级（可选） |
| Lottie (lottie-web) | ~250KB | MIT | ✓ | ✓ | ✓ | 设计师复杂动效 | C 级（体积） |
| dotLottie (wasm) | ~80KB wasm | MIT | ✓ | ✓ | ✓ | 同上轻量版 | B/C 级 |
| Rive | wasm runtime | runtime 开源 | ✓ | ✓ | ⚠️ 与 Three.js 双渲染上下文需管理 | 状态机驱动复杂交互动画 | C 级（观察） |

**共存原则**：所有引擎均以 transform/opacity 为主 → 与 Three.js 画布互不抢主线程长任务；需约定「Three.js 页面（viewer/workbench）动效预算减半」。

## 5. RE.0 现有资产审计（本地只读结论）

| 资产 | 位置 | 能力 | 复用判定 |
|---|---|---|---|
| Morphicons | `src/ui/v5/js/vendor/morphicons/`（element/adapters/dom/spring/region 等）+ `morphicon.js` | SVG 路径重采样形变、spring 预设（smooth/snappy/bouncy）、`morphTo()`/`bindRefreshMorph()` API、失败降级静态 SVG | **核心保留**；spring 预设语言与 Motion/NavPill 统一 |
| NavPillController | `src/ui/v5/js/liquid_nav.js:23-139` | 选中胶囊弹簧滑动、reduced-motion 跳过 | 保留；可加磁吸（鼠标偏移）扩展 |
| 页面圆幕转场 | `src/ui/v5/js/page_transition.js` + `liquid.css` `.liquid-veil` | 离场扩张/进入收缩、快速连点兜底、reduced-motion 240ms→1ms | 保留；概念方案可调参数 |
| Motion Token | `src/ui/v5/css/tokens.css:151-161` | `--dur-1~5`、`--ease`、spring easing | **所有新动效必须挂 token**，禁止硬编码时长 |
| 图标管线 | `icons.js` + `gen-icons.mjs`（Lucide 2051 图标子集 → LUCIDE_SVG → Morphicons NODES） | 形变就绪的 SVG 图标 | 保留；新增状态图标（思考/运行/等待授权）走同一管线 |
| 图表 | `charts.js` | 柱/环/迷你图，基础进入动画 | 概念方案中补 hover 数据提示/切换动效（A 级） |

**明确缺口**（概念方案要解决）：① 二级导航展开无动效规范；② Agent 状态缺常驻可视化（现在靠 Character widget 轮询渲染）；③ 悬浮面板/命令面板缺失；④ Dock 式快速切换缺失；⑤ hover 数据提示与图表切换动效未成体系。

## 6. 12 类交互方向 → RE.0 落点速查

| 类 | 落点 | 级别 |
|---|---|---|
| 1 动态导航 | NavPill + 磁吸 + 分组展开（`grid-rows 0fr→1fr` + stagger） | A |
| 2 页面转场 | 圆幕协议（已有）+ 共享元素转场（GSAP Flip 或 FLIP 手写） | A/B |
| 3 悬浮面板 | 玻璃工具条（backdrop-filter + 内描边高光 + 鼠标光斑 CSS 变量） | A |
| 4 Dock | 距离衰减缩放 + 状态点提示 + 展开菜单 | A |
| 5 按钮微交互 | 磁吸、按压 `scale(.97)`、弹性回弹（spring token）、边框流光（conic-gradient + offset-path） | A |
| 6 卡片交互 | 3D Tilt（perspective + rotateX/Y ≤6°）、Hover Lift、展开卡 | A |
| 7 图标形态变化 | Morphicons（已有）+ Lucide 三态微交互清单复刻 | A |
| 8 Agent 状态动画 | 思考轨道环 / 规划分段进度 / 工具旋转 / 授权琥珀脉冲 / 成功对勾 morph / 失败摇摆 X（CSS + Morphicons） | A |
| 9 进度状态 | 环形进度（SVG stroke-dashoffset）、分段进度、状态脉冲 | A |
| 10 弹性面板 | `grid-rows 0fr→1fr` 手风琴、Drawer、Popover（anchor positioning 渐进增强） | A |
| 11 数据可视化 | hover 数据提示、图表切换（WAAPI 交叉过渡）、局部高亮 | A |
| 12 Liquid Glass | backdrop-filter + saturate、内描边渐变高光、progressive blur（mask 渐变）、位移折射（仅悬浮层使用） | A |

> 完整概念设计见《RE0-DYNAMIC-NAVIGATION-CONCEPTS.md》，动效参数规范见《RE0-MOTION-DESIGN-SYSTEM.md》，概念图见 `concepts/`。

## 7. 来源与未核实事项清单

**直接访问成功**：reactbits.dev、magicui.design、motion-primitives.com、animate-ui.com、ui.aceternity.com、hover.dev、cult-ui.com、eldoraui.site、inspira-ui.com、github.com/sgomez-dev/NudaUI、motion.dev、gsap.com、lordicon.com、rive.app、lucide.dev、github.com/pqoqubbw/icons、phosphoricons.com、lottiefiles.com、svgator.com
**核验渠道**：npm（motion/animejs license+last publish）、官网 FAQ/Introduction 许可页、getdevdone 博客（gooey 实例索引）、77cod-ing Project28 Demo、codingstella Apple Liquid 教程、npm（@data-slot/command、cmdk-zero、cmdk-wc、vanilla-k）、tailwindcss.com 官方博客（vanilla JS support）
**访问失败**：useanimations.lusaxweb.com（空响应）
**许可存疑**：Hover.dev 组件许可、NudaUI 许可、Eldora UI 许可、Inspira UI 许可、pqoqubbw/icons（README 条款与第三方标注不一致 `[DISPUTED]`）、Lordicon 单图标许可
**未运行本地 Demo**：沙箱限制，交互机制判定基于官方文档/仓库源码/教程源码三方一致时定为 `[CONFIRMED]`，否则 `[SINGLE-SOURCE]`
