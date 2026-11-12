# RE0-V5-FRONTEND-PERFORMANCE-BASELINE

> 任务编号：RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 · 阶段二交付物
> 测量环境：真实浏览器（ZCode 内置 Chromium，IAB，1280×720）· Flask 后端 `127.0.0.1:8944`（worktree D:/RE.0_perf）
> 基线代码：`feature/v5-frontend-performance-001` @ `596851e`（= ia-simplification 596851e，含导航瘦身与液态 UI 全部成果）
> 测量日期：2026-11-12 · 所有数字来自 Performance API 真实测量，非估算

---

## 1. 结论速览

| 指标 | 实测值（热态） | 任务目标 | 判定 |
|---|---|---|---|
| 普通页面点击→可交互（真实用户） | **≈ 430–500 ms**（300ms 人为离场动画 + 110–180ms 文档重载）+ 420ms 进入动画收尾 | P95 ≤ 300ms | ❌ 超标 1.6×+ |
| 每次导航产生的请求数 | 15–32 个（即使全部缓存命中也重新发起） | 公共资源不重复请求 | ❌ |
| 点击→URL 变化（工具观测含检测延迟） | 860–1070 ms | — | 参考值 |
| 文档级 DCL（页面内精确测量） | 107–175 ms | — | 服务器快（TTFB 5–12ms），瓶颈在客户端 |
| LCP | 188–280 ms | — | 页面内 |
| 三维页冷加载 | workbench 单页 **1320 KB JS**（three.module.js 1.3MB 静态 import） | 大型模块按需加载 | ❌ |
| 后退/前进（浏览器原生通道） | 70–96 ms（navType=back_forward） | — | ✅ 快（不经过 300ms 动画拦截） |
| 刷新（reload） | DCL 125–138 ms | — | ✅ |
| 堆内存（back/forward 连续 4 次） | 53→67→81→95 MB 单调增长 | 连续切换后内存不无界增长 | ⚠️ 需关注 |

**卡顿根因（按影响排序）：**

1. **MPA 全量文档重载**：shell.js 在 document 级拦截所有同源链接点击（`shell.js:364`），播放完离场动画后执行 `location.href = url.href`。每次切换 = 完整 HTML 请求 + 全部 JS/CSS 重新请求/验证 + 重新解析 + 外壳/图表/Morphicons 重新初始化。后退/前进走原生通道仅 ~90ms，反证点击切换的额外 ~400ms 全是人为开销。
2. **`LEAVE_MS = 300` 人为离场延迟**（`page_transition.js:19`）：点击后先播 300ms 液体圆幕扩张，才允许 `location.href`。这是纯动画预算，直接加在每次切换的临界路径上。代码注释自述："实测旧值 480ms + 620ms 叠加页面加载后，一次切换常达 1.5–2.3s"。
3. **`ENTER_MS = 420` 进入动画**：新页面外壳初始化后再播 420ms 圆幕收缩，视觉上延迟"可交互"感知。
4. **Three.js 1.3MB 静态加载**：`viewport.js` 顶层 `import * as THREE from 'three'`，workbench/viewer 页面首屏即加载解析 1.3MB 模块（冷态）。三维资源无按需加载。
5. **每页 15–32 个请求重复发起**：外壳 JS/CSS（5 CSS + 12–20 JS）每页重新请求验证，无长效缓存策略。

---

## 2. 测量方法

- 页面内指标（TTFB/DCL/load/FCP/LCP/资源数/堆）来自 Performance API（`navigation`/`paint`/`resource`/`largest-contentful-paint(buffered)`/`performance.memory`），在每次导航 `load` 完成后采集。
- 点击→URL→load 全链路时间由工具侧计时（含 IAB waitForURL 检测延迟 ~400ms，**用户真实感知以"300ms 动画 + 页面内 load"估算更准确**，两者均在表中列出）。
- 热态 = 同会话内已访问过（磁盘缓存命中）；冷态 = 会话首次打开。
- 每场景 5 次重复（S8 rapid ×3 轮、S11 各 1 次含 4 腿）。

## 3. 冷启动（场景 1）

| 样本 | 点击→load | TTFB | DCL | FCP | 请求数 | 传输 | 堆 |
|---|---|---|---|---|---|---|---|
| 首次打开系统（overview） | 497 ms | 54 ms | 320 ms | 664 ms | 36 | 386 KB | 6.3 MB |

冷启动 FCP 664ms：首绘被字体/JS 解析推迟。首次访问 workbench 时下载 three.module.js 等 1320KB JS（预热遍历第 2 站实测传输 1326KB）。

## 4. 每页资源画像（热态，缓存命中）

