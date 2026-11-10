# PHASE 1 — 独立交付审计

> 审计对象：`docs/ui/V5_UI_FULL_ACCEPTANCE_REPORT.md`（上一轮交付报告）
> 审计方式：只读代码核查 + Git 考古 + 运行时接口抽查；不依赖报告自述
> 结论：**上一轮主体交付真实成立，但存在 1 处事实性口径错误与若干未实证项**。

---

## 1. 审计基线

| 项 | 值 |
|---|---|
| 分支 / HEAD | `feature/v5-ui-morphicons-001` / `8a37d9c` |
| 报告文件 | `docs/ui/V5_UI_FULL_ACCEPTANCE_REPORT.md`（untracked） |
| 页面范围 | `src/ui/v5/index.html` + `pages/` 12 页 = 13 页 |
| 运行时 | 本地 Flask `127.0.0.1:8000`（只读调用真实接口） |
| 数据库 | `output/agent/agent_context.db`（只读 `mode=ro`） |

## 2. 九个必答问题

### 2.1 报告中的完成声明是否有代码证据？

**大部分成立。** 逐项核对见 §3。不成立或表述不准确的项目已单列（§4）。

### 2.2 Morphicons 是否真正接入生产页面？

**成立。** 不是静态资源堆放：

- 集成层：`src/ui/v5/js/morphicon.js`（`morphMarkup` / `hydrateMorphIcons` / `morphTo` / `staticSvg`）。
- 数据层：`src/ui/v5/js/icons.js`（Lucide ISC，24 图标）。
- vendor：`src/ui/v5/js/vendor/morphicons/` 9 个 JS + LICENSE（MIT）。
- 接线：
  - `pages/viewer.html:110,291,295,311`：13 个牙位 `.mico` 槽位，点击切换 eye/eye-off；
  - `pages/segment.html:79,83,84,105`：上传区 upload ⇄ check；
  - `js/agent_console.js:9,196,219,246-247`：计划步骤 sparkle → check；
  - `js/shell.js` 与 `pages/workbench.html` 仅使用静态 SVG，不宣称 morph。

### 2.3 图标是否根据真实业务事件切换？

**成立。**

- viewer：`data-eye` 点击事件同时调用 `viewport.setToothVisible()` 与 `morphTo()`（`viewer.html:302-313`），不是定时器/悬停。
- segment：文件选择/清空事件驱动 `renderChips()` → `morphTo()`（`segment.html:90-106,128-136`）。
- Agent：步骤状态由真实任务 payload 驱动，`renderStepResults` 中仅对 `succeeded` 的步骤 chip 调用 `morphTo('check')`（`agent_console.js:219,246-247`）。
- 无 `setInterval`/`requestAnimationFrame` 自循环伪造图标状态。

### 2.4 静态降级是否有效？

**代码链路成立，需实测补证。**

- `ensure()` 的 `import()` 失败 → `catch` → `ready=false`（`morphicon.js:34-38`）；
- `hydrateMorphIcons()` 在 `!ok` 时写入 `staticSvg()`（`morphicon.js:69`）；
- `morphTo()` 在库不可用或子元素缺失时同样写静态 SVG（`morphicon.js:96`）。
- 本轮将用“vendor 路径故意 404”的隔离副本做真实浏览器验证（见 Phase 3/4）。

### 2.5 reduced motion 是否有效？

**代码链路成立，需实测补证。**

- 集成层固定 `el.reducedMotion = 'user'`（`morphicon.js:73`），未暴露关闭入口。
- vendor `dom.js:394-397` 在 `user` 策略下读取 `matchMedia('(prefers-reduced-motion: reduce)')`，命中则瞬跳。
- `components.css` 对 CSS 动画有 `prefers-reduced-motion` 兜底。
- 本轮将用 Chromium 媒体模拟验证（见 Phase 3）。

### 2.6 图表是否使用真实 API 数据？

**成立。**

- 唯一统计出口 `js/data/stats.js` → `api.stats()` → `/api/v5/stats`（60s TTL，单飞）。
- 逐页消费：overview/workbench/cases/tasks/qc/agent（`charts.js` 纯函数渲染）。
- 全 UI 目录检索：无 `Math.random` 业务数据、无 mock/fake/demoData（仅 `api_client.js` 的会话 UUID 使用随机数）。
- 实测 `/api/v5/stats`：55 任务 / 55 病例 / `qc: {evaluated: 21, overall: {WARNING: 20, FAIL: 1}}`。

### 2.7 API 失败时是否有诚实的空态/错误态？

**成立（逐页抽查）。**

- overview：统计失败 → 图表区 `emptyState('统计读取失败')`，摘要按钮给出“不生成推测数值”的弹窗；
- cases/tasks：`fetchStats().catch()` → 隐藏图表块，不阻塞列表；
- qc：`load()` catch → `emptyState('质检读取失败')` + toast；
- artifacts：manifest 失败 → `emptyState('产物读取失败')`；
- settings：每个面板独立 catch，显示“读取失败/未响应”，不伪造；
- knowledge：Agent 调用失败显示错误文案；
- 图表自身：`chartEmpty` + `chartCard` 空态。

