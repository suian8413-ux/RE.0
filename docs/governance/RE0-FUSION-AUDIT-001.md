# RE0-FUSION-AUDIT-001 Agent Workspace × Character System 融合审计报告（§4.2 交付物）

> 审计日期：2026-11-10/11；基线 feature/v5-ui-morphicons-001 @ ae9e22e。
> 证据来源：Agent Workspace 深度审计（子代理，全行号取证）+ Character 契约精读（主线 src/character/ 11 文件 1,696 行）+ 分支拓扑核查。

---

## 1. 合并拓扑结论（重要前提）

**四个 Character 线分支与安全分支全部已合入主线**（merge-base 验证 @ ae9e22e）：

| 分支 | HEAD | 内容 | 状态 |
|---|---|---|---|
| feature/character-system-migration | cdaf9ae | Character 系统迁移 + 第二轮对抗审查修复（F-N1..N12） | ✅ 已合入 |
| feature/p3-pet-jsonl | 17b11dd | P3 桌宠 JSONL 通道 | ✅ 已合入 |
| feature/char-auto-002 | 7a6e7b7 | 桌宠联动工程 + P3 tool 播报 | ✅ 已合入 |
| feature/char-auto-002-1 | d84c90d | Character 可视化工作台（全局组件 + 独立页） | ✅ 已合入 |
| feature/b005-r02-security | 8f93292 | 授权安全加固 | ✅ 已合入 |

**融合不是"把 Character 搬进来"，而是在既有融合基底上收敛缺口、补统一工作空间。**

## 2. 现状架构（已融合部分）

### 2.1 Agent Core（真相源）

- **任务系统**：TaskService（`src/agent/runtime/service.py:32`，编排）+ TaskStore（`src/agent/context/store.py:223`，SQLite `output/agent/agent_context.db`，tasks+task_events 表，WAL+写重试）。重启恢复 `_recover_stale`（service.py:46-86，RUNNING→INTERRUPTED）。
- **任务状态**：READY/WAITING_FOR_INPUT/RUNNING/WAITING_FOR_CONFIRMATION/COMPLETED/FAILED/CANCELLED/INTERRUPTED（service.py:20-29）+ V5 入口映射 CREATED/PLANNING（agent_core.py:274-282）。
- **工具系统**：ToolRegistry 14 工具（`project_tools.py:134-202`，权限三态，仅 run_segmentation/render_sample 需确认）；V5 链 UnifiedToolService（别名适配）→ V5Executor（计划编排）。
- **授权**：ConfirmationLedger（`v5/confirmation.py:58`，TTL 600s，token 单次消费，绑定 conversation/plan/plan_version/step）；前端 agent_console.js authorize/rejectPlan/openReplan + 25min 超时兜底轮询。
- **V5 门面**：V5Agent（agent_core.py:395 行）handle/confirm_and_continue/replan_and_execute；意图分类 intent.py（11 类）。

### 2.2 Character Presentation（表现层）

- **契约**：`ICharacterAdapter` 6 方法（initialize/update_state/notify/interact/probe/shutdown），硬约束：**任何方法不得抛异常、不得写库/网络/起线程**（interfaces.py:11-14）——"外设不可用是常态"。
- **状态**：CharacterState 10 态（models.py:25-41），与 TaskStatus **刻意两套词表**；CharacterStatus.task_status 保留后端原始词（数据层保证"角色状态不替代任务状态"）。
- **映射**：state_mapper.map_event 纯函数——`task_finished` 按 payload.status 分流（10 种 status → 状态），`step_succeeded` 恒 → EXECUTING（保守，COMPLETED 只由 task_finished(COMPLETED) 触发），未知词保持现状不降级 ERROR（生产库 diagnostic_write 实证）。
- **粘性（D5）**：WAITING_CONFIRMATION 仅权威离开事件可解锁（manager.py:205-230）；task_finished(REJECTED)→IDLE 对齐（F1 修复）。
- **适配器**：workbench（HTTP 快照）、desktop、pet_channel（P3 JSONL 389 行）三实现。
- **接线**：组合根 app.py:120-162 `_attach_character_runtime`——TaskStore post-commit 旁路 → CharacterManager.consume → adapters；异常吞掉（毒监听器不阻断写库，L12 测试覆盖）。
- **前端**：character.html 独立工作台页 + character_widget.js 全局旁路组件（shell.js:246 动态 import，失败不影响主站）+ character_client.js 2s 轮询 `/api/v5/character`（页面隐藏降频）。

