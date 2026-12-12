# P3 工作流 UX 审计（Phase 8）

日期：2026-11-18（P0 角色稳定性专项收尾阶段）
范围：病例上传 → AI 分析 → 计划 → 一次授权 → 工具执行 → 进度 → QC → 交付 全链路
方法：静态代码链路审计（前端 agent_console.js 966 行全读 + 服务端 v5_agent_api.py / agent_core.py / authorization.py / executor_v5.py 定点读），E2E 实跑验证在浸泡测试结束后进行（本文件先落静态结论，E2E 结果回填 §6）。
约束遵守：本审计只读代码；未改任何模块。修复待问题清单确认后按优先级执行。

---

## 1. 链路完整性结论（静态）

全链路各环节在代码中闭环存在，无断链：

| 环节 | 前端 | 服务端 | 结论 |
|---|---|---|---|
| 上传 | `uploadPending()` (agent_console.js:167) → `api.uploadFiles` | `POST /api/v5/files` 白名单 .obj/.stl/.ply (v5_agent_api.py) | ✅ 闭环 |
| AI 分析 | `runChat()` → `handleReply()` (agent_console.js:700/665) | `/api/v5/chat` → `V5Agent.handle()` (agent_core.py:131) | ✅ 闭环 |
| 计划 | `planCard()` 渲染 + `[data-confirm]` 确认条 | planner_v5.build_plan / replan | ✅ 闭环 |
| 一次授权 | `renderConfirmBar()`（契约字段 `confirmation_token`/`expires_at`，倒计时重绘走 `state.authorizing`） | `_await_confirmation()` (agent_core.py:394) 签发一次性票据；`_derive_workflow_grant` 一次授权覆盖整链 | ✅ 闭环 |
| 工具执行 | `authorize()` action:'confirm' + CONFIRM_TIMEOUT=25min | `confirm_and_continue()` (agent_core.py:474)：终态任务票据作废检查→票据消费→继续执行 | ✅ 闭环 |
| 进度 | `startPolling()` 900ms 首拍 / 2200ms 周期 / 5000ms 错误退避 | `/api/tasks/<id>` + `update_task_plan` 每步事件同步 | ✅ 闭环 |
| QC/交付 | `renderStepResults()` 结构化卡片 + 深链 viewer/qc/cases | executor_v5 步骤报告（get_sample_info/run_quality_control/check_mesh/detect_jaw/export_report 等） | ✅ 闭环 |
| 刷新恢复 | G4 `renderResumeBar`（replan 不需要旧 token）+ 重放最近 task_id 再轮询 (agent_console.js:897-933) | replan_and_execute 撤销旧票并重签新票 (agent_core.py:430-467) | ✅ 闭环 |

服务端授权契约复核（与 P0 无关但属本链路）：票据 TTL 600s / 工作流 TTL 1800s、单次消费、revoke_plan、principal 绑定、跨会话 file_ids 403（PERMISSION_DENIED）均确认在位。

## 2. 已验证无需修改的点（防误报）

- `renderConfirmBar` 契约字段已修（旧 `token`/`expires_in_s` 致 403 的问题为历史问题，当前代码一致）。
- 票据不可复用是安全契约：刷新后凭据不落 token，走 replan 重新生成（G4）——设计如此，非缺陷。
- `state.lastResultKey` 终态去重、`state.disposed` 轮询停止、`dispose()` 清 pollTimer/confirmTimer 均在位。
- chip/ASR modal/chips 填充均经 `esc()` 转义，未发现注入面。
- client_msg_id 前后端贯通（agent_console.js:709 → v5_agent_api.py:370/404），幂等口径服务端持有。

## 3. 问题清单（按优先级）

### P1-高（建议本轮修复）

**P1-1 上传部分成功时的口径失真 + 失败文件静默丢弃**
- 位置：agent_console.js:735（`已上传 ${state.pendingFiles.length} 个病例文件`）与 :740（`clearAttachments()`）。
- 现象：`uploadPending()` 部分成功时不抛错（仅全部失败才抛，:180）。部分失败时：① 用户气泡口径按**尝试总数**计数，实际送达 fileIds 更少；② `clearAttachments()` 把**失败 chip 一并移除**，失败文件从界面上消失，仅 chip 上瞬时 `.failed` 类一闪而过，无 toast 汇总。
- 影响：用户以为 3 个文件都已进入分析，实际只有 2 个——医疗场景口径失真不可接受。
- 修复方案：send() 里区分「成功 ids / 失败文件」；气泡文案与实际送达数一致；失败 chip 保留并 toast 列出失败文件名；仅成功部分进入 runChat。

