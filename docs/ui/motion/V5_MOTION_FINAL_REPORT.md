# RE.0 V5 全站动态交互与视觉升级 · 交付报告

任务：`RE0-V5-MOTION-003`
分支：`feature/v5-ui-morphicons-001`
基线：`2847e05`（非角色 emoji → SVG）
结论：**PASS**（附带 7 条非阻塞说明，见 §9）

---

## 1. 执行方式与现场保护

- 全程使用独立数据根 `%TEMP%\re0_motion_data`，`RE0_DATA_ROOT` 指向该目录，端口 `8022`，`RE0_DEFAULT_UI=v5`。
- 正式 `output/`、正式 SQLite 任务库、上传目录均未被本轮测试写入；QC 强制重跑、上传、Agent 对话都落在隔离数据根。
- 并行 Agent 的未提交改动（`docs/frontend_rebuild/**`、`research/ui_morphicons/playground/stress.html`、`docs/notes/*.log`、`charts.js` 中 `barChart` 零值不画柱 hunk 等）全部保留。
- `charts.js` 采用“HEAD + 本任务 hunk”生成独立 blob 写入索引，只提交本任务的 3 个 hunk；并行 hunk 留在工作区。
- 未修改医学分割算法、QC 规则、授权内核、任务状态机；未 push、未合并 main、未部署。

---

## 2. 修改文件清单（22 个）

| 层级 | 文件 |
|---|---|
| 设计 token | `src/ui/v5/css/tokens.css` |
| 共享动效层 | `src/ui/v5/css/components.css` |
| 外壳 / 页面动效 | `src/ui/v5/css/app.css` |
| 交互基础设施 | `src/ui/v5/js/morphicon.js`、`ui.js`、`shell.js`、`charts.js` |
| 业务组件 | `src/ui/v5/js/agent_console.js`、`character_page.js`、`character_widget.js` |
| 入口 | `src/ui/v5/index.html` |
| 页面 | `overview.html`、`cases.html`、`tasks.html`、`artifacts.html`、`qc.html`、`viewer.html`、`workbench.html`、`segment.html`、`knowledge.html`、`settings.html` |
| 测试 | `tests/test_v5_motion.mjs`（新增 21 项守卫） |
| 文档 | 本文件 |

`agent.html`、`character.html` 无需单独改动：它们通过共享外壳、`agent_console.js` 与 `app.css` 获得同等动效。

---

## 3. Motion Design System

### 3.1 Token

| Token | 值 | 用途 |
|---|---|---|
| `--dur-1` | 90ms | 按压 / 切换即时反馈 |
| `--dur-2` | 180ms | 悬停 / 颜色 / 小状态 |
| `--dur-3` | 280ms | 卡片 / 面板 / Toast |
| `--dur-4` | 420ms | 页面与模块进入 |
| `--dur-5` | 680ms | 图表 / 大块舞台 |
| `--ease-out` | `cubic-bezier(.22,.9,.3,1)` | 常规进入 |
| `--ease-spring` | `cubic-bezier(.34,1.42,.64,1)` | 弹窗 / 图标 / 选中 |
| `--glow-teal` / `--glow-cyan` | 双层阴影 | 局部光晕 |

### 3.2 关键帧与工具类

`mRise / mPop / mFade / mSlideL / mSlideR / mPulseRing / mBreathe / mCheckPop / mShake / mSpin / mSheen / mDraw / mTipIn / mToastBar`。

工具类：`.m-rise`、`.m-pop`、`.m-fade`、`.m-stagger`（1–8 项错峰）。

### 3.3 低动态与性能策略

- 全局 `@media (prefers-reduced-motion: reduce)`：动画时长 `0.001ms`、延迟归零、迭代 1 次、滚动行为自动；仅保留 `spinner` 活动指示与静态骨架。
- `html.is-hidden`（`visibilitychange` 维护）：暂停全站持续动画，包括极光、扫描层、导航流光、呼吸点。
- 动效只用 `transform / opacity / filter`，避免触发布局；卡片 hover 不使用尺寸变化。
- 图表 Tooltip 仅在命中数据点变化时重播入场，避免每次 `mousemove` 强制重排。
- 无新增运行时依赖；Morphicons 仍为本地 vendor。

---

## 4. 全站 13 页动效完成情况

