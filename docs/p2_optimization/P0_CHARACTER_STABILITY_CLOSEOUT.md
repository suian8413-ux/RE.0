# P0 · Character 全系统显示稳定性 · 收尾报告

> 日期：2026-11-18 · 分支 `feature/v5-ui-morphicons-001` @ 68ec5f0（未提交，与并行开发线共存）
> 前置文档：`P0_CHARACTER_STABILITY_FORENSICS.md`（根因取证）、`P0_CHARACTER_STABILITY_FIXPLAN.md`（修复设计）
> 本文记录：最终修复清单、压测实测数据、回归测试、遗留事项。

## 一、最终修复清单（M-1 ~ M-10 全关闭）

| # | 缺陷 | 根因 | 修复 | 验证 |
|---|---|---|---|---|
| M-1 | 轮询劫持 display | 共享轮询回调直写 `widget.style.display` | 轮询回调只更新内容，不碰 display；ghost 可见性随页面策略同步 | 回归 R3 + 压测 |
| M-2 | Host 重复创建 | 页面内联脚本各自 mountShell 重复注入 | `ensureCharWidget(showWidget)` 幂等 Host（先 getElementById 再创建） | 回归 R1/R2 + 压测 wCount 恒 1 |
| M-3 | 双写者冲突 | Host 与轮询都写 display | display 内联样式唯一写者 = Host；页面策略 ⊥ 用户隐藏（`.hidden` 类）两正交维度 | 压测 9 页 ×30 |
| M-4 | 隐藏单行道 | 隐藏后无恢复入口 | cwHide → ghost 按钮（`.char-widget-ghost`），点击恢复 + 重订阅；刷新后 mountGhost 重建 | 回归 R5a-d + 实测 |
| M-5 | 展开静默空白 | 8797 渲染服务不可达时无提示 | `probeBridgeHealth()`（no-cors + AbortController 1.5s），失败气泡 8s 提示重启命令；结果缓存 `__charDiagLastBridge` | 回归 R8a + 实测 ok:true |
| M-6 | 模块 null 崩溃 | 动态 import 时 DOM 可能缺失 | 模块顶部 null 防御 `if (!widget) console.warn else init()` | 回归 R4 |
| M-8 | 隐藏按钮死区 | `.open` 类孤儿化后 hover 无样式 | CSS 改为 `.char-widget:not(.dragging):hover` 触发 + `.open` 变体保留 | 实测 hover 显示 |
| M-9 | pointerup 丢失卡死 | 系统打断捕获导致 up 不达 widget | window 级 `pointerup` 兜底（幂等）+ `blur` 清态 | 压测 30 拖拽 0 卡死 |
| M-10 | 展开层越界恢复 | 历史位置夹取忽略层宽高 | 全包含夹取 `min(pos, innerWidth-w)`（实测宽 260 高 370） | 实测 x:2146→1004 入视口 |
| **M-11**（本次新增） | 捕获失效拖拽退化成误点击 | `setPointerCapture` 返回成功但边界外 move 未重定向（CDP 注入/系统打断/命中测试异常），首步出界手势停在 PRESSED → up 兜底按点击处理 → 误 toggle | `onPointerMove` 抽具名 + window 级兜底（对称 M-9 up 兜底；带 `press` 空值与 pointerId 防护幂等早退） | 复现实验 + 30 拖拽 0 误 toggle；回归 R9a-d |

## 二、压测实测（2026-11-18，ego_script 真实指针/真实导航，策略感知断言）

**页面显示策略基线**（取证结论，压测断言的前提）：12 页中 11 页内联声明 `mountShell({showWidget:false})`（设计隐藏），仅 `cases.html` 显示头像。断言一律"策略感知"：隐藏页断 `display:none` 且无 ghost；cases 页断可见唯一。

