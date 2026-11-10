# PHASE 3 — 跨浏览器与响应式验收报告

> 验收对象：RE.0 V5 全部 13 页
> 引擎：Chromium 157（本机 Chrome）、Firefox 1572（Playwright Gecko）、WebKit 27.2（Safari 引擎代理）
> 视口：1440×900 桌面 / 375×812 窄屏
> 结论：**三引擎全部页面可加载、无 JS 异常、375px 无页面级横向溢出；交互与三维视口可用。Safari 真机不可用，已如实登记。**

---

## 1. 环境与限制

| 项 | 现场 |
|---|---|
| 操作系统 | Windows（无 macOS，无法运行 Safari 真机） |
| Chromium | Chrome 157.0.8103.39，Playwright `channel: chrome` |
| Firefox | Playwright Firefox 1572（Gecko） |
| WebKit | Playwright WebKit 27.2（Safari 引擎代理，**不等于** macOS Safari 真机） |
| 视口 | 1440×900、375×812（桌面 UA，非真机触屏） |
| 服务 | 本地 Flask `127.0.0.1:8000`，真实 SQLite / output 数据 |

**限制声明**：Safari 真机、iOS Safari、Android 真机均未验收；375px 为浏览器视口模拟，不是物理设备。WebKit 结果仅作为 Safari 引擎兼容性的代理证据。

## 2. 结果总览

| 指标 | Chromium | Firefox | WebKit |
|---|---|---|---|
| 页面加载（13 页 × 2 视口） | 26/26 = 200 | 26/26 = 200 | 26/26 = 200 |
| JS 运行时异常 | 0 | 0 | 0 |
| 375px 页面级横向溢出 | 0/13 | 0/13 | 0/13 |
| 图表渲染（overview/cases/tasks/qc/character） | 全部 | 全部 | 全部 |
| Morphicons 水合（viewer/segment） | 13 / 1 | 13 / 1 | 13 / 1 |
| backdrop-filter 玻璃 | 生效 | 生效 | 生效 |
| 三维视口 | WebGL 可用，13/13 | WebGL 可用，13/13 | WebGL 可用，13/13 |
| 上传 / Toast / 弹窗 / 眼图标切换 | 全通过 | 全通过 | 全通过 |

总计 **78 次页面加载**（3 引擎 × 2 视口 × 13 页），状态 200，JS error = 0，`documentElement.scrollWidth == innerWidth`（375px）全部成立。

## 3. 桌面（1440×900）

- 13 页无横向溢出；左侧悬浮导航 244px；主内容 1176px。
- Liquid Glass：`backdrop-filter: blur(22px) saturate(1.25)` 在三引擎均生效；入口页无导航（门户形态）。
- 图表：overview 2、cases 3、tasks 2、qc 2、character 1（时间线面板可见时），SVG 正常。
- 三维工作站：Canvas 1 个，`STL 13 颗 · 下颌 · 不切割`，牙位 13/13，`.vp-empty` 隐藏。
- 无 JS 异常；无 CSS 特性缺失。

## 4. 375×812 窄屏

### 4.1 修复前发现的问题（真实测量）

| 页面 | 问题 | 根因 |
|---|---|---|
| overview / segment / tasks | 表格被 `.panel` 的 `overflow:hidden` 裁切，无法横向查看 | `.panel-body` 无横向滚动 |
| cases / tasks / qc | 图表卡固定 320px，超出 287px 内容区 | `.charts-row` 使用 `minmax(320px,1fr)` |
| workbench | Agent 快捷 chips 单条 305px，溢出并裁切 | `.chip` 不换行、无 `max-width` |
| workbench | 统计条 `.wb-insight` 内容溢出 20px，页面多 8px | 4 个 mini-stat 强制单行 |
| viewer / qc / artifacts | 病例下拉 `min-width:300px` 导致页面级横向滚动 | 内联 `min-width` |
| artifacts | 类型筛选 segmented 被裁切 | `.panel-head .tail` 不换行、无滚动 |
| settings | 长健康徽标 240px 被裁切 | `.layer-row` 不换行 |
| knowledge | 搜索框 `min-width:220px` + 按钮溢出 | 输入行不换行 |
| qc | `3 类检查 · 2 类 PASS` 徽标被裁切 | `.qc-hero` 子项不换行 / 中间块被压缩 |
| character | 时间线文本行溢出 59px | `.tl-row .txt` 无 `min-width:0` |

Firefox/WebKit 在修复前出现 8 / 25 / 25 / 25 / 80px 页面级横向溢出，Chromium 的表格与图表则被裁切（页面不滚但内容不可达）。

### 4.2 本轮响应式加固（全部为窄屏媒体查询，不改桌面端）

