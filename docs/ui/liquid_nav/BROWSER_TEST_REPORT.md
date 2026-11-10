# Chromium / Firefox / WebKit 测试报告

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
测试日期：2026-11-10
测试方式：Playwright 驱动真实浏览器引擎，真实点击、真实 MPA 导航、真实 API 请求；无头模式，软件渲染。
被测服务：独立 Flask 实例 `127.0.0.1:8030`，`RE0_DATA_ROOT=D:\RE.0\.runtime\liquid_test`，`RE0_VLM_AUTOSTART=0`。
未触碰用户主服务 `:8000`。

---

## 1. 环境

| 引擎 | 版本 | 桌面 | 窄屏 | reduced-motion |
|---|---|---|---|---|
| Chromium | 158.0.8127.18 | 1440×960 | 375×812 | 是 |
| Firefox | 159.0 | 1440×960 | 375×812 | 是 |
| WebKit | 27.2 | 1440×960 | 375×812 | 是 |

操作系统：Windows。
渲染：无头 + 软件渲染（未启用 GPU），因此绝对 FPS 仅供参考，不能代表真机。

---

## 2. 页面矩阵

13 个页面（入口 + 12 导航页）× 3 引擎 × 2 视口 = 78 个加载用例。

| 引擎 | 桌面 13 页 | 375 13 页 | 桌面导航交互 | 375 导航交互 | reduced-motion |
|---|---|---|---|---|---|
| Chromium | 13/13 PASS | 13/13 PASS | PASS | PASS | PASS（122ms） |
| Firefox | 13/13 PASS | 13/13 PASS | PASS | PASS | PASS（234ms） |
| WebKit | 13/13 PASS | 13/13 PASS | PASS | PASS | PASS（174ms） |

每个页面的检查项：

- HTTP 加载成功，模块脚本无异常；
- `.nav-item.active` 与页面 `data-page` 一致；
- 12 个导航项存在；
- `.lf-svg` 存在，桥路径长度 > 20；
- 选中胶囊 opacity = 1；
- 无 `re0-nav-enter` / `re0-nav-leaving` 残留；
- 横向溢出 = 0（桌面与 375）；
- 控制台 error / pageerror = 0。

证据：

- [liquid_nav_matrix.json](./evidence/integration/liquid_nav_matrix.json)
- [桌面截图目录](./evidence/integration/)
- [375 截图](./evidence/integration/matrix-chromium-overview-375.png)
- [离场中途截图](./evidence/integration/nav-mid-leave.png)

---

## 3. 导航转场交互

### 3.1 逐项点击

Chromium 1440×960 从 overview 开始，依次点击 12 个导航项：

- 每次点击后 220ms：active 已切换、Morphicons path 处于插值中、桥 `data-state=moving`、圆幕 scale 0.09–0.58；
- 每次新页加载后 1300ms：active 唯一、圆幕隐藏、桥有效、pill 与目标中心误差 < 2px；
- 12/12 PASS。

跨引擎抽查 overview → cases：

- Chromium：PASS；
- Firefox：PASS；
- WebKit：PASS。

### 3.2 快速连点

cases → 120ms → tasks → 120ms → qc：

- 只产生一次最终导航；
- URL `/v5/pages/qc.html`；
- active 只有 `qc`；
- 无残留 `re0-nav-enter/leaving`；
- sessionStorage 已清理。

三个引擎均 PASS。

### 3.3 进入期间再次点击

tasks 进入动画尚未结束时点击 artifacts：

- 离场圆幕不被进入动画的清理函数隐藏；
- 最终 artifacts 页面正常、active 唯一、无残留遮挡。

Chromium PASS。

### 3.4 前进 / 后退

overview → cases → tasks → qc，后退两次、前进两次：

| 引擎 | 后退 1 | 后退 2 | 前进 1 | 前进 2 |
|---|---|---|---|---|
| Chromium | tasks | cases | tasks | qc |
| Firefox | cases | — | tasks | — |
| WebKit | cases | — | tasks | — |

说明：跨引擎用例只做一次后退/前进；Chromium 做完整两次往返。所有 active 与 URL 一致，溢出 0。

历史导航使用浏览器原生 MPA 加载，不播放自定义圆幕；这是本轮已知降级，不影响选中态与业务。

### 3.5 入口页

- `/v5/` 直接加载：无残留圆幕；
- 点击工作台入口：圆幕扩张 → 新页收缩 → workbench active；
- 工作台点击 rail 品牌：圆幕回到 `/v5/`，入口页无残留遮挡。

