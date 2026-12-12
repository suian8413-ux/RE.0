# GitHub 候选仓库深度研读报告

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
研读方式：9 个仓库浅克隆到 `D:\RE.0\.runtime\repos\`，逐个读取 README/package.json/LICENSE/核心源码/示例/测试；关键实现追踪到具体文件与函数。
许可证结论：**8 个代码仓库均为 MIT**；`view-transitions` 为 WICG 规范仓库（无代码许可证问题，规范已迁移至 CSS View Transitions L2）。
未修改任何候选仓库。

---

## 1. fluidkit（液态融合几何）

- 仓库：`https://github.com/runvendo/fluidkit`，v0.5.0，MIT © Yousef Hindy
- 依赖：核心运行时零依赖；React/Motion 仅用于示例组件；`package.json` 无 dependencies。

**机制（源码级）**
- `src/liquid/geometry.ts:40` `circlePath()`：用两段 `A` 弧生成逆时针圆子路径。
- `src/liquid/geometry.ts:57` `roundRectPath()`：圆角矩形，绕向与圆一致（nonzero 填充规则要求同向）。
- `src/liquid/geometry.ts:82-133` `bridgePath()`：两个圆之间的 Bezier 颈桥；`waist` 控制腰部宽度，`handle=2.1`、`reach=1.6`；先算两圆交点角，再算 4 个切点与 4 个控制柄，输出 `M/C/L/C/Z`。
- `src/liquid/tension.ts:16-81`：`stretch = 圆心距/(r1+r2)`；滞回 `<1.02` 连接、`>1.3` 断开；waist 随拉伸变细。
- `src/liquid/useMotionSprings.ts:39-81`：body 240/24、satellite 150/14、pour 160/24 的 spring 参数。
- `src/liquid/LiquidRenderer.tsx:116-215`：层栈 shadow/clip/fill/spec/content；**内容层只做淡入和位移，不缩放**。
- `src/components/LiquidPanel.tsx:74-109`：pour 比例几何；`Droplets.tsx:265-366`：断开后的液滴。

**可复用**
- `geometry.ts` 与 `tension.ts` 约 200 行，无运行时依赖，可转为原生 ES module。
- 弹簧参数、颈桥 waist 与滞回阈值、层栈设计。

**不能直接用**
- React JSX、Motion 值、`useId/ref`、WebGL caustics。
- `bridgePath` 只生成两圆之间的颈桥，不负责两端本体的形变。

**适配 RE.0**
- 用 `circlePath + bridgePath` 生成 SVG path（nonzero 填充），直接绘制导航 pill → 主内容边的真几何颈桥；自写 rAF 弹簧（替代 Motion）。
- 不把 `clip-path` 与 `backdrop-filter` 放同一元素（Chromium 伪影）；把玻璃 capsule 与 SVG 桥分层。
- 成本：中等；几何/张力移植约 200 行，弹簧 ~60 行。

**风险**
- 大面积每帧重算 path 有栅格化成本；仅用于导航连接区（约 60×100px），可控。
- 许可证需保留 MIT 版权声明。

---

## 2. liquid-taffy（Goo + 弹簧 + 拉伸）

- 仓库：`https://github.com/arknow91/liquid-taffy`，v0.2.0，MIT
- 依赖：demo 依赖 `gsap/react/react-dom`；算法本身不需要。

**机制**
- `src/components/liquid/goo.ts:21-57`：`feGaussianBlur → 两条 feColorMatrix alpha 阈值 → feFlood/feComposite/feMerge`；外阈值在 CSS 边框外沿、内阈值略向内，中间细缝形成 1px 边框。
- `src/components/liquid/stretch.ts:28-347`：6 节 bead 链，pull 上限 44px，随张力变细；松手 house spring 回弹 + squash/splat。
- `src/components/liquid/seam.ts:29-58, 312-388, 450-579`：圆-圆、圆-圆角矩形 SDF 计算 gap/neck/接触点；`-3/+2px + 0.18s` 滞回。
- `src/components/liquid/springs.ts:9-36`：spring 采样；`squircle.ts`：squircle path。

**可复用**：goo 阈值表与 rim 标定（~40 行）；spring 采样思路；stretch 状态机；seam 的 gap/neck 数学。

**不能直接用**：GSAP timeline/ticker/CustomEase、React 组件、固定 32px 尺寸、PlayStation 色板；seam 每帧 `getCTM` 全配对 O(n²) 不适合大列表。

**风险**：全区域 blur 每帧重算；Safari 对 HTML 元素 `filter:url()` 不可靠，必须放到真实 `<svg><g>` 并留足模糊尾距。仓库无测试、无 exports。

**对 RE.0**：只借鉴 rim/阈值与“运动时 goo、静止时 CSS”的双层思路；不引入 GSAP。主连接区用 fluidkit 真几何，goo 仅作为小面积降级/备选。

