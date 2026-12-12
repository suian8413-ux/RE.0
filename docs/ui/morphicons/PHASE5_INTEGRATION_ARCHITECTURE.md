# PHASE 5 — RE.0 正式接入架构（INTEGRATION_ARCHITECTURE）

> 任务编号：RE0-UI-MORPHICONS-001 · Phase 5
> 依据：PHASE0 审计（现有架构约束）+ PHASE1 技术调研 + PHASE2 设计规范 + PHASE3/4 原型实测
> 原则：**不改变现有按钮行为、不改变后端接口、不改变 Agent/任务状态机、不新增全局依赖、与现有图标体系共存、渐进增强**
> 状态：方案设计（未写入任何生产代码）。**现场更新**：并行任务线 RE0-V5-UI-MORPHICONS-AUTONOMOUS-001 已以单文件形态（`src/ui/v5/js/morphicon.js`，98 行）先行完成集成（main @ 8a37d9c）；本文件保留为三层分离的备选架构参考，若未来集成层需要扩展（多 morph 对注册表化、生命周期细分）可按本方案演进。

---

## 1. 总体架构

```
浏览器页面（MPA，零构建）
│
│  <script type="module" src="/v5/js/shell.js">（现有，不改动其行为）
│        │
│        └── mountShell() 完成后 → morphicons/adapter.js 的 ensureMorphicons()
│              （动态 import + catch，镜像 shell.js:120 character_widget 先例）
│
└── src/ui/v5/js/morphicons/            ← 全部新增代码收口于此（单命名空间）
     ├── vendor/                          ← morphicons 2.0.2 官方 dist 原样复制
     │   ├── element.js  controller--7SSBggk.js  dom.js
     │   ├── normalize-CYnN3Npw.js  resample-CXlaZ5ZQ.js
     │   ├── spring-B_P92nf6.js  region-BjECuWZR.js  region.js
     │   ├── adapters.js
     │   └── LICENSE（MIT 原文）+ README.md（来源、版本、升级方法）
     ├── icons.js                         ← RE.0 图标注册表（数据，纯函数无副作用）
     ├── adapter.js                       ← 库适配层（唯一 import vendor 的文件）
     ├── controller.js                    ← 状态与生命周期控制（唯一业务出口）
     └── morphicons.css                   ← .mico 容器样式（独立文件，~40 行）
```

**分层职责（严格单向依赖）**：`页面/shell → controller → adapter → vendor`。业务页面只允许 import `controller.js`；只有 adapter 允许 import vendor 与 `svgToIcon`；icons.js 只含数据。

## 2. 三个模块的职责边界

### 2.1 icons.js — Registry（注册表）

```js
// 职责：图标数据唯一来源。两种数据源统一为 IconNode：
//   1) 复用现有 ICONS d 字符串（ui.js 的 43 个图标，24 网格天然兼容）
//   2) morph 对需要的成对/补充图标（Lucide ISC 数据，含声明注释）
// 导出：MORPH_ICONS（name → IconNode）、MORPH_PAIRS（对定义）、staticSvg(name)（降级渲染）
```

- **morph 对两端必须同为描边型**（PHASE0 风险 #9：现有体系 fill 型图标如 overview/play 不参与 morph 对）。
- 现有 `icon()` 体系（`ui.js:44-88`）**保持原样不动**——morph 层是叠加，不是替换。
- 每个条目携带 `license` 字段（"lucide-isc" / "re0-native"），分发合规可追溯。

### 2.2 adapter.js — Adapter（库适配层）

```js
// 职责：封装 Morphicons 原生 API，业务层永不直接接触第三方接口
// 导出：
//   ensureMorphicons()   → Promise<boolean>  // 动态 import vendor/element.js + adapters.js
//                                            // 失败 resolve(false)，绝不 reject、绝不阻塞页面
//   createMorphButton(opts) → { el, setState(state), destroy() }
//                            // 内部创建 <morph-icon> + 包装；库不可用时自动降级为静态 SVG
//   setReducedMotionPolicy(mode)             // 默认强制 "user"（PHASE2 §6.1，业务层不可覆盖为 never）
```

关键实现约束（全部来自 PHASE0 审计风险表）：

1. **动态 import + .catch 容错**（镜像 `shell.js:120` 先例）；vendor 加载失败时 `createMorphButton` 内部回退为 `staticSvg()` 渲染（原型 §⑦ 已验证该路径）。
2. **不导出顶层 `icon`/`toast` 等被占用符号**（PHASE0 风险 #7：ui.js 已导出 `icon`，toast 存在双实现）。
3. **`<morph-icon>` 使用 `.mico` 独立类名**，不复用 `.ico`（风险 #8：tint 系统对 `.ico` 有 30×30 inset ring 布局假设）。
4. IconNode 引用稳定（模块级解析一次），命中库内端点对 plan 缓存。
5. `reducedMotion:"user"` 在 adapter 层统一注入，Controller/业务无权改回 `"never"`。

### 2.3 controller.js — Controller（业务控制层）

```js
// 职责：状态切换、事件驱动、生命周期、降级策略的唯一业务出口
// 导出：
//   mountMorphToggle(btn, pairKey, { onChange }) → destroy()   // 交互型切换（用户点击驱动）
//   bindAgentMorph(el, store)                                   // 事件驱动型（Level 3，业务状态机驱动）
//   pageTeardown()                                              // MPA 页面卸载清理（MPA 天然整页销毁，实为兜底）
```

核心规则：

1. **两种触发源严格分离**：
   - `mountMorphToggle`：用户交互（click/toggle），PHASE2 §3.2 规则；
   - `bindAgentMorph`：**仅**订阅真实业务事件（`store.js` pub/sub 或 API 响应回调），禁止定时器/轮询伪造状态。Agent running 态**不循环动画**——"进行中"反馈仍由现有 spinner/进度条体系承担，morph 只在状态**迁移瞬间**播放一次。
