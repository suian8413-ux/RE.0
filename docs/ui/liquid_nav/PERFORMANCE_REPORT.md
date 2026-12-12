# 性能与 Reduced Motion 测试报告

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
日期：2026-11-10
环境：Windows + Playwright 无头浏览器 + 软件渲染（未启用 GPU）。
原则：不把未经测量的数字当作性能通过；本报告只陈述实测值，并明确区分“相对基线”与“绝对帧率”。

---

## 1. 测量方法

- 页面：overview（图表、统计、Agent 状态等真实内容）。
- 空闲基线：`networkidle` + 2s 后，采样 800ms 的 `requestAnimationFrame` 间隔。
- 动画窗口：点击导航后采样 420ms（Chromium）或直接驱动 `LiquidNav.setActive` 700ms（Firefox/WebKit，避免低帧率下采样被导航卸载打断）。
- Chromium 额外通过 CDP `Performance.getMetrics()` 读取：
  - TaskDuration / ScriptDuration / LayoutDuration / RecalcStyleDuration；
  - JSHeapUsedSize / Nodes。
- 长任务：`PerformanceObserver({entryTypes:['longtask']})`。
- 所有值均为本机无头环境的实测值，不代表真机 GPU 性能。

---

## 2. Chromium 158（1440×960）

### 2.1 帧间隔

| 窗口 | 帧数 | 平均 | P95 | 最大 | 折算 FPS |
|---|---|---|---|---|---|
| 空闲 1（800ms） | 14 | 57.51ms | 66.7ms | 66.7ms | 17 |
| 空闲 2（800ms） | 15 | 57.43ms | 66.7ms | 66.7ms | 17 |
| 导航动画（420ms） | 8 | 54.95ms | 83.3ms | 83.3ms | 18 |

结论：动画窗口的平均帧间隔不高于空闲基线；P95 有 1 帧抖动（83.3ms），没有出现连续长帧。该环境空闲本身约 17fps，因此不能据此宣称 60fps，但可以判断本轮动画层没有引入系统性退化。

### 2.2 主线程任务（CDP）

| 指标 | 空闲 0.8s | 动画 0.42s | 说明 |
|---|---|---|---|
| TaskDuration | 0.006s | 0.029s | 动画期间主线程任务约 7%（0.029 / 0.42） |
| ScriptDuration | 0.000s | 0.003s | 弹簧/路径计算 < 3ms |
| LayoutDuration | 0.000s | 0.002s | pill / 桥无布局抖动 |
| RecalcStyleDuration | 0.001s | 0.012s | `--pill-y` 与 transform 更新 |
| JSHeapUsedSize | 3.6MB | 4.6MB（新页稳定后） | MPA 新文档，非 SPA 累积 |
| Nodes | 716 | 867（workbench） | 旧文档随导航销毁 |

长任务：0。
持续 rAF：无。弹簧稳定后 `raf=0`、`svg.dataset.state=idle`。

### 2.3 几何更新成本

- 每帧只重算 3 条子路径（两个圆 + 一条贝塞尔桥），写入 4 个 `d` 属性；
- 不使用 `filter: url()`、`drop-shadow` 或大面积 `backdrop-filter`；
- 移动胶囊 34px，仅局部 backdrop blur；
- pill 位置用 CSS 变量 + transform，无逐帧布局读写循环。

---

## 3. Firefox 159（1440×960）

| 窗口 | 帧数 | 平均 | P95 | 最大 | 折算 FPS | 长任务 |
|---|---|---|---|---|---|---|
| 空闲（800ms） | 9 | 93.36ms | 129.16ms | 129.16ms | 11 | 0 |
| 弹簧 / 桥动画（700ms） | 6 | 125.46ms | 133.32ms | 133.32ms | 8 | 0 |

另一次同环境采样：空闲 125.68ms（8fps），动画 114.01ms（9fps），动画窗口反而更快。两次结果说明 Firefox 无头软件渲染的帧间隔噪声较大；动画未产生长任务，也没有持续的脚本占用。

进入圆幕在 Firefox 无头环境可能因首绘延迟而较晚推进 WAAPI 时间轴；`playEnter` 已加入 `duration + 1600ms` 兜底清理，保证不会残留全屏遮挡。

---

## 4. WebKit 27.2（1440×960）