| 页面 | 动态化内容 |
|---|---|
| 入口 `index.html` | 入口卡整体弹出、8 个入口错峰上浮、图标悬停旋转放大、渐变光晕、隐藏暂停 |
| 工作台总览 | 页面分块进入、统计卡悬停抬升 + 环徽章旋转、数字滚动、图表绘制/Tooltip、Agent 洞察状态值弹入、摘要弹窗开关动画 |
| 工作台 | 视口扫描层、工具栏按压/成功回声、线框/隔离激活光晕、牙位 tile 脉冲、工作流步骤脉冲、刷新 Morphicons、迷你趋势线绘制 |
| 病例管理 | 刷新按钮 `refresh-cw → check → idle`、表格悬停指示条/选中强调、统计卡、图表 Tooltip、骨架→内容、详情预览 |
| 三维工作站 | 重新加载 Morphicons、牙位 `eye ↔ eye-off` 就地形变、工具栏响应、牙位行滑入/选中条、加载遮罩淡入、报告图悬停、QC 徽标呼吸 |
| Agent 工作区 | 发送 `arrow-right → sparkle`、附件 `plus → check`、真实等待思考三点、消息入场、计划/步骤运行-成功-等待-失败态、进度条流光、授权条入场与琥珀光、结果卡弹出 |
| 分割工作区 | 上传 `upload → check`、拖拽缩放与光晕、文件 chip 弹入/失败抖动、规划按钮忙碌态、刷新 Morphicons、Agent 控制台全套状态 |
| 任务中心 | 刷新与详情重读 Morphicons、步骤运行脉冲/完成勾弹入、时间线滑入与运行点呼吸、选中行强调、统计与图表 |
| QC 质控 | 重新质检 Morphicons、结论大字弹出、报告卡错峰进入、检查行悬停、牙位/图表动效 |
| 文件与产物 | 刷新 Morphicons、文件卡悬停抬升与勾选高亮、报告图悬停、预览遮罩淡入 |
| 知识库 | 检索 `sparkle → loader-circle（旋转）→ check → sparkle`、结果卡错峰、chip 响应、复制成功回声 |
| 系统设置 | 刷新全部 Morphicons、统计卡悬停、层级/能力行滑入高亮、徽标呼吸 |
| Character | 标签页内容上浮、角色 glyph 浮动/状态切换弹入、执行态脉冲与光环、浮层 pill ⇄ 卡片展开动画 |

侧栏导航：悬停图标微旋转、激活项渐变流光、品牌标记悬停、连接状态点呼吸。页面切换：站内链接点击后 150ms 内容收束再导航，`pageshow` 复位。

---

## 5. Morphicons 实际使用情况

| 交互 | 形变 | 触发条件 |
|---|---|---|
| 8 个刷新入口（病例/设置/任务/任务详情/产物/QC/三维/工作台/分割） | `refresh-cw → check → refresh-cw` | 点击后进入真实异步加载；完成后停留 1.5s 回落；`aria-busy` + `disabled` 防重入 |
| 分割上传区 | `upload → check → upload` | 文件就绪/清空，绑定真实文件列表 |
| 三维牙位显隐 | `eye ↔ eye-off` | 点击隐藏/显示，就地 morph，不重绘列表 |
| Agent 发送 | `arrow-right → sparkle → arrow-right` | 请求在途/结束 |
| Agent 附件 | `plus → check → plus` | 文件加入/移除/清空 |
| Agent 工具步骤 | `sparkle → check` | 步骤真实 `succeeded` 事件 |
| 知识库检索 | `sparkle → loader-circle → check → sparkle` | 检索在途/成功/复位 |

保障：vendor 加载失败自动退回静态 SVG；`reducedMotion="user"` 恒跟随系统；同名 morph 为 no-op；槽位销毁后放弃飞行。

---

## 6. 视觉效果与组件改造

- **Liquid Glass**：仅用于侧栏、顶栏、弹窗、Toast、Agent 洞察、授权条、图表 Tooltip、Character 浮层等“浮于内容之上”的层级；新增高光扫过、悬停抬升与局部光晕。
- **高斯模糊**：弹窗遮罩 3px、Toast 12px、Tooltip 12px、侧栏 22px；没有整页模糊。
- **渐变与光影**：保留薄荷/青蓝/薰衣草/柔橙/浅粉五色；新增极慢极光背景、标题下划三色光条、统计环悬停旋转、柱/线/环图表入场。
- **场景取舍**：内容面板保持不透明与清晰；玻璃和模糊只出现在导航、浮层与确认区域；医学影像区维持深色专业底。
- **窄屏加固**：≤560px 顶栏只保留页名与连接点，消除 375px 面包屑/连接文案换行；此前 375px 横向溢出仍为 0。

---

## 7. 真实业务状态约束

- 不伪造上传/分割进度：上传按钮与 chip 只随真实文件事件变化；分割执行进度仍来自后端任务轮询/SSE。
- 不伪造 Agent 状态：思考指示仅在 `/api/v5/chat` 请求在途时出现，响应到达立即移除；步骤运行/成功/失败完全由任务快照驱动。
- 不伪造 QC：QC 数值、四态、报告卡全部来自 `/api/qc`；刷新触发真实 `force` 重算。
- 数字滚动只对真实统计值做旧值→新值过渡；没有真实旧值时直接显示终值。
- 页面刷新后任务、会话、授权凭据恢复逻辑未改动。

---

