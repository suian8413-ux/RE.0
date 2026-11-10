# RE.0 V5 导航液态融合与页面转场 · 集成报告

任务：`RE0-V5-LIQUID-NAV-TRANSITION-001`
分支：`feature/v5-ui-morphicons-001`（集成前 HEAD `25036a3`）
实施日期：2026-11-10
范围：V5 入口页 + 12 个导航页面（共 13 页）；未改动算法、QC、授权、数据库与任务执行逻辑。

---

## 1. 实施结论

| 目标 | 状态 |
|---|---|
| 导航与主页之间真实液态桥（形变 / 拉伸 / 断开 / 回弹） | 已实现 |
| 选中背景与液态桥共用同一运动状态、快速连点可中断 | 已实现 |
| Morphicons 在点击瞬间真实形态变换 | 已实现并逐项点击验证 |
| MPA 页面离场 / 进入连续转场，首帧无白闪 | 已实现 |
| 13 个页面统一接入 | 已实现 |
| Chromium / Firefox / WebKit，1440 与 375 | 已通过真实引擎自动化交互验证 |
| reduced-motion / 页面隐藏暂停 / 前进后退 | 已通过 |
| 业务回归（Viewer / 图表 / Agent / 上传 / QC / 任务 / 产物） | 已通过 |
| 真实 GPU 下的绝对帧率 | 环境限制，未验证（见 §8） |

**总体验收建议：PASS_WITH_WARNINGS。** 功能、跨浏览器、响应式与业务回归均通过；保留项集中在“无头软件渲染环境的绝对帧率不可作为真机指标”和历史导航的原生降级体验。

---

## 2. 落地文件

### 新增

| 文件 | 作用 |
|---|---|
| `src/ui/v5/js/liquid_nav.js` | 液态桥几何（fluidkit MIT 几何移植）+ 双弹簧 + 选中胶囊 + 生命周期 |
| `src/ui/v5/js/page_transition.js` | MPA 液体圆幕：`startLeave / playEnter / resetTransition` |
| `src/ui/v5/js/boot-transition.js` | `<head>` 同步预绘制，读取 `sessionStorage` 后首帧前铺满圆幕 |
| `research/ui_liquid_nav/poc/` | 可独立运行的 PoC（3 个模拟页面、桥、弹簧、圆幕、Morphicons、玻璃） |

### 修改

| 文件 | 变更 |
|---|---|
| `src/ui/v5/js/shell.js` | 删除旧 `placeFusion` / `fusionNeck` / 拉伸动画；接入 `LiquidNav` 与页面转场控制器；统一点击链、快速连点、pageshow、隐藏暂停与取消兜底 |
| `src/ui/v5/css/liquid.css` | 删除旧 neck / orbs / weld / seam 伪元素与 keyframes；新增 `.lf-svg` / `.lf-glass` / `.liquid-veil`；移除 pill 的 CSS transform 过渡（改由弹簧逐帧驱动）；更新 responsive 与 reduced-motion |
| `src/ui/v5/pages/*.html`（12） | `<head>` 增加 boot-transition；`<body>` 首个子元素增加 `#liquidVeil` |
| `src/ui/v5/index.html` | 同上，并接入入口页的离场 / 进场圆幕逻辑 |

### 未修改

- 所有页面业务脚本、`api_client`、`charts.js`、Viewer / Agent / QC / 上传 / 任务逻辑；
- Python 服务端、算法、模型、数据库、授权与产物；
- 其他 Agent 未提交的 `charts.js`、`docs/frontend_rebuild/*`、`research/ui_morphicons/*`、`docs/notes/*`、`.workbuddy`、`.zcode`。

---

## 3. As-built 架构

```
┌──────────────────────── Document A (MPA) ────────────────────────┐
│ shell.js                                                         │
│  ├─ initNavMotion()                                              │
│  │   ├─ new LiquidNav({rail, main, nav, pill, reduced})           │
│  │   ├─ setActive(item, {instant})                               │
│  │   ├─ rail/nav scroll + resize → refresh({instant:true})       │
│  │   └─ visibilitychange → pause() / refresh()                   │
│  ├─ activateNavTarget()                                          │
│  │   ├─ morphTo(旧项 → idleIcon)                                 │
│  │   ├─ morphTo(新项 → activeIcon)                               │
│  │   └─ liquidNav.setActive(新项)                                │
│  └─ click 统一拦截                                                │
│      ├─ nav → activateNavTarget + startLeave                     │
│      ├─ 其它 V5 链接 → startLeave                                │
│      └─ 旧版页面 → 保留 data-leaving 短暂收束                     │
└──────────────────────────────┬───────────────────────────────────┘
                               │ sessionStorage + location.href
┌──────────────────────────────▼───────────────────────────────────┐
│ boot-transition.js（head，同步）                                  │
│  └─ html.re0-nav-enter + --veil-x/y/size/a/b                     │
│ body 首个子元素：#liquidVeil > .lv-disc                           │
│ shell.js                                                         │
│  ├─ 选中项 / 胶囊 / 桥首帧直接落位                                │
│  └─ 两帧后 playEnter({activeItem}) → 圆幕 1 → 0                   │
└──────────────────────────────────────────────────────────────────┘
```

