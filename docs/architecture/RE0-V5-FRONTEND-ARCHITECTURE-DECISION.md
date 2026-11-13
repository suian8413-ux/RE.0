# RE0-V5-FRONTEND-ARCHITECTURE-DECISION

> 任务编号：RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 · 阶段四交付物
> 决策日期：2026-11-12 · 状态：**已定稿并按此实施**

---

## 1. 候选路线对比

| 维度 | 原生 JS SPA（页面模块化 + 宿主外壳） | Vue 3 + Vue Router | React |
|---|---|---|---|
| 页面切换性能 | ✅ 最优：fetch 几 KB 文档 + 内容替换 ≈ 20–50ms | ✅ 好（需引入运行时 ~34KB gz） | ✅ 好（~40KB gz） |
| 迁移成本 | ✅ 最低：12 页 HTML 零改写即可被宿主复用 | ❌ ~4000 行内联页面 JS 组件化重写 | ❌ 同左 + JSX 范式冲突 |
| 现有代码复用 | ✅ 全部（ui/charts/shell/api/data 层原样） | ⚠️ 需包裹适配层 | ⚠️ 同左 |
| Three.js 集成 | ✅ 原生 ES Module + importmap 已就绪 | ⚠️ 需 TresJS/手写生命周期 | ⚠️ react-three-fiber 引入新范式 |
| Agent/Character 状态 | ✅ 已有 store/单例模式，直接沿用 | ⚠️ Pinia 重构 | ⚠️ Redux/Zustand 重构 |
| 构建与部署成本 | ✅ 零构建（现状即无 package.json） | ❌ Vite 工具链 + 产物管理 | ❌ 同左 |
| 依赖安全 | ✅ 零新依赖 | ❌ 框架 + 路由 + 状态库长期维护 | ❌ 同左 |
| 维护性（现状单人 + AI 协作） | ✅ 与现有代码风格连续 | ❌ 双范式并存 | ❌ 同左 |
| 长期扩展（缺牙分析等新模块） | ✅ 页面模块注册即插 | ✅ | ✅ |

**关键否决理由**：任务书第十六节明确"不要为了升级架构而升级架构；不要为了减少 HTML 文件而重写系统"。当前代码库零框架、零构建、组件抽取良好（ui/charts/shell/api/data 全部共享），卡顿根因是 **MPA 全量重载 + 720ms 人为动画**，不是"缺少框架"。引入 Vue/React 收益仅限响应式便利，代价是整库重写 + 构建链 + 双范式。

## 2. 最终决策：原生 JavaScript SPA（混合式持久外壳）

**方案**：**fetch-提取-执行（HTML-over-the-wire）+ 持久应用外壳 + 客户端路由**，12 个旧 HTML 文件**零改写**继续作为事实源与深链入口。

### 2.1 运行模型

```
用户点击导航
  → router.js 拦截（shell 已有的 document 级点击拦截点改造）
  → fetch 目标页 HTML（本地 Flask，1–5ms）
  → DOMParser 提取 <main> 内容 + 内联 <script type="module">
  → 离场 cleanup：调用页面注册的 __re0PageCleanup（viewport.dispose、SSE close、轮询停止、agent.dispose）
  → 替换 #main 内容；重建 module script 元素（内联模块重新 append 会重新执行，PoC P1 已证）
  → 页面脚本内的 mountShell(...) 在宿主模式下自动降级为 setShellRoute（更新选中态/面包屑/标题，不重建外壳）
  → history.pushState；popstate 走同管道
```

### 2.2 关键机制（全部经 PoC 验证，见 §3）