### 2.3 事件协议（两套词表的桥）

- 15 词封闭集（event_protocol.py:40-67，`assert len==15`）：task 级 8 + step 级 5 + cancel_requested + diagnostic_write（死词，源码零写入）。
- 双订阅路径：进程内 push（add_event_listener post-commit）+ HTTP pull（`/api/v5/character` events=recent_events(80)）。
- V5Executor emit 五个 step 事件（executor_v5.py:76-142）；emit 的事件**无 event_id**，dedup 退化为内容哈希（event_protocol.py:145-163）。

## 3. 缺口与风险清单（融合工作对象）

| # | 缺口 | 证据 | 影响 | 等级 |
|---|---|---|---|---|
| G1 | **状态映射四处重复且拼写不一致**：service.py:20-29、agent_core.py:274-282、v5_agent_api.py:415-420、agent_console.js:624-627；`WAITING_CONFIRMATION`（v5_agent_api:417）vs `WAITING_FOR_CONFIRMATION` | 子代理审计 §7 | 前端拿到不一致状态词，映射表可能 miss | 高 |
| G2 | **PLANNING 角色态无事件源**：枚举保留但永不产生（B006R2-R09 未关闭） | state_mapper.py:22-23 | 规划期角色表现为 THINKING，规划/思考不可分 | 中 |
| G3 | **SSE/轮询双轨**：SSE 端点（app.py:700-730）仅 tasks.html 一处消费，Agent 控制台 2.2s 轮询、Character 2s 轮询 | 子代理审计 §5 | 事件延迟最高 2.5s、三处轮询冗余负载 | 中 |
| G4 | **确认凭据进程内存态**：页面刷新后 token 丢失须重新生成计划 | confirmation.py:19-24 + agent audit §5 | 刷新即失去待确认计划的可恢复性（任务态可恢复，凭据不可） | 中 |
| G5 | **emit 事件无 event_id**：V5Executor 五个 step 事件 dedup 靠内容哈希 | event_protocol.py:145-163 | 同内容同秒事件可能被误去重 | 中 |
| G6 | **三代聊天 API 并存**：/agent/chat（V1）、/agent/v3/chat（V4.3.1）、/api/v5/chat（V5），V5 前端只用后者 | app.py:414/587、v5_agent_api.py:301 | 维护面大；V4 退役决策悬置 | 中（产品决策） |
| G7 | **统一工作空间未成形**：workbench.html 已是"左结果右对话"，但 Character 仅为旁路 widget + 独立页；任务步骤/工具执行/授权与 Character 无同屏联动 | shell.js:246、character_widget.js | §4.5 要求的统一交互未达成 | 高（本阶段主工程） |
| G8 | Character 隐藏时 Agent 正常工作 ✓（widget 旁路 + 服务端独立）已满足；但"适配器异常时核心可运行"仅有进程内吞异常证据，pet 进程级故障恢复缺测试 | L12 用例 + adapters/pet_channel.py | 低（补测试即可） | 低 |

## 4. 计划书 §4.4 状态映射对账

| Agent 真实状态 | Character 表现 | 现状 |
|---|---|---|
| IDLE | 待机 | ✅ task_rejected→IDLE、初始态 |
| THINKING | 思考 | ✅ task_created→THINKING |
| PLANNING | 规划 | ⚠️ 枚举在、事件无（G2） |
| TOOL_RUNNING | 工具执行 | ✅ task_started/step_*→EXECUTING（含 tool 名登记 models.py:114-116） |
| WAITING_CONFIRMATION | 等待确认 | ✅ step_needs_confirmation + task_finished(WAITING_FOR_CONFIRMATION)，D5 粘性 |
| WAITING_INPUT | 等待输入 | ⚠️ 映射为 WAITING_CONFIRMATION 同态（TASK_FINISHED_STATUS_MAP:52）——规划书允许但需前端文案区分 |
| SUCCESS | 成功 | ✅ task_finished(COMPLETED) |
| FAILED | 失败 | ✅ task_failed / task_finished(FAILED)→ERROR |
| CANCELLED | 已取消 | ✅ →WARNING（文案"已取消"） |