统一状态源：`activeNavId`。选中背景、液态桥、Morphicons、圆幕目标全部由同一次点击触发；不存在两套独立动画系统。

---

## 4. 运动参数（实际代码）

| 项 | 值 |
|---|---|
| 桥根部 c1 | `railRight - 8` |
| 桥接入点 c2 | `mainLeft + 14`（rail < 120px 时 +4） |
| 根部半径 r1 | 18（窄屏 11） |
| 接入半径 r2 | 20（窄屏 10） |
| waist | `0.64 - stretch * 0.28`，`stretch = min(1, |dy| / 220)` |
| source spring | stiffness 260 / damping 26 |
| target spring | stiffness 120 / damping 18 |
| 弹簧停止 | `|v| < 0.08 且 |target - x| < 0.12` |
| 离场圆幕 | 300ms `cubic-bezier(.4,0,.2,1)`（2026-11-10 二次优化，原 480ms） |
| 进入圆幕 | 420ms `cubic-bezier(.22,.9,.3,1)`（2026-11-10 二次优化，原 620ms） |
| 桥 / capsule 层级 | SVG z58 / capsule z57 / rail z60 / topmask z65 / veil z9999 |
| reduced-motion | 不创建圆幕动画；弹簧直接落位；导航立即发生 |

二次优化（2026-11-10）：用户反馈每次转场耗时较长。实测旧时序 480ms + 620ms 叠加页面加载后常达 1.5–2.3s；压缩为 300ms + 420ms 后，动画预算从 1100ms 降到 720ms。Chromium 实测点击到进入完成约 1.15–1.30s（优化前 1.56–1.68s），Firefox/WebKit 约 1.6–1.9s（优化前 2.1–2.3s）。300ms 时选中背景弹簧已完成约 95%，圆幕已覆盖主要视口；新页 boot 会补齐全屏遮罩，不会白闪。详见 [PERFORMANCE_REPORT.md](./PERFORMANCE_REPORT.md) §9。

关键实现细节：

- 桥由 `circlePath(c1) + bridgePath(c1,c2) + circlePath(c2)` 组成，`nonzero` 填充；另用同路径画 rim，用收窄路径画 specular；边缘不使用 goo filter，因此不会糊边。
- 选中胶囊使用 `backdrop-filter: blur(18px) saturate(1.7)`，只覆盖 34px 圆点，不模糊正文、图表或影像。
- pill 的 `--pill-y` 由同一 source 弹簧逐帧写入；CSS 已移除 transform transition，避免 CSS 缓动与物理弹簧互相覆盖。
- 快速连点：只重定向 spring target 与导航计时器，不重启动画；最终只保留最后一次目标。
- 进入动画尚未结束时再次点击：`startLeave` 取消进入动画并扩张圆幕；`playEnter` 的清理函数检测 `re0-nav-leaving`，不会把离场圆幕隐藏。
- 取消兜底：若导航被浏览器取消，2600ms 后 `armNavRecovery()` 恢复导航状态并清除圆幕。
- 进入兜底：`playEnter` 在 `duration + 1600ms` 后强制清理，避免任何引擎因时间轴延迟而残留全屏圆幕。
- `pageshow` 仅在 `event.persisted` 时重置转场，避免首次加载被误判为 bfcache。

---

## 5. 13 页面接入

| 页面 | 导航 active | 桥 | 圆幕 | 375px |
|---|---|---|---|---|
| `/v5/` 入口 | 无 rail | 不适用 | 入口链接离场 / 返回进入 | 无溢出 |
| overview | overview | 261 | 是 | 无溢出 |
| workbench | workbench | 261 | 是 | 无溢出 |
| cases | cases | 261 | 是 | 无溢出 |
| viewer | viewer | 261 | 是 | 无溢出 |
| agent | agent | 264 | 是 | 无溢出 |
| segment | segment | 255 | 是 | 无溢出 |
| tasks | tasks | 261 | 是 | 无溢出 |
| qc | qc | 261 | 是 | 无溢出 |
| artifacts | artifacts | 261 | 是 | 无溢出 |
| knowledge | knowledge | 243 | 是 | 无溢出 |
| settings | settings | 243 | 是 | 无溢出 |
| character | character | 243 | 是 | 无溢出 |

桥路径长度会随选中项 y、视口高度、滚动位置变化；上表为 Chromium 1440×960 首屏实测值，均 > 20（有效路径）。

---

## 6. 验证摘要