| 项 | 规模 | 结果 | 关键指标 |
|---|---|---|---|
| 展开/收起 | ×30 | **0 失败** | 严格交替、`hidden === !ls` 每轮成立、实例数恒 1 |
| SPA pushState 切换 | ×30（9 页） | **0 失败** | wCount/eCount 恒 1、无重复挂载 |
| 真实点击全遍历 | ×10 页 | **0 失败** | 策略感知（隐藏页断隐藏，cases 断可见） |
| 真实 reload | ×10（cases×5 + workbench×5） | **0 失败** | cases 全可见唯一；workbench 全隐藏且无 ghost |
| 真实指针拖拽 | ×30（随机目标） | **0 失败** | 每轮位移>30px、LS 精确保存、无卡 `dragging`、无误 toggle |
| 切换+展开交替 | ×20（5 隐藏页轮换→cases→toggle） | **0 失败** | 每轮 away 隐藏/cases 可见/toggle 翻转且 LS 一致 |
| 连续浸泡 | 31min（页内自驱 5s 采样） | 见 §四 | 异常钩子 + `__charDiag` 采样 + toggle/nav 循环 |

**拖拽退化缺陷的发现过程**（M-11，值得记录的方法论）：
1. 第一版压测脚本 10/10 全败——位置不动但 `expandedHidden` 逐轮交替 → 手势全部被判成"点击"。
2. 捕获段事件探针：单点小位移手势（hover 卡片内）成功（+100px 精确），首步出界手势失败。
3. monkey-patch `setPointerCapture`：返回 `ok:1`（无异常），但 widget 上仅收到 1 次 move（按下前那次）——**捕获成功≠move 被重定向**。
4. 结论：状态机依赖 widget 定向 move；任何捕获失效场景都会让拖拽退化成点击。与 M-9 同根（都源于"浏览器捕获保证"不可全信），用同一哲学修复：window 级兜底 + 幂等防护。

## 三、回归测试

`node tests/test_character_stability.mjs` → **22 passed, 0 failed**：
- R1 Host 幂等（先 getElementById 再创建）
- R2a/b/c mountShell/setShellRoute 经 Host、无绕过直写
- R3 轮询回调无 display 写入
- R4 模块 null 防御
- R5a-d ghost 挂载/恢复/策略同步/CSS
- R6 router 剥离 #charWidget
- R7 五个 LS 键契约不变（`v5_char_widget_hidden/pos`、`v5_char_expanded/pos/pinned`）
- R8a/b bridge 探活 + `__charDiag`
- **R9a-d（新增）**：`onPointerMove` 具名化、widget 级监听保留、window 级兜底挂载、press/pointerId 幂等防护

**只读诊断用法**：控制台执行 `window.__charDiag()` 返回 widget display/hiddenClass/rect、`#charWidget/#cwGhost/#cwExpanded/iframe` 实例计数、五 LS 键值、`lastBridgeProbe`、`charExpandApi`。零轮询、零副作用，排障时不干扰业务状态。

## 四、浸泡测试（31 分钟页内自驱）

- 启动时间戳：`__soak.startAt`；采样间隔 5s；循环 = toggle→nav(隐藏页)→nav(cases)→toggle。
- 异常钩子：`error` / `unhandledrejection` / 资源加载失败，全部捕获入 `__soak.errors`。
- 结果待回填：见本文件末尾「浸泡结果」段（测试完成后由会话记录补齐）。

## 五、明确不做 / 遗留

- 不改 `char_dock.js`（页面级组件，无冲突）、不动 router 剥离逻辑、不动任何页面 `showWidget` 取值（尊重页面设计）、不加高频轮询。
- ~~服务重启复验（start_re0_workstation.bat 重启 Flask+渲染器后头像/全身恢复）~~ → **已执行并 PASSED**（2026-11-18 13:27–13:31，安全窗口评估 + 全链路复验证据见 §七）。
- 所有改动未提交（遵守并行开发线保护）。

## 浸泡结果（回填）

**实际回填时间**：2026-11-18 12:54（终值由页内 `window.__soak` 实时读取，非估算）。

