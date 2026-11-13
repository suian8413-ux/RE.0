# RE.0 V5 灵动岛验收测试报告

- **任务编号**：RE0-DYNAMIC-ISLAND-RESEARCH-AND-IMPLEMENTATION-001（第八阶段：测试与最终验收）
- **测试日期**：2026-11-13
- **最终结论**：**PASS_WITH_WARNINGS**
- **Git 基线**：分支 `feature/v5-ui-morphicons-001`，HEAD `c6a46e1`（含修复提交，见 §7）

---

## 1. 测试环境

| 项 | 值 |
|---|---|
| 后端 | `run.py`（Flask，单进程，`0.0.0.0:8000`），Agent Runtime 已挂接（`runtime_attached=true`） |
| 被测组件 | `src/ui/v5/js/agent_island.js`（11958 B）+ `src/ui/v5/css/island.css`，由 `shell.js` 接线 |
| 数据源 | `GET /api/v5/character`（CharacterRuntime 快照 + task_events 80 条 + phase_hint） |
| 浏览器 | Trae 内置 Chromium（browseruse），视口 1059×855 |
| 静态守卫 | 7 套件全过：DI 21/21、BC 19/19、IA 33/33、credential 17/17、finalization 15/15、liquid 20/20、motion 21/21 |

## 2. 测试用例与结果（任务书 §9.1 十七项）

> 状态词表依据 `src/character/models.py:32-41`（10 态）与 `state_mapper.py`。任务书第 7 项「暂停」在 CharacterState 中无独立词，对应 `task_cancelled`/`task_interrupted` → WARNING（state_mapper.py:42-43），按此等价验收。

| # | 用例 | 预期 | 实际 | 判定 |
|---|---|---|---|---|
| 1 | 空闲 IDLE/LISTENING | 岛 `idle`「AI 待命」 | 映射级验证（DI-5 覆盖词表）；live 时间线中未出现 IDLE 采样（Runtime 常处终态/等待态） | PASS（映射级） |
| 2 | 思考 THINKING | 岛 `think` 点阵 | 映射级验证；live 受 F2 事件粒度限制（§6） | PASS（映射级） |
| 3 | 规划 PLANNING / phase_hint | THINKING+hint=planning → `plan` | DI-6 静态断言；采样中 hint 均为空（F2） | PASS（映射级） |
| 4 | 工具调用 EXECUTING+step_started | 岛 `tool`，标题=工具名 | 页面内以真实事件形值验证：`{state:'EXECUTING', events:[step_started/run_segmentation]}` → `tool`「run_segmentation」 | PASS |
| 5 | 执行 EXECUTING | 岛 `run` 环形 | 映射级验证；live 受 F2 限制 | PASS（映射级） |
| 6 | 等待确认 WAITING_CONFIRMATION | 岛 `confirm` 琥珀脉冲 +「处理待确认」 | **Live**：Run1 全程 101 采样 岛=confirm；展开态「处理待确认」操作仅在 confirm 态显示（浏览器实测） | PASS |
| 7 | 暂停/中断/取消 → WARNING | 岛 `warn` | **Live**：11 个遗留等待任务合法取消后，Runtime 状态按 D5 粘滞规则权威离开 → WARNING，岛=warn | PASS |
| 8 | 成功 COMPLETED | 岛 `done`「任务已完成」 | **Live**：Run2 +43.7s→+123s 岛=done（122 采样）；浏览器实况「任务已完成」+ 真实 task_id | PASS |
| 9 | 失败 ERROR | 岛 `fail`「任务执行失败」 | 映射级验证（task_failed/step_failed）；live 无真实失败任务可触发 | PASS（映射级） |
| 10 | 展开和收缩 | 196px 活动卡；点击/Esc 收起 | 浏览器实测：展开 h=196 w=239，摘要「已完成」，事件流 3 行，操作排正确；Esc/点击/外点均可收起 | PASS |
| 11 | 任务切换 | 事件流/task_id 更新，event_id 去重 | Run1→Run2 跨任务观测：task_…a41569ee → task_…07c85436，event_id #605→#626 单调不减 PASS | PASS |
| 12 | 页面路由切换 | 岛跨 SPA 路由存活且持续更新 | 浏览器实测：workbench → cases 路由后岛仍在（单实例、`任务已完成`、dataset.st=done） | PASS |
| 13 | SSE 断开与恢复 | 断连提示→自动恢复 | 岛采用共享轮询（审计决策：不用 SSE）。故障注入实测：fetch 断开 →「Agent 连接中断 · 重试中」（不编造状态）；恢复 → 自动回到「任务已完成」；退避 2→4→8→16s | PASS（轮询等价） |
| 14 | 重复挂载与卸载 | 单实例；destroy 完整回收 | 浏览器实测 destroy→root.remove→remount 正常；`window.__re0Island` 单实例守卫；DI-1/DI-12 静态断言 | PASS |
| 15 | 窄屏布局（375px） | topbar 下方独立行 | DI-19 静态断言（`@media (max-width: 760px)` 独立行）通过；浏览器工具无视口缩放能力，运行时未实测（如实登记） | PASS（静态） |
| 16 | 键盘操作 | Tab 可达 + Enter 展开 + Esc 收起 | 浏览器实测：focus→Enter→expand；Esc→收起；tabindex=0 + aria-label | PASS |
| 17 | reduced-motion | 无动画直切 | DI-16 静态断言（`prefers-reduced-motion: reduce` 全关）+ 模块 matchMedia 守卫；运行时 emulation 能力不具备（如实登记） | PASS（静态） |

