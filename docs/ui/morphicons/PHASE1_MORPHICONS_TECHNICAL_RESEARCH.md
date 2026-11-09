# PHASE 1 — Morphicons 深度技术调研报告

> 任务编号：RE0-UI-MORPHICONS-001 · Phase 1
> 调研方式：直接克隆官方仓库源码 + npm 发行包实解 + 官方文档/测试逐行核对
> 调研日期：2026-11-09/10
> 上游版本：**morphicons 2.0.2**（npm latest，发布于 2026-10-24）

---

## 0. 结论摘要

| 评估项 | 结论 | 证据 |
|---|---|---|
| 项目真实性/活跃度 | ✅ 真实且活跃（3.2k stars，99 forks，59 commits，最新提交 2026-10-24） | GitHub 仓库页、`git log -1` |
| 核心机制可信度 | ✅ 机制文档化并有测试钉住（中断再规划、reduced-motion、SSR 均有专项测试） | `docs/how-it-works.md`、`test/dom.test.ts` |
| 无构建链接入 | ✅ 支持：`morphicons/element`（Web Component）/ `morphicons/dom`（纯 JS）均为零依赖 ESM，直接静态托管即可运行 | `package.json` exports、dist 实解 |
| 离线运行 | ✅ dist 全部本地化后无 CDN 依赖；fill 图标 chunk 为相对路径动态 import，同样本地可用 | `dist/dom.js`（`import("./region.js")`） |
| 许可证 | ✅ 代码 MIT；⚠️ 图标数据单独授权（Lucide ISC / Feather MIT / Tabler MIT），需按集保留声明 | `LICENSE`、README「Playground icons」 |
| 体积 | ✅ 极小：element 绑定全量打包 11.1KB gzip（CI 强制上限）；无打包直发实测约 20.3KB gzip（7 个 chunk 文件） | 本文 §4 |
| reduced-motion | ✅ 原生三态策略 `never`/`user`/`always`，`user` 跟随 OS 设置 | `src/dom/index.ts:58`、`test/dom.test.ts:189-245` |
| 中断/连续触发 | ✅ 弹簧可中断：中途 `morphTo` 从屏幕当前形状重新规划并保留速度（限幅 ±14） | `src/core/spring.ts:10-15`、`test/dom.test.ts:108` |
| 浏览器兼容 | ⚠️ 仅现代浏览器（ESM + 私有字段 + `Object.hasOwn`），无 legacy 构建产物 | 本文 §6 |
| **总体判断** | **适合 RE.0 作为动态图标微交互基础设施进行原型验证** | — |

---

## 1. 项目概况

- 仓库：https://github.com/guillermolg00/morphicons （公开，MIT）
- 官网/在线 playground：https://www.morphicons.com
- npm：`morphicons`，当前 latest = **2.0.2**（本机 `npm view morphicons dist-tags` 实测）
- 版本历史（CHANGELOG.md 摘录）：
  - 1.7.0（2026-08-13）：新增第五绑定 `morphicons/element`（Web Component）
  - 2.0.0（2026-10-15）：**fill 图标也可 morph**（新增 `morphicons/region` 惰性 chunk）；`svgToIcon` 接受实心 markup
  - 2.0.1 / 2.0.2（2026-10-23/24）：修复 stroke/fill 混用时的回绘问题
- 维护信号：release 节奏约每月，社区 PR（#50、#52）被及时合并修复，语义化版本 + Keep a Changelog 规范。
- 活跃度快照：3.2k stars / 99 forks / 6 watchers / 2 open issues；最新提交 `8c3e3c7`（2026-10-24，`chore(release): 2.0.2`）。

## 2. 核心技术机制（源码级）

### 2.1 变形管线（`docs/how-it-works.md`）

```
icon A ─┐
        ├→ normalize → resample → match → align → plan → interpolate(t) → d
icon B ─┘                                        (按图标对缓存)
```