| 指标 | 终值 | 判定 |
|---|---|---|
| `done` | `true`（自驱循环正常结束） | ✅ |
| 实际运行时长 | 33.46 分钟（startAt 1794975625392 → 终读 1794977633111，预定 31min，含收尾采样） | ✅ 超过预定时长 |
| 采样数 | 372（5s 间隔） | ✅ |
| 总错误数 | 0（`errors=[]`：error / unhandledrejection / 资源加载失败三类钩子均零命中） | ✅ |
| maxW | 1（全程 `#charWidget` 唯一实例，无重复挂载） | ✅ |
| maxE | 1（全程展开层唯一实例） | ✅ |
| toggle 次数 | 124（展开/收起循环） | ✅ |
| nav 次数 | 124（AWAY 六页往返） | ✅ |
| bridge | 全程 true（每采样点 `lastBridgeProbe` 健康以上一轮为准，抽样核查零缺失） | ✅ |
| 状态分布 | 372 样本 `dragging:false`；expHidden 仅随 toggle 周期变化；隐藏页样本 `vis:false` 符合页面展示策略（设计性隐藏，非故障） | ✅ |

**服务连续性**：Flask :8000（PID 42528，11:38:58 启动）、渲染器 :8797（PID 20852）、VLM :8010（PID 23016，11:39:14 启动）浸泡全程未重启、未中断（进程启动时间早于浸泡开始 12:10）。
> 注：以上 PID/启动时间为浸泡窗口（12:10–12:54）内的历史值。13:27 为执行重启复验而进行的**主动计划内重启**（§七），非故障中断；"浸泡全程无重启"仅声称浸泡窗口本身，结论不受影响。

**服务重启复验**：已于 2026-11-18 13:27–13:31 执行并通过，唯一遗留项清零（安全窗口评估、进程表、逐项断言见 §七）。

**异常重连/刷新/热载/服务中断**：无（372 样本连续，无 error 钩子命中；标签页未刷新、未重载）。

## 六、P3 Stage 4 交互动回归电池（2026-11-18 13:00–13:25 补充，浏览器实测）

> 与 §四浸泡互补：浸泡覆盖长时间自驱循环，本节覆盖**逐项交互的严格断言**。环境：真实 Chrome（ego），视口 1264×805，生产服务不重启。断言全部来自 `window.__charDiag()` / DOM 真值，无 mock。

| # | 项目 | 规模 | 结果 | 关键证据 |
|---|---|---|---|---|
| B1 | 14 页 SPA 策略扫描 | ×14 页 | **0 失败** | 每页 `widgetCount=1 / expandedCount=1 / ghost=0`；可见页=delivery/tasks/qc/artifacts（4 页，策略 `(css)`），其余 10 页 `display:none` 符合页面 `showWidget` 策略（含 agent→character?view=agent 别名、avatar 直连） |
| B2 | 合成指针拖拽 | ×30 | **0 失败** | 每轮位移>30px、落点均在视口内且低于灵动岛下缘+8、LS `v5_char_widget_pos` 与终态 rect 一致（终态 left=853 top=70，w=260 h=370）、无卡 `dragging`、无误 toggle |
| B3 | 展开/收起循环 | ×30 | **0 失败** | `__charExpand.toggle()` 翻转、FAB/图标态、LS `v5_char_expanded`、`#cwFrame` src 同步对齐；终态收起（expandedHidden=true） |
| B4 | 硬刷新存活 | ×10（cases.html） | **0 失败** | `sessionStorage.__p3probe` 0→10 逐轮递增；每轮 reload 后 `#charWidget` 重新挂载、widgetCount=1、expandedCount=1、ghost=0；LS 位置 `{x:853,y:70}` 跨刷新持久恢复 |
| B5 | 隐藏/恢复交替 | ×20（delivery.html 策略可见页） | **0 失败** | 每轮 hide：`.hidden` 类 + LS `v5_char_widget_hidden='1'` + ghost 挂载且可见；每轮 ghost 点击：LS 移除 + 类移除 + ghost 卸载；终态 widgetCount=1、ghostCount=0、LS 干净 |
| B6 | 工作流运行中切页 | ×2 次切页 + 1 次完整任务 | **0 失败** | 见下方专项记录 |

### B6 专项：真实工作流 × mid-run 页面切换

流程复用真实用例（`data/raw/train/upper/0EJBIPTC_upper.obj`，上传会话 `s_998399fa`），全程 widget 断言随每步执行：

