# RE.0 导航与页面转场现状审计报告

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
审计时间：2026-11-10
审计对象：分支 `feature/v5-ui-morphicons-001`，HEAD `25036a3`
方法：逐文件阅读真实代码 + 本地浏览器实测；不引用旧 Agent 结论作为事实依据。

---

## 1. 技术栈与运行方式

| 项 | 现状 | 代码位置 |
|---|---|---|
| 前端框架 | 无 React/Vue；原生 ES modules，无打包器 | 13 个 HTML 内 `<script type="module">` |
| 样式 | 原生 CSS，四层：tokens → components → app → liquid；character 页额外一层 | 各页 `<head>` 链接 |
| 服务 | Flask 静态伺服 `/v5/` 与 `/v5/<path>` | `src/server/v5_agent_api.py:579-586` |
| 默认入口 | `/` → `/v5/pages/overview.html` | `src/server/app.py:904-909` |
| 路由 | 13 个独立 HTML 文档；**完整页面加载（MPA）**，无前端 router | 页内 `<a href>` + Flask |
| 构建 | 无 npm/打包；浏览器直接加载 vendor ESM | `src/ui/v5/js/vendor/` |
| 三维 | Three.js 0.160 本地 vendor | `viewport.js:2-5` |

结论：**当前是 MPA**。页面切换必然销毁旧 document 并创建新 document；没有 SPA 容器替换、没有前端路由。

---

## 2. 当前外壳 DOM 结构

```
body.app-bg
├── .shell
│   ├── aside.rail#rail (position:fixed; left:12; width:258)
│   │   ├── a.rail-brand
│   │   ├── nav.rail-nav
│   │   │   ├── span.fusion-pill#fusionPill   ← 单块滑动选中背景
│   │   │   └── 4 × .rail-group > 12 × a.nav-item
│   │   └── .rail-foot
│   ├── div.main (margin-left: rail+gap; 玻璃内容面)
│   │   ├── header.topbar#topbar (sticky)
│   │   └── .page / .wb-page / .viewer-page / .cw
│   └── .fusion-layer (由 shell.js 注入)
│       ├── .fusion-topmask
│       ├── .fusion-seam
│       ├── .fusion-weld.top / .bottom
│       └── .fusion-neck#fusionNeck (CSS 胶囊 + 两个 orb)
├── .char-widget (可选，部分页面)
└── script type=module → mountShell()
```

关键定位：
- `.rail`：`position:fixed`，`z-index:60`（`liquid.css:42-62`）
- `.main`：普通流 + margin，`position:relative`，内容层 `z-index:1`（`liquid.css:64-100`）
- `.fusion-neck`：`position:fixed`，`z-index:58`，JS 设置 `--nav-y`（`liquid.css:160-200`）
- `.fusion-weld`：`z-index:57`（`liquid.css:137-157`）
- `.fusion-seam`：`z-index:55`
- `.fusion-topmask`：`z-index:65`

---

## 3. 导航状态与事件处理

`src/ui/v5/js/shell.js`：

| 函数 / 变量 | 作用 | 行 |
|---|---|---|
| `NAV_GROUPS` | 12 项导航、idle/active 图标、双色强调 | 9-46 |
| `activeNavId` | 当前导航 id（模块级） | 72 |
| `ensureFusionLayer()` | 注入 topmask/seam/weld/neck | 91-105 |
| `paintNav()` | 写 `--fusion-a/b` | 108-114 |
| `placeFusion()` | 计算 pill 内容坐标、neck 视口坐标、可见性 | 120-145 |
| `initFusion()` | 初始定位 + rail scroll / resize 监听 | 147-157 |
| `syncNavToPage()` | pageshow 时恢复 active/aria/图标/pill | 160-172 |
| `activateNavTarget()` | 旧项回退、新项形变、pill/neck 目标、press 反馈 | 178-211 |
| `mountShell()` | 渲染 rail/topbar、hydrate Morphicons、initFusion/initChrome | 213-275 |
| `initChrome()` | 顶栏滚动、visibility、pageshow、点击拦截 | 279-335 |

### 当前点击链路

