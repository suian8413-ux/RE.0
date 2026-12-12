# RE.0 V5 Liquid Fusion 设计规范

任务：`RE0-V5-LIQUID-FUSION-002`
适用：V5 全部 13 个页面（入口页 + 12 个业务页）
状态：已落地（2026-11-10）
样式层：`src/ui/v5/css/tokens.css`、`src/ui/v5/css/liquid.css`

---

## 1. 设计概念

**同一块玻璃拉出的工作站。** 左侧导航与主内容不再是两个互不相干的圆角矩形，而是：

1. 共用同一条环境光与雾白基座；
2. 通过顶部/底部**玻璃焊点**与竖向**湿接缝**连续过渡；
3. 当前导航项伸出一条**液态触手（fusion neck）**进入内容区；
4. 导航选中背景是一块会滑动的**液态选中块（fusion pill）**，而非每一项各自高亮。

关键词：连续、柔和曲面、内反射、层次阴影、可读性优先。

---

## 2. 几何规范

| 项 | 值 | 说明 |
|---|---|---|
| 外壳内缩 `--shell-inset` | 12px | 与视口边缘留出环境光 |
| 导航宽度 `--rail-w` | 258px | 桌面；≤900px 收为 68px 图标栏 |
| 导航/内容缝隙 `--rail-gap` | 14px | 液态连接发生区 |
| 外壳圆角 `--fusion-radius` | 30px | 导航左侧 32px，右侧 24px，形成方向感 |
| 顶栏高度 `--topbar-h` | 64px | 粘性吸顶，顶部圆角与主面板一致 |
| 页面内边距 | 30 / 34 / 60px | 窄屏降为 18/16/40、12px |
| 内容最大宽度 | 1600px | 避免超宽屏信息拉散 |
| 导航项高度 `--nav-h` | 46px（≤900px 44px） | 选中块与项同高，滑动时不错位 |

主面板左边缘 = `258 + 12 + 14 = 284px`；导航右边缘 = `270px`，液态触手跨过 14px 缝隙并进入内容区约 20px，但不侵入正文（正文左内边距 34px）。

---

## 3. 材质层级

玻璃不是全站滥用，而是**分层使用**：

| 层级 | 组件 | 材质配方 | 目的 |
|---|---|---|---|
| L0 环境 | `body.app-bg` | 四组径向渐变 + 缓慢漂移 | 为玻璃提供可被模糊的颜色源 |
| L1 导航 | `.rail` | `blur(40px) saturate(1.8)` + 62%→36% 白 + 顶部高光 | 最明显的液态玻璃 |
| L2 内容面 | `.main` | 58%→36% 白，**不加 backdrop blur** | 有玻璃色温，但正文保持像素级清晰 |
| L3 顶栏 | `.topbar` | `blur(24px)` + 内反射 + 底部彩线 | 滚动时悬浮层次 |
| L3 功能条 | `.case-filter`、`.ov-insight` | `blur(18–20px)` | 筛选/洞察与内容分层 |
| L4 浮层 | `.modal`、`.toast`、`.char-widget`、`.ac-confirm` | `blur(22–40px)` + 白色边缘 + 大阴影 | 明确的“悬浮玻璃” |
| L5 内容 | `.panel`、`.stat`、`.chart-card`、`.viewer-stage` | 实底白/深色，**不模糊** | 医学影像、图表、表格清晰 |

约束：`.chart-card`、`.viewer-stage`、`.stat` 不加 `backdrop-filter`，由静态守卫 L12 固化。

### 3.1 关键 token

```css
--glass-strong: rgba(255,255,255,.80);
--glass: rgba(255,255,255,.58);
--glass-blur-strong: blur(40px) saturate(1.8);
--glass-shadow:
  inset 0 1px 0 rgba(255,255,255,.9),
  inset 0 -1px 0 rgba(255,255,255,.28),
  0 2px 6px rgba(18,32,27,.04),
  0 30px 64px -40px rgba(12,48,40,.42);
--glass-sheen: linear-gradient(115deg,
  rgba(255,255,255,.62) 0%, rgba(255,255,255,.10) 34%,
  rgba(255,255,255,0) 58%, rgba(255,255,255,.28) 100%);
```

### 3.2 浏览器降级

