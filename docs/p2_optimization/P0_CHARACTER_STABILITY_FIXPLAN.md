# P0 · Character 稳定性修复设计（最小架构修复）

> 原则：不推翻现有系统，不重写；只把「显示状态的权威」收归唯一 Host，并补齐静默失败的可观测性。
> 对应取证报告：P0_CHARACTER_STABILITY_FORENSICS.md §5 根因链 M-1 ~ M-6。

## 目标架构映射（在现有文件上划分角色，不新建运行时）

| 角色 | 落点 | 改动 |
|---|---|---|
| Character Host | shell.js（外壳，唯一 DOM 注入者） | 新增 `ensureCharWidget(showWidget)`：幂等创建或同步显隐；`mountShell` 与 `setShellRoute` 都经由它 → SPA 切页可**补救创建**（修 M-2） |
| 显示策略唯一写者 | shell.js `ensureCharWidget` | 页面策略（showWidget）+ 用户隐藏（LS_HIDE `.hidden` 类）两个正交维度；`display` 内联样式只由 Host 写（修 M-3） |
| Renderer（行为） | character_widget.js | 轮询回调**只更新内容**（glyph/文案/气泡），不再触碰 display（修 M-1/M-3）；模块加 null 防御（修 M-6） |
| 恢复入口 | character_widget.js cwHide 路径 | 隐藏后挂 `.char-widget-ghost` 小圆钮（仅隐藏态存在），点击恢复 + 重订阅（修 M-4 单向门） |
| Event Adapter | character_client.js（不变） | 共享轮询契约保持；隐藏时退订、恢复时重订阅（省 2s 轮询） |
| Persistence | 各 LS key（不变） | key 名与语义全部保留，兼容既有用户数据 |
| 全身层 | shell.js mountCharExpanded | 展开时桥探活；8797 不可达时气泡提示（不再无声空白，修 M-5） |
| 诊断 | shell.js `window.__charDiag()` | 只读快照函数（零轮询），供 E2E 断言与人工排查 |

## 修复清单（文件 → 变更点）

1. **shell.js**
   - `ensureCharWidget(showWidget)`：`document.getElementById('charWidget')` 存在→按策略同步 display；不存在且 showWidget=true→注入模板 + `import('./character_widget.js')`（catch 里 console.warn 不再全静默）。
   - `mountShell` / `setShellRoute` 改调 `ensureCharWidget`；`showWidget` 缺省=维持现状。
   - `mountCharExpanded`：展开路径加 bridge 探活（fetch `/__bridge/hello`，1.5s 超时）失败→`say('全身渲染器离线(8797)…')` 提示。
   - 新增 `window.__charDiag`。
2. **character_widget.js**
   - 删除轮询成功回调里的 `widget.style.display = ''`（连同 err 分支保持现状）。
   - 顶部 `if (!widget) return;` 防御 + `$('gwSub')` 等更新点 null 安全。
   - cwHide：隐藏时退订共享轮询 + 挂 ghost；ghost 点击→恢复显示 + 重订阅 + 清 LS。
3. **character.css**：`.char-widget-ghost` 样式（约 10 行）。
4. **tests/test_character_stability.mjs**（新增，Node 静态断言，仿 test_asr_modal_fill.mjs）：
   - R1 Host 幂等（ensureCharWidget 存在且含已存在守卫）
   - R2 mountShell/setShellRoute 均经 ensureCharWidget（SPA 补救创建）
   - R3 轮询回调不得写 `widget.style.display`
   - R4 widget 模块 null 防御
   - R5 ghost 恢复入口存在
   - R6 router 仍剥离 `#charWidget`（防 SPA 重复挂载）
   - R7 LS key 契约不变
5. **明确不做**：不改 char_dock.js（页面级组件，无冲突）；不动 router 剥离逻辑；不动后端；不改任何页面 showWidget 取值（尊重页面设计）；不加轮询/探针。

## 显隐判定矩阵（修复后）

| 页面策略 | 用户隐藏 | 结果 | 写者 |
|---|---|---|---|
| true | 否 | 显示（轮询成败无关） | Host |
| true | 是 | 隐藏 + ghost 可恢复 | Host |
| false | 任意 | 隐藏（页面设计），无 ghost | Host |
| SPA 切页 | 任意 | 每次路由都重判定（可创建可隐藏） | setShellRoute→Host |

## 验收（第六阶段压力测试的判定基准）

- 任何入口页进站 → 五个 true 页可见头像；false 页不可见且 ghost 不出现。
- 8000 离线时：true 页头像仍显示（状态=同步异常），恢复后内容自动刷新。
- cwHide 后 ghost 出现；ghost 点击后头像恢复 + 轮询恢复。
- 刷新/SPA 切换 30 次/服务重启后，以上全部保持，`__charDiag()` 无重复实例。

---

## 状态（2026-11-18 收尾）

本设计已实施并压测闭环（实际实现与设计有少量合理偏差，以代码为准）：最终修复清单、实测数据（拖拽×30 / 交替×20 / 浸泡 31min 等）与新增 M-11 缺陷记录见 `P0_CHARACTER_STABILITY_CLOSEOUT.md`；回归断言 R1-R9 见 `tests/test_character_stability.mjs`（22/22 通过）。