1. **内联 module 重复执行**：同一文本的 `<script type="module">` 重新 append 会重新执行（PoC P1：执行 2 次 ✅）。
2. **Blob 不需要**：提取的脚本直接以 inline module 元素注入宿主文档即可执行（比 Blob 更简单，且天然继承 importmap）。绝对路径 import（`/v5/js/...`）不受文档替换影响。
3. **importmap 归宿主**：宿主文档无条件声明 three importmap（现仅 workbench/viewer 有），页面 fetch 来源有没有都无所谓。
4. **宿主模式 shell**：`shell.js` 增加 `__re0SPAHost` 全局开关；宿主模式下 `mountShell()` 幂等委托到 `setShellRoute()`，rail/topbar/健康轮询/NavPillController/CharWidget 只初始化一次，跨路由存活。
5. **清理协议**：`window.__re0PageCleanup`（单函数）+ `window.__re0PageCleanups`（多函数数组）双约定；重资源页面逐页注册（viewer/workbench: viewport.dispose；tasks: SSE close + 轮询停止；agent/character/segment: console/poller 清理）。宿主换页前统一调用。
6. **模块级缓存自然跨页**：`/v5/js/*.js` 静态模块（data/cases.js 缓存、api_client、store）按 URL 去重，SPA 会话期内持续存活——MPA 时代"每次导航缓存作废"自动变为跨页共享。
7. **全量回退**：未知路径 / fetch 失败 / 非同源 → `location.href` 传统跳转兜底；直接打开任何旧 URL 仍是完整文档（boot wrapper 模式），深链/刷新/分享天然兼容。

### 2.3 与三个产品决策的对接

- **决策 1.1（Character 唯一入口）**：路由表将 `/v5/pages/agent.html` 映射为 Character 工作空间内部的 Agent 子区（旧 URL 在 SPA 内呈现为 Character 页对应视图并 replaceState 到 character 路由；直接打开旧 URL 走兼容跳转）。NAV_GROUPS 中撤销独立 Agent 一级。
- **决策 1.2（质量与交付）**：tasks/qc/artifacts 三页内容模块成为质量与交付工作空间的三个子区（内部 Tab），一级导航撤销三入口。
- **决策 1.3（系统设置吸收知识库）**：knowledge 成为系统设置内部功能子区；资源中心按 7.1 保留（工具能力等）。

## 3. PoC 结果（src/ui/v5/research/spa_poc.html，真实浏览器验证）

| 验证项 | 结果 |
|---|---|
| P1 内联 module 重新 append 重复执行 | ✅ 执行 2 次，符合预期 |
| P2 动态 import('three') 继承宿主 importmap + 绝对路径 | ✅ renderer-ok，49ms |
| P3 WebGLRenderer create/dispose 三循环 | ✅ 每轮 49ms，画布数恒为 1，无上下文丢失 |
| P4 fetch 真实 cases.html → 提取 main+scripts → 注入 | ✅ main/panel/h1 正确注入，脚本元素注入 |
| pushState/popstate/深链 | ✅ hash 路由管道正常（生产版为 history API） |
| P4 附带发现 | 提取页 mountShell 因宿主缺 #topbar 安全提前返回 → 证实宿主模式委托设计的必要性 |

## 4. 性能预算（实施后目标，验收见 PERFORMANCE-VERIFICATION）

| 项 | 预算 |
|---|---|
| 点击→内容可交互（热切换） | fetch 5ms + 提取/替换 5ms + 页面 init 30–100ms ≈ **≤150ms**（目标 P95 ≤300ms 留一倍余量） |
| 转场动画 | 不再阻塞导航（视觉反馈与内容替换并行，总时长 ≤240ms 且可跳过） |
| 公共资源请求 | 外壳级仅初始化一次；每跳仅 1 个页面文档请求 |
| Three.js | 动态 import 按需 + 离场 dispose + 空闲停帧 |
| 内存 | 离场 cleanup 强制释放；连续切换复测无无界增长 |

## 5. 明确不做的事

- 不引入任何 npm 依赖、不建立构建步骤、不改后端业务 API（仅加静态缓存头）。
- 不把页面内容改写为 JS 模板字符串（HTML 文件保持唯一事实源）。
- 不使用 iframe 承载子页（状态共享/样式一致性差）。
- 不因整合删除任何业务能力或测试断言（断言按新结构更新）。
- 不恢复 gooey/metaball 导航黏连效果（任务书 7 节明令禁止）。