1. **Normalize**：一切形状（线/二次曲线/圆/弧）统一转为三次贝塞尔（`src/core/normalize.ts`）。
2. **Resample**：每条子路径按**弧长均匀采样 64 点**（`src/core/resample.ts`），点 i ↔ 点 i 对应；角点保留为精确点，静止时形状锐利。
3. **Match**：双向尝试 + 闭合路径 64 个起点全试；子路径按位置与长度配对，数量不等时从最近的子路径分裂补齐（`src/core/plan.ts`）。
4. **Align**：2D Procrustes 闭合解求最优旋转 θ* 与缩放 σ*（`docs/how-it-works.md:25-32`），`error + 0.05·|θ|/π` 最低者胜——同形异转走最短转角。
5. **Interpolate**：旋转、缩放、形状三者**分离插值**，旋转不会塌缩穿过中点：
   `P(t) = c(t) + σ*^t · R(t·θ*) · [(1−t)·aᵢ + t·b̃ᵢ]`
6. **落定**：动画结束时驱动器直接写出目标图标的精确 `d`（无累积误差）。

**通用性的关键**：正因为有 resample + Procrustes 对齐，**任意两个 24×24 网格描边图标之间都能 morph**，不要求 path 结构同构。这正是任务书要求的"menu ⇄ close""eye ⇄ eye-off"等任意组合可行的技术根据。

### 2.2 弹簧物理（`src/core/spring.ts`）

- 阻尼谐振子 `ẍ = k·(1−x) − c·ẋ`，**半隐式欧拉**，固定 1/240s 子步（上限 16 步/帧，`ω·h ≈ 2` 稳定裕度充足）。
- 预设（`src/core/spring.ts:35-44`）：

| 预设 | k | c | 阻尼比 ζ | 观感 |
|---|---|---|---|---|
| `smooth` | 170 | 26 | 1.00（临界阻尼） | 无过冲 |
| `snappy`（默认） | 420 | 30 | 0.73 | 快、轻微过冲 |
| `bouncy` | 300 | 14 | 0.40 | 活泼、明显过冲 |

- 也支持自定义 `{ stiffness, damping }`。
- **中断语义**（`src/core/spring.ts:10-15` + `src/dom/index.ts` `retarget`）：飞行中再次 `morphTo`，从**屏幕上的当前形状**（已渲染缓冲，非端点）重新建 plan，并**保留当前速度**（限幅 ±14），故连续点击/反向切换是平滑链式过渡而非跳变。同帧两次 `morphTo` 亦有专项修复（2.0.0 changelog「Fixed」）。

### 2.3 DOM 驱动器与调度（`src/dom/index.ts`）

- `createMorph(pathEl, icon, options?)` → `Morph`：
  - `morphTo(icon, spring?)` / `set(icon)`（无动画跳转）/ `seek(icon, t)`（受控模式：手势、进度条驱动）/ `progress` 读写
  - `reducedMotion`、`strokeWidth` 为活属性；`destroy()` 注销实例
- **单例 rAF 调度器**（`src/dom/index.ts:96-129`）：所有实例共享**一个** `requestAnimationFrame` 循环；**无实例飞行时 rAF 完全停止**（不是常驻空转循环）；`dt` 钳制 ≤0.1s，后台标签页恢复不跳变。→ 任务书关注的"持续运行的动画循环/资源释放"两点均为良性：空闲零开销，`destroy()`/`disconnectedCallback` 可完全释放。
- **缓存**：IconNode 采样、canonical d、端点对 plan 三级 WeakMap 缓存（`src/dom/index.ts:135-137`）；中断产生的中间 plan 不缓存。字符串图标的 plan 每次现算（<1ms，不值得缓存）。
- **Fill 图标**：任一端为实心时双方降为"可见表面区域"（distance field → 闭合轮廓）走同一管线，复杂轮廓（螺旋/齿轮）用 128 点。该代码是独立 chunk `morphicons/region`（gzip 8.6KB 实测），**首次遇到 fill 图标才动态加载**；等待上限 **100ms**（RAIL），超时/失败飞行"收缩-弹出"降级动画（`popPlan`），绝不卡死；失败不缓存会重试，且对 Chromium/Safari 的失败缓存问题有 fresh-URL 重载对策（`src/dom/index.ts:213-301`）。RE.0 Level 1/2 全部是描边图标对——**fill chunk 根本不会被下载**。