**结论：映射协议已满足规划书主体要求；工作重心是 G1 拼写统一、G2 规划态事件、G7 统一工作空间。**

## 5. 融合实施建议（§4.3-4.5 输入）

1. **状态词表单源化**（G1）：新建 `src/agent/state_vocab.py`（或等价物）作为唯一映射表，service/agent_core/v5_agent_api/前端 states.js 全部引用之；修正 WAITING_CONFIRMATION 拼写；前端从 `/api/v5/capabilities` 或独立 `/api/v5/meta` 拉词表。
2. **PLANNING 事件补源**（G2）：V5Planner.build_plan 开始/结束 emit `plan_started/plan_finished`？——注意 15 词封闭集 assert，扩词需同步 event_protocol + 测试断言（有 test 守卫 len==15）。备选：不扩词，用 V5 响应 type=plan 触发前端 PLANNING 展示（HTTP 层已有语义，无需改协议）。
3. **事件通道统一**（G3/G5）：V5Executor emit 补 event_id（uuid4）；Agent 控制台轮询间隔降频 + 复用 character 轮询合并请求（或 `/api/v5/character` 扩展返回 agent console 所需 payload）。SSE 保留给任务详情 live 视图。
4. **凭据可恢复**（G4）：pending confirmation 快照进 chat_messages metadata（与 plan 同路），刷新后前端可展示"等待确认（凭据已过期，点击重新生成）"而不是空白。
5. **统一工作空间**（G7）：workbench.html 扩展为 §4.5 布局——对话/计划/工具/结果四区已具备（agent_console + wb-* 网格），补：Character 同屏联动区（widget 升级为可停靠面板）、授权等待时 Character 表达、步骤级工具状态行。遵循 2026-11-10 用户裁定：**导航是导航、内容是内容，不做黏连**；右侧对话面板保持固定尺寸。
6. **扩展性保留**（§4.6）：ICharacterAdapter 6 方法契约不动；新增适配器（语音/桌宠变体）只需实现接口注册 manager；asset_ref 已预留视觉资源字段。

## 6. 验收基线（§4.7 十二项对现状）

| 项 | 现状证据 |
|---|---|
| 1 消息后状态同步 | ✅ /api/v5/character 轮询 + 测试 character_workspace_api |
| 2 思考表达 | ✅ THINKING 映射 |
| 3 工具执行真实状态 | ✅ step_started(tool) 播报（P3 tool 字段） |
| 4 授权等待 | ✅ D5 粘性 + WAITING_CONFIRMATION |
| 5 拒绝后恢复 | ✅ task_rejected→IDLE + REJECTED 对齐（F1）+ L8b/L8c 用例 |
| 6 成功显示结果 | ✅ COMPLETED + task_result 消息类型 |
| 7 失败真实错误 | ✅ task_failed(error) + ERROR 态 |
| 8 刷新恢复 | ✅ 会话/消息/任务可恢复；⚠️ 凭据不可（G4） |
| 9 多轮不错乱 | ✅ L9a/L9b 聚合口径用例 |
| 10 Character 隐藏 Agent 正常 | ✅ widget 旁路 + 服务端解耦 |
| 11 适配器异常核心可运行 | ✅ 进程内（吞异常）；⚠️ 进程级（pet 崩溃）缺测试（G8） |
| 12 未来桌宠不重写 Core | ✅ ICharacterAdapter 契约 + pet_channel 已证 |

**总体判定：融合基底 PASS_WITH_WARNINGS——协议与解耦设计优秀，缺口集中在词表单源化（G1）、统一工作空间（G7）与凭据恢复（G4）。**