---

## 3. gooey-react（最小 Goo Filter）

- 仓库：`https://github.com/luukdv/gooey-react`，v1.1.0，MIT © Luuk de Vlieger
- 依赖：零运行时依赖；peer React 16/17（过时，但原生移植无关）。

**机制**：`src/index.tsx:18-66`
- `feGaussianBlur stdDeviation 8/12/16`；
- `feColorMatrix` 保留 RGB 单位矩阵，alpha 行 `0 0 0 α shift`，`α=6×blur`、`shift=-α/2`，形成硬 alpha 阈值；
- 可选 `feComposite in="SourceGraphic"` 恢复锐边，但颜色不再融合；
- 滤镜通过 `filter: url(#id)` 挂在 div 上。

**可复用**：`α=6σ` 参数公式 + 阈值矩阵；composite 锐边复制思路。约 20 行。

**不能直接用**：React 封装、实例 id 管理；默认滤镜用于 HTML div，Safari/iOS 有重绘问题；没有接触/拉伸/回弹逻辑。

**对 RE.0**：作为小面积 fallback/原型对照，不作为主连接体；主路径用真几何避免模糊边缘。

---

## 4. liquid-orb-navigation（液态导航 + 全屏转场）

- 仓库：`https://github.com/Anima529/liquid-orb-navigation`，MIT
- 依赖：零依赖、单文件原生 JS/SVG，无构建。
- 文件：`index.html`（约 3358 行）。

**机制**
- 主球/子球用极坐标采样圆生成 Q 曲线 path（`:407-455, 828-858`）。
- 共用一个 `<filter id="goo">`：`feGaussianBlur 8.5 + alpha 矩阵 28/-11`（`:118-152`）；文字不经过滤镜（`:154`）。
- 选中/展开是一条 `open` 标量时间轴：分裂/合并只是正放/倒放（`:3676-3696`）；growth 在 0–0.34 鼓包、0.12–1 外移（`:3703-3732`）。
- 表面 = 基础半径 + wobble/disturbance + 最多两个 influence 径向拉扯（`:3255-3415`）；吸引点沿圆周按角度追赶，避免穿心翻转（`:1621-1651`）。
- 点击后另一条独立 path 铺满全屏再 `location.href`（`:1216-1369`）；返回页凭 `?return=slug` 反演（`:1425-1448`）。
- 中断/节流：`smoothApproach` 指数逼近、定速追赶、handoff 交叉淡化、`visibilitychange` 停帧。

**可复用**：极坐标顶点变形、单标量开合时间轴、双 influence 交接、Q 曲线 builder、MPA 全屏液态转场 + 返回参数约定。

**不能直接用**：固定 1000×700 viewBox/绝对坐标、纯指针交互、无键盘/a11y、4013 行内联 IIFE、无测试；径向菜单需重写为侧边栏。

**对 RE.0**：借鉴“单标量时间轴 + 全屏液态转场 + 返回参数”的 MPA 思路；不搬 96 点 × 7 path 的常驻计算。

---

## 5. liquid-glass-js（折射位移场）

- 仓库：`https://github.com/Amir-Abushanab/liquid-glass-js`，MIT，`@liquidglassjs/core`
- 依赖：core 零运行时依赖；pnpm/TS/tsup 工作区。

**机制**
- `packages/core/src/displacement.ts:173-215`：圆角矩形 SDF，四象限镜像只算 1/4；R/G 存法线偏移、B 存高光、128 中性；`erf/circle` 倒角剖面。
- `packages/core/src/mount.ts:158-217`：feFlood 中性底 + feImage + 先 blur 再三通道 feDisplacementMap（色散 1/0.2/0.1）+ RGB 重组 + B 通道 feColorMatrix 镜面 alpha。
- `group-map.ts:73-77`：quadratic smooth-min 融合 N 个圆角矩形，先写 SDF 场再取梯度作法线；间距 ≈ k/2 开始桥接。
- `glass-lens.ts:81-117`：选中态移动只移动 feImage；`glass-tabs.tsx:297-445`：半隐式 Euler 弹簧 + pointerdown 接管 + 末速投掷。
- `filter-origin.ts`：Safari 把 `userSpaceOnUse` 解析到页面原点，需修正；`blur-quantize.ts`：三引擎模糊量化。

**可复用**：`displacement.ts`、`map-encode.ts`、`filter-origin.ts`、`blur-quantize.ts`、`dynamics.ts` 约 800 行纯函数。

**风险**：`mountGlass` 自带 chrome 层/CSS 变量，会与现有 backdrop-filter 叠加；`backdrop-filter: url()` 仅 Chromium；尺寸动效时折射会降到 ~20fps；大面积 filter 成本高。

