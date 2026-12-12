# P0 · Character 全系统显示稳定性专项 — 取证报告（第一阶段）

> 日期：2026-11-18 · 执行者：lead（单一主 AI）· 分支：feature/v5-ui-morphicons-001 @ 68ec5f0
> 性质：系统级故障排查。目标 = 找到 Character 系统反复失效的**共同根因**，拒绝孤立 CSS/事件补丁。

## 1. Git / 工作区状态

- 分支 `feature/v5-ui-morphicons-001`，HEAD `68ec5f0`（灵动岛卡顿治理）。
- 未提交修改 44 个跟踪文件 + 大量 untracked；**含全部 Character 前端文件**（character_widget.js / shell.js / character.css / character.html / workbench.html / router.js）。这些是并行开发线的活工作，本轮**只追加不回滚**，修改前逐文件 `git diff` 确认基线。
- Worktree 20 个，其中 character 相关 4 条线：char002 / char002_1 / character_migration / fusion。本轮在主工作树 D:\RE.0 工作，不触碰其他 worktree。

## 2. Character 系统组件清单（含所有权）

| 组件 | 文件 | 职责 | 状态 |
|---|---|---|---|
| 全局 widget DOM 模板 | shell.js:81-101 `CHAR_WIDGET_HTML` | 注入 `#charWidget`（pill+卡片） | `style="display:none"` 起步 |
| widget 行为 | character_widget.js (195 行) | 状态轮询渲染/拖动/点击状态机/事件气泡 | 顶层 `$()` 无防御 |
| 全身展开层 | shell.js:105-122 + mountCharExpanded():173-344 | `#cwExpanded` + iframe 8797 + 拖动/图钉/气泡 | body 级常驻，幂等 |
| SPA 路由 | router.js | extract 时剥离 `#charWidget`（:45）；广播 `re0:page-mounted` | — |
| 工作台停靠条 | char_dock.js + workbench.html:139 | `#charDock` 独立组件（订阅同源轮询） | 与 widget 无冲突 |
| 页面策略 | 各 pages/*.html `mountShell({showWidget})` | true 仅 5 页：cases/artifacts/knowledge/qc/tasks；其余 10 页 false | — |
| 后端状态源 | app.py:161 `/api/v5/character` | snapshot/adapters/events/phase_hint/avatar | 2s 轮询 |
| Avatar 后端 | src/character/avatar/integration.py | 适配器+命令桥(8797 `/__bridge`)+大脑(8010) | 全部静默降级设计 |
| 渲染器 | D:\RuiC2D_ABTEST\...\ruic2d-lab :8797 | 立绘 iframe + bridge-preload | 独立 Node 服务 |
| 守护 | scripts/watch_re0_workstation.py | 4 服务健康+自动重启（配额/宽限） | **当前未运行** |

## 3. 服务现状（取证时刻 11:30）

- **8000 / 8797 / 8010 全部不在线**（Test-NetConnection 全 False；无 python 进程）。
- 无活跃生产任务，允许启动服务（§9 允许"不在线期间启动"，禁止的是活跃任务期间强制重启）。

## 4. 已确认的故障机制（静态证据，全部可复现推导）

### M-1 头像显示被轮询劫持（显示链断裂的核心）
`CHAR_WIDGET_HTML` 内联 `display:none`（shell.js:82）→ 唯一的显示解除点在 character_widget.js:140（轮询**成功**回调里 `widget.style.display=''`）。推论：
- 8000 离线 / 接口 5xx / 轮询启动失败 → **头像永不显示**；
- 动态 `import('./character_widget.js')` 失败被 `.catch(() => {})` 吞掉（shell.js:633）→ 同样永不显示，且无日志；
- 这解释了"服务重启前后头像时有时无"。

### M-2 SPA 模式下 widget 注入不可恢复（存在性取决于入口页）
`mountShell` 仅首个文档执行（shellMounted 门闩，shell.js:560）。首屏页 `showWidget=false` 时 widget 根本不创建；SPA 内后续切到 `showWidget=true` 页时 `setShellRoute` 只调已存在节点（shell.js:555-556，`if (widget && ...)` 静默跳过）。推论：
- 从 overview/workbench/viewer 等入口进站 → 整个会话无头像；
- 从 cases/qc 等页进站 → 有头像；
- 刷新哪个页 = 抽签 → **"随机不显示"的直接来源**。

### M-3 双头写 `display` 互相覆盖
- 页面策略写入：setShellRoute（`display:none`）；
- 轮询写入：character_widget.js:140 每 2s 无条件 `display=''`。
即使页面策略正确隐藏，2s 内被轮询覆盖；反向亦然。**没有唯一权威写者** —— 违反任务书 §3 状态原则。

### M-4 隐藏后无恢复入口（单向门）
`v5_char_widget_hidden=1`（cwHide 按钮）后全站无任何 UI 可恢复；全库 grep 仅 character_widget.js 两处引用。误触即永久消失。

### M-5 全身层 iframe 空白（历史 C12 已修懒加载，但服务面缺陷仍在）
- `cwFrame.src=8797` 只在展开路径设置；8797 死亡时 iframe 空白且无重试/无提示（上次 P2 已复现一次渲染器死亡）。
- `cwFrameLoaded` 模块级布尔：iframe 重载/换页后无法重置（refresh 场景下模块重建，实际可接受；SPA 场景 layer 常驻，OK）。

### M-6 character_widget.js 顶层脆弱性
`const widget = $('charWidget')` 在模块顶层直接解引用（:13），后续 `widget.classList`（:14）、`$('cwHide').onclick`（:17）——DOM 未就绪或元素缺失即整模块抛错死亡（且被 shell.js:633 catch 吞掉 → 无声）。ES module 是 defer 语义，正常流 document.body 已存在，但任何 DOM id 变更/模板裁剪都会引爆且不可见。

### M-7 状态键盘点（无互相覆盖发现，除 M-3）
`v5_char_widget_hidden`（widget 显隐）/ `v5_char_widget_pos`（widget 位置）/ `v5_char_expanded`（全身层显隐）/ `v5_char_expanded_pos` / `v5_char_expanded_pinned` / `v5_char_dock_collapsed`。写入点唯一（除 M-3 的 display 双头），持久化恢复逻辑有 clamp。

## 5. 根因链（共同原因）

**共同根因 = Character 显示状态没有唯一权威：**
1. 「是否存在」由入口页一次性决定（M-2）；
2. 「是否可见」被两个写者竞争（M-1/M-3）；
3. 「用户隐藏」是单向门（M-4）；
4. 全部失败路径静默（catch 吞错）→ 每次表现不同，反复"修好又坏"。

## 6. 反馈回路（第二阶段基建）

- 服务：`scripts/start_re0_workstation.bat` 三件套 + watchdog `--check` 探针。
- 浏览器：ego 工具真实 Chrome 驱动 http://localhost:8000/v5/pages/*。
- 回归 seam：Node 静态断言（tests/*.mjs 模式已存在，test_asr_modal_fill.mjs 为模板）+ 真实浏览器 E2E 脚本。
- 压测计划：§6（30 切换/10 刷新/30 展开/30 拖动/交替 20/30min 长稳/服务重启复验）。

## Recoverable
- shell.js 关键行：82（display:none 起步）、140 区域在 character_widget.js、555-556（setShellRoute）、629-634（注入+吞错）、173-344（mountCharExpanded）
- 事件 73 = shell.js 全文快照（session://session-51486ef9-b12c-4b86-aa07-04bcab8cc94f/event/73）

---

## 状态（2026-11-18 收尾）

本文为 Phase-1/2 取证快照，**结论已由实施与压测闭环**：修复清单 M-1~M-11、压测与回归实测数据见 `P0_CHARACTER_STABILITY_CLOSEOUT.md`。后续新增缺陷编号从 M-8 起顺延（M-7 空缺为计划期预留）。
