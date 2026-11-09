# PHASE 0 — RE.0 现场审计报告

> 任务编号：RE0-UI-MORPHICONS-001 · Phase 0
> 审计方式：只读检查（git 状态 + 只读子代理深度审计 `src/ui/v5`，全程零写入目标区域）
> 审计日期：2026-11-09
> 审计基线：main @ `ccbb13e`

---

## 1. 当前 Git 现场与工作区保护情况

### 1.1 分支与 worktree

- 当前工作区：`D:\RE.0`，分支 **main**，HEAD `ccbb13e`（"style(ui): 统一全站浅色主题与 Character 页组件风格"）。
- 仓库共有 **15 个 worktree**：

| 路径 | 分支 |
|---|---|
| D:/RE.0 | main（**本工作区，含未提交修改**） |
| D:/RE.0_ui_v2 | feature/ui-glass-v2 @ 755c84e |
| D:/RE.0_v5_integration | feature/v5-integration @ 5d4fa76 |
| 其余 12 个 | feature/b005-r02-security、feature/char-auto-002(-1)、feature/character-system-migration、feature/v5-imaging-migration、feature/p3-pet-jsonl、feature/v5-r3-impl、feature/v5-phase1.1-task-source、feature/v5-phase3-implementation、feature/v5-stage0.5-langgraph、feature/visual-001、m4a_baseline(detached) |

### 1.2 未提交修改（= 前端 AI Agent 的活跃现场，全部只读保护）

`git status` 显示以下路径存在未提交修改，**本任务全程未触碰其中任何一个字节**：

- `src/ui/v5/**`：css/tokens.css、components.css、app.css、character.css、index.html、js/agent_console.js、api_client.js、character_page.js、pages/ 全部 8 个页面
- `src/agent/v5/executor_v5.py`、`src/server/v5_agent_api.py`
- `docs/frontend_rebuild/page_completion.md`、`ui_design_spec.md`
- `tests/test_ui_credential_flow.mjs`、`tests/test_v5_agent_core.py`

**工作区保护结论**：本任务所有产出仅落在两个全新隔离目录（见 §6），未执行任何 `git reset/clean/checkout/rebase`，未合并、未 push、未重启任何服务（8000/8124/8125/8126 端口已有服务在运行，均未占用）。

## 2. 当前技术架构（`src/ui/v5`）

### 2.1 总体形态

- **零构建多页应用（MPA）**：无 package.json、无打包器、纯浏览器原生 ESM（`ui.js:2` 注释明确"无构建，供全部页面复用"是设计约束）。
- `index.html` 为门户，`<a href="/v5/pages/xxx.html">` 链接 10 个独立页面（workbench/viewer/agent/segment/cases/tasks/qc/artifacts/knowledge/settings/character）。
- CSS：每页固定 4 个 `<link>`（`/v5/css/tokens.css → components.css → app.css → character.css`）。
- JS：全部 `<script type="module">`；业务逻辑多为页面 HTML 内联 module，仅 character.html 外链 `character_page.js`。
- `shell.js` = 导航壳（非路由）：`mountShell()` 向每页 `#rail`/`#topbar` 注入侧栏与面包屑，30s 健康轮询，动态 `import()` 挂载桌宠浮层（`shell.js:120`，全库唯一动态 import，带 .catch 容错）。
- **vendor/ 先例**：仅 three.js（`vendor/three/three.module.js` + addons），经 importmap 使用（仅 workbench/viewer 两页有 importmap）。证明"手放 vendor 单文件"是本仓库既定做法。

### 2.2 模块依赖图（js/ 内）

api_client.js（唯一网络出口）← store.js ← character_page.js；ui.js ← shell.js / charts.js / agent_console.js；viewport.js → three（仅 importmap 两页可用）。

## 3. 现有图标体系

### 3.1 单一收口

- **唯一来源**：`ui.js:44-88` 的 `ICONS` 字符串字典（43 个图标，24×24 viewBox、stroke 1.6、`fill:none`、`stroke:currentColor`、round cap/join）。
- **唯一出口**：`icon(name, cls, size)`（`ui.js:90-93`）拼 SVG 字符串，页面以 innerHTML/模板串消费。
- 无 sprite/use、无字体图标、无第三方图标库。
- Unicode 字符"图标"并存（✕ ○ ◔ ▸ ✋ ✓ ✕ ⏸ ◈ ✦ ☰ ▤ ⚙ ⤢，`ui.js:306-319` 等）。
- `menu`、`lock`、`maximize` **不存在**于现有体系。
- 死库存（已定义未使用）：chevronDown、plus、grid、wire、server、arrowRight、external、dot（`ui.js:64,65,76,77,80,83,84,87`）。

### 3.2 与 Morphicons 的天然对齐点