```css
@supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px))) {
  .rail, .topbar, .modal, .toast, .char-widget-card { background: rgba(255,255,255,.94); }
  .vp-toolbar, .vp-tool { background: rgba(10,22,24,.92); }
}
```

---

## 4. 液态连接的构成

### 4.1 焊点（weld）

顶部/底部各一块 60×38–46px 的玻璃，左侧压住导航 28px，右侧压住主面板，使用单侧大圆角形成“材料被拉过去”的曲面。

### 4.2 湿接缝（seam）

14px 缝隙中央一条 2px 竖向高光，从上到下由透明 → 白 → 青绿/青蓝 → 白 → 透明，`filter: blur(.35px)`，让两个面板看起来由同一块玻璃切开。

### 4.3 液态触手（neck）

- 位置：当前导航项垂直中心，`position: fixed`，JS 用 `--nav-y` 驱动 `translate3d`。
- 形状：44%–56% 不规则圆角 + 两端 `fn-orb` 液滴，避免“标签”感。
- 颜色：跟随当前导航项的双色渐变（`--fusion-a` / `--fusion-b`），与选中块一致。
- 点击时播放 `neckStretch`（0.5s）与 `orbPulseA/B`，模拟液体黏连拉伸。
- 滚动导航时隐藏到不可见项之外（`opacity: 0`）。

### 4.4 选中块（pill）

- 导航内唯一的绝对定位元素，`--pill-y` 由 JS 计算，`transform: translate3d` 平移。
- 切换 460ms `--ease-liquid`，快速连点时从当前插值位置继续，不做重置。
- 渐变按 12 个导航项分配（见 §5），旧项文字/图标立即退出，新项进入。

---

## 5. 色彩体系

### 5.1 五色基座（保留并加深）

| 语义 | soft | line | deep | 用途 |
|---|---|---|---|---|
| 薄荷绿 | `#e1f4ee` | `#b9e3d7` | `#0a6a59` | 主操作、成功、临床 |
| 青蓝 | `#e7f1fc` | `#c8ddf5` | `#1b5a9f` | 信息、任务、链接 |
| 薰衣草紫 | `#eeebfa` | `#d5cff0` | `#5046a0` | Agent / 智能分析 |
| 柔和橙 | `#fdf1e2` | `#f0d8b8` | `#8e5113` | 待确认、提示、分割 |
| 浅粉 | `#fbeaf1` | `#efcbda` | `#923e5f` | 病例、质量、Character |

### 5.2 语义状态

成功 `#0b8a68` / 警告 `#a56a12` / 失败 `#b83730` / 运行 `#256fc4` / 空闲 `#60726a`。

总览页按真实数据动态着色：
- 等待确认 > 0 → 橙色，0 → 薄荷绿；
- QC 通过率 ≥90% → 绿，70–89% → 橙，<70% → 红，未评估 → 紫。
- 不改统计口径，只改视觉映射。

### 5.3 12 个导航项的独立强调色

| 导航 | 渐变 | 分组 |
|---|---|---|
| 工作台总览 | `#0b7d69 → #1f6fb8` | 临床 |
| 工作台 | `#1f6fb8 → #6a5bc0` | 临床 |
| 病例管理 | `#a84e71 → #b46a1c` | 临床 |
| 三维工作站 | `#6a5bc0 → #256fc4` | 临床 |
| Agent 工作区 | `#6a5bc0 → #a84e71` | 智能 |
| 分割工作区 | `#b46a1c → #a84e71` | 智能 |
| 任务中心 | `#a84e71 → #6a5bc0` | 质量 |
| QC 质控 | `#0b7d69 → #2a8f86` | 质量 |
| 文件与产物 | `#b46a1c → #0b7d69` | 质量 |
| 知识库 | `#256fc4 → #0b7d69` | 系统 |
| 系统设置 | `#4a5a54 → #6a5bc0` | 系统 |
| Character | `#a84e71 → #6a5bc0` | 系统 |

所有渐变起始色对白字对比 ≥ 4.5:1（深色端更高）。

---

## 6. 布局节奏

原则：**一行放不下就换两行，不为紧凑而压缩。**

