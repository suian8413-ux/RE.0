# RE0-V5-FRONTEND-MIGRATION

> 任务编号：RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 · 阶段七交付物（迁移与兼容）
> 适用对象：从 `feature/v5-ia-simplification-001`（596851e）迁移到 `feature/v5-frontend-performance-001`

---

## 1. 旧 URL 兼容总表（任务书第九节硬性要求）

**原则：所有原有深链必须有明确处理方式；无任何页面文件删除。**

| 旧 URL | 处理方式 | 验证 |
|---|---|---|
| `/v5/pages/overview.html` | 原样（SPA 宿主 boot 页之一） | ✅ 全程使用 |
| `/v5/pages/workbench.html` | 原样 | ✅ |
| `/v5/pages/cases.html` | 原样 | ✅ |
| `/v5/pages/viewer.html` (+`?sample=`) | 原样，深链参数保留 | ✅ reload 验证 |
| `/v5/pages/segment.html` | 原样 | ✅ |
| `/v5/pages/tasks.html` (+`?task=`) | 原样 | ✅ |
| `/v5/pages/qc.html` (+`?sample=`) | 原样 | ✅ |
| `/v5/pages/artifacts.html` (+`?sample=`) | 原样 | ✅ |
| `/v5/pages/character.html` (+`?view=`) | 原样并升级为统一工作空间 | ✅ |
| `/v5/pages/knowledge.html` | **原样保留**（直接打开仍是完整文档）；导航入口移至系统设置（`settings.html?view=knowledge` 内嵌同一内容模块） | ✅ |
| `/v5/pages/agent.html` (+`?sample=`) | **兼容跳转**：页面内 `location.replace('/v5/pages/character.html?...&view=chat')`；SPA 内点击由路由别名归并（`router.js ALIASES`，replaceState 不新增历史） | ✅ 双路径验证 |
| `/v5/pages/delivery.html`、`/v5/pages/resources.html` | 新增工作空间页（含 `?view=` 子视图） | ✅ |
| `/` | 302 → `/v5/pages/overview.html`（原逻辑未动） | ✅ |
| `/v4`、`/viewer`（V4 遗留） | 原样保留（`app.py:930-941` 未动） | ✅ 静态验证 |
| `/health`、`/output/<path>`、全部 `/api/*` | **后端业务 API 零修改**（仅 `/v5/<path>` 静态响应加缓存头） | ✅ |

## 2. SPA 模式与 MPA 模式的关系

每个 V5 HTML 文档仍可独立完整加载（boot wrapper 模式）——直接打开、刷新、分享链接、爬虫行为不变。SPA 是**同一批文档的另一种打开方式**：

```
直接打开/刷新  → 完整文档 + 外壳构建（boot wrapper，mpa 全兼容）
站内点击       → router.fetch(文档) → 提取 main+scripts → 同文档替换 → pushState
浏览器后退     → popstate → 同管道（同文档内）
未知路径/失败  → location.href 整页加载回退（router.js 内建）
```

## 3. 页面级迁移明细（升级了什么的完整清单）

| 文件 | 变更 |
|---|---|
| `js/router.js` | **新增** 269 行：客户端路由 + 内容提取 + 清理协议 + 别名 + 嵌入 API |
| `js/shell.js` | NAV_GROUPS 目标 IA；宿主模式（`shellMounted` + `setShellRoute`）；点击拦截改接 SPA；`initNavGroups` 锁定态实时化 |
| `js/page_transition.js` | LEAVE_MS 300→120、ENTER_MS 420→240；语义改为并行装饰 |
| `js/viewport.js` | three 动态 import；按需渲染循环（2.6s 空闲停帧 + hidden 跳过）；hover 50ms 节流；`forceContextLoss`；对外 API 不变 |
| `js/ui.js` | +`registerCleanup` |
| `js/store.js` | 修复轮询恢复 bug（`schedule(p._key||p)` → `schedule(key)`） |
| `js/character_page.js` | 相对导入→绝对（SPA 内联前提）；+Agent 控制台接入（对话工作台） |
| `js/character_client.js` | 隐藏分支语义修复（4×interval + 保留退避） |
| `js/data/cases.js` | manifest 负缓存 20s TTL |
| `pages/*.html`（12 页） | 模块标识符加 `?v=perf1`；workbench/viewer 正文包进 `<main>`；逐页 `registerCleanup` 注册（viewer/workbench：viewport.dispose；tasks：SSE+定时器；segment：agent.dispose；overview：轮询暂停；character：poller.stop） |
| `pages/character.html` | +对话工作台 Tab（agent-layout 复用） |
| `pages/agent.html` | 重写为兼容跳转页 |
| `pages/delivery.html` | **新增** 质量与交付工作空间（4 视图嵌入） |
| `pages/resources.html` | **新增** 工具能力（自 settings 迁入） |
| `pages/settings.html` | 四区重构 + knowledge 嵌入 |
| `server/v5_agent_api.py` | `/v5/<path>` 响应缓存头（vendor 7 天 / js·css·html no-store） |
| `tests/`（5 个 .mjs） | 断言对齐新架构（105 断言全绿） |

## 4. 已知行为差异（升级后与旧行为不同处）

1. **导航不再整页刷新**：`performance.getEntriesByType('navigation')` 全程 1 条；依赖"每次导航重建"的旧假设失效（如旧脚本在页面 unload 前才保存状态——现在离场走 cleanup 协议）。
2. **同 URL 自点击仍为 no-op**（按压反馈，无导航）——与旧行为一致。
3. **点击切换耗时从 ~500ms 降到 5-76ms**；转场圆幕变为纯装饰（不再阻塞）。
4. **数据层缓存跨页存活**（SPA 会话期内）：cases.js 的 manifest/qc 缓存不再每次导航作废——QC 重检按钮仍提供 force 旁路。
5. **模块 URL 带版本参数** `?v=perf1`：后续迭代升版时同步递增（或引入内容指纹）；vendor/three importmap 不受影响。
6. **js/css/html 响应 no-store**：本地磁盘读取，代价亚毫秒；如未来部署到网络盘，建议引入指纹文件名后改为强缓存。

## 5. 回退指南

```bash
# 分支级回退：主工作区切回整合前状态
git checkout feature/v5-ia-simplification-001   # 或 main

# 本分支内逐步回退（按提交逆序）：
git revert ac95ebc   # 定时器化修复（不建议单独回退）
git revert b91400e   # 测试对齐
git revert b5c19d3   # SPA 核心 + 工作空间整合（回退即回到 596851e 行为）
```

后端仅有缓存头一处改动（v5_agent_api.py），revert 该文件即可恢复原响应行为；数据库、业务 API、授权内核零改动。

## 6. 后续接入指引

- **新页面**：建 HTML（现有 boot 模板）→ NAV_GROUPS 加一项 → 即同时获得 SPA 与 MPA 两种打开方式。
- **新工作空间子视图**：在 delivery/settings 的 `VIEWS` 表加一项 + `SOURCES` 指向目标页面即可复用嵌入机制。
- **缺牙分析**：影像分析组加二级项 + 页面文件，路由自动覆盖（`/v5/pages/<name>.html` 模式匹配）。
- **性能守卫**：`tests/test_v5_ia_navigation.mjs` 的 SPA-1~8 断言防止架构回退。