- 现有口径 **24×24 网格 + 描边 + round cap/join**，与 Morphicons 默认网格完全一致，图标数据可直接互换。
- 已成对的现成试点：**eye ⇄ eyeOff**（`ui.js:72-73`，`viewer.html:290,300-305` 牙位可见性切换已是互切实现）。
- 已成对可用：check（成功）、refresh、close、chevron、play/stop、upload、send。

## 4. 动效现状

- Motion 令牌仅一档：`--dur: 160ms`、`--ease: cubic-bezier(0.2, 0.7, 0.3, 1)`（`tokens.css:118-120`）。
- 10 个 keyframes（spinner/shimmer/toastIn/modalIn/chart 类），约 22 处 transition 引用 `var(--dur)`。
- **prefers-reduced-motion 已有 CSS 侧兜底**（`components.css:448-450` 图表专项 + `:457-459` 全局 `*{animation-duration:.001ms!important;...}`）——**但对 JS/rAF 驱动的 path morphing 无效**，JS 侧必须自检 `matchMedia`（Morphicons 的 `reducedMotion:"user"` 恰好补上这一层）。
- 无 Web Animations API / rAF 手写补间；唯一 JS 动画循环是 three.js 渲染循环（`viewport.js:76`）。
- 全库无 customElements 用例（引入 `<morph-icon>` 不与任何现有机制冲突）。

## 5. 潜在兼容性问题（风险清单）

| # | 风险 | 影响 | 对策（进入 Phase 5 设计） |
|---|---|---|---|
| 1 | 零构建管线 | 第三方库必须免构建、原生 ESM、无依赖 | ✅ Morphicons dist 即原生 ESM，vendor 单目录手放（沿 three.js 先例） |
| 2 | `guard`/`setBusy`（`shell.js:160-176`、`ui.js:480-497`）整体替换按钮 innerHTML | morph 实例绑定的 `<path>` 被销毁 | Controller 支持从 data 标记重建；busy 态图标避免 morph |
| 3 | viewer 牙位列表每次点击全量重绘 innerHTML（`viewer.html:294-314`） | 过渡起点丢失 | 该处 morph 仅做"瞬时到位"或接受重播 |
| 4 | 授权确认条每秒重绘（`agent_console.js:274-305`） | 该区域图标**禁用** morph | 划入"保持静态"清单 |
| 5 | reduced-motion CSS 兜底拦不住 JS 动画 | 无障碍缺口 | Morphicons `reducedMotion:"user"` 原生覆盖 |
| 6 | `three` importmap 仅 2 页存在 | 不得依赖裸说明符 | morphicons 用相对路径 import，零裸说明符 |
| 7 | 顶层符号占用（`icon`、`toast` 双实现） | 命名冲突 | 独立命名空间 `/v5/js/morphicons/`，不导出 `icon`/`toast` |
| 8 | `.ico` 类与 tint 系统深度耦合（`app.css:132-159`） | 结构性冲突 | `<morph-icon>` 用独立类名（如 `.mico`），不复用 `.ico` |
| 9 | fill 型与 stroke 型图标混用（`ui.js:45,66` vs `:55,72`） | morph 对必须同型 | 规范强制：morph 对两端同为描边 |
| 10 | MPA 每页全新 DOM | 无持久动画元素 | 每页按需初始化，`disconnectedCallback` 天然清理 |

## 6. 可复用代码点与独立原型安全方案

### 6.1 可复用（未来正式接入时）

- `icon(name, cls, size)` + ICONS 字典：morph 层可作为同签名补充（Phase 5 Adapter 设计输入）
- `--dur`/`--ease` 令牌：morph 参数规范对齐全局节奏（Phase 2 输入）
- `guard`/`setBusy` busy 语义：morph 确认态挂点
- eye/eyeOff 互切（viewer）、`data-tool` 分发（workbench）：首批 morph 试点落点
- `--aux-*` 五色 tint 系统：morph 后着色零新增令牌

### 6.2 独立原型的隔离方案（已执行）

| 项 | 方案 |
|---|---|
| 原型目录 | `research/ui_morphicons/`（全新，未跟踪文件，与生产 UI 零交集） |
| 上游研究材料 | `research/ui_morphicons/vendor/morphicons-upstream/`（git 浅克隆，只读） |
| npm 发行包 | `research/ui_morphicons/vendor/npm-pack/`（morphicons-2.0.2.tgz 已解包） |
| 图标数据 | `research/ui_morphicons/icons-lucide/`（Lucide 官方 SVG ×23，ISC 声明随文件保留） |
| 交付文档 | `docs/ui/morphicons/`（全新目录） |
| 运行时 | 独立静态服务器（Node `serve.mjs`，端口 8765，避开已占用端口） |
| 撤销方式 | 删除上述两个新目录即可 100% 还原，不产生任何已跟踪文件变更 |

**审计结论**：现场清晰、隔离方案可行、零冲突推进。✅ Phase 0 通过，进入 Phase 1。
