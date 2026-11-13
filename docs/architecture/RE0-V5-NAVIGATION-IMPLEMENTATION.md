# RE.0 V5 导航瘦身实施记录

**任务编号**：RE0-V5-IA-SIMPLIFICATION-001
**阶段**：第四阶段（Implement）　**日期**：2026-11-12
**分支**：`feature/v5-ia-simplification-001` @ 独立工作树 `D:/RE.0_ia_simplify`
**基线**：`ae9e22e`（主仓当前分支 `feature/v5-ui-morphicons-001`）

---

## 1. 隔离方式

主仓工作区存在其他 AI 的未提交改动（`charts.js`、`docs/frontend_rebuild/*`、`research/ui_morphicons/*` 等）。为避免覆盖，本次**不切主仓分支**，改用 `git worktree add -b` 新建独立工作树，主仓工作区与分支指针保持原样。

由于用户已确认的「导航与内容区分离、对话框固定高度」等 UI 修复尚未提交（HEAD 里仍是被否决的液态桥），直接基于 HEAD 会**恢复用户明确否决的 gooey 效果**。因此从主仓复制 4 个已确认的 UI 文件作为视觉基线，其余文件用 HEAD 版本：

| 基线同步文件 | 来源 | 理由 |
|---|---|---|
| `src/ui/v5/js/shell.js` | 主仓未提交（前序 UI 任务） | 已移除液态桥引用 |
| `src/ui/v5/js/liquid_nav.js` | 同上 | 仅驱动导航内部选中胶囊 |
| `src/ui/v5/css/liquid.css` | 同上 | 分离式面板 + 固定对话框 |
| `tests/test_ui_credential_flow.mjs` | 同上 | C16 行为夹具补 stub |

**未复制**：`charts.js`（其他 AI 的 +1 行「零值不画柱」）、任何文档/截图/日志、任何后端文件。因此提交范围内不含其他 AI 的改动。

## 2. 改动清单

| 文件 | 改动 | 性质 |
|---|---|---|
| `src/ui/v5/js/shell.js` | `NAV_GROUPS` 由 4 组 12 平铺项改为 **7 个一级（含 href / icon / items）** + 12 个二级；渲染新增 `.nav-primary` / `.nav-sub` / `.nav-toggle`；新增 `initNavGroups()` 负责当前组展开、其余组手动展开、`sessionStorage` 持久化、选中胶囊刷新 | 核心改造 + 基线同步 |
| `src/ui/v5/css/app.css` | 新增一级/二级样式；窄屏图标模式隐藏一级文字与展开按钮 | 核心改造 |
| `src/ui/v5/pages/*.html`（12 个） | `mountShell({ parent })` 改为新一级名；`active` id 一律不变 | 面包屑对齐 |
| `src/ui/v5/pages/agent.html` | 移除「助手身份」「工具能力」两个重复 panel 及两段重复 API 请求，改为指向系统设置的入口卡片 | 重复消除 U-2 |
| `src/ui/v5/pages/agent.html` / `segment.html` / `workbench.html` | 三处 `sessionKey` 统一为 `v5_session_re0` | 会话统一 U-1 |
| `tests/test_v5_ia_navigation.mjs` | **新增** 18 条 IA 守卫（层级、旧 URL、展开、会话、重复消除、边界保护） | 新增测试 |
| `src/ui/v5/js/liquid_nav.js`、`src/ui/v5/css/liquid.css`、`tests/test_ui_credential_flow.mjs` | 仅基线同步，本次未改写 | 基线 |
| `docs/architecture/RE0-V5-NAVIGATION-*.md`（5 份） | 审计 / 目标 / 映射 / 实施 / 验收报告 | 文档 |

**未改动**：任何后端 `.py`、任何 API、数据库结构、授权与凭据机制、分割/缺牙算法、QC 阈值、模型权重、12 个页面文件名与 URL、页面间互跳 href。

## 3. 逐项调整说明

| # | 原来 | 调整后 | 为什么 | 原功能位置 | API 变化 | 数据结构变化 | 如何验证 |
|---|---|---|---|---|---|---|---|
| 1 | 12 项平铺、4 个视觉分组 | 7 个一级 + 12 个二级，当前组自动展开 | 减少顶层入口、建立真实层级 | 12 个 URL 全部保留 | 无 | 无 | 12 页 DOM 计数 7/12/1 |
| 2 | 一级无点击目标 | 每个一级是直达该组主页面的普通 `<a>` | 少一次点击即可进入主工作面 | 7 个主页面 URL 不变 | 无 | 无 | href 与 200 校验 |
| 3 | 三处 Agent 对话各自独立会话 | 统一 `v5_session_re0` | 用户换页后对话不丢 | 三页对话能力保留 | 无 | 无 | 源码一致 + 页面渲染 |
| 4 | 工具能力/身份在 agent 与 settings 各渲染一次 | agent 页改为入口链接，不再重复请求 | 消除重复展示与重复请求 | settings 两个 panel 完整保留 | 无 | 无 | IA-15 / IA-16 |
| 5 | 面包屑 parent 用旧分组名 | 改为新一级名 | 导航与页面层级一致 | 页面 `<h1>` 不变 | 无 | 无 | IA-12 |
| 6 | 窄屏隐藏 `.nav-item span.nx` | 同时隐藏一级文字与 toggle | 图标模式不溢出 | 二级项仍可点 | 无 | 无 | 900px 截图 |

## 4. 明确未做的事（任务书 §7 / §6.3）

- **未删除**任何页面文件、任何 API、任何路由、任何数据。
- **未修改**后端业务逻辑、数据库结构、Agent 授权/凭据、分割与缺牙算法、QC 阈值、模型权重。
- **未在主仓导航加入 `missing.html`**：审计确认主仓无该页面与 `/api/missing/*`，加入即死链；预案写在 MIGRATION §5。
- **未重做** Character Adapter / Runtime / 事件机制；未新建第二套任务状态机。
- **未恢复**任何 gooey / metaball / 跨区黏连图层；未重新设计整套 UI、未新增大面积模糊光晕、未增加无意义卡片。
- **未合并**到 main、**未 push**、**未部署**。

## 5. 其他 Agent 边界保护

| 边界 | 结果 |
|---|---|
| 主仓 `charts.js` 等未提交改动 | 保留在主仓工作区，未复制、未提交 |
| 主仓 `docs/frontend_rebuild/*` 等 | 未触碰 |
| `D:/RE.0_missing` 缺牙分支 | 未触碰；记录 `NAV_GROUPS` 潜在合并冲突 |
| `D:/RE.0_fusion` Character 融合分支 | 未触碰 |
| 主仓分支指针 | 保持 `feature/v5-ui-morphicons-001` 不变 |

## 6. 已知风险

1. `RE.0_missing` 分支同样修改过 `NAV_GROUPS`，未来合并存在冲突点；已在 MIGRATION §5 给出补入口方案。
2. `tests/test_v5_liquid_fusion.mjs` 实施前已有 6 个 FAIL（断言已移除的液态桥样式），本次未删除、未放宽该测试；新增 IA 守卫独立验证新结构。
3. 独立工作树缺少主仓 gitignored 运行时数据（`output/_agent/` 等），导致 2 个后端测试在该树内表现不同；后端代码逐文件 hash 与主仓一致，已在主仓完整基线完成回归，详见 VERIFICATION §4。

> 验收结果与最终状态见 `RE0-V5-NAVIGATION-VERIFICATION.md`。