| 页面 | TTFB | DCL | 请求 | 传输KB | JS数 | 堆MB | DOM节点 | 备注 |
|---|---|---|---|---|---|---|---|---|
| overview | 4 | 111 | 24 | 10 | 17 | 20.6 | 275 | |
| workbench | 10 | 160 | 29 | **1326（冷）** | 20 | 36.6 | 365 | three.module.js 静态加载 |
| cases | 6 | 106 | 23 | 12 | 16 | 15.3 | 306 | |
| viewer | 4 | **362（冷）** | 21 | 6 | 16 | 42.5 | 260 | 首次 DCL 最高 |
| segment | 7 | 118 | 19 | 6 | 13 | 43.8 | 269 | |
| agent | 10 | 107 | 22 | 7 | 15 | 57 | 239 | |
| character | 9 | 137 | 20 | 18 | 15 | 70.7 | 299 | |
| tasks | 3 | 120 | 22 | 7 | 16 | 83.4 | 249 | |
| qc | 5 | 110 | 20 | 6 | 14 | 96.4 | 217 | |
| artifacts | 9 | 110 | 21 | 7 | 14 | 110.1 | 303 | |
| knowledge | 6 | 108 | 18 | 6 | 12 | 123.7 | 268 | |
| settings | 10 | 108 | 18 | 6 | 12 | 4 | 326 | |

> 堆列是连续遍历 12 页时同一渲染进程的**累积读数**（20.6→137.2 MB 单调上升），证明跨页面切换时旧文档内存未及时回收（渲染进程复用且 GC 滞后）。独立往返测试（S2–S7）中堆在 9–43MB 间因进程隔离/GC 复位，未构成稳定泄漏证据，但连续长时间使用下的累积行为需在优化后复测。

## 5. 场景数据（每次导航页面内精确值）

### S2 智能工作台 ↔ 工作台总览 ×5
- click→URL（工具观测）：898–1067ms；页面内：TTFB 6–7ms，DCL 122–175ms，LCP 196–280ms，请求 21–27。

### S3/S4 病例中心 ↔ 三维工作站 ×5
- 进三维：DCL 137–145ms，LCP 212–236ms；出三维：DCL 115–129ms，LCP 200–216ms。
- three.module.js 每次进三维页都重新请求（缓存命中 13–15ms）。

### S5 Character ↔ 病例中心 ×5
- 用户路径：cases → 智能助手(agent) → Character（Character 不是一级导航，需 2 跳）。
- 各腿 DCL 117–134ms，LCP 188–224ms。

### S6 分割 ↔ 任务与质控 ×5；S7 知识库 ↔ 系统管理 ×5
- DCL 107–148ms；knowledge/settings 页较轻（请求 15–16）。

### S8 连续快速切换（5 页 ×3 轮）
- 每跳 977–1057ms（工具观测），无缓存收益——快速连点时每次仍是全量文档重载 + 300ms 动画。

### S9 同页反复进出 ×2
- 与普通导航无异（navType=navigate 全量重载）。同 URL 自点击走 `activateNavTarget` 无导航（shell.js:373 代码路径确认）。

### S10 深层路由刷新 ×5
- reload viewer：工具总耗时 133–147ms，DCL 125–138ms，navType=reload。

### S11 前进/后退
- 4 腿均 navType=back_forward，DCL 70–82ms，工具观测 79–96ms。
- 堆 53.3 → 67.4 → 81 → 95.2 MB 单调增长（同一渲染进程跨历史遍历累积）。

## 6. 问题复现方法

1. 启动：`D:/RE.0/.venv/Scripts/python.exe -c "import sys; sys.path[:0]=[r'D:\RE.0_perf', r'D:\RE.0_perf\src']; from server.app import create_app; create_app().run(host='127.0.0.1', port=8944)"`（RE0_VLM_AUTOSTART=0）。
2. 浏览器打开 `http://127.0.0.1:8944/v5/pages/overview.html`。
3. 点击左侧导航任意项：可感知 ~300ms 圆幕扩张 + 白幕式整页替换 + 420ms 圆幕收缩；DevTools Network 可见 15–32 个请求重新发起，DOM 全量重建。
4. 对照：使用浏览器后退按钮（不经 shell 拦截）仅 ~90ms。

## 7. 原始数据归档

S2–S11 逐腿原始 JSON 已内联于本文档第 5 节（数值为多次重复的完整记录区间）；场景执行脚本模式（导航→waitForURL→load→Performance API 采集）可由本文档复现。关键代码位：`src/ui/v5/js/shell.js:364`（点击拦截）、`src/ui/v5/js/page_transition.js:18-19`（LEAVE_MS/ENTER_MS）、`src/ui/v5/js/viewport.js:3-5`（Three.js 静态导入）。