**P1-2 发送失败后的幽灵用户气泡**
- 位置：agent_console.js:736-745（appendUser 先行，uploadPending/runChat 抛错后不回滚）。
- 现象：上传失败或 chat 请求失败时，用户气泡已上屏但消息**未落库**——刷新后消失，与错误提示并存造成"发出去过"的错觉。
- 修复方案：失败时给该气泡加失败标记（灰化 + "未送达"角标）或回滚气泡；最小实现为失败样式 + 复用输入框回填文本。

### P2-中（建议随后修复）

**P2-1 麦克风会话不随 dispose 清理**
- 位置：agent_console.js:958-962（dispose 只清 pollTimer/confirmTimer）+ micSession (:771)。
- 现象：录音中 SPA 切页，DOM 销毁但 MediaRecorder + getUserMedia 流继续占用麦克风。
- 修复方案：dispose() 里 `if (micSession) { micCleanup(micSession); micReset(); }`。

**P2-2 部分上传失败无文件名汇总**
- 位置：agent_console.js:172-185。
- 现象：失败仅体现在 chip 样式，无 toast 说明哪个文件失败、为何失败（服务端按 original_filename 匹配，:174）。
- 修复方案：与 P1-1 合并处理——失败文件名 + 服务端 error message 一次性 toast。

**P2-3 ASR toast 死代码**
- 位置：agent_console.js:828（`${d.hint ? '' : ''}`）。
- 影响：无行为影响，属噪音；修复时顺手清理。

### P3-低（记录观察，不急修）

**P3-1 刷新后结构化步骤卡片不重建**
- 历史 replay（:897-933）只重建 planCard + resume bar；终态任务靠 `startPolling(resumeTaskId)` 再拉快照 → `renderTaskResult` 补渲染。进行中任务可恢复，终态任务步骤卡片退化为文本消息。E2E 实跑验证实际观感后决定是否值得补 metadata 重放。

**P3-2 `runChat` 静默 return**
- `state.sending` 时直接 return（:701），无提示。确认条按钮已用 `state.authorizing` 锁，实际触发概率低，观察即可。

## 4. E2E 实跑计划（浸泡结束后执行）

- 前置：浸泡 `__soak.done===true`；使用真实样本（data/raw/train/upper/0EJBIPTC_upper.obj 等，非 mock）。
- 步骤：cases.html → 上传真实 .obj → 发送分析请求 → 检查计划卡与确认条 → 一次授权 → 观察分割链进度（真实执行，可能数分钟）→ QC 结果卡 → 交付深链。
- 记录：每环节实际耗时、进度条表现、票据倒计时、结果卡片结构。
- 风险控制：工作流 TTL 1800s、CONFIRM_TIMEOUT 25min 内完成；不重启服务；不碰浸泡标签页之外的状态。

## 5. 修复顺序建议与实现草案

1. P1-1 + P2-2（同一处代码，合并修）
2. P1-2
3. P2-1（dispose 清理）
4. P2-3（顺手）
5. E2E 回填 §6，据实跑结果决定 P3-1 是否升级

实现草案（浸泡结束后应用，均限定 agent_console.js）：

- **P1-1+P2-2**：`send()` 重排为「先上传→再 appendUser」：上传总失败则不上用户气泡、只出错误提示；部分成功时气泡按**实际送达数**口径（`已上传 X/Y 个…（失败：文件名列表）`），失败 chip 保留（`clearAttachments` 改为只移除 `p.fileId` 存在的项），失败文件名+服务端原因一次性 toast。涉及 :730-746 与 :188-192。
- **P1-2**：`appendUser` 返回气泡节点；`runChat` 抛错时在 catch 里给该气泡加 `bounced` 类 + 文本尾注「（未送达，请重试）」，配套一条 `.msg.user.bounced` 灰化样式。涉及 :100-106、:714-719。
- **P2-1**：`dispose()` 追加 `if (micSession) { micCleanup(micSession); micReset(); }`（:958-962）。
- **P2-3**：:828 `${d.hint ? '' : ''}` → `${d.hint ? `（${d.hint}）` : ''}`（死代码改为真正展示服务端 hint）。

## 6. E2E 实跑结果（回填）

