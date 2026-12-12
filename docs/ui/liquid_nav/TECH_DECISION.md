# 技术选型与架构设计

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
依据：《GitHub 候选仓库深度研读报告》《RE.0 导航与页面转场现状审计报告》
结论：**保留 MPA；真几何液态桥 + 双弹簧；MPA 液体圆幕转场；不引入 React/GSAP/Swup/Barba。**

---

## 1. 选型结论

| 层 | 选择 | 不选择 | 理由 |
|---|---|---|---|
| 液态融合 | fluidkit 的 `circlePath/roundRectPath/bridgePath` + 自制 spring | liquid-taffy 全区域 goo、orb 极坐标常驻 | 边缘清晰、零依赖、小面积成本低 |
| 玻璃材质 | 三层：backdrop blur + rim/sheen + 内反射；小胶囊可选折射 | 整条侧栏 `backdrop-filter:url()` | Safari 不支持 url() backdrop；大面积 filter 成本高 |
| 导航运动 | 单 pill + 双 spring（source 快 / target 慢） | 单一 CSS cubic-bezier | 真正的拉伸、滞后、回弹、可中断 |
| 页面转场 | 自研 MPA 液体圆幕 + `sessionStorage` 承接 | Swup/Barba 容器替换 | 13 页 WebGL/图表/Agent 生命周期不能冒险 |
| 原生 View Transitions | 记录为后续增强，不本轮叠加 | 跨文档 VT 作为唯一方案 | 跨浏览器覆盖不足；与点击先播 Morphicons/桥有时序冲突 |

许可证：移植 fluidkit 几何需保留 MIT 版权说明（见源码注释）。

---

## 2. 总体架构

```
┌─────────────────────────────────────────────────────────────┐
│ Document A (MPA)                                            │
│  shell.js                                                   │
│   ├─ NavigationController                                   │
│   │   ├─ LiquidBridge (SVG 真几何 + 双 spring)              │
│   │   ├─ FusionPill     (同一 source spring)                │
│   │   └─ Morphicons     (既有)                              │
│   ├─ PageTransitionController                               │
│   │   ├─ startLeave(): 圆幕从点击项扩张 → 导航              │
│   │   └─ sessionStorage: {to, accent, x, y, t}              │
│   └─ Chrome (topbar/health/widget)                          │
└──────────────────────────┬──────────────────────────────────┘
                           │ location.href (340–420ms)
┌──────────────────────────▼──────────────────────────────────┐
│ Document B (MPA)                                            │
│  boot-transition.js (head, classic)                         │
│   ├─ 读 sessionStorage，加 html.re0-nav-enter                │
│   └─ 设置 --veil-x/y/size/a/b（首帧前）                      │
│  body: <div class="liquid-veil"><span class="lv-disc">…     │
│  shell.js                                                   │
│   ├─ init NavigationController (目标项就位)                  │
│   ├─ playEnter(): 圆幕 scale 1 → 0（420ms），清理状态         │
│   └─ 页面脚本照常执行（Viewer/图表/Agent 生命周期不变）      │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. 液态桥几何

### 3.1 路径组成

使用 fluidkit 的三段子路径（同向、nonzero 填充）：

```
circlePath(c1, r1)        // 导航边缘液滴
+ bridgePath(c1,r1,c2,r2,waist)
+ circlePath(c2, r2)      // 主内容边缘液滴
```

- `c1 = (railRight - 4, pillCenterY)`，`r1 = 16`（≤900px 时 10）
- `c2 = (mainLeft + 34, targetCenterY)`，`r2 = 18`（≤900px 时 12）
- `waist` 由两圆距离/垂直拉伸决定：静止 0.66；拉伸时降到 0.38。
- 路径写入一个 `<path>`，`fill-rule="nonzero"`，再用同 path 的 `stroke` 画 1.2px 白色 rim。
- 另加一条 `specular` path（沿上缘的细曲线），`stroke: rgba(255,255,255,.75)`，形成玻璃高光。

### 3.2 弹簧

```
v += ((target - x) * stiffness - v * damping) * dt
x += v * dt
```

| 对象 | stiffness | damping | 作用 |
|---|---|---|---|
| pill / c1（source） | 260 | 26 | 快速跟随，选中块滑动 |
| c2（main edge） | 140 | 18 | 滞后，产生拉伸 |
| 回弹 | 同一积分器 | — | 到目标后自然过冲/回弹 |

- 只在运动时启动 rAF；`|v| < 0.05 && |target-x| < 0.1` 停止，避免常驻开销。
- 快速连点：直接改 target，速度保留；物理连续。
- `stretch = clamp(|c1.y - c2.y| / 220, 0, 1)`；`waist = 0.66 - stretch*0.28`；`r1/r2` 随速度轻微放大 4–8%。
- 页面滚动/rail 滚动：目标即时更新（`instant=true`），不播弹簧；断点 resize 同样即时。

### 3.3 玻璃 capsule

- 固定在 c1 的 34px 圆：`backdrop-filter: blur(18px) saturate(1.7)`；白色内高光、底部内阴影、1px 渐变 rim。
- 与 SVG 桥分层：capsule z-index 57，SVG z-index 58；rail z-index 60。避免 `clip-path + backdrop-filter` 同层伪影。
- 桥本身不带 filter，边缘清晰；高光层用白色渐变，不依赖 `filter:url()`。
- 移动端保留桥：半径/厚度缩小，仍可见；不隐藏。

---

## 4. 页面转场

### 4.1 状态

```js
sessionStorage['re0.nav.transition'] = {
  t: Date.now(),
  from: 'overview',
  to: 'cases',
  x: 129, y: 228,      // 点击项中心（视口坐标）
  size: 3200,          // 覆盖全屏的圆直径
  a: '#a84e71', b: '#b46a1c',
}
```

- `boot-transition.js` 在 `<head>` 同步读取；若 `navigation.type === 'reload'` 或 reduced-motion，则忽略并清理。
- 新页首帧：`html.re0-nav-enter` + `#liquidVeil` 已在 HTML 中，圆盘 `scale(1)` 覆盖全屏，避免白闪。
- `shell.js` 初始化完成后调用 `playEnter()`：
  - 用真实目标 nav item 重新计算 x/y（视口变化时更准）；
  - 圆盘 `scale(1) → scale(0)`，420ms `--ease-liquid`；
  - 移除 `re0-nav-enter`，清 sessionStorage；页面内容动画开始/继续；
  - `veil.hidden = true`。
