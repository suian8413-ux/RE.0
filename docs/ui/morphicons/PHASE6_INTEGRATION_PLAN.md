# PHASE 6 — 生产接入实施计划（INTEGRATION_PLAN）

> 任务编号：RE0-UI-MORPHICONS-001 · Phase 6
> 前提：**本计划尚未获得执行授权。** 前端 AI Agent 工作区（`src/ui/v5/**` 未提交修改）正式交付并确认后，方可申请进入生产 UI 集成。
> **现场更新（2026-11-10）**：并行任务线 RE0-V5-UI-MORPHICONS-AUTONOMOUS-001 已独立完成生产集成并提交 main（8a37d9c：viewer/segment/agent_console/workbench 四落点 + 集成层 js/morphicon.js + 独立验收报告）。本计划不再按原样执行；其中仍有价值的部分：M1 的 FF/Safari 真机复核清单、参数校准流程（PHASE2 回填）、以及以 Playground 为回归套件的升级验收路径。
> 本文件回答任务书 §10 的 12 个问题，并给出可执行的分阶段步骤。

---

## 1. 哪些页面适合使用

| 页面 | 适合度 | 落点 |
|---|---|---|
| viewer.html | ★★★ | 牙位可见性 eye⇄eyeOff（`viewer.html:290` 现成互切）；牙位隔离 fit 工具 |
| workbench.html | ★★★ | 视口工具 `data-tool`（maximize⇄minimize 等） |
| segment.html | ★★ | 上传区 upload→check（上传成功一次性反馈） |
| settings.html | ★★ | 凭据锁定 lock⇄unlock |
| agent.html | ★（受限） | 工具 chip 完成态 tool-call→tool-completed（**仅真实工具事件**；授权条/倒计时区禁用） |
| tasks.html | ★（受限） | 任务详情 refresh 按钮（仅用户点击驱动） |
| cases/qc/artifacts/knowledge/character | 暂缓 | 无明确 morph 语义落点，不为用而用 |

## 2. 哪些图标应该保持静态（禁止 morph）

导航 rail 11 个图标、统计卡 play/check/alert/clock、toast 结果图标、授权确认条（shield/check，每秒重绘）、modal 关闭钮、状态符号（○◔▸✋✓✕⏸）、深色视口内影像标注图形。——完整清单与理由见 PHASE2 §5。

## 3. 哪些图标适合做形态变换

五组 Level 1（eye/eyeOff 已有现成落点）+ Level 2 中落点成立的：maximize⇄minimize、upload→check、lock⇄unlock、refresh→check。全部为 24 网格描边对（PHASE1 §8 已证可行性）。

## 4. 哪些动画不适合医学工作站

- `bouncy` 弹簧（ζ0.40 明显过冲）——全站默认禁用（仅 character 桌宠页可例外）；
- 一切循环/hover 触发/与业务状态不符的动画（PHASE2 §4 反模式清单）；
- 深色影像区内的任何高频或大面积动效。

## 5. 需要新增哪些文件（全部为新增，不覆盖任何现有文件）

```
src/ui/v5/js/morphicons/vendor/          （9 个 dist 文件 + LICENSE + README，来自 npm 包原样复制）
src/ui/v5/js/morphicons/icons.js         （RE.0 图标注册表，~150 行）
src/ui/v5/js/morphicons/adapter.js       （库适配层，~120 行）
src/ui/v5/js/morphicons/controller.js    （业务控制层，~150 行）
src/ui/v5/js/morphicons/morphicons.css   （容器样式，~40 行）
```

参考实现：`research/ui_morphicons/playground/` 的 icons.js（生成脚本 tools/gen-icons.mjs）与交互逻辑已验证同样的 API 形态。

## 6. 需要修改哪些现有文件（最小侵入，逐处评审）

| 文件 | 修改内容 | 规模 |
|---|---|---|
| `pages/viewer.html` | 牙位可见性按钮加 `data-morph="visibility"` + 接线 ~5 行 | 极小 |
| `pages/workbench.html` | `data-tool` 按钮接线（maximize 对）~6 行 | 极小 |
| `pages/segment.html` | 上传成功回调中调用一次性 morph ~3 行 | 极小 |
| `pages/settings.html` | 凭据 lock 对接线 ~5 行 | 极小 |
| `pages/agent.html` | 工具 chip 完成态接线 ~6 行（订阅既有事件回调） | 极小 |
| `pages/tasks.html` | refresh 按钮接线 ~3 行 | 极小 |
| 每页 `<head>` 或 morphicons.css 由各页现有 4-link 之后追加 1 行 | +1 行/页 | 极小 |

**不修改**：ui.js、shell.js、api_client.js、store.js、states.js、tokens.css、components.css、app.css、character.css、后端任何文件。

## 7. 资源加载顺序