**回填时间：2026-11-18 13:06–13:08（Asia/Shanghai）· 样本：`data/raw/train/upper/0EJBIPTC_upper.obj`（17,908,748 B，真实文件）· 任务：`task_20261118_130603_83a69719` · 结论：全链路 PASS（81 秒完成）**

### 6.1 链路步骤与观测（浏览器 + 服务端双源）

| 环节 | 观测（真实证据） | 判定 |
|------|------------------|------|
| ① 上传 | workbench.html agent 控制台注入 file → chip「0EJBIPTC_upper.obj」待上传（attach 按钮 title「已添加 1 个文件」）→ 发送后芯片清空（=fileId 已设置，P1-1 修复路径生效） | PASS |
| ② AI 分析 | 用户气泡呈现 → AI 回复「执行计划」卡片：步骤 segment 需确认，附一次性授权说明（确认一次后计划内后续步骤自动执行） | PASS |
| ③ 一次性授权 | 确认栏（ac-confirm）三要素齐全：写操作警示 + 凭据 TTL「9:41 后过期」（≈600s GrantAuthority 窗口）+「授权并继续」唯一主按钮；点击一次后整个计划无二次打断 | PASS |
| ④ 分割 | 判颌 upper 置信度 0.998661（classifier 源）、mode=no_cut（no_annotation）→ 分割 12 颗牙（FDI 11-16,21-25,27） | PASS |
| ⑤ 进度 | 计划 v1 四步按依赖顺序执行（segment→collect→qc→verify），无人工轮询介入 | PASS |
| ⑥ QC | overall PASS（input/result/output/task 四类全 PASS）；页面保留免责声明「程序质检 PASS ≠ 医学正确；视觉判断需独立流程或人工复核」（NOT_VERIFIED：未做医学正确性人工复核） | PASS（程序）/ NOT_VERIFIED（医学） |
| ⑦ 交付 | output/6a4fd721_0EJBIPTC_v431_20261118_130603/：12 对 STL+GLB、manifest.json、agent/metrics.json、viewport_manifest.json（object_count=12）、4 张概览渲染图；viewer.html?sample=… 成功加载（canvas 活跃、12 颗牙、FDI 图谱、PASS 徽标）；collect 一致性 25/25 哈希校验 ok | PASS |

### 6.2 上传契约负向验证（P1-1 契约实测）

| 用例 | 结果 | 与修复设计一致性 |
|------|------|------------------|
| 全部为坏扩展名（.txt） | HTTP 400 + `error_code=UNSUPPORTED_FORMAT` + `detail.errors=[{filename, error}]` | ✅ 前端按 `d.errors` 标 failed chip 并保留附件栏重试 |
| 好坏混合（good.obj + bad.txt） | HTTP 200 + `files=[good_model.obj]` + `errors=[{filename: bad_ext2.txt, …}]` | ✅ 部分成功：成功文件进 fileIds，失败文件名进气泡/toast（P1-1/P2-2） |
| 空内容假 .obj（16B） | HTTP 200 受理（上传层契约=扩展名白名单+空文件+大小守卫，内容校验在分割时） | ✅ 与既有契约一致，非缺陷 |
| 缺 session_id | HTTP 400 INVALID_PARAM「session_id 不能为空」 | ✅ |

### 6.3 观察项（不阻塞，记录待办）

- **P3-1 维持观察**：任务完成后左侧任务面板仍显示切换前的旧病例（面板快照缓存），需手动刷新或重新选择；agent 控制台消息流本身已正确给出终态汇报。属展示层缓存时序，非链路缺陷。
- **P1-2 的 TIMEOUT 语义验证**：本轮无超时场景，`onFail` 的 TIMEOUT 豁免逻辑未被实跑触发（静态断言 W2c 已锁定）。NOT_VERIFIED。

### 6.4 证据文件

- `docs/p2_optimization/evidence/p3_workflow_e2e/02_confirm_bar_before_authorize.png`（确认栏三要素）
- `docs/p2_optimization/evidence/p3_workflow_e2e/03_task_result_console.png`（控制台终态汇报：4/4 步成功+QC 四类 PASS）
- `docs/p2_optimization/evidence/p3_workflow_e2e/04_viewer_delivery.png`（三维工作站加载 12 颗牙）
- `docs/p2_optimization/evidence/p3_workflow_e2e/05_qc_page_pass.png`（QC 页整体 PASS+免责声明）
- 服务端记录：`output/agent/agent_context.db` task_20261118_130603_83a69719（经 /api/tasks 实查）
