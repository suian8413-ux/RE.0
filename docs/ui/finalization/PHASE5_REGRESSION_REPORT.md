# PHASE 5 — 完整回归报告

> 范围：13 页访问、静态资源、Console、真实统计、图表数据源、Morphicons、Toast、上传与任务 UI、既有 61 项测试、本轮新增守卫
> 结论：**全部通过**；无本轮引入的失败；存在 2 项如实登记的非阻塞项（旧样本 manifest 404、测试写入的 workspace 任务）。

---

## 1. 测试结果总表

| 套件 | 结果 | 说明 |
|---|---|---|
| `node tests/test_ui_credential_flow.mjs` | **16/16 PASS** | 授权凭据流静态守卫，未被本轮 UI 改动破坏 |
| `tests/test_v5_agent_core.py` | **16/16 PASS** | V5 Agent 核心 12 场景 |
| `tests/test_task_store.py` | **10/10 PASS** | 任务生命周期 |
| `tests/test_character_workspace_api.py` | **19/19 PASS** | Character 工作区 API |
| 既有合计 | **61/61 PASS** | 与上一轮报告一致，测试文件未改动 |
| `node tests/test_ui_finalization.mjs`（本轮新增） | **15/15 PASS** | 死文件/双 Toast/断链/响应式/Morphicons 接线守卫 |
| 自动化总计 | **76/76 PASS** | 61 既有 + 15 新增 |
| 页面访问 | **13/13 = 200** | 入口 + 12 页 |
| 静态资源 | **18/18 = 200** | 页面直接引用的 CSS/JS |
| 跨浏览器页面加载 | **78/78 = 200** | 3 引擎 × 2 视口 × 13 页 |
| JS 运行时异常 | **0** | 三引擎、两视口 |
| 375px 页面级横向溢出 | **0/39** | 3 引擎 × 13 页 |

## 2. 13 页访问与 Console

| 页面 | HTTP | JS error | 资源 404 | 备注 |
|---|---|---|---|---|
| `/v5/` 入口 | 200 | 0 | 0 | 8 卡、总览 CTA |
| overview | 200 | 0 | 0 | 4 卡 + 2 图 |
| workbench | 200 | 0 | 11 | 旧样本无 manifest（见 §6） |
| viewer | 200 | 0 | 0 | 3D 13/13、morph 13 |
| segment | 200 | 0 | 0 | 上传 morph |
| agent | 200 | 0 | 0 | 能力环形图 |
| cases | 200 | 0 | 11 | 旧样本无 manifest（见 §6） |
| tasks | 200 | 0 | 0 | 5 卡 + 2 图 |
| qc | 200 | 0 | 0 | 2 图 + 牙位图谱 |
| artifacts | 200 | 0 | 0 | 4 张真实统计卡 |
| knowledge | 200 | 0 | 0 | 结构完整 |
| settings | 200 | 0 | 0 | 4 张真实统计卡 |
| character | 200 | 0 | 0 | 标签页 + 事件图 |

- “JS error”指 `pageerror` 或非资源类 `console.error`；**全部为 0**。
- 资源 404 仅出现在 workbench/cases，属旧样本无 `manifest.json`，由 `getManifest()` 捕获并显示“旧样本/未登记”，功能不受影响。

## 3. 真实统计 API 与前端一致性

实测（2026-11-10，回归时点）：

| 数据 | `/api/v5/stats` | 前端显示 | 判定 |
|---|---|---|---|
| 任务总数 | 57 | overview 57；tasks 卡 57 | 一致 |
| 病例总数 | 55 | overview 55；cases 55 | 一致 |
| 待确认 | `WAITING_FOR_CONFIRMATION=13` | overview 13；tasks 13 | 一致 |
| QC 已评估 | 21 | overview 21 | 一致 |
| QC 分布 | WARNING 20 / FAIL 1 | 图表 20/1；meta“警告 20 / 失败 1” | 一致 |
| 已完成 | 26 | tasks 26 | 一致 |
| 失败 | 10 | tasks 10 | 一致 |

> 任务总数由上一轮的 55 变为 57，原因：数据库中现有 5 条 `task_ws_*` 测试任务，其中 2 条创建于 2026-11-10（09:37 / 10:10）；本轮复跑 `test_character_workspace_api.py` 至少新增 1 条。属测试副作用，未删除，登记于 §6。

## 4. 图表数据源检查

- `js/data/stats.js` 是唯一统计出口 → `/api/v5/stats`（60s TTL + 单飞）。
- 全 UI 目录无 `Math.random`/mock/fake/demoData 业务数据。
- overview 图表渲染出 13 个 SVG 图元；cases 3 图、tasks 2 图、qc 2 图、character 1 图均渲染。
- 图表空态/错误态仍在（`chart-empty`、`emptyState`）。

