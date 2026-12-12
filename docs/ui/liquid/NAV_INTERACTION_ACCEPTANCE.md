# 导航动态交互专项验收报告

任务：`RE0-V5-LIQUID-FUSION-002`
验收方式：Playwright 真实点击（非静态代码检查）
环境：Chromium 1.65 / 1440×960 / 真实隔离任务库
证据：`docs/ui/liquid/evidence/nav_matrix.json`

---

## 1. 验收标准与判定

| 标准 | 判定 | 证据 |
|---|---|---|
| 点击瞬间导航图标真实形态变换 | PASS 12/12 | 每项 `midChanged=true`，SVG path `d` 在动画帧内发生变化 |
| 旧导航项自然退出、新项进入激活 | PASS 12/12 | `oldReset=true`，旧项 data-mi 回到 idle |
| 选中背景平滑滑动/液态形变 | PASS 12/12 | `moving=true`，pill `translate3d` 在帧间插值 |
| 文字/颜色/激活同步过渡 | PASS | 白色文字 + 渐变切换 + 图标 Morphicons |
| 内容区与导航同步过渡 | PASS | `data-leaving=1`，main opacity/transform/filter 过渡 |
| 液态连接关系连续 | PASS | neck 同步移动 + `stretch` + 双液滴脉冲 |
| 快速连续点击不混乱 | PASS | 3 连点最终进入 tasks，activeCount=1，pill 对齐 |
| 不延迟实际导航响应 | PASS（340ms 窗口） | 点击即视觉反馈；340ms 开始导航，不等待 460ms 动画完成；reduced-motion 0ms |
| 刷新/前进/后退选中正确 | PASS | `pageshow → syncNavToPage()`；back/forward 实测 |
| 13 个页面入口逐一实测 | PASS | 12 个导航项 + brand → 入口页 |

---

## 2. 交互时序

```
0ms      click
         ├─ 旧项 active 移除，旧图标 morph → idle
         ├─ 新项 active + aria-current，新图标 morph → active
         ├─ pill / neck 目标更新（460ms --ease-liquid）
         ├─ neck.stretch / orb 脉冲
         └─ html[data-leaving=1]：main 280ms 淡出 + 420ms 下移 + 3px 模糊
340ms    location.href 开始导航（可被下一次点击重置）
~435ms   新页面到达（本地服务器），播放 520ms 内容进入
```

关键点：视觉反馈在 0ms 发生，导航只等待一个过渡起始窗口；不等 460ms 动画结束。

---

## 3. 12 个导航入口逐一结果

| 目标页 | 导航成功 | 实测耗时* | Morphicons 形变 | 旧项回退 | 选中块移动 | 新页 active |
|---|---|---|---|---|---|---|
| 工作台 | ✅ | 505ms | ✅ | ✅ | ✅ | workbench |
| 病例管理 | ✅ | 1147ms | ✅ | ✅ | ✅ | cases |
| 三维工作站 | ✅ | 1180ms | ✅ | ✅ | ✅ | viewer |
| Agent 工作区 | ✅ | 1147ms | ✅ | ✅ | ✅ | agent |
| 分割工作区 | ✅ | 451ms | ✅ | ✅ | ✅ | segment |
| 任务中心 | ✅ | 451ms | ✅ | ✅ | ✅ | tasks |
| QC 质控 | ✅ | 434ms | ✅ | ✅ | ✅ | qc |
| 文件与产物 | ✅ | 431ms | ✅ | ✅ | ✅ | artifacts |
| 知识库 | ✅ | 467ms | ✅ | ✅ | ✅ | knowledge |
| 系统设置 | ✅ | 433ms | ✅ | ✅ | ✅ | settings |
| Character | ✅ | 1201ms | ✅ | ✅ | ✅ | character |
| 工作台总览（从 cases 返回） | ✅ | — | ✅ | ✅ | ✅ | overview |

\* cases/viewer/agent/character 的耗时包含测试专用 700ms 路由延迟（用于截取动画中段）；其余为真实 340ms 过渡 + 页面加载，约 435ms。

**左侧选中块与 active 项最终位置完全一致**：例如 tasks 页 `pillTop=508.25 / activeTop=508.25`。

### 动画中段截图

- [nav-cases-mid.png](evidence/nav-cases-mid.png)：点击病例管理 230ms，pill 已迁移、folder→folder-open、内容淡出。
- [nav-agent-mid.png](evidence/nav-agent-mid.png)：点击 Agent 230ms，紫色强调色、bot→sparkles。

---

## 4. 快速连续点击

测试序列：工作台 →（70ms）→ 病例管理 →（70ms）→ 任务中心。

| 项 | 结果 |
|---|---|
| 最终 URL | `/v5/pages/tasks.html` |
| active 元素 | `["tasks"]`，activeCount=1 |
| pillTop / activeTop | 508.25 / 508.25 |
| 图标最终状态 | tasks=clipboard-check，其余=idle |
| 异常/重复选中 | 无 |

实现：每次点击 `clearTimeout(navGoTimer)` 并重设 340ms；pill/neck 从当前插值位置继续，不重置动画。

---

## 5. 同页点击

在 overview 点击“工作台总览”：

- 不设置 `data-leaving`；
- 不导航；
- 仅播放一次 `navPress` 按压缩放反馈；
- activeCount 仍为 1。

---

## 6. 浏览器后退 / 前进

路径：overview → cases → `goBack` → `goForward`。

| 操作 | URL | active | aria-current | 图标 |
|---|---|---|---|---|
| 后退 | overview.html | overview | overview | layout-dashboard |
| 前进 | cases.html | cases | cases | folder-open |

`pageshow` 会清除 leaving 并调用 `syncNavToPage()`，覆盖 bfcache 恢复时旧 DOM 选中态错位的问题。

---

## 7. Reduced Motion

`context.reducedMotion: 'reduce'`：

- 点击 cases 后 **104ms** 完成导航；
- `.main` animation `none`，duration `1e-06s`；
- `.fusion-pill` transition duration `0s`；
- 图标仍切换到目标 active 形态（不做 path 插值动画）；
- 无 `data-leaving` 长等待。

---

## 8. 第 13 个入口：入口页

导航栏 12 项之外，入口页通过左侧品牌区 `R0 RE.0` 进入：

- 任意业务页点击 `.rail-brand` → `/v5/`；
- 点击 60ms 后 `data-leaving=1`，原页面开始收束；
- 入口页 12 个 `.entry-item` 全部可达（HTTP 200）；
- 入口页自身无外壳导航（合理的独立入口）。

证据：`business_test.json` 的“入口：12 个入口链接全部可达”，12/12 = 200。

---

## 9. 实现位置

- 导航状态与液态几何：`src/ui/v5/js/shell.js`
  - `NAV_GROUPS`（12 项 idle/active/双色）
  - `initFusion` / `placeFusion` / `paintNav`
  - `activateNavTarget` / `syncNavToPage`
  - `initChrome` 点击拦截与 340ms 导航窗口
- 视觉：`src/ui/v5/css/liquid.css`（`.fusion-pill` / `.fusion-neck` / `.fusion-weld` / `.fusion-seam`）
- 图标数据：`src/ui/v5/js/icons.js`（Lucide 0.544，45 个图标）

---

## 10. 结论

**PASS**：12 个导航入口 + 第 13 个入口页均实测可用；Morphicons 真实形态变换、旧项回退、选中块滑动、触手联动、内容过渡、快速连点、同页点击、前进后退、reduced-motion 全部通过，无控制台错误。