```
click .nav-item
  └─ document click (capture=false)  shell.js:300
      ├─ activateNavTarget(a)  shell.js:178
      │   ├─ prev.classList.remove('active')
      │   ├─ morphTo(prev, idle)
      │   ├─ next.classList.add('active')
      │   ├─ morphTo(next, active)
      │   ├─ paintNav(next)
      │   ├─ placeFusion({animate:true})
      │   └─ neck.stretch (CSS keyframes)
      ├─ html.dataset.leaving = '1'  (非 reduced-motion)
      ├─ setTimeout 340ms → location.href
      └─ 新 document 完整加载
          ├─ HTML/CSS/JS 重新请求（部分缓存）
          ├─ mountShell()
          ├─ initFusion(active)
          ├─ .rail 动画 liquidRailIn (-16px → 0)
          ├─ .main 动画 liquidMainIn (translateY 10px → 0)
          └─ .page > * 动画 liquidRise 逐块
```

### 当前页面过渡视觉

- 离场：`html[data-leaving="1"] .main` → `opacity .32 + translateY(12px) scale(.994) + blur(3px)`，280/420ms（`liquid.css:833-836`）。
- 进入：`.main` `liquidMainIn` 0.55s、`.rail` `liquidRailIn` 0.55s、`.page > *` `liquidRise` 0.52s 逐块（`liquid.css:97, 388-392, 839-840`）。
- 导航 pill：460ms `--ease-liquid`（`liquid.css:259`）；页面在 340ms 跳转，**pill 动画尚未完成**。
- 跨文档没有共享状态；新页 pill 直接在目标位置出现。

---

## 4. 现有动效资产

| 资产 | 位置 | 可复用性 |
|---|---|---|
| Motion tokens（dur/ease/spring/liquid） | `tokens.css:154-163` | 高，统一时长/缓动来源 |
| `.page > * / .m-rise / .m-pop` | `components.css:470-492`、`liquid.css:388` | 高，页面内容入场 |
| Morphicons 2.0.2 + 45 图标 | `morphicon.js`、`icons.js`、`vendor/morphicons` | 高，保留 |
| 导航 pill / neck / weld / seam | `shell.js` + `liquid.css` | 部分；pill 保留，neck 需替换为真几何 |
| 图表绘制 / Tooltip | `charts.js:298`、`components.css:606-616` | 保留 |
| Viewer WebGL 渲染循环 | `viewport.js:69-77` | 保留；转场不得重建/遮挡 |
| Agent 轮询 / 确认计时器 | `agent_console.js:308,433-438`，`dispose()` 733 | 保留；SPA 方案需显式清理 |
| 页面隐藏暂停 | `shell.js:289-291`、`components.css` `html.is-hidden` | 保留 |

---

## 5. 页面生命周期与资源

| 页面 | 复杂资源 | 生命周期风险（若改 SPA） |
|---|---|---|
| viewer | `ToothViewport` + WebGLRenderer + TrackballControls + ResizeObserver + RAF loop | 必须 `dispose()`；否则 WebGL context / RAF / canvas 泄漏 |
| workbench | ToothViewport + AgentConsole + charts + stats polling | 需 dispose viewport/console；图表 DOM 替换 |
| agent | AgentConsole（轮询、确认计时器、会话状态） | 需 `dispose()`，否则重复请求/计时器 |
| segment | AgentConsole + 上传状态 + 任务列表 | 同上 |
| tasks/cases/qc/artifacts/overview | 图表 SVG、fetch 请求、行选中 | DOM 替换后需重新 fetch 与绑定 |
| character | 角色状态轮询、80 条时间线 | 需重建轮询 |
| knowledge | 搜索会话/引用 | 需重建会话 |
| settings | 健康轮询 | 需重建 |

`ToothViewport.dispose()` 已实现（`viewport.js:221-231`），`AgentConsole.dispose()` 已实现（`agent_console.js:733-737`），**但当前页面没有在 pagehide 调用**；MPA 卸载由浏览器回收，所以现状无泄漏。若采用 Swup/Barba 的容器替换，必须为每页补 teardown，否则会泄漏且重复绑定。这是本项目选择转场方案的关键约束。

---

## 6. 当前缺陷清单