| 测试 | 结果 | 证据 |
|---|---|---|
| 12 项导航逐一点击（Chromium） | 12/12 PASS | `evidence/integration/liquid_nav_cycle.json` |
| 快速连点（cases → tasks → qc） | 最终 qc，唯一 active | 同上 |
| 进入动画期间再次点击 | 最终 artifacts，无残留圆幕 | 同上 |
| 前进 / 后退（Chromium / Firefox / WebKit） | 选中态与 URL 一致 | 同上 / `liquid_regression_extra.json` |
| 入口页 → 工作台 → 品牌返回 | 三次转场均正常 | `liquid_nav_cycle.json` |
| reduced-motion（三引擎） | 无圆幕、无弹簧、导航 110–234ms 完成 | `liquid_nav_matrix.json` |
| 13 页 × 3 引擎 × 1440/375 | 78/78 PASS | `liquid_nav_matrix.json` |
| 业务回归 12 项 | 12/12 PASS | `business_test.json` |
| Viewer 转场后 WebGL | meshes=2，frame 22 → 37 | `liquid_regression_extra.json` |
| 页面隐藏 | raf 31 → 0，恢复后桥/胶囊对齐 | 同上 |
| 控制台错误 | 0（全部矩阵与业务用例） | 三个 JSON |

详细结果见：

- [ACCEPTANCE_CHECKLIST_13.md](./ACCEPTANCE_CHECKLIST_13.md)
- [BROWSER_TEST_REPORT.md](./BROWSER_TEST_REPORT.md)
- [PERFORMANCE_REPORT.md](./PERFORMANCE_REPORT.md)

---

## 7. 交付物状态

### 已完成并真实浏览器验证

1. GitHub 候选仓库深度研读报告：`GITHUB_RESEARCH_REPORT.md`
2. RE.0 导航与页面转场现状审计报告：`RE0_AUDIT_REPORT.md`
3. 技术选型与架构设计：`TECH_DECISION.md` + 本报告 §3/§4
4. 独立可运行 PoC：`research/ui_liquid_nav/poc/` + `POC_REPORT.md`
5. V5 正式集成代码
6. 13 页面导航与转场验收清单：`ACCEPTANCE_CHECKLIST_13.md`
7. Chromium / Firefox / WebKit 测试报告：`BROWSER_TEST_REPORT.md`
8. 性能与 Reduced Motion 报告：`PERFORMANCE_REPORT.md`
9. 截图与录屏：`evidence/integration/`（含 13 页桌面截图、375 截图、跨引擎截图、离场中途截图、webm 录屏）
10. Git 变更摘要 / 提交记录 / 遗留问题：见 §8 与最终提交

### 仅通过自动化 / 非人工目检

- 全部浏览器交互由 Playwright 驱动真实引擎完成，不是 HTTP 200 或静态代码检查；
- 截图由脚本在真实渲染后生成，但未进行人工逐像素审美评审；
- 绝对帧率只在无头软件渲染环境测得，不能代表有 GPU 的真实桌面浏览器。

### 因环境限制未验证

- 真实 GPU / 高刷新率显示器下的 60fps / 120fps 表现；
- 有头浏览器的人眼观感与录屏色彩还原；
- Safari 真机（当前 WebKit 为 Playwright 27.2 引擎）。

---

## 8. 遗留问题与风险

1. **历史前进/后退使用浏览器原生 MPA 加载**，不播放自定义圆幕；选中态、URL、页面内容均正确。若要覆盖历史导航，需要跨文档 View Transition 或 Service Worker 级拦截，超出本轮安全范围。
2. **无头环境绝对帧率低**：Chromium 约 17–18fps、Firefox 8–11fps、WebKit 约 4fps（软件渲染）。对比同环境 idle 基线，动画帧时间未出现系统性退化；不能据此宣称真机 60fps。
3. **Firefox 无头首绘较慢**时，进入圆幕的 WAAPI 时间轴会延迟推进；已加入 `duration + 1600ms` 兜底清理，确保不会残留全屏遮挡。真机有头环境需复测观感。
4. **圆幕进入的首帧依赖两帧 rAF**：极端长任务下会延后收缩，但不会白闪或卡死；兜底清理已覆盖。
5. 跨文档共享元素仅使用“导航项 + 圆幕”作为连续锚点；未对每页标题/卡片做 FLIP 共享元素。这是为避免与 MPA、Viewer/图表生命周期冲突而做的取舍。

---

## 9. 业务保护声明

- 未修改牙齿分割算法、自动判颌、缺牙识别、QC 规则/阈值、授权与确认、数据库结构、任务执行与产物生成。
- 未伪造任务进度、成功状态或加载结果。
- 未执行 `git reset --hard`、`git clean`、`push`、`merge main`、生产部署或入口切换。
- 其他 Agent 的未提交修改保持原样，未纳入本次提交。
