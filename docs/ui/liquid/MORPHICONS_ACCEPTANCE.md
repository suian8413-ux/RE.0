# Morphicons 使用与形态变换验收记录

任务：`RE0-V5-LIQUID-FUSION-002`
范围：左侧 12 个导航项的点击形态变换
数据：Lucide 0.544（ISC），本地 `src/ui/v5/js/icons.js`，45 个图标
运行时：`src/ui/v5/js/vendor/morphicons` + `src/ui/v5/js/morphicon.js`

---

## 1. 导航图标对

| # | 导航 | idle | active | 语义 |
|---|---|---|---|---|
| 1 | 工作台总览 | `layout-grid` | `layout-dashboard` | 四宫格 → 仪表盘布局 |
| 2 | 工作台 | `layout-panel-left` | `layout-panel-top` | 左栏布局 → 顶栏布局 |
| 3 | 病例管理 | `folder` | `folder-open` | 合上文件夹 → 打开 |
| 4 | 三维工作站 | `box` | `scan` | 模型盒 → 扫描框 |
| 5 | Agent 工作区 | `bot` | `sparkles` | 机器人 → 智能闪光 |
| 6 | 分割工作区 | `sparkle` | `scan-line` | 单点智能 → 扫描线 |
| 7 | 任务中心 | `list-checks` | `clipboard-check` | 清单 → 完成板 |
| 8 | QC 质控 | `shield` | `shield-check` | 盾牌 → 通过盾牌 |
| 9 | 文件与产物 | `folder-archive` | `package-check` | 归档 → 校验包 |
| 10 | 知识库 | `book-open` | `book-marked` | 打开书 → 书签 |
| 11 | 系统设置 | `settings` | `sliders-horizontal` | 齿轮 → 滑杆 |
| 12 | Character | `smile` | `smile-plus` | 笑脸 → 强化角色 |

12 个 active 图标全部来自 21 个新增的本地 Lucide SVG（其余为既有 `bot`/`sparkle`/`settings`），无远程运行时依赖。

---

## 2. 实现方式

```js
// shell.js
import { morphMarkup, hydrateMorphIcons, morphTo } from './morphicon.js';

// 初始：active 页渲染 active 图标，其余渲染 idle
morphMarkup(item.id === activeId ? item.iconActive : item.icon, {
  size: 18, spring: 'snappy', sw: 1.9,
});

// 点击：旧项回退 + 新项形变（真实 path 插值）
morphTo(prevSlot, prev.dataset.idleIcon);
morphTo(nextSlot, next.dataset.activeIcon);
```

- `morphTo` 只在真实点击/状态切换时调用，不在定时器或装饰动画中调用。
- 图标槽位为 `<span class="mico" data-mi="...">`，`hydrateMorphIcons(rail)` 在 shell 渲染后统一初始化。
- vendor 加载失败时保留静态 SVG 兜底（`morphMarkup` 先输出占位，hydrate 失败不阻断导航）。
- `prefers-reduced-motion` 由 Morphicons 原生策略与 CSS 双重降级：状态立即切换，不做长 path 插值。

---

## 3. 验收方法与证据

Playwright 逐个点击 12 个导航项，在点击后持续采样（rAF + sessionStorage，跨越页面跳转仍可读）：

- 目标项 `path.d` 与点击前是否不同；
- 旧项 `data-mi` 是否回到 idle；
- 选中块 transform 是否变化；
- 最终页面 active / aria-current / 图标是否一致。

结果（`evidence/nav_matrix.json`）：

| 指标 | 结果 |
|---|---|
| 导航成功 | 12/12 |
| 目标图标 path 变化 | 12/12 |
| 旧项图标回退 | 12/12 |
| 选中块移动 | 12/12 |
| 最终 active 正确 | 12/12 |
| 控制台错误 | 0 |

动画中段截图：

- [nav-cases-mid.png](evidence/nav-cases-mid.png)：folder → folder-open，选中块已到病例管理。
- [nav-agent-mid.png](evidence/nav-agent-mid.png)：bot → sparkles，紫色 Agent 强调色。

---

## 4. 快速连点与中断

- 工作台 → 病例 → 任务 三连点：最终任务中心，图标 `clipboard-check`；被跳过的项回到 idle，无残留 active。
- `morphTo` 对同一槽位的连续调用以最新目标为准；Morphicons 的 spring 从当前形态继续，不重置为 idle。
- 页面导航在 340ms 时发生，早于 460ms 选中块动画结束；新页面用服务端渲染的 active 图标重新初始化，视觉连续。

---

## 5. 其他 Morphicons 使用面

本轮未推翻既有接入，继续复用：

- 刷新按钮：`refresh-cw` → `check`；
- 上传：`upload` → `check`；
- Agent 发送：`arrow-right` → `sparkle`；
- Viewer 牙位显隐：`eye` ⇄ `eye-off`（实测 11 号牙 visible true → false）；
- 搜索/确认/授权等：既有 8 个刷新入口与确认链路。

---

## 6. 结论

**PASS**：12 组导航图标均发生真实 path 形态变换，语义匹配；旧项回退、快速连点、前进后退、reduced-motion 均正确；无控制台错误。未新增第二套图标动画系统。
