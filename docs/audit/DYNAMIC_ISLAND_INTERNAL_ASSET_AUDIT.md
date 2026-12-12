# DYNAMIC_ISLAND_INTERNAL_ASSET_AUDIT · RE.0 内部资产审计报告

> RE0-DYNAMIC-ISLAND-RESEARCH-AND-IMPLEMENTATION-001 · Phase 1
> 审计方式：源码直接核实（grep/read 源文件），非文件名/注释推断。
> Git 基线：morphicons @ cc61abb（B+C 改造 c7eb0ae 已提交且受保护）。

## 1. RE.0 当前已具备的能力（源码确认）

### 1.1 Agent Runtime（只读审计，本轮不修改）
- 任务状态词表单源：`src/agent/state_vocab.py:43-45` —— `TASK_STATES` = CREATED / PLANNING / READY / RUNNING / WAITING_FOR_INPUT / **WAITING_FOR_CONFIRMATION** / COMPLETED / FAILED / CANCELLED / INTERRUPTED（10 态）
- 计划态映射：`PLAN_TO_TASK_V5`（pending/needs_confirmation/… → 任务态）
- 任务事实源：`TaskStore`（SQLite `output/agent/agent_context.db`，tasks/task_events 表）+ `recent_events(80)`
- 确认授权：GrantAuthority 服务端一次性票据（`agent_core._prepare_grants`；**票据不落盘**，恢复时重签）
- Character 状态机：`src/character/models.py:32-41` `CharacterState` = IDLE / LISTENING / **THINKING / PLANNING / EXECUTING / WAITING_CONFIRMATION** / COMPLETED / WARNING / ERROR / OFFLINE（10 态）
- Character 事件协议 v2：`event_protocol.py` `normalize()` + `dedup_key()` 幂等
- 规划期提示（G2）：`TaskService.phase_hint`（"planning"），agent_core 在 build_plan 前后写/清

### 1.2 现有 API（真实端点）

| 端点 | 方法 | 返回/作用 | 源码位置 |
|---|---|---|---|
| `/api/v5/character` | GET | `{ok, snapshot{state,...}, adapters[], pet, events[80], phase_hint, runtime_attached}` | app.py:155-177 |
| `/api/tasks` | GET | 任务列表（status/limit/sample_id 过滤） | api_client.js:96 |
| `/api/tasks/<id>` | GET | 单任务详情（plan/steps/status） | api_client.js:98 |
| `/api/tasks/<id>/events` | GET | 任务事件（limit）+ **SSE**（EventSource 同路径） | api_client.js:100,103 |
| `/api/tasks/<id>/confirm` | POST | 确认（confirmation_token，G4 恢复入口） | api_client.js:105 |
| `/api/tasks/<id>/cancel` | POST | 取消任务 | api_client.js:102 |
| `/api/v5/chat` | POST | 对话/确认/重规划（confirm_step+confirmation_token） | v5_agent_api.py |

### 1.3 前端消费层
- `character_client.js:73 subscribeCharacter(onUpdate, onError)` —— **共享轮询**（2s，多订阅者合并请求，页面隐藏退避）——岛可直接复用，**零重复轮询**
- `api_client.js` 统一请求封装（错误 envelope ok:false/code:1）
- B+C 资产：`rail_fx.js`（光斑/磁吸/生命周期守卫模式）、`liquid_nav.js` NavPill spring(320/26)、`page_transition.js` 圆幕、`tokens.css` motion token（--dur-1~5/--ease-spring/--ease-liquid）
- Morphicons：`morphTo()` 双态形变管线（岛图标可复用）

## 2. 灵动岛信息需求 → 接口映射表（任务书 §3.2）