## 8. 浏览器、性能与自动化结果

### 8.1 页面加载（1440×900）

| 引擎 | 结果 | 控制台/页面错误 |
|---|---|---|
| Chromium（Chrome channel） | 13/13 | 0 |
| Firefox（Playwright 1572） | 13/13 | 0 |
| WebKit（Playwright 2388） | 13/13 | 0 |
| 合计 | **39/39** | 0 |

### 8.2 375×812

7 个关键页 × 3 引擎横向溢出均为 0。

### 8.3 reduced-motion

三引擎均验证：页面动画时长 `0.000001s`、延迟 `0s`、极光 `animation-name: none`；低动态模式不隐藏内容。

### 8.4 性能抽样

- 总览页：1s 内 116 帧（rAF）。
- 三维工作站：1s 内 78 帧（含 WebGL 渲染）。
- 无持续布局抖动；页面隐藏后 CSS 动画暂停。

### 8.5 交互实测

- 刷新忙碌态 `disabled=true / aria-busy=true`，完成后 `check`，1.5s 后回 `refresh-cw`。
- Agent 真实对话：思考指示 3 点出现 → 响应后消失，发送图标 sparkle → arrow-right。
- 知识库真实检索：5 条引用，loader → check → sparkle。
- 图表 Tooltip：`13-16 颗：1 例`，入场动画 `mTipIn`。
- 数字滚动：模拟 1 → 50，中间帧 16，终值 50。
- Character 7 个标签页均触发 `mRise`。
- 工作台线框/隔离按钮 active + 成功回声。

### 8.6 自动化回归

| 测试 | 结果 |
|---|---|
| `tests/test_ui_credential_flow.mjs` | 16/16 |
| `tests/test_ui_finalization.mjs` | 15/15 |
| `tests/test_v5_agent_core.py` | 16/16 |
| `tests/test_task_store.py` | 10/10 |
| `tests/test_character_workspace_api.py` | 19/19 |
| `tests/test_v5_activation.py` | 16/16 |
| `tests/test_v5_motion.mjs`（新增） | 21/21 |
| **合计** | **113/113** |

---

## 9. 遗留问题与非阻塞说明

1. 隔离任务库为空，任务详情中的“重新读取”Morphicons 未做端到端点击；同一 `bindRefreshMorph` 已在 8 个刷新入口实测通过。
2. Agent 思考态通过给 `/api/v5/chat` 注入 900ms 延迟观察；真实响应可能更快，但状态逻辑仍为真实请求在途。
3. Safari 使用 Playwright WebKit 代理验证，未在物理 Safari / iOS 设备上人工走查。
4. `app.css` 沿用仓库既有 CRLF 约定；`git diff --check` 会把新增行末的 CR 报为 trailing whitespace，属仓库既有换行约定，内容无异常。
5. 总览左下 Agent 洞察浮层在矮视口会覆盖侧栏底部版本号，属既有设计，本轮未改动其定位。
6. 三维工作站仅做加载、工具、选择与 375px 检查，未在低端 GPU 实机做长时间旋转压测。
7. 环形图 Tooltip 需悬停到环带（SVG 几何特性），圆心空白区不触发，属正常交互。

---

## 10. Git 提交记录

| 提交 | 说明 |
|---|---|
| `1f38149` | `feat(ui): 全站动态交互与视觉升级（RE0-V5-MOTION-003）` — 22 文件，+829/−51 |
| 本次 docs 提交 | `docs(ui): 动效交付报告与验收清单` |
| `2847e05` | 前置基线：非角色 emoji → SVG |

未 push、未合并 main、未部署。并行未提交改动保持原样。

---

## 11. 最终验收清单

- [x] 全部 13 个 V5 页面完成动态化检查（入口 + 12 业务页）
- [x] Morphicons 参与真实点击/状态交互，不止静态替换
- [x] 按钮悬停/按压/忙碌/成功反馈
- [x] 页面切换、模块进入、内容更新过渡
- [x] 卡片悬停/选中/数据变化
- [x] 弹窗、Toast、浮层、Character 展开收起动画
- [x] 图表加载/绘制/更新/Tooltip
- [x] Agent 思考/工具/等待/执行/完成/失败态
- [x] 上传/分割/QC/产物/下载/历史反馈
- [x] 三维 Viewer 工具栏、模式、选择、加载响应
- [x] 输入、搜索、筛选、徽标、骨架、空状态
- [x] Liquid Glass / 高斯模糊 / 五色渐变光影按场景使用
- [x] 动画无卡顿、闪烁、冲突与布局抖动
- [x] `prefers-reduced-motion` 有效
- [x] Chromium / Firefox / WebKit 兼容性检查
- [x] 医学算法、QC 规则、授权内核未改动
- [x] 113/113 自动化回归通过
- [x] 未覆盖他人未提交修改，未 push / 合并 / 部署