**对 RE.0**：只作为**小面积选中胶囊**的可选折射增强；主玻璃仍用 backdrop blur + 渐变高光，避免整条侧栏 filter。

---

## 6. liquid-glass-nav（SDF 玻璃 + FLIP）

- 仓库：`https://github.com/hasib41/liquid-glass-nav`，MIT，零运行时依赖。
- 文件：`app.js`、`index.html`、`style.css`。

**机制**
- `app.js:48-116` `warp()`：逐像素圆角矩形 SDF，仅边缘 band `min(h*0.46,26)` 内把外法线编码进 R/G，其余 128；`toDataURL` 喂 feImage；`feDisplacementMap scale` 24–60；滤镜内 blur 3.4 + saturate 1.7（`index.html:40-49`）。
- 五层玻璃：普通 blur 垫底 + url() 折射层 + tint + 指针 sheen + 1px 渐变 rim（`style.css:180-217`）。
- 选中胶囊 FLIP：静止几何写 width/transform，动画只做 transform；前缘 0.64/后缘 0.28 拉伸（`app.js:132-159`）；弹簧预生成 `linear()` 交给合成器（`:22-37`）。
- APG radiogroup/roving tabindex（`:161-183`）；View Transitions 圆形擦除（`:212-228`）。

**可复用**：SDF→法线编码（~60 行）、五层叠法、FLIP + `linear()` 弹簧、键盘模型。

**不能直接用**：`r=h/2`、只支持横向 `translateX/offsetLeft`；竖向侧栏需参数化 radius 并改 translateY/offsetTop；无测试、无 @supports 门控。

**对 RE.0**：这是改造成本最低的玻璃参考；保留五层结构/rim/sheen，把 FLIP 改为纵向；折射只放在选中胶囊，不放在整条轨道。

---

## 7. Barba.js（页面转场）

- 仓库：`https://github.com/barbajs/barba`，`@barba/core 2.10.3`，MIT
- 依赖：`is-promise`、`path-to-regexp`；无 `exports`；最后提交约 2024-08。

**机制**
- `packages/core/src/modules/Transitions.ts:125-265`：`before → beforeLeave → leave → afterLeave → beforeEnter → enter → afterEnter → after`；`sync:true` 时 leave/enter 并行。
- `src/utils/dom.ts:99-121`：移除旧容器、插入新容器；`helpers.ts:25-56`：XHR + DOMParser。
- `core.ts:473-564`：预取；`:255-261`：销毁；`history.ts:85,150-157`：pushState/方向。
- **只替换容器，目标页 `<script>`（含 head 的 ES module）不会执行**。

**风险**：转场中再次点击会 `force()` 整页刷新（`core.ts:298-303`）；13 页脚本需全部改造成 View + dispose；旧 WebGL/图表/Agent 监听不会自动销毁。适配 4–8 人周。

**结论**：不采用。

---

## 8. Swup（页面转场）

- 仓库：`https://github.com/swup/swup`，v4.10.0，MIT
- 依赖：`delegate-it`、`path-to-regexp`；仍在维护。

**机制**
- `src/Swup.ts:27-79` options；`:189` native 判定；`src/modules/navigate.ts:71-257` fetch + DOMParser；`replaceContent.ts:10-51` `replaceWith(cloneNode(true))`；`renderPage.ts:26-43`；`animatePageIn/Out` 读 computedStyle 动画时长；`Cache.ts`、`Hooks.ts`、`plugins.ts`。
- `native:true` 用 `startViewTransition` 包住 renderPage，但仍是**同文档**转场。
- **同样不执行目标页脚本**。

**风险**：要求“常驻外壳 + 容器替换”；WebGL/rAF/图表/Agent 不会卸载或重建；缓存无上限；业务状态需序列化。适配 3–6 人周。

**结论**：不采用；除非未来需要跨页常驻长连接。

---

## 9. View Transitions API（WICG）

- 仓库：`https://github.com/WICG/view-transitions`（规范已迁移至 CSS View Transitions L2），无 package.json。
- 关键文档：`explainer.md`、`cross-doc-explainer.md`、`document-render-blocking.md`。

**机制**
- Same-document：`document.startViewTransition(cb)` → 旧态截图 → 改 DOM → 新态截图 → `::view-transition-*` 伪元素；默认 0.25s 交叉淡入。
- Cross-document：两端声明 `@view-transition { navigation: auto; }`；旧页 `pageswap`、新页 `pagereveal`；`view-transition-name` 标记共享元素；只在同源、无跨源重定向、push/replace/traverse 生效。
- 规范位置：`explainer.md:54-58, 98-120, 174-233, 289-345`；`cross-doc-explainer.md:64-131, 143-202`。