## 5. 交互回归

| 项 | 结果 | 证据 |
|---|---|---|
| segment 上传 .obj | PASS | 1 个附件 chip；`#dzIcon` data-mi=check；规划按钮启用 |
| viewer eye ⇄ eye-off | PASS | data-mi eye→eye-off；aria-label“显示牙位 31”；13 个 morph-icon |
| 三维视口 | PASS | 三引擎 WebGL=true、canvas=1、13/13、状态“STL 13 颗 · 下颌 · 不切割” |
| settings Toast | PASS | 1 条 `.toast`“正在刷新全部真实状态”；统一实现 |
| overview 摘要弹窗 | PASS | 可见、视口内、ESC 关闭；三引擎一致 |
| tasks 详情（真实完成任务） | PASS | 2/2 步、2 个 SVG 对勾、7 条事件、结果卡完整 |
| 任务牙数显示（本轮修复） | PASS | 由 `0 颗` 修正为 `13 颗`（FDI 兜底，见 §7） |
| 高频 morph（12 次） | PASS | 无异常、终态正确 |
| 静态降级 | PASS | vendor 404 → 静态 SVG=1、morph-icon=0 |
| reduced motion | PASS | reduce 时 60ms 内到终态并稳定 |

## 6. 发现的问题与处理

### 6.1 本轮修复

| # | 问题 | 根因 | 处理 |
|---|---|---|---|
| 1 | 375px 表格裁切、图表 320px、chips/徽标溢出 | 缺少窄屏规则；内联 `min-width` | 追加 720px 媒体块；`min()` 限制下拉宽度（Phase 3） |
| 2 | tasks 结果卡显示“0 颗” | 后端顶层 `result.tooth_count=0`，而真实 FDI 有 13 个 | 前端以 `fdi_ids.length` 兜底，0 时显示 `—`（`tasks.html`、`agent_console.js`） |
| 3 | 弹窗关闭仍用字符 `✕` | 历史图标残留 | 改为 SVG close（`ui.js:438`） |
| 4 | 双 Toast | 两套实现 | 统一到 `ui.js`（Phase 4） |
| 5 | `viewer.css` 死文件 | 零引用 | 删除（Phase 4） |

### 6.2 未修复但登记

| # | 项 | 原因 | 影响 |
|---|---|---|---|
| 1 | workbench/cases 各 11 个 manifest 404 | 旧样本目录无 manifest；接口 `/api/samples` 不返回 manifest 存在性 | 控制台资源 404，页面显示“旧样本”，无功能影响；修复需后端增加 `has_manifest` 字段，本轮不动后端 |
| 2 | 任务总数 55→57 | `test_character_workspace_api.py` 写入 2 条 `task_ws_*` | 真实测试数据，按“不删除历史数据”原则保留；不影响页面功能 |
| 3 | confirm 同步执行无步骤中间态 | 后端语义 | 步骤级 morph 只能在终态播放；不伪造进度 |
| 4 | Safari/物理移动端未测 | 环境限制 | 已用 WebKit 代理与 375 视口验收，明确登记 |

## 7. 本轮修改对回归的影响

| 文件 | 变更 | 回归结论 |
|---|---|---|
| `app.css` | 追加 375px 媒体块（未改既有行） | 桌面布局不变；三引擎桌面 0 溢出 |
| `character.css` | `min-width:0`、时间线断行 | Character 页 375px 0 溢出 |
| `components.css` | 移除 `.v5-toast*` | 统一 Toast 正常 |
| `viewer.css` | 删除 | 无页面引用；13 页 200 |
| `character_page.js` / `store.js` | Toast 统一 | Character 页无异常 |
| `ui.js` | 弹窗关闭 SVG | 弹窗三引擎通过 |
| `tasks.html` / `agent_console.js` | 牙数兜底 | 13 颗正确显示 |
| `viewer/qc/artifacts/workbench.html` | 下拉 `min()` | 375px 0 溢出，桌面可用 |
| `tests/test_ui_finalization.mjs` | 新增 15 项守卫 | 15/15 |

## 8. 结论

- 既有 **61/61** 与新增 **15/15** 全部通过，无跳过、无降低断言。
- 三引擎 × 两视口 **78 次加载全部 200**，JS 异常 0，375px 横向溢出 0。
- 真实统计与页面数值一致；图表无 Mock。
- 上传、Toast、弹窗、Morphicons、三维视口、任务详情均通过。
- 本轮引入的问题均已修复并复测；剩余 2 项为如实登记的非阻塞数据/环境项。