1. **连接体不是真几何**：`.fusion-neck` 是 CSS 圆角胶囊 + 两个 orb；`neckStretch` 只是 scale 关键帧，没有 Bezier 颈桥、接触判定、断裂/回弹。
2. **MPA 断层**：离场 340ms 后整页替换；新页 rail/topbar/main 重新播放入场动画，视觉上像刷新。
3. **导航与页面状态不同步**：pill 460ms 动画在 340ms 被卸载；新页直接显示终态，缺少跨文档连续感。
4. **无共享元素**：标题、顶栏、内容区没有跨页承接。
5. **无预绘制过渡层**：旧页淡出到 32% 后浏览器可能先绘制新页空白/骨架，产生白闪。
6. **液态层在 ≤900px 被隐藏**：移动端完全没有融合视觉效果。
7. **玻璃层没有折射/边缘高光层次**：仅有 backdrop blur + 渐变；连接处缺少液态玻璃的镜面边缘。
8. **快速连点只处理导航状态**：没有页面过渡层的重定向/收束机制；veil 若加入需专门的最终目标策略。
9. **页面切换后旧动画**：MPA 卸载会自然清理，但 CSS 动画在离场与浏览器提交之间仍可能被截断。
10. **无统一 Motion Controller**：导航、页面、Morphicons、卡片各自使用 CSS 时长；没有跨状态的中断/重定向协议。

---

## 7. 必须保留 / 可以替换

### 必须保留
- 13 个独立页面与 Flask 路由（业务脚本、WebGL、图表、Agent 状态）。
- Morphicons 2.0.2 接入与 45 个本地图标。
- 现有 Motion tokens、卡片/图表/Toast/Modal 动画。
- Viewer 的 WebGL 生命周期、Agent 轮询、任务状态接口。
- 真实数据与业务状态，不得伪造。

### 可以替换 / 增强
- `.fusion-neck` 及其 orbs → 真几何 Bezier 颈桥 + 弹簧 + 高光。
- 340ms 离场 + 新页 shell 入场 → 统一 Page Transition Controller（液体圆幕 + 预绘制 + 共享导航状态）。
- 新页 rail/topbar 入场动画 → 过渡期间不重播，保持“同一工作空间”连续。
- 移动端隐藏融合层 → 保留缩小版融合桥（至少视觉可见）。
- 导航点击的 `setTimeout` 协议 → 统一 `NavigationMotionController`，支持中断/重定向。

---

## 8. 外部技术适配矩阵（占位，待研读报告回填）

| 技术 | 适配 RE.0 | 结论 |
|---|---|---|
| fluidkit 真几何 + clip-path | 无 React；几何/张力可移植；需自写弹簧 | 候选主路径 |
| liquid-taffy goo + rim | 算法可借鉴；GSAP/React 不可用；Safari HTML filter 风险 | 仅小面积/边框参考 |
| gooey-react SVG filter | 20 行可移植；边缘/兼容性一般 | 备选/降级 |
| liquid-orb-navigation | 待研读 | 待定 |
| liquid-glass-js | 待研读 | 待定 |
| liquid-glass-nav | 待研读 | 待定 |
| Barba.js | 容器替换，需全站 teardown | 高风险，暂不采用 |
| Swup | 同上，页面脚本重初始化成本高 | 高风险，暂不采用 |
| View Transitions | 跨文档保留 MPA 生命周期；浏览器支持受限 | 可作渐进增强，非唯一依赖 |

---

## 9. 审计结论

1. RE.0 的 MPA 架构本身不是问题；问题在于**跨文档没有承接层**，以及**融合层只是 CSS 造型**。
2. 最安全的路线是：**保留 MPA**，用预绘制的液体过渡层 + 共享导航状态承接两个文档；导航连接体改为真几何 Bezier 颈桥 + 弹簧。
3. 不采用 Swup/Barba 的容器替换，除非为 13 页全部补齐 teardown；这会触碰 Viewer/Agent 核心生命周期，风险高于收益。
4. 外部仓库中，fluidkit 的几何/张力与 gooey-react 的 goo 基线最可移植；liquid-taffy 的 rim/goo 适合小面积；具体结论以《GitHub 候选仓库深度研读报告》为准。