- 离场 `startLeave(item)`：
  - 圆盘从点击项中心 `scale(0) → scale(1)`，300ms；
  - nav pill/桥/图标先启动（Morphicons 可见）；
  - 300ms 时 `location.href`（新页 boot 已铺满遮罩，不等待进入动画）；
  - 快速连点时只更新目标与 accent，重置导航计时器。

### 4.2 为什么不用跨文档 View Transition

- 跨文档 VT 支持：Chromium 126+、Safari 18.2+、Firefox 144+ 部分；无法覆盖全部目标。
- 与“点击瞬间先播 Morphicons/桥拉伸”冲突：VT 需要尽早导航；若先播 300ms，VT 捕获的旧态已接近目标，共享元素动画收益下降。
- 自研圆幕在三个引擎一致、可精确控制颜色/中心/中断，且不引入第二套转场系统。
- 保留 `pageswap/pagereveal` 作为未来渐进增强的接口位置，本轮不启用。

### 4.3 失败降级

- JS 失败：`#liquidVeil` 默认 `display:none`；导航仍是普通 MPA，页面完全可用。
- SVG 不支持：桥隐藏，保留 capsule + 现有 pill。
- `backdrop-filter` 不支持：capsule 用 `@supports` 降级为半透明实底。
- reduced-motion：不显示圆幕、不跑 spring；pill 直接落位；导航立即发生。

---

## 5. 统一 Motion Controller

`NavigationController` 同时管理 pill、桥、capsule 的时间/弹簧/中断；`PageTransitionController` 管理圆幕。二者共享：

- `tokens.css` 的 `--dur-nav`、`--ease-liquid`、`--dur-4/5`；
- `prefers-reduced-motion` 判定；
- `document.visibilityState` 暂停；
- `pageshow` 重置；
- 同一个 `activeNavId` 状态源。

不新增第二套动画系统；不修改 Morphicons 的 `reducedMotion:"user"` 策略。

---

## 6. 文件计划

### 生产
- 新增 `src/ui/v5/js/liquid_nav.js`：`LiquidNavigation`（SVG 桥 + 双 spring + pill）。
- 新增 `src/ui/v5/js/page_transition.js`：`playEnter/startLeave/clear`。
- 新增 `src/ui/v5/js/boot-transition.js`：head 同步预绘制。
- 修改 `shell.js`：接入两个 controller；替换 `placeFusion`/neck；点击链改为 `startLeave`。
- 修改 `liquid.css`：桥/capsule/veil 样式；移除旧 neck 的 orbs/stretch；保留 welds/seam/topmask。
- 修改 13 个 HTML：head 加 boot-transition.js；body 首个子元素加 veil；可加 `data-page`（已有）。
- 不修改页面业务脚本、后端、算法、QC、授权、数据库。

### PoC
- `research/ui_liquid_nav/poc/`
  - `index.html` / `overview.html` / `tasks.html`
  - `poc.css`
  - `poc-shell.js`（3 页共用；复用生产思路）
  - `poc-liquid.js`（真几何桥 + 双 spring）
  - `poc-transition.js`（圆幕）
  - 复制/引用 `boot-transition.js`