2. **innerHTML 销毁规避**（PHASE0 风险 #2/#4）：
   - `guard`/`setBusy` 会整体替换按钮 innerHTML → busy 态按钮内禁止放 morph 图标；
   - 授权确认条（每秒重绘 `agent_console.js:274-305`）、统计卡、导航 rail、toast 图标 → **保持静态**（PHASE2 §5 清单）；
   - Controller 提供从 `data-morph` 标记重建实例的 `hydrate(root)`（供列表重绘后恢复，如 viewer 牙位列表）。
3. **加载时序**（PHASE0 风险 #1）：页面内联 module 同步渲染静态图标（现有行为），morph 层 `ensureMorphicons()` 异步就位后由 `hydrate(root)` 接管带 `data-morph` 标记的按钮——**首帧永远是静态图标，morph 是增强，不是依赖**。
4. **路径约定**：全部使用 `/v5/js/morphicons/...` 绝对路径（仓库既有约定，PHASE0 §2.1）；vendor 内部相对 import 保持原样；不使用任何裸说明符（不依赖 importmap，风险 #6）。

## 3. 页面接入模式（按页面类型）

```html
<!-- 唯一的页面级改动（可选，也可由 shell.js 统一代理）： -->
<script type="module">
  import { mountMorphToggle } from "/v5/js/morphicons/controller.js";
  // 具体按钮的接线代码放在各页面现有 module 的末尾，逐个显式接线
</script>
```

| 落点 | 类型 | 驱动 | 里程碑 |
|---|---|---|---|
| viewer 牙位可见性（`viewer.html:290`） | toggle | 用户点击 | M1 |
| viewer/workbench 视口工具（`data-tool`，maximize 等） | toggle | 用户点击 | M2 |
| segment 上传成功（upload→check） | 一次性 | 上传成功事件 | M2 |
| settings 凭据锁定（lock⇄unlock） | toggle | 用户点击 | M2 |
| agent console 工具 chip 完成（tool-call→tool-completed） | 一次性 | 工具结束事件 | M3 |
| FDI/面板/汉堡（未来交互诞生时） | toggle | 用户点击 | M3+ |

## 4. 与现有体系的共存契约

| 现有机制 | 共存方式 |
|---|---|
| `icon()` / ICONS（ui.js:44-93） | 不动。morph 图标独立走 `.mico`；两套可并存于同一页面 |
| `guard`/`setBusy` | busy 态按钮不放 morph；busy 结束后 `hydrate()` 重建 |
| toast / 模态 | 图标保持静态（出现即终态，无 morph 语义） |
| `--dur`/`--ease` 令牌 | morph 用 spring 物理而非时长插值，两者观感衔接规则见 PHASE2 §3.3 |
| tint 五色系统 | `.mico` 通过 `color: currentColor` 继承按钮色，天然兼容 tint 着色 |
| three.js importmap（2 页） | 零交集（不用裸说明符） |
| prefers-reduced-motion CSS 兜底 | morph 层 JS 侧 `reducedMotion:"user"` 补齐 CSS 拦不住的缺口（PHASE0 风险 #5） |
| store.js pub/sub | Level 3 事件源；不修改 store 本身 |

## 5. CSS 契约（morphicons.css）

```css
/* 仅容器职责，~40 行 */
.mico { display: inline-flex; line-height: 0; }        /* morph-icon 自身 display:contents */
.mico svg, .mico morph-icon { display: block; }         /* 消除 inline 空隙 */
button .mico { pointer-events: none; }                  /* 点击语义归按钮 */
@media (prefers-reduced-motion: reduce) { /* CSS 侧兜底占位：morph 由 JS 策略负责，此处仅静止装饰类过渡 */ }
```

不新增颜色/圆角/阴影令牌；不改 `.ico`；不注入全局样式。

## 6. 降级矩阵（分层防御）

| 故障层级 | 行为 | 用户感知 |
|---|---|---|
| vendor ESM 加载失败（网络/部署裁剪） | `ensureMorphicons() → false`，所有按钮静态 SVG | 图标静止，功能 100% |
| `<morph-icon>` 未升级（脚本时序） | 元素内容为预置静态 SVG，升级后被替换 | 无感 |
| 单实例 morphTo 异常 | Controller try/catch → 该按钮回退静态，其余不受影响 | 单按钮静止 |
| OS reduced-motion | `reducedMotion:"user"` → 瞬跳 | 无动画，状态即时 |
| Save-Data / 慢网 | region chunk 惰性（描边场景零依赖）；vendor 可延迟到 idle 加载 | 首屏无变化 |

## 7. 升级与退出策略

- **升级**：vendor 目录整体替换为新版 dist + 更新 vendor/README 版本记录；registry/adapter/controller 不感知（只依赖 element/dom/adapters 的稳定导出面，1.7→2.0 的 breaking 记录显示导出面稳定且变更均有 changelog）。
- **退出**：删除 `js/morphicons/` 目录 + 移除页面接线代码 + 移除 morphicons.css link = 完整回滚；静态图标体系（ui.js ICONS）全程未动，回滚零损伤。

## 8. 明确不做的事

1. 不替换全站图标体系（44 处 icon() 调用点不动）。
2. 不做 hover morph、不做循环动画、不做与业务状态无关的装饰动画（PHASE2 §4）。
3. 不在 busy/倒计时/每秒重绘区域放 morph 实例。
4. 不引入构建工具、npm 依赖树、CDN。
5. 不修改 Agent 状态机与任务状态机——只订阅其事件。
