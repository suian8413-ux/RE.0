# 独立 PoC 报告：Liquid Nav + MPA 液体圆幕

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
PoC 位置：`research/ui_liquid_nav/poc/`
运行：在仓库根目录执行 `python -m http.server 8040`，打开 `http://127.0.0.1:8040/research/ui_liquid_nav/poc/index.html`
（必须通过 HTTP 运行，PoC 复用 `/src/ui/v5/js/morphicon.js` 与 Morphicons vendor。）

---

## 1. PoC 范围

- 3 个可切换页面：总览、病例、任务。
- 左侧导航 + 中间内容区 + 顶部栏。
- **真几何液态桥**：`circlePath + bridgePath + circlePath`，nonzero 填充。
- **双弹簧**：pill/source 260/26，main 端 120/18；快速移动时桥倾斜、变细，再回弹。
- **玻璃胶囊**：34px（≤860px 26px），`backdrop-filter: blur(18px) saturate(1.7)` + rim/sheen。
- **MPA 液体圆幕**：离场 460ms、进入 640ms；新页首帧预绘制。
- Morphicons：3 组 idle/active 图标。
- 快速连续点击：最终只进入最后目标。
- Reduced Motion：无圆幕、无弹簧，导航即时。

不含真实业务数据、后端、Viewer、图表引擎；这些在正式集成时由原页面脚本承担。

---

## 2. 文件

| 文件 | 作用 |
|---|---|
| `poc/index.html` | 模拟总览 |
| `poc/cases.html` | 模拟病例 |
| `poc/tasks.html` | 模拟任务 |
| `poc/poc.css` | 外壳/玻璃/桥/圆幕样式 |
| `poc/poc-liquid.js` | 真几何桥 + Spring + capsule |
| `poc/poc-transition.js` | 圆幕离场/进入 |
| `poc/poc-shell.js` | 导航状态、Morphicons、点击/快速连点 |
| `src/ui/v5/js/boot-transition.js` | head 首帧预绘制（正式集成共用） |

---

## 3. 验收结果

### Chromium / Firefox / WebKit

| 引擎 | 进入 cases | 当前 active | 圆幕清理 | 375 溢出 | reduced-motion | 控制台错误 |
|---|---|---|---|---|---|---|
| Chromium | 成功 | cases | 是 | 0 | 42ms | 0 |
| Firefox | 成功 | cases | 是 | 0 | 77ms | 0 |
| WebKit | 成功 | cases | 是 | 0 | 90ms | 0 |

证据：`evidence/poc_matrix.json`。

### 视觉证据

- [poc-final-overview.png](evidence/poc-final-overview.png)：静止桥（真几何 + 玻璃胶囊 + 主端湿斑）。
- [poc3-stretch-80.png](evidence/poc3-stretch-80.png)：快速移动 80ms，桥倾斜/拉伸/变细。
- [poc-final-wipe.png](evidence/poc-final-wipe.png)：离场 70ms，圆幕边缘扫过。
- [poc-final-cases.png](evidence/poc-final-cases.png)：新页进入后的 cases 状态。
- [poc-final-mobile.png](evidence/poc-final-mobile.png)：375px，桥保留、0 溢出。
- [poc-firefox.png](evidence/poc-firefox.png)、[poc-webkit.png](evidence/poc-webkit.png)：跨引擎。

### 关键数据

- 初始桥 path 长度 232 字符；移动中变为 293 → 264，证明几何实时变化，不是 CSS 缩放。
- pill `--pill-y` 80ms 内从 30px 到 134.56px，桥主端滞后，形成拉伸。
- 快速连点 3 次最终 `tasks`，active 唯一。
- reduced-motion 导航 42–90ms。

---

## 4. 结论

PoC 验证通过：

1. 真几何桥边缘清晰，无 goo 模糊黑边。
2. 双弹簧产生可见拉伸/滞后/回弹，且可被快速点击打断并重定向。
3. MPA 圆幕可以跨文档承接，首帧无白闪；三引擎可用。
4. Morphicons、玻璃胶囊、375px 与 reduced-motion 均正常。

决定将该实现路线移植到 V5：`liquid_nav.js` + `page_transition.js` + `boot-transition.js`，替换现有 CSS neck 与 340ms 简单淡出。