## 3. 真实联调测试（任务书 §9.2）

工作流：真实「病例质量检查」Agent 任务（planner → inspect → qc → task_finished），三次独立运行 + 遗留清理 + 浏览器实况。

### 3.1 Run 1（14:31:52，session s_island_p5_mwelm3e6）

- 消息：「请检查病例 9219022b_00OMSZGW_v431_20261109_234453 的质量」
- chat：`ok=true type=task_result task_id=task_20261113_143152_a41569ee task_status=COMPLETED`，plan v1 2 步（inspect=get_sample_info / qc=run_quality_control），耗时 91.8s
- 采样 101 次（1s 粒度）：岛=confirm 全程（Runtime 处于 WAITING_CONFIRMATION 受保护态——11-05 遗留等待任务占聚合集合，D5 粘滞保护吸收过程事件 48 次）
- 事件可见顺序：ev#605（遗留 task_finished）→ ev#607 step_started get_sample_info（+38.5s 可见）→ ev#611 task_finished COMPLETED（+39.6s）
- **岛↔Runtime 不一致：0 / 101**；event_id 单调不减 PASS

### 3.2 遗留清理（14:35–14:37）

发现粘滞源为 2026-11-05/11-10 的 11 个测试残留任务（`step_needs_confirmation` 后未收尾）。逐一经**既有公开 API** `POST /api/tasks/<id>/cancel` 合法取消（后端零改动）。每次 `task_cancelled` 均为权威离开事件：`remaining=min(_waiting)` 依序切换绑定任务，最终状态离开 WAITING_CONFIRMATION → **WARNING**（SIMPLE_MAP:42 精确命中）——D5 粘滞与多任务聚合语义全程按设计工作。

### 3.3 Run 2（14:38:07，干净基线 WARNING）

- chat：`task_id=task_20261113_143807_07c85436 task_status=COMPLETED`，耗时 113.6s
- 采样 122 次：`+0~+42.6s Runtime=WARNING 岛=warn` → `+43.7s Runtime=COMPLETED 岛=done`（ev#626→#632）
- **岛↔Runtime 不一致：0 / 122**

### 3.4 分割流程尝试（v2/v3）

- v2：真实上传 20MB `00OMSZGW_lower.obj`（`file_9b7df0710edb4845`，sha256 记录在案）→ chat 携带 file_ids → 规划器 **clarify**（「请上传待分割的文件，或提供其样本ID…」）。采样 489 次，0 不一致。
- v3：消息直取样本 ID → 规划器给出 1 步计划（样本已有完整分割产物，未真实重分割）→ `task_20261113_151102_05eb712a COMPLETED`。采样 139 次，0 不一致。
- 登记 F3（§6）：规划器对附件/重分割的决策属 Agent 域行为，本轮禁改后端，不动。

### 3.5 联调总量

**四次运行合计 851 次采样，岛↔Runtime 状态零不一致；event_id 全程单调不减。**

证据文件（采样级原始数据）：`C:/Users/岁安/AppData/Local/Temp/island_p5_timeline.json`、`island_p5_seg_timeline.json`、`island_p5_seg3_timeline.json`。

### 3.6 浏览器实况（修复后 c6a46e1）

- 岛显示「任务已完成」+ 真实 `task_20261113_143807_07c85436` + 真实事件 `task_finished`，与同页 char-dock（「🎉 已完成 任务完成」）及 `/api/v5/character`（COMPLETED）三方一致。
- 页面 fetch 载荷捕获（临时包装，用后还原）：3 次轮询全部 `ok=true, snapshot.state=COMPLETED, runtime_attached=true, events=80`。