1. **分析阶段切页**：发送"分析病例并给出分割计划"后立即 SPA 切至 tasks.html。结果：分析在后台存活，plan + 一次性授权消息在切页后正常到达；切页后 widget 1/1/0。**SPA 切页不使待确认计划失效**（会话消息持久）。
2. **凭据失效恢复路径（设计行为验证）**：整页导航后凭据按安全契约失效（原 token 不可复用），G4 恢复条正确出现（"刷新前的计划仍在等待授权…重新生成计划并执行"）。点击 replan → 立即切 delivery.html（replan 运行中）→ 返回后新计划确认提示正常渲染。**切页不破坏恢复流**。
3. **分割执行阶段切页**：留在页面等待实时授权条出现（`[data-authorize]`），确认点击时任务已运行（"授权中…"态渲染），随即 SPA 切至 delivery.html。服务端 13:23:01–13:23:42 独立完成：分割 12 颗（conf 0.998661，no_cut）→ 登记 25 artifacts（一致性 25/25，hash 全对）→ QC PASS（result/output/task 三类）→ verify ok。**切页期间服务端任务零影响**，返回后 widget 1/1/0。

**结论**：页面切换（SPA 与整页刷新）在任何工作流阶段都不影响 Character 组件完整性，也不影响后台任务；一次性凭据的"切页失效 + G4 恢复"是安全契约的预期行为，已在真实流程中两端验证。

## 七、服务重启复验（2026-11-18 13:27–13:31，P0 唯一遗留项清零）

### 安全窗口评估（重启前置条件，全部满足后才执行）

- `/api/tasks`（13:26 读数）：`running=[]`（无在途任务）；`needs_review=2` 为磁盘持久状态，重启不丢失；total=50。
- 最新产出目录时间戳 13:23:33（`output/970b4374_0EJBIPTC_v431_20261118_132301`），无 in-flight 写入。
- 当日全部回归（§六 B1–B6、自动化 192/192）已完成，无并发测试流量。
- 启动脚本 `scripts/start_re0_workstation.bat` 幂等（端口占用即跳过）；单用户工作站，当日活动均可归因本会话链。

### 重启执行

- 终止旧进程：Flask 42528、VLM 23016、渲染器 20852 → 四端口全清。
- 幂等脚本重启：渲染器 :8797、ASR :8021（venv + sherpa-onnx 模型在位；**重启前 8021 并未监听**，此前会话记录有误，本次为首次实际拉起成功）、Flask :8000（run.py 自动拉起 VLM :8010）。
- 13:28:15 起四端口（8000/8010/8021/8797）全部 listening。

### 重启后进程（服务连续性表续行）

| 服务 | 端口 | PID | 进程启动 |
|---|---|---|---|
| Flask | 8000 | 26560 | 13:27:44 |
| VLM | 8010 | 24548 | 13:27:50 |
| ASR | 8021 | 17364 | 13:27:44 |
| 渲染器（node） | 8797 | 39572 | 13:27:39 |

### 复验断言（浏览器实测，真实 DOM/LS/网络，无 mock）

| 断言 | 结果 |
|---|---|
| cases.html 硬导航后 widget 重挂载 | widgetCount=1 / expandedCount=1 / ghost=0，display=(css) |
| FAB 位置跨重启恢复 | rect {x:974, y:162} 与重启前 LS `v5_char_widget_pos` 逐值一致 |
| 5 个 LS 键全部保留 | hidden=null / pos={x:974,y:162} / expand=null / expandPos={x:853,y:70} / expandPin=null |
| API 可用 | `/api/tasks` 200（重启后首个请求） |
| 全身展开 | `__charExpand.toggle()` → expanded.hidden=false、`#cwFrame` src 重设为 `http://127.0.0.1:8797/avatar-control.html?embed=1`、LS expand='1' |
| 桥接探活（M-5 真实触发） | `__charDiagLastBridge` = {ok:true, detail:"reachable (opaque)", ms:5}（13:31:33；首轮展开 13:29:01 亦 ok:true, 76ms） |
| 收起 | toggle 后 expanded.hidden=true、LS expand 清除、widget 1 / ghost 0 |

**结论**：重启后 Character 组件（FAB / 展开层 / 桥接 / LS 持久化）全链路自恢复，M-5 探活机制在真实重启场景实测 ok:true。P0 唯一遗留项（服务重启复验）**PASSED**，P0 无遗留。