| 窗口 | 帧数 | 平均 | P95 | 最大 | 折算 FPS | 长任务 |
|---|---|---|---|---|---|---|
| 空闲（800ms） | 4 | 239.75ms | 268ms | 268ms | 4 | 0 |
| 弹簧 / 桥动画（700ms） | 3 | 263.33ms | 266ms | 266ms | 4 | 0 |

WebKit 在无头软件渲染下整体只有约 4fps，属于环境限制；动画窗口与空闲窗口差异约 10%，未观察到额外长任务。该数据不能用于评价真机 Safari 的流畅度。

---

## 5. Reduced Motion

| 引擎 | 点击 → URL 切换 | 圆幕 | 弹簧 rAF | 新页 enter 类 |
|---|---|---|---|---|
| Chromium | 122–130ms | display:none | 0 | 无 |
| Firefox | 227–234ms | display:none | 0 | 无 |
| WebKit | 159–174ms | display:none | 0 | 无 |

时间包含本地 Flask 响应与页面加载，不包含后续资源加载。reduced-motion 下没有圆幕、没有弹簧、没有残留类名。

---

## 6. 页面隐藏 / 恢复

| 阶段 | raf | svg state | html class |
|---|---|---|---|
| 弹簧运行中 | 31 | moving | — |
| 触发隐藏 | 0 | idle | is-hidden |
| 隐藏 300ms 后 | 0 | idle | is-hidden |
| 恢复 | 0（瞬时刷新） | idle | — |

恢复后桥路径有效、pill 回到真实选中项（27.75px），无后台持续动画。

---

## 7. 资源占用与泄漏

- V5 是 MPA：每次导航销毁旧文档，Viewer / WebGL / 图表 / Agent 不会跨页面悬挂；
- 单页 JS 堆约 3.6–4.6MB（Chromium，overview/workbench）；
- 节点数 716–867（示例页），无随导航次数增长的证据；
- 无持续 rAF、无跨页 interval 残留；
- 页面隐藏时 LiquidNav 主动取消 rAF，CSS 环境光动画由既有 `is-hidden` 规则暂停。

---

## 8. 结论与限制

### 可以确认

- Chromium 动画窗口的平均帧间隔不高于空闲基线；
- 三引擎动画窗口均未产生 long task；
- 弹簧计算 ScriptDuration 约 3ms/420ms；
- 无持续 rAF、无 SPA 容器替换、无重复监听导致的持续占用；
- reduced-motion 与隐藏暂停有效。

### 不能确认

- 真实 GPU / 高刷新率显示器下的 60fps / 120fps；
- 有头浏览器的人眼流畅度；
- 低端移动设备上的 backdrop-filter 成本。

### 建议

1. 在目标真机（有头 Chrome / Edge / Safari）上用 DevTools Performance 复测一次离场/进入窗口；
2. 若低端设备出现掉帧，可优先关闭 `.lf-glass` 的 backdrop-filter（保留渐变与 rim），不影响桥与转场；
3. 历史前进/后退为原生 MPA，不参与本轮圆幕性能预算。

**性能结论：相对基线无退化；绝对 GPU 帧率未验证，不能宣称真机性能通过。**

---

## 9. 后续优化：转场时长压缩（2026-11-10）

用户反馈每次转场耗时较长。实测原时序：

| 引擎 | 原 480ms + 620ms | 优化后 300ms + 420ms | 变化 |
|---|---|---|---|
| Chromium（5 跳） | 1.56–1.68s | 1.15–1.30s | 约 -20% ~ -27% |
| Firefox（2 跳） | 2.26–2.29s | 1.64–1.92s | 约 -18% ~ -28% |
| WebKit（2 跳） | 2.08–2.24s | 1.79–1.91s | 约 -14% ~ -24% |

- 动画预算从 1100ms 降到 720ms（离场 480→300，进入 620→420）。
- 300ms 时 source 弹簧已完成约 95%，选中背景与桥的可见迁移不会被截断；新页 boot 会立即补齐全屏遮罩，不产生白闪。
- 进入期间再次点击的保护：`playEnter` 若检测到 `re0-nav-leaving` 则放弃收缩，避免离场方向被反转。
- 本机环境同时运行 Trae、壁纸、其他应用，后续全量循环的帧率数据波动较大（Chromium 空闲 13–18fps），不作为真机指标；功能与状态断言仍全部通过。

**结论：转场动画预算降低 35%，实测总时长降低约 14%–28%；视觉链路保持完整。**