| 岛需要的信息 | 数据通道 | 是否存在 | 是否可信 | 是否需要适配 |
|---|---|---|---|---|
| Agent 当前状态 | `/api/v5/character` → `snapshot.state`（CharacterState 10 态） | ✓ | ✓（TaskStore 事实源驱动） | 轻映射：10 态 → 岛 8 态（见 §4） |
| 规划 vs 思考区分 | 同上 + `phase_hint`（G2） | ✓ | ✓ | ✓（THINKING+phase_hint=planning → PLANNING） |
| 当前任务 | `/api/v5/character` → `events`（最近 80 条任务事件）或 `api.tasks()` | ✓ | ✓ | 取最新 task 事件聚合 |
| 当前步骤/工具 | 任务事件（step_started/tool 等）+ `/api/tasks/<id>` plan.steps | ✓ | ✓ | 从 events 取当前 step 的 tool 名 |
| 任务进度 | **后端无百分比进度** | ✗（步数级存在） | — | **不伪造百分比**：展示 step k/n（计划步数）或持续动态光效 |
| 等待确认 | `snapshot.state=WAITING_CONFIRMATION` + 事件 | ✓ | ✓ | 直映射；确认按钮复用 `api.confirmTask`/chat 确认流（G4 恢复入口） |
| 任务结果 | 任务态 COMPLETED/FAILED + 事件 | ✓ | ✓ | 短暂展示后回紧凑态 |
| 错误信息 | FAILED + 任务 error 字段 | ✓ | ✓ | 展开态显示 error 摘要 + 查看详情 |

**结论：现有接口足够，零后端改动。** 适配层 = 前端纯函数 `mapCharacterSnapshotToIslandState(snapshot, events)`。

## 3. 可直接复用 / 需轻适配 / 缺失

- **直接复用**：subscribeCharacter 共享轮询、state_vocab 词表、motion token、spring 参数语言、Morphicons、B+C 生命周期守卫模式、api_client
- **轻适配（前端新模块）**：状态映射器（CharacterState+phase_hint+events → 岛态）、岛 UI 组件、命令式 API 壳
- **确实缺失（岛新增）**：全局常驻顶栏容器、展开任务卡片、多活动优先级仲裁（单活动够用——当前 RE.0 单任务链）、多任务切换（暂以"最新任务"为主，列表留待后续）

## 4. 状态映射表（真实词表 → 岛态）

| 岛态 | 来源（真实） | 视觉 |
|---|---|---|
| IDLE | IDLE / OFFLINE | 紧凑胶囊、AI 标 + 在线点 |
| THINKING | THINKING（phase_hint≠planning） | 薰衣草紫三点流光 |
| PLANNING | THINKING + phase_hint="planning"，或 PLANNING | 分段轨道动效 |
| RUNNING | EXECUTING（无当前工具事件） | 青蓝脉冲 |
| TOOL_CALLING | EXECUTING + 最近事件含工具步骤 | 工具名（中文 tool_labels）+ 进度点 |
| WAITING_CONFIRMATION | WAITING_CONFIRMATION | 琥珀脉冲 + 确认按钮 |
| COMPLETED | COMPLETED | 薄荷绿对勾 morph，3s 后回紧凑 |
| FAILED | ERROR | 浅粉 X + 展开详情 |
| PAUSED/CANCELLED/INTERRUPTED | WARNING / CANCELLED / INTERRUPTED | 静态灰蓝 + 说明（低频态简化为一条） |

**不做第二套状态系统**：岛仅消费 snapshot/events，绝不自行推断成功/失败；无进度百分比时用步骤计数或持续光效。

## 5. 冲突与风险核查

- **重复轮询风险**：岛必须 `subscribeCharacter` 共享订阅（不得另起 poller）——已锁定方案
- **事件重复**：events 来自 recent_events(80)，带 event_id/dedup_key；岛渲染按 event_id 去重
- **与 Character 冲突**：零。岛不触碰 character/*；Character Widget/Dock 继续独立消费同一快照
- **与 B+C 冲突**：零。岛为新增模块（agent_island.js + island.css），不改动 rail_fx/NavPill/圆幕；顶栏中央定位避开 rail/topbar 现有元素
- **SSE**：任务级 SSE（/api/tasks/<id>/events）由 Agent Workspace 已用；岛用轮询快照即可（全局态），避免双通道复杂度——降级天然成立
- **票据安全**：岛确认按钮**只跳转/触发既有确认流 UI**（Agent Workspace 计划卡确认，同 token 契约）；不显示 token、不新建授权路径