- 页面标题 30px（窄屏 23–25px），标题下 54px 三色渐变短线。
- 统计卡最小高度 172px，数字 40px，内边距 24px。
- 面板头 58px、面板体 20px、面板脚 14px。
- 列表行高 ≥60px；表格单元格 14×18px；长 case id 允许 `overflow-wrap:anywhere`。
- 按钮 36px（sm 30 / lg 44），分两行时 `row-gap: 8px`。
- 工作台/三维工作站不再锁死单屏：`min-height` + `clamp()`，空间不足允许页面纵向滚动。
- 任务中心 5 张统计卡桌面固定一行，≤1240px 变 3 列、≤900px 2 列、≤480px 1 列。
- 病例/任务/产物筛选条 `flex-wrap`，窄屏搜索框独占一行。
- 375px 全站 0 横向溢出。

---

## 7. 动效规范

| 场景 | 时长 / 缓动 | 说明 |
|---|---|---|
| 导航选中块迁移 | 460ms `--ease-liquid` | 位移 + 局部拉伸，不做旋转 |
| 液态触手拉伸 | 500ms `--ease-liquid` | scaleY 1.35 → 0.86 → 1 |
| 页面离场 | 280ms opacity / 420ms transform | 主内容下移 12px + 3px 模糊，导航保持可见 |
| 页面进入 | 520ms `--ease-out` | 内容块 14px 上升，逐块 45ms 延迟 |
| 导航图标形变 | Morphicons spring | 真实 path 插值 |
| 按钮/卡片反馈 | 160–280ms | 不改业务状态 |
| 数字滚动 | 900ms | 仅真实数据变化 |

### 7.1 导航点击时序（关键）

```
0ms     用户点击
0ms     旧项 active 移除 + 图标回退；新项 active + 图标形变；pill/neck 开始 460ms 迁移
0–280ms 主内容淡出、下移、轻微模糊（视觉响应立即发生）
340ms   浏览器开始导航（不等待 460ms 动画完成）
~435ms  新页面到达，播放 520ms 进入动画；新页 active 由服务端渲染的 active 决定
```

快速连点：每次点击重定向 pill/neck 目标并重置 340ms 导航计时器；最终只导航到最后一次点击目标，不累积动画。

`prefers-reduced-motion: reduce`：所有过渡/关键帧时长降为 ~0，图标直接切换到目标形态，导航立即发生（实测 104ms，主要为页面加载）。

### 7.2 中断与状态一致性

- 导航状态以 URL/页面 `active` 为准；`pageshow`（含 bfcache）调用 `syncNavToPage()` 重新对齐 active、aria-current、图标和 pill 位置。
- 同页点击不触发导航，只播放一次按压反馈。
- 页面隐藏时暂停非必要光效；三维 Viewer 渲染循环不受影响。

---

## 8. 可访问性

- 导航保持原生 `<a href>`，支持键盘 Enter / 新标签页 / 修饰键；动效层不拦截这些行为。
- 当前项 `aria-current="page"`；液态连接层全部 `aria-hidden="true"`。
- 文字对比：正文 `--ink` ~17:1，次级 `--ink-3` ≥5:1；选中项白字在深色渐变上 ≥4.5:1。
- 焦点样式沿用系统 focus-visible；不因玻璃层移除。
- 支持 `prefers-reduced-motion`，不依赖动画传达唯一信息。

---

## 9. 性能约束

- 只有导航、顶栏、功能条、浮层使用 `backdrop-filter`；面积最大的 `.main` 不使用。
- 液态连接使用 `transform`/`opacity`，避免触发布局；`will-change` 仅用于 pill/neck 两个小元素。
- 不新增独立 rAF 动画循环；复用现有 Motion Design System token。
- 页面隐藏时 `animation-play-state: paused`。
- Viewer 场景信息与工具条分层，不覆盖三维画布中心。

---

## 10. 文件与验收

- 样式：`src/ui/v5/css/tokens.css`、`src/ui/v5/css/liquid.css`
- 外壳与导航：`src/ui/v5/js/shell.js`、`src/ui/v5/js/icons.js`
- 静态守卫：`tests/test_v5_liquid_fusion.mjs`（20 项）
- 浏览器/导航/业务/性能证据：`docs/ui/liquid/evidence/`
- 最终视觉：`docs/ui/liquid/evidence/overview-1440.png`