```
1. 现有 4 个 CSS + 页面 module（静态图标照常首帧渲染——现状不变）
2. morphicons.css（无阻塞，display:contents）
3. controller.js 的 ensureMorphicons() 动态 import vendor（idle/页面就绪后）
4. 就绪后 hydrate(root) 接管 [data-morph] 按钮（首帧静态 → morph 增强的无感升级）
```

关键点：**静态首帧不被阻塞**；morph 就位是渐进增强，加载失败自动停留静态形态（PHASE4 §1#10 实测路径）。

## 8. 浏览器兼容性

| 浏览器 | 结论 | 依据 |
|---|---|---|
| Chrome/Edge ≥ 93 | ✅ 实测通过（PHASE4） | IAB Chromium 全功能验证 |
| Firefox ≥ 92、Safari ≥ 15.4 | ✅ 理论兼容（ESM+私有字段基线），**接入 M1 时真机复核一轮** | PHASE1 §6 语法推导 |
| IE / 旧版 | ❌ 不支持也不降级到可用（静态图标照常显示，morph 不激活） | 静态首帧设计天然兜底 |

## 9. 性能预算

| 项 | 预算 | 实测 |
|---|---|---|
| 新增 JS 传输量（gzip） | ≤ 35KB（7 vendor 文件 + icons.js，无构建直发） | 24.0KB ✅（PHASE4 §3.1） |
| region fill chunk | 仅 fill 场景按需；RE.0 首批全为描边对 → 0 | ✅ |
| 运行时空闲开销 | 0（单例 rAF 空闲即停） | 源码核实 ✅ |
| 动画期间主线程 | 单帧仅分配 d 字符串；60 实例同帧 morphTo 零异常 | 实测 ✅（帧率统计待补 ⏸） |
| 首屏影响 | 0 阻塞（异步增强）；CSS ~1KB | ✅ |
| 内存 | disconnectedCallback→destroy 全量释放；无泄漏路径 | 源码核实；长会话观察 ⏸ |

## 10. 与 Liquid Glass 视觉规范的融合

- 颜色：`color: currentColor` 全链路继承（.btn/.img-btn/.tint-* 现有着色体系零适配）；
- 尺寸：沿用 16/20/24 口径 + `stroke-width 2`（24 网格），与现有 ICONS 视觉重量一致；
- 动效观感：snappy（默认）/smooth（大尺寸/深色视口），时长感 200–350ms 与 `--dur:160ms` CSS 过渡形成主次节奏（PHASE2 §3.3，最终数值待 M1 实测校准）；
- 容器：`.mico` 独立类，无玻璃材质叠加（图标本身不做玻璃效果，避免廉价感）。

## 11. 与现有前端 AI 成果的融合（协作边界）

1. **等待正式交付**：`src/ui/v5/**` 当前存在未提交修改（main 工作区），本计划在其交付、状态确认后方可启动。
2. **交接物**：本套文档（PHASE0-6 + FINAL）+ `research/ui_morphicons/playground/`（可运行原型，含 serve.mjs）。
3. **合并策略**：morphicons 为纯新增目录 + 各页极小接线改动，与前端 AI 的工作（CSS/页面/JS 深度改造）在文件层面几乎无交集；接线改动建议在**其交付后的基线上**逐页进行，每页独立提交、独立可回滚。
4. **沟通点**：若前端 AI 对 `.mico` 容器或接线模式另有规划（例如其自身的动效体系），以现场评审为准调整本架构，不强行推行。

## 12. 未来升级 Morphicons 版本

vendor/ 目录整体替换（npm pack 新版 → 覆盖 dist 文件）+ vendor/README 记录版本变更；adapter 只依赖三个稳定导出面（`defineMorphIcon`/`svgToIcon`/`createMorph`），1.7→2.0 的破坏性变更均限于未使用的 fill 渲染行为与适配器输入扩展，升级风险低。升级后必须重跑本任务 PHASE4 的功能回归（原型页即回归套件）。

---

## 执行里程碑（获批后）

| 里程碑 | 内容 | 验收标准 | 回滚点 |
|---|---|---|---|
| M0 vendor 落地 | 复制 vendor + 三模块骨架 + 冒烟页（静态） | 冒烟页静态形态与现网一致；零控制台错误 | 删目录 |
| M1 试点 | viewer eye⇄eyeOff + workbench maximize | PHASE4 全部功能项在该页复测通过；FF/Safari 真机复核；参数校准回填 PHASE2 | revert 单页提交 |
| M2 扩展 | segment 上传反馈、settings lock、tasks refresh | 同上 + busy/重绘规避评审 | revert 单页提交 |
| M3 事件驱动 | agent 工具 chip 完成态（订阅真实事件） | 状态机事件审计：morph 时刻 == 业务事件时刻（日志比对） | revert 单页提交 |
| M4 校准收尾 | PHASE2 参数定稿（CALIBRATED）+ PHASE4 ⏸ 项补测 | 文档闭环 | — |

**每步完成即提交，单步可回滚；main 合并与 push 需用户明确授权。**