- 用 `python -m http.server 8040` 运行；截图/测帧/三浏览器。

---

## 7. 验收指标

| 项 | 目标 |
|---|---|
| 桥边缘 | 无模糊黑边/脏边；1px rim 清晰 |
| 拉伸 | 快速切换时 bridge 滞后、变细、回弹；无跳变 |
| 页面转场 | 首帧无白闪；离场/进入连续；导航状态一致 |
| 快速连点 | 最终目标唯一；无多个动画叠加 |
| 3 浏览器 | Chromium/Firefox/WebKit 均可导航；不支持项降级 |
| reduced-motion | 无圆幕/弹簧；导航即时 |
| 性能 | 桥动画主线程任务 < 30ms/600ms；无持续 rAF |
| 业务 | Viewer/图表/Agent/上传/QC 不受影响 |

---

## 8. 风险与缓解

1. SVG 每帧 path 字符串成本：桥仅 3 条子路径，小面积；停止即停 rAF。
2. `backdrop-filter` 与 SVG 分层：不同元素，避免 Chromium 伪影。
3. 圆盘全屏缩放：只用 `transform`，合成层；不叠加 backdrop-filter，避免重栅格化。
4. 快速连点：物理 target 重定向 + 单一导航计时器。
5. BFCache：`pageshow` 清理 `re0-nav-enter`/veil，重置 nav。
6. Firefox 对 `clip-path`/filter 的差异：不使用 clip-path/filter 作为主路径。
7. 移动端：桥缩小但保留；圆盘中心来自真实 item rect。

---

## 9. 实施结果（As-built，2026-11-10）

本节记录最终代码与设计稿的差异，§3–§6 的设计参数以本节为准。

### 9.1 实际几何参数

| 项 | 设计稿 | 最终代码 |
|---|---|---|
| c1 | `railRight - 4` | `railRight - 8` |
| c2 | `mainLeft + 34` | `mainLeft + 14`（rail < 120px 时 +4） |
| r1 | 16 / 10 | 18 / 11 |
| r2 | 18 / 12 | 20 / 10 |
| waist | `0.66 - stretch*0.28` | `0.64 - stretch*0.28` |
| source spring | 260 / 26 | 260 / 26 |
| target spring | 140 / 18 | 120 / 18 |
| 弹簧停止 | `|v| < 0.05 且 < 0.1` | `|v| < 0.08 且 < 0.12` |

调整原因：RE.0 的 rail 宽度 258px、rail 与 main 间隙 14px；c1 内收 8px、c2 仅进入主区 14px，能让桥的主体落在缝隙与主面板边缘，不被 rail 遮住过多，也不会侵入正文。半径与 target 弹簧调慢后，拉伸与回弹更明显。

### 9.2 实际转场时序

| 项 | 设计稿 | 最终代码 |
|---|---|---|
| 离场 | 420ms，400ms 时导航 | 300ms，300ms 时导航（二次优化） |
| 进入 | 620ms | 420ms（二次优化） |
| 动画预算 | 1040ms | 720ms |
| 快速连点 | 只更新目标 | 只更新目标，并返回剩余离场时间（最少 80ms） |
| 进入期间再次点击 | 未定义 | `startLeave` 取消进入动画；`playEnter` 清理时检测 `re0-nav-leaving`，不隐藏离场圆幕 |
| 超时兜底 | 无 | 进入 `duration + 1600ms`；导航取消 2600ms 后恢复 |

### 9.3 文件与样式差异

- 旧 `.fusion-neck`、`.fn-orb`、`.fusion-weld`、`.fusion-seam` 及其 keyframes 全部删除；
- 保留 `.fusion-topmask`（顶部 12px 玻璃檐口），由 `ensureEave()` 创建；
- pill 的 `transform` CSS transition 删除，完全由 source 弹簧逐帧写入 `--pill-y`；
- 新增 `.lf-svg`、`.lf-glass`、`.liquid-veil`、`.lv-disc`；
- 12 个导航页与入口页均加入 `boot-transition.js` 与 `#liquidVeil`；
- 入口页也接入 `startLeave/playEnter`，并在 `pageshow(persisted)` 时复位。

### 9.4 验证结论

- 12/12 导航逐项点击、13 页 × 3 引擎 × 1440/375、reduced-motion、历史导航、快速连点、进入竞态、隐藏恢复、12 项业务回归全部通过；
- 详细证据：[INTEGRATION_REPORT.md](./INTEGRATION_REPORT.md)、[ACCEPTANCE_CHECKLIST_13.md](./ACCEPTANCE_CHECKLIST_13.md)、[BROWSER_TEST_REPORT.md](./BROWSER_TEST_REPORT.md)、[PERFORMANCE_REPORT.md](./PERFORMANCE_REPORT.md)；
- 绝对 GPU 帧率与有头观感因环境限制未验证。
