# 13 页面导航与转场验收清单

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
验收方式：Playwright 驱动 Chromium 158 / Firefox 159 / WebKit 27.2，真实 DOM 点击与真实页面加载；非静态代码检查、非 HTTP 200 截图验收。
证据：`evidence/integration/liquid_nav_cycle.json`、`liquid_nav_matrix.json`、`liquid_regression_extra.json`、`business_test.json`。

---

## 1. 导航逐项点击（Chromium 1440×960）

从 overview 开始，依次点击 12 个导航入口，每次在点击后采样离场中间态，并在新页加载后采样最终态。

> 说明：下表圆幕 scale 为初版 480ms/620ms 时序下的采样值。2026-11-10 二次优化把离场/进入压缩为 **300ms/420ms**，功能与选中态结论不变；最终时序与实测总时长见 [INTEGRATION_REPORT.md](./INTEGRATION_REPORT.md) §4 与 [PERFORMANCE_REPORT.md](./PERFORMANCE_REPORT.md) §9。

| # | 目标 | 选中态（点击后立即） | Morphicon 目标 | 离场中桥长 | 圆幕 scale（220ms） | 最终桥长 | 最终 pill / 期望 | 结果 |
|---|---|---|---|---|---|---|---|---|
| 1 | workbench | workbench | layout-panel-top | 286 | 0.307 | 261 | 79.75 / 79.75 | PASS |
| 2 | cases | cases | folder-open | 281 | 0.308 | 261 | 131.75 / 131.75 | PASS |
| 3 | viewer | viewer | scan | 282 | 0.220 | 261 | 183.75 / 183.75 | PASS |
| 4 | agent | agent | sparkles | 285 | 0.221 | 255 | 271.50 / 271.50 | PASS |
| 5 | segment | segment | scan-line | 284 | 0.094 | 255 | 323.50 / 323.50 | PASS |
| 6 | tasks | tasks | clipboard-check | 286 | 0.220 | 261 | 411.25 / 411.25 | PASS |
| 7 | qc | qc | shield-check | 284 | 0.094 | 261 | 463.25 / 463.25 | PASS |
| 8 | artifacts | artifacts | package-check | 287 | 0.307 | 261 | 515.25 / 515.25 | PASS |
| 9 | knowledge | knowledge | book-marked | 278 | 0.220 | 243 | 603.00 / 603.00 | PASS |
| 10 | settings | settings | sliders-horizontal | 287 | 0.575 | 243 | 655.00 / 655.00 | PASS |
| 11 | character | character | smile-plus | 273 | 0.401 | 243 | 707.00 / 707.00 | PASS |
| 12 | overview | overview | layout-dashboard | 162（远距拉伸） | 0.307 | 261 | 27.75 / 27.75 | PASS |

每次点击同时验证：

- `.nav-item.active` 数量恒为 1，且 `aria-current="page"`；
- Morphicons 的 SVG path `d` 在 220ms 时既不同于 idle 形态，也不同于最终形态（真实插值）；
- 液态桥 `d` 长度随弹簧变化，`data-state="moving"`；
- 选中胶囊 `--pill-y` 处于起点与终点之间，证明弹簧滞后而非瞬移；
- 新页最终 `re0-nav-enter` / `re0-nav-leaving` 均已清除，`#liquidVeil` 已隐藏；
- 最终 `--pill-y` 与目标项中心误差 < 2px；
- 页面横向溢出 0；控制台错误 0。

---

## 2. 13 页面静态接入验收

### Chromium 1440×960

| 页面 | active | 桥长 | 横向溢出 | 控制台错误 | 结果 | 截图 |
|---|---|---|---|---|---|---|
| 入口 `/v5/` | — | — | 0 | 0 | PASS | [entry](./evidence/integration/matrix-chromium-entry-1440.png) |
| overview | overview | 261 | 0 | 0 | PASS | [overview](./evidence/integration/matrix-chromium-overview-1440.png) |
| workbench | workbench | 261 | 0 | 0 | PASS | [workbench](./evidence/integration/matrix-chromium-workbench-1440.png) |
| cases | cases | 261 | 0 | 0 | PASS | [cases](./evidence/integration/matrix-chromium-cases-1440.png) |
| viewer | viewer | 261 | 0 | 0 | PASS | [viewer](./evidence/integration/matrix-chromium-viewer-1440.png) |
| agent | agent | 264 | 0 | 0 | PASS | [agent](./evidence/integration/matrix-chromium-agent-1440.png) |
| segment | segment | 255 | 0 | 0 | PASS | [segment](./evidence/integration/matrix-chromium-segment-1440.png) |
| tasks | tasks | 261 | 0 | 0 | PASS | [tasks](./evidence/integration/matrix-chromium-tasks-1440.png) |
| qc | qc | 261 | 0 | 0 | PASS | [qc](./evidence/integration/matrix-chromium-qc-1440.png) |
| artifacts | artifacts | 261 | 0 | 0 | PASS | [artifacts](./evidence/integration/matrix-chromium-artifacts-1440.png) |
| knowledge | knowledge | 243 | 0 | 0 | PASS | [knowledge](./evidence/integration/matrix-chromium-knowledge-1440.png) |
| settings | settings | 243 | 0 | 0 | PASS | [settings](./evidence/integration/matrix-chromium-settings-1440.png) |
| character | character | 243 | 0 | 0 | PASS | [character](./evidence/integration/matrix-chromium-character-1440.png) |