### 2.4 `<morph-icon>` Web Component（`src/element/index.ts`，选定接入面）

| 类别 | API |
|---|---|
| HTML 属性 | `icon`（d 字符串）、`from`/`to`/`progress`（受控对）、`spring`（预设名）、`reduced-motion`、`size`、`color`、`stroke-width`、`absolute-stroke-width`、`label`（无障碍名） |
| JS 属性（完整面） | `icon`/`from`/`to`/`progress`/`spring`/`reducedMotion` —— 可传 IconNode 数组（多元素图标必需） |
| 方法 | `morphTo(icon, spring?)`、`set(icon)` —— 元素本身即 MorphHandle |
| 无障碍 | 有 `label` → `role="img"` + `<title>`；无 → `aria-hidden="true"`（`src/element/index.ts:366-380`） |
| 渲染 | 自动生成 `<svg viewBox="0 0 24 24" fill="none" stroke-linecap="round" stroke-linejoin="round">` + 单 `<path>`；`display: contents` 包装不破坏布局 |
| SSR 采纳 | 内含服务端渲染的 `<svg><path>` 时逐字采纳（升级期零 `d` 写入，write-gate 机制） |
| 生命周期 | `connectedCallback` 挂载、`disconnectedCallback` **销毁驱动器**（`src/element/index.ts:207-212`）、`upgradeProperty` 兼容先赋值后定义 |
| 注册 | `defineMorphIcon(tag?)` 幂等，可自定义标签名 |

生命周期契约（`src/dom/controller.ts:109-117`，全绑定共享同一实现并被镜像测试钉住）：
1. 惰性驱动器：无 icon 挂载不报错，首个 icon 出现才创建驱动器（无动画亮相）；
2. 受控优先：`from`+`to` 同时在场时 `icon` 变更被忽略；
3. 每次退出受控模式都使冻结对失效，重进时从 `from` 重新出发。

## 3. 技术接入评估

| 检查项 | 结论 |
|---|---|
| 原生 JavaScript | ✅ `morphicons/dom`（`createMorph`）与 `morphicons/element`（自定义元素） |
| Web Component | ✅ 一等公民（第五绑定，`src/element/index.ts`） |
| 框架依赖 | ❌ 无。react/vue/svelte/react-native 均为**可选** peerDependencies（`package.json:92-115` peerDependenciesMeta 全 optional） |
| ESM | ✅ `"type": "module"` + `exports` 映射（`package.json:44-91`）；dist 为纯 ESM chunk |
| 无构建链 | ✅ dist 是标准 ESM，`<script type="module">` + 相对路径静态托管即可（本任务 Phase 3/4 将实测证明） |
| 本地静态资源 | ✅ chunk 间相对引用（`element.js → ./controller--7SSBggk.js → ./dom.js …`）；region chunk `import("./region.js")` 相对路径动态加载 |
| 额外字体/图标包/运行时依赖 | ❌ 无（图标是**数据**：IconNode 或 d 字符串，由调用方提供；官方不捆绑图标集） |
| 离线 | ✅ 本地 vendor 后零网络请求 |
| CDN | ❌ 非必需（README 不要求 CDN；本任务要求不依赖 CDN，满足） |
| 模块加载失败降级 | ⚠️ 库本身不含自动降级（这是 RE.0 Controller 层的职责，Phase 5 架构中有设计）；fill chunk 加载失败时库内部有降级飞行（§2.3） |

**dist 依赖图**（实测 grep import 语句）：

```
element.js ──→ controller--7SSBggk.js ──→ dom.js ──┬→ normalize-CYnN3Npw.js
                                                   ├→ resample-CXlaZ5ZQ.js
                                                   ├→ spring-B_P92nf6.js
                                                   ├→ region-BjECuWZR.js（小桩）
                                                   └→ import("./region.js")  [惰性，仅 fill]
adapters.js ──→ normalize-CYnN3Npw.js（svgToIcon 用）
index.js（纯核心）──→ normalize / resample / spring
```

## 4. 体积实测（非官方转述，本机 gzip 实测）