### 2.8 13 个页面是否存在入口断链、交互失效或样式不一致？

- 入口断链：**无**。扫描 13 页全部 `/v5/...` 内部链接共 17 个，全部 200；导航 12 项与页面一一对应。
- 交互失效：本轮浏览器巡检（Chromium）未发现；上传/任务/图表/模态均有真实响应。
- 样式不一致：存在但属已登记范围（见 §4.3），不构成断链或失效。

### 2.9 61/61 测试是否仍可复现？

测试文件与 HEAD 一致（`git status tests` 为空）。组成：

| 文件 | 断言数 |
|---|---|
| `tests/test_ui_credential_flow.mjs` | 16 |
| `tests/test_v5_agent_core.py` | 16 |
| `tests/test_task_store.py` | 10 |
| `tests/test_character_workspace_api.py` | 19 |
| 合计 | **61** |

本轮 Phase 5 将按原样复跑，不以报告数字代替结果。

## 3. 报告声明逐项核验

| # | 上一轮声明 | 核验结果 | 证据 |
|---|---|---|---|
| 1 | 13 页 HTTP 200、29 项资源 200 | ✅ 成立 | 本轮重跑：13/13、29/29 |
| 2 | Console 零 error | ✅ 成立（Chromium 巡检） | Phase 5 复测 |
| 3 | 真实统计接口与图表 | ✅ 成立 | `data/stats.js`、`/api/v5/stats` |
| 4 | Morphicons 三处事件驱动 | ✅ 成立 | 见 §2.3 |
| 5 | `data-mi` 可双向切换 | ✅ 成立 | 上一轮浏览器实测；本轮复核代码 |
| 6 | 静态降级 / reducedMotion | ⚠️ 代码成立，缺独立实测 | 本轮补测 |
| 7 | 五色覆盖 | ✅ 基本成立（口径应为“10 页含彩色元素，其中 6 页为统计卡/徽章”） | 见 §4.2 |
| 8 | 入口页高彩重做 | ✅ 成立 | `index.html` |
| 9 | 产物/设置统计卡 | ✅ 成立 | 真实接口回填 |
| 10 | 图标语言规则 | ✅ 成立（功能性字符已清理） | grep 通过 |
| 11 | 61/61 自动化 | ✅ 测试文件一致，待 Phase 5 复跑 | `git status tests` 空 |
| 12 | 未合并/未推送/未提交 | ✅ 成立 | `git status`、`git log` |
| 13 | **“21 条 QC 全部 WARNING”** | ❌ **不成立：实际 20 WARNING + 1 FAIL** | `/api/v5/stats`；DB 26 条 COMPLETED 明细 |
| 14 | “QC 通过率 0% 不是前端缺陷” | ✅ 成立，但前端标签易误读 | 后端 `evaluated=21`、`PASS=0` |

## 4. 审计发现

### 4.1 事实性错误（必须纠正）

上一轮报告 §1/§3.8 写“21 条全部 WARNING”，实际为 **20 WARNING + 1 FAIL**：

- `/api/v5/stats` 返回 `"overall":{"FAIL":1,"WARNING":20}`，`evaluated:21`；
- 数据库 26 条 COMPLETED 中：20 条 QC overall=WARNING、1 条=FAIL、5 条无 QC 步骤（mesh_check / model_inspect / 信息查询类，正确不计入）。

该错误不影响前端功能，但会误导质量判断。Phase 2 已逐条定性；最终报告以真实数据为准。

### 4.2 口径措辞偏差（非缺陷）

- “五色扩展到 9 个页面”：实际含彩色元素的页面为 10 个（index、overview、workbench、cases、tasks、artifact、settings、character，以及 qc/agent 的语义色图表）。其中 qc/agent 使用状态语义色而非辅助五色，符合规范。
- “vendor 9 文件”：实为 9 个 JS + LICENSE，共 10 个文件。

### 4.3 已登记但未关闭的 UI 遗留

| 项 | 现状 | 本轮处理 |
|---|---|---|
| 双 Toast | `ui.js`（SVG 图标、`.toast`）与 `store.js`（纯文本、`.v5-toast`）；仅 `character_page.js:4` 使用后者 | Phase 4 评估统一 |
| `viewer.css` | 全仓 `src/tests/run.py` 检索零引用 | Phase 4 确认后删除 |
| Emoji 与 SVG 并存 | 已定规则：emoji 仅作彩色徽章 | 保持 |
| `overview.html` 属并行未跟踪文件 | 上一轮仅增量修改 | 本轮继续“只加不改” |

## 5. 审计结论

- **Morphicons 生产接入真实成立**，非静态摆设；事件驱动、降级链路、无循环伪造。
- **真实数据链路成立**，无 Mock；失败态诚实。
- **页面与链接完整**，13 页可达，17 个内部链接无断链。
- **上一轮报告存在 1 处必须纠正的事实错误**（QC 21 条并非全 WARNING）。
- **静态降级与 reducedMotion 尚缺独立实测**，本轮补齐。
- **61 项测试需按原样复跑**（Phase 5）。

判定：交付主体 **可信**；在完成 QC 根因、跨浏览器/窄屏与回归后，方可给出正式交付裁定。