### 375×812

13/13 页面横向溢出均为 0；rail 宽度 68px；移动端桥仍保留（路径长度 240+，半径缩小）；`re0-nav-enter/leaving` 无残留。

- [overview 375](./evidence/integration/matrix-chromium-overview-375.png)
- [viewer 375](./evidence/integration/matrix-chromium-viewer-375.png)
- [Firefox overview 375](./evidence/integration/matrix-firefox-overview-375.png)
- [WebKit overview 375](./evidence/integration/matrix-webkit-overview-375.png)

### Firefox / WebKit

三引擎 × 13 页 × 两种视口共 78 个页面加载用例全部 PASS：

- Firefox：桌面 13/13，375 13/13，导航交互 PASS，reduced PASS；
- WebKit：桌面 13/13，375 13/13，导航交互 PASS，reduced PASS；
- 控制台错误：0。

关键截图：

- [Firefox overview](./evidence/integration/matrix-firefox-overview-1440.png)
- [Firefox viewer](./evidence/integration/matrix-firefox-viewer-1440.png)
- [WebKit overview](./evidence/integration/matrix-webkit-overview-1440.png)
- [WebKit viewer](./evidence/integration/matrix-webkit-viewer-1440.png)

---

## 3. 专项交互验收

| 场景 | 操作 | 期望 | 实测 | 结果 |
|---|---|---|---|---|
| 快速连点 | cases → 120ms → tasks → 120ms → qc | 只导航到 qc，只保留 qc active | URL `/v5/pages/qc.html`，active=`qc`，无残留类名 | PASS |
| 进入期间再次点击 | tasks 进入未结束时点击 artifacts | 离场圆幕不被进入清理函数隐藏 | 最终 artifacts，圆幕正常隐藏 | PASS |
| 前进 / 后退 | overview → cases → tasks → qc，后退两次、前进两次 | active 与 URL 一致 | tasks / cases / tasks / qc 全部正确 | PASS |
| 入口页离场 | `/v5/` 点击工作台入口 | 圆幕从入口卡片扩张，新页选中 workbench | 已测 | PASS |
| 品牌返回 | 工作台点击左上 RE.0 | 圆幕回入口页，入口无残留遮挡 | 已测 | PASS |
| 减少动态 | reduced-motion 点击 cases | 无圆幕、无 spring、立即导航 | Chromium 122–130ms、Firefox 227–234ms、WebKit 159–174ms 完成 URL 切换 | PASS |
| 页面隐藏 | 运行弹簧动画时触发 visibilitychange | 取消 rAF，恢复后重新对齐 | raf 31 → 0，state idle；恢复后 bridge 248、pill 27.75px | PASS |

离场中间态截图：[nav-mid-leave.png](./evidence/integration/nav-mid-leave.png)

录屏：[nav-transition-recording.webm](./evidence/integration/nav-transition-recording.webm)（overview → viewer → cases → overview）

---

## 4. 业务回归（同一套 V5 代码）

| 业务 | 验证点 | 结果 |
|---|---|---|
| 总览 | 真实统计、2 个图表、Tooltip | PASS |
| 病例 | 真实病例行、详情、报告图、表格宽度 | PASS |
| 三维工作站 | STL 网格 2 个、canvas、线框、牙位显隐 Morphicons | PASS |
| Agent | 真实工具能力回答 | PASS |
| 分割 | 上传 STL、文件 chip、生成计划、确认区 | PASS |
| QC | WARNING 报告、15 项检查、28 牙位、2 图表 | PASS |
| 任务 | 50 行、详情、时间线 | PASS |
| 产物 | 9 个文件、4 张图、下载按钮 | PASS |
| 知识库 | 5 条真实引用、1617 篇索引 | PASS |
| Character | 标签切换、80 条时间线、运行时在线 | PASS |
| 设置 | 4/6 健康层、14 工具、14 能力 | PASS |
| 入口 | 12 个入口链接全部 200 | PASS |

转场后复杂组件：

- overview → viewer：meshes=2，WebGL frame 22 → 37（持续渲染）；
- viewer → cases：表格 2 行正常；
- cases → overview：统计值与离开前完全一致，图表 2 个 SVG 正常。

---

## 5. 结论

- 13 个页面全部接入并通过导航 / 转场验收；
- 12 个导航项逐一点击均产生完整视觉链路：Morphicons 形变 → 选中背景弹簧迁移 → 液态桥拉伸/回弹 → 圆幕离场 → 新页圆幕收缩 → 选中态落位；
- 快速连点、进入期间再次点击、历史导航、入口页、reduced-motion、隐藏恢复均无状态错乱；
- 无控制台错误、无横向溢出、无输入阻塞。

**验收结果：PASS（功能与跨浏览器）；整体交付建议 PASS_WITH_WARNINGS（绝对 GPU 帧率未验证，历史导航为原生降级）。**
