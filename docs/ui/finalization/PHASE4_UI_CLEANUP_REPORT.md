# PHASE 4 — UI 遗留问题收敛报告

> 范围：双 Toast、`viewer.css`、Morphicons 体验、视觉一致性
> 原则：只修明确问题；不重设计已验收页面；不覆盖并行 Agent 成果。

---

## 4.1 Toast 双实现 — 已统一

### 现状核查

| 实现 | 位置 | 样式 | 使用方 |
|---|---|---|---|
| A | `js/ui.js:166` | `.toast-wrap` / `.toast`，内嵌 SVG 状态图标，3.4s | 全站页面与控制台 |
| B | `js/store.js:78` | `.v5-toast-wrap` / `.v5-toast`，纯文本，3.2s | 仅 `js/character_page.js:4` |

全仓检索确认：`store.js` 的 Toast 只被 `character_page.js` 引用；`.v5-toast*` CSS 只服务该实现。

### 处置

1. `character_page.js` 改为 `import { toast } from './ui.js'`，两处调用由 `toast(msg, true)` 改为 `toast(msg, 'error')`。
2. 删除 `store.js` 的 `toast()` 导出（`store.js` 的 store/轮询基础设施保留，不删除）。
3. 删除 `components.css` 中 `.v5-toast-wrap` / `.v5-toast` / `.v5-toast.t-error` 选择器，仅保留统一 `.toast`。

### 验证

- `node --check` 通过；
- 三引擎设置页“刷新全部”均出现 1 条 `.toast`，文案“正在刷新全部真实状态”；
- 新增守卫 `tests/test_ui_finalization.mjs` P8–P10 通过。

**结论**：单一 Toast 实现，视觉与全站一致（含 SVG 图标与玻璃模糊）。

---

## 4.2 viewer.css — 已确认无依赖并删除

### 依赖检索

全仓 `src/`、`tests/`、`run.py` 检索 `viewer.css`：**0 处引用**。

- 13 个页面均引用 `tokens.css` / `components.css` / `app.css` / `character.css`，没有 `viewer.css`；
- 无动态 `import()`、无构建入口、无 Flask 模板注入；
- 该文件内容为深色 `.stage-overlay` / `.tooth-item` 旧样式，与 V5 浅色体系不一致。

### 处置

删除 `src/ui/v5/css/viewer.css`（git 历史仍可恢复）。新增守卫 P7 锁定“文件不存在且无引用”。

**结论**：死文件清除，页面加载与三维视口不受影响（三引擎 13/13 模型加载通过）。

---

## 4.3 Morphicons 动画体验

### 4.3.1 事件驱动正确性

| 落点 | 触发 | 是否真实事件 | 结果 |
|---|---|---|---|
| viewer 牙位 eye ⇄ eye-off | 用户点击 `[data-eye]` | 是（同时调用 `viewport.setToothVisible`） | 三引擎 data-mi 双向切换 |
| segment upload ⇄ check | 文件选择/清空 | 是（`input[type=file]` / 拖拽） | 选择 .obj 后 data-mi=check，规划按钮启用 |
| Agent 工具步骤 sparkle → check | 任务 payload 步骤成功 | 是（真实 `run_quality_control`/工具结果） | 仅 succeeded 步骤转换 |

无 hover 触发、无页面加载触发、无定时器自循环。

### 4.3.2 重复触发与竞争

- viewer 连续 12 次点击（40ms 间隔）：无 pageerror、无 morph 实例丢失，最终 `data-mi` 与点击次数奇偶一致。
- `morphTo()` 对同名状态 no-op，避免重复播放。
- `hydrateMorphIcons()` 使用 `[data-ready]` 防重复水合；列表重绘后由页面重新水合。

### 4.3.3 reduced motion

Chromium 媒体模拟：

| 模式 | `matchMedia(reduce)` | 60ms 后 | 460ms 后 |
|---|---|---|---|
| reduce | true | 已到终态 | 保持稳定 |
| no-preference | false | 仍在变化 | 仍在变化 |

集成层恒设 `reducedMotion="user"`，未提供关闭入口。

### 4.3.4 静态降级

真实 `morphicon.js` 副本 + vendor 路径故意 404：`.mico` 内 `svg=1 / morph-icon=0`，无 pageerror；控件功能不受影响。

### 4.3.5 已知限制（不在本轮修改）

- 后端 `confirm` 同步执行（约 40–65s），步骤级 morph 缺少中间态事件窗口；前端只能在终态响应时播放一次。
- 不为动画伪造任务进度，不修改后端执行语义。该限制保留并记录。

---

## 4.4 视觉一致性

### 4.4.1 图标语言

| 规则 | 现状 |
|---|---|
| 功能性图标 = SVG | 按钮、关闭、对勾、搜索、附件、工具、状态操作均为 `icon()` 或 Morphicons |
| emoji = 彩色徽章 | 导航项、统计卡环形徽章（17 处）、入口 tile、Character 情绪 glyph |
| 状态符号字符 | `○ ◔ ▸ ✓ ✕ ⏸` 仅存在于 `ui.js` 的状态字典，作为文本状态符号（规范允许） |
| 本轮清理 | 弹窗关闭 `✕` → SVG close（`ui.js:438`） |

### 4.4.2 五色与玻璃

- 五色令牌与图表色板未改动；统计卡 tint 覆盖 overview/cases/tasks/artifacts/settings，入口 8 卡五色轮转。
- 玻璃仅用于导航、顶栏、连接胶囊、模态、Toast、授权条、chips、Character 浮层、图表 tooltip；内容卡保持实色。
- 页面背景统一 `body.app-bg` 彩色渐变；无页面自造整页背景。
- 三引擎 `backdrop-filter` 生效（blur 22px / saturate 1.25）。

### 4.4.3 响应式一致性

见 Phase 3。本轮新增的 375px 规则全部在 `@media (max-width:720px)` 内，桌面端无布局变化（三引擎桌面复测无溢出）。

### 4.4.4 保留项

| 项 | 说明 |
|---|---|
| 未使用 `store.js` 基础设施 | Toast 移除后无页面引用，但保留 store/轮询 API，避免影响未来页面或并行分支 |
| 旧 `/viewer` 深色界面 | V4 遗留，不属 V5；按既有规范保留路由兼容 |
| `character_page.js` 的 `⚠` 文本 | 属诊断文案符号，不是操作图标 |

---

## 5. 改动清单（Phase 4）

| 文件 | 改动 |
|---|---|
| `src/ui/v5/js/character_page.js` | Toast 改从 `ui.js` 引入，错误调用改为 `'error'` |
| `src/ui/v5/js/store.js` | 删除重复 `toast()` |
| `src/ui/v5/css/components.css` | 删除 `.v5-toast*` 选择器 |
| `src/ui/v5/css/viewer.css` | 删除（零引用） |
| `src/ui/v5/js/ui.js` | 弹窗关闭按钮改为 SVG close |
| `tests/test_ui_finalization.mjs` | 新增 15 项收尾守卫 |

## 6. 结论

- 双 Toast 已收敛为单一 `ui.js` 实现；
- `viewer.css` 已确认零依赖并删除；
- Morphicons 事件驱动、降级、reduced motion、高频触发均通过实测；同步执行限制保留登记；
- 视觉语言保持既有验收方向，未重设计；桌面端零布局变化。