| 文件 | 原始 | gzip |
|---|---|---|
| element.js | 7,574 B | 2,512 B |
| controller--7SSBggk.js | 6,583 B | — |
| dom.js | 13,870 B | 4,999 B |
| normalize-CYnN3Npw.js | 13,517 B | — |
| resample-CXlaZ5ZQ.js | 16,008 B | — |
| spring-B_P92nf6.js | 2,700 B | — |
| region-BjECuWZR.js | 2,777 B | — |
| adapters.js（svgToIcon） | 10,989 B | 4,212 B |
| region.js（fill，惰性） | 24,987 B | 8,647 B |
| **element 绑定全 7 文件合计（拼接 gzip）** | 74,018 B | **20,338 B** |
| +adapters 拼接 gzip | — | 24,010 B |
| +region.js 拼接 gzip | — | 31,647 B |

> 注：官方 README/CI 的「element 11.1KB gzip all-in」是 **bundler 合并 chunk + 单遍压缩**后的数字（size-limit CI 上限 11.2KB 强制）。无构建链直发时浏览器按文件分别解压，总传输量≈各文件 gzip 之和（略高于拼接 gzip）。**RE.0 无构建链，预算按 ~21-24KB 计**，对医学工作站首屏完全可接受；若未来引入打包链可再省一半。

## 5. 性能特征（源码证据）

- 单图标对 plan：<1ms，缓存后零成本（`docs/how-it-works.md:55-56`）。
- 每帧只分配一个 `d` 字符串，无逐帧对象分配风暴（`docs/how-it-works.md:56`）。
- 全部实例共享 1 个 rAF；**空闲时循环完全停止**（`src/dom/index.ts:102-129`）——多图标同时动画只是同一循环里多几个 ticker，无多循环叠加。
- 后台标签页 dt 钳制 0.1s：隐藏后恢复无跳帧暴冲（`src/dom/index.ts:103`）。
- fill 首次归一化 ~1ms，惰性加载不打扰描边场景。

## 6. 浏览器兼容性（按 dist 语法基线推导）

dist 使用的现代语法：class 私有字段 `#`、可选链 `?.`、空值合并 `??`、`Object.hasOwn`（element.js）。
官方**不提供 legacy/转译构建**（仓库仅有 ESM dist）。

| 浏览器 | 最低版本依据 | 判定 |
|---|---|---|
| Chrome / Edge | 93（`Object.hasOwn`） | ✅ |
| Firefox | 92（`Object.hasOwn`） | ✅ |
| Safari | 15.4（`Object.hasOwn`）/ 私有字段 14.1 | ✅ |
| IE / 旧版 | — | ❌ 不支持 |

> RE.0 为内部医学工作站（现代 Chromium 系为主），该基线可接受；正式接入时需在 Phase 6 兼容性声明中固化。**最终兼容结论以 Phase 4 实测为准**。

## 7. 许可证核查

| 对象 | 许可证 | 义务 |
|---|---|---|
| morphicons 代码 | MIT © 2026 Guillermo（`LICENSE` 全文已核） | 保留版权+许可声明副本 |
| Lucide 图标数据 | **ISC**（各 SVG 文件头自带 `<!-- @license lucide-static v0.544.0 - ISC -->`） | 随分发保留 ISC 声明 |
| Feather | MIT；Tabler | MIT（README「Playground icons」节明示） |
| 官方未捆绑图标集 | — | **调用方自带图标数据**，授权责任在使用方 |

> 结论：商业项目可用、可修改、需保留声明；**图标数据的授权必须与代码分开记录**（任务书特别要求项）。RE.0 原型仅使用 Lucide 数据子集，将在 `icons.js` 头部保留 ISC 声明。

## 8. 与 RE.0 需求逐条对照

