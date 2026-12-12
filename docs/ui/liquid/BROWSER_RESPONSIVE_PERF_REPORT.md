# 浏览器、响应式与性能测试报告

任务：`RE0-V5-LIQUID-FUSION-002`
日期：2026-11-10
测试服务：`http://127.0.0.1:8030`（隔离数据根 `.runtime/liquid_test`）
证据：`docs/ui/liquid/evidence/browser_matrix.json`、`perf_test.json`、`cpu_test.json`、`page_audit.json`

---

## 1. 浏览器矩阵

Playwright 1.65，Chromium / Firefox / WebKit 三个引擎。

| 引擎 | 桌面 13 页 | 375px 13 页 | 横向溢出 | 控制台错误 | backdrop-filter | reduced-motion |
|---|---|---|---|---|---|---|
| Chromium | 13/13 | 13/13 | 0 | 0 | 13/13 | animation none, 1e-06s |
| Firefox | 13/13 | 13/13 | 0 | 0 | 13/13 | animation none, 1e-06s |
| WebKit | 13/13 | 13/13 | 0 | 0 | 13/13 | animation none, 1e-06s |

合计 78 次页面加载（3 引擎 × 13 页 × 2 尺寸），**0 横向溢出、0 控制台错误**。

跨引擎视觉抽查：

- [firefox-overview-1440.png](evidence/firefox-overview-1440.png)
- [webkit-cases-1440.png](evidence/webkit-cases-1440.png)

说明：WebKit 为 Playwright WebKit 构建，在 Windows 上模拟 Safari 渲染，非物理 iOS Safari。

---

## 2. 响应式

| 断点 | 布局策略 |
|---|---|
| >1500px | 12 列内容最大 1600；工作台右栏 400；视口 264/1fr/340 |
| 1320px | 页面 padding 26；病例/产物详情 340；视口隐藏右栏 |
| 1180px | 工作台单列；病例/任务/知识库/设置单列；Character 2 列 |
| 900px | 导航 68px 图标栏（隐藏文字/分组标签/版本）；页面标题 25px；洞察条换行 |
| 720px | 页面 padding 18/16；统计 2 列；视口工具条整行换行；meta 移到底部 |
| 480px | 统计 1 列；筛选按钮铺满；Toast 全宽；工作台面板 1 列 |

### 375px 关键修复

- 工作台/视口工具条不再与场景信息重叠（[workbench-375.png](evidence/workbench-375.png)、[viewer-375.png](evidence/viewer-375.png)）。
- 病例图表 `minmax(340px,1fr)` 在 375px 不再溢出；搜索框不再强制 260px。
- Character 时间线/Agent 行改为换行，消除 24–27px 溢出。
- 导航隐藏纵向文字版本号，避免 68px 图标栏内逐字换行。
- 全站 `document.scrollWidth - clientWidth = 0`（39/39 移动加载）。

---

## 3. 性能

### 3.1 总览页加载

| 指标 | 值 |
|---|---|
| 实际墙钟（含网络/等待） | 988ms |
| DOMContentLoaded | 268ms |
| loadEventEnd | 268ms |
| 资源数 | 31 |
| 传输量 | 570KB |
| Long Task（>50ms） | 0 |
| 最大 Long Task | 0ms |

### 3.2 主线程占用（CDP Performance，2.5s 空闲窗口）

| 页面 | TaskDuration | ScriptDuration | 说明 |
|---|---|---|---|
| 总览 | 6ms | 1ms | 0.24% 主线程 |
| 任务中心（50 行 + 图表） | 5ms | 1ms | 0.20% |
| 三维工作站（2 meshes / 194 triangles） | 111ms | 5ms | 4.4%，含 WebGL 渲染循环 |
| Character | 16ms | 1ms | 0.64% |

### 3.3 导航动画

- 600ms 观察窗口：TaskDuration **29ms**、Script 3ms、Layout 2ms、Style 8ms（约 4.8% 主线程）。
- Long Task：1 次 55ms（点击瞬间的样式/布局与路由请求），无持续长任务。
- 使用 `transform`/`opacity`，pill/neck 两个小元素 `will-change`；无布局抖动。

### 3.4 三维 Viewer

- 加载 1163ms（真实 STL，2 meshes / 194 triangles / 2 draw calls）。
- STL 解析 Long Task：114ms、207ms 各一次（加载期一次性，非交互期）。
- 交互：线框、牙位显隐、工具按钮均即时响应。
- 玻璃层未覆盖画布；`.viewer-stage` 无 `backdrop-filter`。

### 3.5 动画暂停

`document.documentElement.classList.add('is-hidden')` 后：

- `body::before` animation-play-state = `paused`
- `.rail` animation-play-state = `paused`

### 3.6 Headless FPS 说明

Playwright headless 环境将 rAF 限制在约 4–11 FPS（无真实显示器垂直同步），因此 rAF 采样不能代表用户显示器上的帧率。本报告不引用 FPS 作为结论，改用：

- 主线程 TaskDuration（真实 CPU 占用）；
- Long Task 数量与时长；
- 是否使用合成层友好属性（transform/opacity）；
- 是否新增持续 rAF 循环（结论：未新增）。

---

## 4. 结论

- 三引擎桌面/移动布局稳定，0 溢出、0 错误。
- 新玻璃层没有引入持续脚本开销；总览/任务页空闲主线程 <0.3%。
- 导航动画主线程成本 29ms/600ms，无持续长任务。
- Viewer 的玻璃工具栏不覆盖画布，STL 加载 long task 为一次性解析。
- 结论：**无明显性能退化**；物理低端设备与真机 Safari 需后续观察（见风险清单）。