三引擎 PASS。

### 3.6 Reduced Motion

`reducedMotion: 'reduce'`：

- 点击瞬间无 `re0-nav-leaving`；
- 圆幕 computed display = none；
- LiquidNav 不启动 rAF；
- 选中态直接落位；
- 导航 110–234ms 内完成（含服务端响应）；
- 新页无 `re0-nav-enter`。

三引擎 PASS。

---

## 4. 复杂组件与生命周期

| 场景 | 结果 |
|---|---|
| overview → viewer 转场 | meshes=2，canvas 存在，WebGL frame 22 → 37 持续渲染 |
| viewer → cases 转场 | 病例表格 2 行正常 |
| cases → overview 转场 | 统计值 `["2","61","16","0%"]` 与离开前完全一致；图表 2 个 SVG 正常 |
| 页面隐藏 | raf 31 → 0，桥 state idle；恢复后桥重新对齐，pill 27.75px |
| 控制台错误 | 0 |

MPA 每次导航销毁旧文档，Viewer / WebGL / 图表 / Agent 不会跨页面悬挂；不存在 SPA 容器替换导致的重复监听或上下文泄漏。

证据：[liquid_regression_extra.json](./evidence/integration/liquid_regression_extra.json)

---

## 5. 业务回归

同一套 V5 代码、同一服务实例，12 项业务回归全部 PASS：

1. 总览：真实统计 + 2 图表 + Tooltip；
2. 病例：列表 + 选择 + 详情 + 表格宽度；
3. 三维工作站：2 个 STL 网格 + 线框 + 牙位显隐 Morphicons；
4. Agent：真实工具能力回答；
5. 分割：上传 STL + 文件 chip + 生成计划 + 确认区；
6. QC：WARNING 报告 + 15 检查项 + 28 牙位 + 2 图表；
7. 任务：50 行 + 详情 + 时间线；
8. 产物：9 个文件 + 4 张图 + 下载按钮；
9. 知识库：5 条引用 + 1617 篇索引；
10. Character：标签切换 + 80 条时间线；
11. 设置：4/6 健康层 + 14 工具 + 14 能力；
12. 入口：12 个入口链接全部 200。

证据：[business_test.json](./evidence/integration/business_test.json)

### 5.1 授权确认长请求回归

针对「授权后请求超时」缺陷，用 Playwright 把 `action=confirm` 的 `/api/v5/chat` 延迟 45 秒：

| 检查点 | 结果 |
|---|---|
| 42s 时按钮 | 仍为「授权中…」，disabled |
| 42s 时错误提示 | 无「请求超时」 |
| 等待期间任务轮询 | 21 次 `/api/tasks/<id>` |
| 完成后结果卡 | 1 张，无重复 |
| 控制台错误 | 0 |
| 总耗时 | 47.2s（含 45s 人为延迟） |

旧前端在 40s 会主动 abort；本次证明已不再中断。详细根因与修复见 [AGENT_CONFIRM_TIMEOUT_FIX.md](../AGENT_CONFIRM_TIMEOUT_FIX.md)。

---

## 6. 控制台与网络

- 全部矩阵、交互、业务用例：console error = 0，pageerror = 0；
- 未发现 404 资源、模块导入失败或跨域错误；
- 未发现重复导航（快速连点最终只加载最后一个目标）。

---

## 7. 局限与未覆盖

1. 无头软件渲染：绝对 FPS 低，不能代表真机；详见 [PERFORMANCE_REPORT.md](./PERFORMANCE_REPORT.md)。
2. 有头浏览器的人眼观感、显示器色彩、120Hz 高刷未验证。
3. Safari 真机未测；WebKit 27.2 引擎通过。
4. 历史前进/后退不播放自定义圆幕（原生 MPA 降级）。
5. 未测试移动端真实触摸手势（Playwright 375 视口 + 点击通过）。

---

## 8. 结论

- Chromium / Firefox / WebKit：13 页面、桌面与 375、导航、reduced-motion、业务回归均通过；
- 关键交互（快速连点、进入期间点击、前进后退、入口页、隐藏恢复）通过；
- 复杂组件生命周期正常；
- 无控制台错误、无横向溢出。

**浏览器验收：PASS。
整体交付建议：PASS_WITH_WARNINGS（绝对 GPU 帧率与有头观感未验证，历史导航为原生降级）。**
