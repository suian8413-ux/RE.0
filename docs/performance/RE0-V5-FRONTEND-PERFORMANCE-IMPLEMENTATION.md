# RE0-V5-FRONTEND-PERFORMANCE-IMPLEMENTATION

> 任务编号：RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 · 阶段六交付物
> 基线数据：`RE0-V5-FRONTEND-PERFORMANCE-BASELINE.md` · 验收数据：`RE0-V5-FRONTEND-PERFORMANCE-VERIFICATION.md`

---

## 1. 基线根因 → 对应优化实施

| # | 根因（基线测量） | 实施 | 提交 |
|---|---|---|---|
| 1 | MPA 全量文档重载（每次切换 15–32 请求 + 外壳重建 + 全部 JS 重新解析） | 原生 SPA：`router.js` fetch-提取-执行 + 持久外壳（shell.js 宿主模式），公共资源会话内只加载一次 | b5c19d3 |
| 2 | `LEAVE_MS=300` 人为离场延迟在临界路径（点击→300ms 定时器→才允许跳转） | 点击立即进路由管道；圆幕改为**纯并行装饰**（只启动不等待）；LEAVE_MS/ENTER_MS 降至 120/240 | b5c19d3 + ac95ebc |
| 3 | `ENTER_MS=420` 收尾动画推迟可交互感知 | 240ms 且与内容渲染并行 | b5c19d3 |
| 4 | Three.js 1.21MB 静态 import（workbench/viewer 冷加载 1.3MB JS） | `viewport.js` 动态 `import('three')` 引擎单飞——非 3D 路径零成本，选中病例才加载 | b5c19d3 |
| 5 | 服务端零缓存策略（每次导航对 1.2MB vendor 走 304 协商） | vendor → `max-age=604800`；js/css/html → `no-store`（无指纹，正确性优先，本地磁盘代价亚毫秒） | b5c19d3 |
| 6 | 未知延迟：未聚焦窗口定时器节流（实测 `setTimeout(120)` 实际 872ms——基线 clickToUrl ~900ms 的隐藏成因） | **导航临界路径去定时器化**：fetch+extract+swap 零 setTimeout 依赖 | ac95ebc |

## 2. SPA 架构实施细节

### 2.1 路由管道（router.js，269 行）
```
点击(.nav-item / 站内链接)
  → shell.js 点击拦截：Morphicons 形变 + 选中胶囊迁移（视觉反馈 ~0ms）
  → router.navigate(href)
      ├ runCleanups()：window.__re0PageCleanups 逐个执行（viewport.dispose / SSE close / 轮询停止 / agent.dispose）
      ├ veil.leave()  ←只启动不等待（纯装饰）
      ├ loadContent(path)：
      │    fetch 文档（本地 4–16ms）→ DOMParser → 提取 <main> 内容
      │    → 剥离外壳残留（#rail/#topbar/#liquidVeil/charWidget）
      │    → 收集内联 module 脚本 + 外链 src 模块取回源码内联
      │    → LRU 缓存（上限 8，同会话复访零网络）
      ├ .main > main.innerHTML 替换 + 重建脚本元素（内联 module 重新执行）
      ├ history.pushState + scrollTo(0,0)
      └ veil.enter()：圆幕收缩到新选中项
```
- 回退链：非业务路径 / 非同源 / fetch 失败 / 未知路由 → 浏览器原生行为或 `location.href` 整页加载。
- 深链别名：`ALIASES`（agent.html → character.html?view=agent，replaceState 归并）。
- popstate：同管道 `push:false`。

### 2.2 宿主模式外壳（shell.js）
- `shellMounted` 标志：同文档第二次 `mountShell()` 委托 `setShellRoute()`——只更新 document.title / body.dataset / 面包屑 / 导航选中态 / 桌宠可见性。**页面代码零改动即兼容两种模式**。
- 外壳级单例跨路由存活：健康轮询（30s）、NavPillController、Morphicons、`window.__re0Liquid` 钩子。
- 组锁定态实时化：`syncGroupLocks` + 点击时动态判定当前组（修复 SPA 下闭包过期问题）。

### 2.3 清理协议（防 SPA 内存/定时器泄漏）
- `ui.js registerCleanup(fn)` → `window.__re0PageCleanups`；router 离场时逐个 await 执行。
- 工作空间嵌入（delivery/settings）用 `embedPageContent` 返回的 `disembed()` 精确回收嵌入内容的清理项。
- 注册清单：viewer/workbench（viewport.dispose）、tasks（closeLive SSE）、segment（agent.dispose）、character（poller.stop + agent.dispose）、overview（轮询 clearInterval）。

### 2.4 嵌入式工作空间（embedPageContent）
delivery.html 四视图 / settings 知识库区直接复用原页面内容模块；被嵌入页面的 `mountShell` 在宿主模式下自动降级为路由态更新（面包屑/选中态随之同步，如"质量与交付/质量控制"）。

## 3. Three.js 生命周期实施（viewport.js 重写）

| 项 | 前 | 后 |
|---|---|---|
| three 加载 | 顶层静态 import（每 3D 页 1.21MB 解析） | `import('three')` 动态单飞，选病例才加载 |
| 渲染循环 | `setAnimationLoop` 无条件每帧（含空转） | 交互/加载/选中唤醒，2.6s 空闲停帧；`document.hidden` 跳过渲染 |
| hover | 每次 pointermove 全量 raycast | 50ms 节流 |
| 离场释放 | dispose() 死代码（无人调用） | cleanup 协议调用：停循环 + geometry/material dispose + renderer.dispose + forceContextLoss + canvas.remove |
| 上下文配额 | 靠文档销毁回收 | SPA 反复进出安全（PoC + E2E 三循环验证） |
| 对外 API | — | 完全不变（select/isolate/snapshot/setWireframe/...） |

**真实浏览器闭环验证**：加载 00OMSZGW（14 牙 STL 真实渲染）→ 离场 canvas 数 0 → 复入重建 → 加载 chat_test_upper（12 牙）成功，堆 16.8MB。

## 4. 状态管理与轮询治理

- **修复 store.js 恢复 bug**：页面隐藏过一次后全部轮询永久停摆（`schedule(p._key||p)` 传对象）→ `schedule(key)`。
- **修复 character_client 隐藏分支语义反转**：隐藏时 1500ms（比可见态更频繁且丢退避）→ `max(4×interval, backoff×interval)`。
- **修复 overview 5s 轮询**：加 `document.hidden` 门控 + cleanup 注册。
- **修复 cases.js manifest 负缓存**：失败永久缓存 → 20s TTL 自动恢复。
- **修复 artifacts 会话 key**：读从未写入的 `v5_session_agent/workbench/segment` → 真实的 `v5_session_re0`。
- 未统一迁移 4 套裸轮询（风险大于收益，如实记录）；store.js 统一轮询层 bug 修复后已可用，供后续逐步收敛。

## 5. 转场动画预算

| 阶段 | 旧（MPA） | 新（SPA） |
|---|---|---|
| 点击→视觉反馈 | 立即（形变+胶囊） | 立即（不变） |
| 点击→内容可交互 | 300ms 定时器 + 文档加载（+节流放大） | fetch+extract+swap ≈ 5–76ms |
| 圆幕离场 | 300ms 阻塞 | 120ms 非阻塞（并行装饰） |
| 圆幕进场 | 420ms | 240ms |
| prefers-reduced-motion | 跳过 | 跳过（不变） |