| 任务书要求 | Morphicons 支持 |
|---|---|
| menu ⇄ close、chevron ⇄、eye ⇄ eye-off、plus ⇄ check、play ⇄ pause | ✅ 任意描边对皆可 morph（§2.1 通用性） |
| upload/refresh/lock/maximize/arrow（Level 2） | ✅ 同上；均可用 Lucide 24×24 描边数据 |
| Agent 状态（idle ⇄ processing 等） | ✅ 技术上可行；**但必须由业务事件驱动切换**（库只负责动画，状态机在 RE.0 Controller 层，见 Phase 2/5） |
| 不自行造轮子冒充 | ✅ 使用真实官方 API（`morphTo`/`set`/spring 预设） |
| 连续点击/中断 | ✅ 弹簧保速续飞（§2.2），且有测试钉住（`test/dom.test.ts:108`） |
| reduced-motion | ✅ 三态策略 + OS 跟随（§0） |
| 静态降级 | ⚠️ 库不含按钮级降级逻辑，需 RE.0 Controller 实现（不加载 JS 时 `<morph-icon>` 只是未升级的自定义元素——**内容为空**，故降级方案必须在元素内预置静态 SVG 或由 Controller 注入，Phase 5 设计） |
| 自定义 SVG / 自定义图标组合 | ✅ `svgToIcon` 适配器（官方 `morphicons/adapters`）可把任意 SVG markup 转 IconNode；`fitIcon(icon, 32)` 适配非 24 网格 |

## 9. 风险与限制（如实记录）

1. **单一 `<path>` 渲染**：`<morph-icon>` 只产出一个 `<path>`，多色图标（如 duotone）在飞行中是单色描边；静止时 fill 图标也合并为单 path（nonzero）。RE.0 图标若需要双色分层，morph 期间只能近似。
2. **无 legacy 浏览器支持**：现代 ESM 基线（§6）。
3. **图标数据不随库分发**：需自备 24×24 描边图标数据（本任务用 Lucide ISC 数据解决）。
4. **项目较年轻**：2026 年中起步、单一主力作者；但代码质量高（TS 全量类型、镜像测试矩阵、ADR 记录设计决策、CI 体积防回归线），且 MIT 无锁定风险——最坏情况 vendor 的 2.0.2 可长期冻结使用。
5. **`icon` 属性只接受 d 字符串**：多元素图标（Lucide 的 rect/circle）必须经 JS 属性传 IconNode（用 `svgToIcon` 转换），HTML 内直接写属性做不到——Controller 层需要 JS 初始化，纯 HTML 声明式用法仅限单 path 图标。
6. **fill chunk 在无构建链下是运行时动态 import**：若部署环境 CSP 禁止动态 import 或模块脚本，fill morph 退化为 100ms 后的降级飞行（描边场景完全不受影响，RE.0 Level 1/2 均为描边）。

## 10. 证据索引

| 证据 | 路径 / URL |
|---|---|
| 上游克隆（只读，供本地核查） | `research/ui_morphicons/vendor/morphicons-upstream/`（浅克隆 @ 8c3e3c7） |
| npm 发行包（已解包） | `research/ui_morphicons/vendor/npm-pack/package/dist/`（morphicons-2.0.2.tgz，36 files） |
| 机制文档 | `vendor/morphicons-upstream/docs/how-it-works.md` |
| 设计决策记录 | `vendor/morphicons-upstream/docs/adr/0001-0004` |
| 弹簧实现 | `vendor/morphicons-upstream/src/core/spring.ts` |
| DOM 驱动器 | `vendor/morphicons-upstream/src/dom/index.ts` |
| 生命周期控制器 | `vendor/morphicons-upstream/src/dom/controller.ts` |
| Web Component | `vendor/morphicons-upstream/src/element/index.ts` |
| 中断/降速测试 | `vendor/morphicons-upstream/test/dom.test.ts:108,189-245` |
| 许可证 | `vendor/morphicons-upstream/LICENSE`（MIT）；`icons-lucide/*.svg` 文件头（ISC） |
| 仓库主页 | https://github.com/guillermolg00/morphicons |
| Lucide 图标数据来源 | https://unpkg.com/lucide-static@0.544.0/icons/<name>.svg（23 个，存于 `research/ui_morphicons/icons-lucide/`） |

---

**Phase 1 完成。** 下一步：Phase 2 制定 RE.0 动态图标设计规范（等待 Phase 0 现场审计结果以对齐现有 token 体系）。