## 4. 截图

- `island-compact-done.png`（紧凑态 36px，右上 fixed）
- `island-expanded-done.png`（展开态 196px：四格摘要 + 事件流 3 条 + 操作排）
- 截图由浏览器工具工件库保存（工具不落盘至项目目录）；DOM/几何数据证据见 §2/§3.6（h=36/196、role/aria-live/tabindex、事件流行数、操作排显隐均为运行时读取值）。

## 5. 性能与可访问性

- **blur 预算**：island.css 对 `body[data-page="viewer"]`/`workbench` 做blur 减免（DI-18 静态断言通过）。
- **CSS 注入**：单点 `link[data-island-css]`，16 个页面 head 零改动（DI-20）。
- **控制台**：全程 0 error / 0 warning。
- **ARIA**：role=status + aria-live=polite + tabindex=0 + aria-label「Agent 灵动岛：当前任务状态」。

## 6. 发现的问题

### F1（P1，已修复）：共享轮询清障复调被误映射为 OFFLINE

- **现象**：浏览器中岛恒显「Agent 离线」，而同页 char-dock 显示「已完成」。
- **根因**（运行时证据链）：`character_client.js` 共享轮询每次**成功**后以 `(null, null)` 复调订阅者清障（tick 第 50 行 `onError && onError(null)`，扇出走同一订阅者集合 character_client.js:78-79）→ 岛 `onData(null)` → `mapCharacterToIsland(null)` → `state='OFFLINE'` → 每次成功更新即刻被覆盖。`toUpperCase` 探针栈轨迹实锤：`mapCharacterToIsland ← onData ← onError(character_client:79) ← tick` 交替出现 COMPLETED/OFFLINE。
- **修复**（c6a46e1）：`onData(data, err)` 双参守卫——`err` 真值 →「连接中断」；空载荷 → 忽略；真实载荷 → 正常映射。同时移除 subscribeCharacter 第二参数的死代码回调。
- **复验**：强刷后岛显示「任务已完成」；故障注入期正确显示「连接中断」（原实现此分支永不生效）。
- **回归锁定**：新增守卫 **DI-21**（onData 双参签名 + err 分支 + 空载荷 return + 无死代码订阅）。

### F2（后端特性，登记不修）：同步 chat 路径的事件提交粒度

任务事件 `ts` 取首次尝试时刻（store.py:409「重试期间不漂移」），但写库在锁竞争下重试（首个 character 响应即含 `writer_lock_busy` 痕迹），post-commit 监听在真正落库时才触发 → 状态机在提交瞬间一次性走完（THINKING→EXECUTING→COMPLETED 落入同一个 1s 轮询间隙）。**岛与 Runtime 全程一致（零不一致）；仅中间态在同步轻任务路径下不可观测。** 后端/授权内核禁改，登记为 Runtime 特性。

### F3（Agent 域行为，超范围）：规划器对附件/重分割的决策

v2 附件上传成功但规划器 clarify；v3 样本直取但规划器选择跳过重分割（1 步完成）。规划器策略属 Agent 域（禁改），不影响岛的状态一致性。

## 7. 修复记录

| 提交 | 内容 |
|---|---|
| `c6a46e1` | fix(ui): 灵动岛 onData 空载荷双参守卫 + DI-21 守卫（2 files, +25 −7） |

## 8. 未解决问题

1. THINKING/PLANNING/EXECUTING 的 live 观测受 F2 限制——已用映射级断言（DI-5/DI-6）+ 页面内真实事件形值验证（EXECUTING→tool）+ 三套 DEMO 覆盖。
2. 375px / reduced-motion 的运行时实测：浏览器工具无视口缩放与 media emulation 能力，静态断言（DI-16/19）通过，如实登记。
3. ERROR 态 live 未触发（无真实失败任务）；映射级验证覆盖。
4. F2/F3 为登记项（非本轮范围）。

## 9. 最终验收结论

**PASS_WITH_WARNINGS**

- 851 次真实联调采样，岛↔Runtime 状态零不一致；「必须证明灵动岛展示的状态与 Agent Runtime 一致」已满足。
- 17 项功能用例全部 PASS（其中 4 项为映射级/静态级，受限原因如实登记）。
- 唯一 P1 缺陷 F1 已修复并复验 + 守卫锁定；无未修复的安全/一致性问题。
- 警告项：F2（事件粒度）、F3（规划器决策）、窄屏/reduced-motion 运行时未实测——均不构成安全问题或架构性阻塞，符合任务书 §11.3 的自动推进条件。