| 文件 | 改动 |
|---|---|
| `app.css` | 追加 `@media (max-width:720px)` 块：`.charts-row` 单列、`.panel-body` 横向滚动、`.panel-head` 换行、`.search-box` 可收缩、`.segmented` 横向滚动、`.ac-chips .chip` 换行、`.row` 换行、`.mono` 任意断行、`.qc-hero`/`.cap-row`/`.layer-row` 换行、`.wb-insight` 两列换行、`.qc-check` 换行 |
| `character.css` | `.cw-grid3 > *`/`.cw-card` `min-width:0`；`.tl-row .txt` `min-width:0` + `overflow-wrap:anywhere` |
| `viewer.html` / `qc.html` / `artifacts.html` | 病例下拉 `min-width:300px` → `min-width:min(300px,100%)` |
| `workbench.html` | 病例搜索框 `min-width:250px` → `min-width:min(250px,100%)` |

所有改动只影响 ≤720px；1440 桌面布局、图表宽度、统计卡尺寸未变。

### 4.3 修复后结果

- 三引擎 375px **页面级横向溢出 = 0**。
- 表格：全部进入可横向滚动的 `.panel-body` / `.table-wrap`（`scrollWidth > clientWidth` 且 `overflow-x:auto`）。
- 图表：宽度收敛到 263px，不裁切。
- 导航：折叠为 68px 图标栏，主内容起点 88px；导航项可点击、`title` 提供名称。
- 弹窗：overview“数据摘要”弹窗 327×346，完全位于 375×812 视口内，ESC 可关闭。
- 操作按钮：病例下拉、刷新、新建分割均可见；segmented 可滚动。
- Viewer：左右栏隐藏，视口 263×260（工作台 263×320），牙位列表可滚动，眼图标可用。
- Character：时间线、卡片、消息文本均在容器内。

## 5. 功能交互（三引擎一致）

| 交互 | Chromium | Firefox | WebKit | 证据 |
|---|---|---|---|---|
| segment 选择 .obj 文件 | PASS | PASS | PASS | 1 个附件 chip，`#dzIcon .mico` → `check`，规划按钮启用 |
| settings“刷新全部”Toast | PASS | PASS | PASS | 1 条 Toast“正在刷新全部真实状态” |
| overview“数据摘要”弹窗 | PASS | PASS | PASS | 弹窗可见、视口内、ESC 关闭 |
| viewer 牙位 eye ⇄ eye-off | PASS | PASS | PASS | `data-mi` eye → eye-off；aria-label 变“显示牙位 31”；13 个 morph-icon |
| 三维加载 | PASS | PASS | PASS | Canvas 1，13/13 颗，状态“STL 13 颗 · 下颌 · 不切割” |
| 图表 | PASS | PASS | PASS | 各页 `.chart-card` 均有渲染 |
| 玻璃材质 | PASS | PASS | PASS | 三引擎 `backdrop-filter` 计算值非 none |

## 6. 动画、降级与无障碍

### 6.1 reduced motion（实测）

Chromium 媒体模拟结果：

| 策略 | `matchMedia(reduce)` | `morph-icon.reducedMotion` | 点击后路径 | 60ms → 460ms |
|---|---|---|---|---|
| `reduce` | true | `user` | 60ms 内到达终态 | 保持稳定（跳变） |
| `no-preference` | false | `user` | 60ms 后继续变化 | 持续变化（动画） |

结论：`reducedMotion="user"` + 系统 reduce 时图标瞬跳；无设置时正常播放。

### 6.2 静态降级（实测）

用真实 `morphicon.js` 副本，仅把 vendor 路径改为不存在的文件：

- 结果：`.mico` 内 `svg=1`、`morph-icon=0`、`data-ready=1`，无 pageerror。
- 结论：vendor 缺失时自动回退静态 SVG，控件功能不受影响。

### 6.3 高频点击

viewer 牙位按钮连续 12 次（40ms 间隔）：无 JS 异常、13 个 morph 图标路径完整、最终 `data-mi` 与点击次数奇偶一致。未观察到竞争或崩溃。

## 7. 已知非阻塞项

| 项 | 证据 | 判定 |
|---|---|---|
| workbench/cases 各 11 个 `manifest.json` 404 | 旧样本目录无 manifest；`getManifest()` 捕获并显示“旧样本/未登记”，页面功能正常 | 预期资源 404，非 JS 错误；不阻断交付 |
| Safari 真机未测 | Windows 环境无 Safari | 登记为限制；WebKit 代理已通过 |
| 375px 为视口模拟 | 非物理设备 | 登记；断点与滚动已验证 |

## 8. 结论

- Chromium / Firefox / WebKit 三引擎 **13 页全部通过**，零 JS 异常。
- 375px 三引擎 **零页面级横向溢出**，表格可滚动、图表不裁切、弹窗在视口内、导航可用。
- 上传、Toast、弹窗、Morphicons、三维视口三引擎一致。
- reduced motion 与静态降级均经真实运行验证。
- Safari 真机与物理移动设备未验收，已明确登记，不伪造结果。