**浏览器（2026-11）**：同文档 Chrome/Edge 111+、Safari 18+、Firefox 144+；跨文档 Chrome/Edge 126+、Safari 18.2+、Opera 112+，Firefox 144+ 仅部分支持（MDN 仍标 `@view-transition` 不支持）；全球完全支持约 86.8%。

**风险**：WebGL 截图可能黑屏（RE.0 的 `preserveDrawingBuffer:true` 可规避）；重型 module 阻塞首帧时可能延后/跳过；BFCache 可能丢 WebGL 上下文；伪元素期间不可交互。

**结论**：技术上是最安全的“页面转场”增强（不改变 MPA 生命周期），但**跨浏览器覆盖不足**，且与“点击瞬间先播 Morphicons/液态桥”存在时序冲突。RE.0 选择自研 MPA 液体幕 + 共享导航状态作为统一方案；跨文档 VT 记录为后续渐进增强，不作为唯一依赖。

---

## 10. 技术比较与推荐

### 10.1 液态融合层

| 方案 | 边缘质量 | 依赖 | 性能 | Safari | 推荐 |
|---|---|---|---|---|---|
| fluidkit 真几何 + nonzero path | 清晰 | 零 | 小面积低 | 好 | **主路径** |
| liquid-taffy goo + rim | 依赖阈值，边框需标定 | GSAP/React | 全区域 blur 高 | HTML filter 风险 | 仅小面积参考 |
| gooey-react 最小 filter | 易糊边 | 零 | 小面积可 | 有伪影 | fallback/原型 |
| liquid-orb 极坐标 + goo | 有机，但整层模糊 | 零 | 每帧 ~672 点 | 好 | 转场/顶点参考 |

**选择**：移植 fluidkit `circlePath/roundRectPath/bridgePath` + 自制弹簧；连接区真实 SVG 几何，玻璃 capsule 分层。

### 10.2 Liquid Glass 材质

| 方案 | 效果 | 兼容 | 成本 | 推荐 |
|---|---|---|---|---|
| 现有 backdrop blur + 渐变 | 真实模糊，无折射 | 三引擎 | 低 | **基础层** |
| liquid-glass-nav SDF→位移图 | 边缘折射/rim | `backdrop-filter:url()` 仅 Chromium | 中 | 小面积可选 |
| liquid-glass-js 共享位移场 | 多元素透镜 | Chromium 为主 | 高 | 不整站使用 |

**选择**：三引擎统一的 backdrop blur + 多层 rim/sheen/内反射；折射仅作为小胶囊的可选增强，不用于整条侧栏/内容区。

### 10.3 页面转场层

| 方案 | 文档生命周期 | 13 页脚本 | WebGL 风险 | 跨浏览器 | 成本 | 结论 |
|---|---|---|---|---|---|---|
| 跨文档 VT | MPA 原样 | 不重初始化 | 截图/BFCache | ~87% | 2–4 人日 | 可作增强 |
| Swup | 常驻 shell | 不执行新页脚本 | 高 | 全 | 3–6 人周 | 不采用 |
| Barba | 常驻 shell | 不执行新页脚本 | 高 | 全 | 4–8 人周 | 不采用 |
| **自研 MPA 液体幕** | MPA 原样 | 不重初始化 | 无重建 | 全 | 中 | **主方案** |

**选择**：保留 MPA；用预绘制液体圆幕承接两个文档，`sessionStorage` 传递目标/颜色/位置；新页预绘制遮罩 + 弹簧导航桥 + 内容错峰。这样不需要为 13 页补 teardown，也不触碰 Viewer/Agent 生命周期。跨文档 VT 作为研读结论与未来增强，不在本轮叠加（避免双转场）。

### 10.4 许可证

- fluidkit、liquid-taffy、gooey-react、liquid-orb-navigation、liquid-glass-js、liquid-glass-nav、barba、swup 均 MIT；移植/借鉴需在源码注释与本报告保留版权说明。
- GSAP 非 MIT，不随源码引入；本方案不依赖 GSAP、React、Motion。

---

## 11. 最终推荐

1. **融合层**：fluidkit 真几何颈桥 + 自制 spring；SVG path 用 nonzero 填充；胶囊层用 backdrop blur + rim/sheen。
2. **导航运动**：单块 pill + 双 spring（pill 快、主端慢）产生拉伸/回弹；Morphicons 保持现状。
3. **材质**：三引擎统一 backdrop blur + 多层高光/内反射；不整站折射。
4. **页面转场**：自研 MPA 液体圆幕（预绘制 + 目标反演），保留 13 页生命周期；不采用 Swup/Barba。
5. **失败降级**：SVG/backdrop/JS 任一失败 ⇒ 静态融合层 + 普通 MPA 跳转；reduced-motion ⇒ 无圆幕/无弹簧。
