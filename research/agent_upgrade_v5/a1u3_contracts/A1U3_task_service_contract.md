# A1U3 统一 TaskService 读写契约（A1U3_task_service_contract.md）· v1.0

**日期**：2026-11-06 · **对应差异项**：D5 · **代码证据**：runtime/service.py 全文逐方法核对、app.py:505-534/631-700。

## 1. TaskService 真实接口清单（现场核对，不编造）

### 1.1 公开方法（当前真实存在）

| 方法 | 签名要点 | 语义 | 行号 |
|---|---|---|---|
| `start` | (plan: TaskPlan, *, conversation_id="", file_id="", confirm=False) → dict | **创建任务并启动**：生成 task_id → 落库 CREATED → 同步执行或提交后台 | :137 |
| `confirm` | (task_id) → dict | 校验 WAITING_FOR_CONFIRMATION → RUNNING → 后台执行；非法状态抛 ValueError | :158 |
| `cancel` | (task_id) → dict | 运行中 → cancel_requested 安全点停止；未运行 → 直接 CANCELLED；终态幂等返回 | :171 |
| `payload` | (task_id) → dict | 任务详情组装（含 plan、产物状态） | :256 |
| `list` | (*, limit=20, status=None) → dict | SQLite 任务列表（note 标注数据来源） | :286 |
| `summary_text` | (payload) → str | 详情文本摘要 | :292 |
| `_recover_stale` | (minutes=30) | 重启恢复：RUNNING/CREATED/PLANNING → 查产物 → INTERRUPTED（不盲目重跑） | :46 |

内部方法：`_run/_run_inner`（执行编排：任何异常落库 FAILED）、`_require/_result/_verify/_artifact_state`。

### 1.2 计划书 §7.3 能力名对照（如实标注，不虚构同名方法）

| 计划书名称 | 真实对应 | 差距 |
|---|---|---|
| create_task | `start(plan, …)` | 无（语义相同：创建+落库） |
| get_task | `payload(task_id)` | 无 |
| list_tasks | `list(limit, status)` | 无 |
| update_task / update_status | **无独立公开方法**——状态更新内嵌于 _run_inner/confirm/cancel（tasks.update 直调） | A1 若 V5 编排需细粒度更新，**新增包装方法**（标记 A1 实施项），不改动现有内部调用 |
| append_event | **无公开方法**——事件经 TaskStore.add_event 直调（_run_inner._on_event :210） | 同上，A1 包装 |
| get_events | 无（app.py:534 直接调 TaskStore.events） | 无需新增（复用现有端点） |
| save_plan / get_plan | save_plan 为模块级函数（planner.py），任务完成时调用（service.py:243）；get_plan 经 payload().plan | plan_snapshots 契约承接历史 |
| list_plan_versions | **不存在** | A1 实施项（基于 plan_snapshots 表） |

## 2. 统一任务写入路径（冻结）

```text
用户请求
Flask /api/v5/chat（A1 新蓝图）
→ V5Agent.handle / confirm_and_continue / replan_and_execute
→ V5Planner.build_plan / replan
→ TaskService.start(plan, conversation_id, file_id)     ← 唯一任务创建入口
   → TaskStore.create（CREATED + task_created 事件）
→ Executor（V4: execute_plan / V5: V5Executor.execute）
→ Tool Registry → 真实工具
→ 每步：事件回调 add_event + plan_json 同步快照
→ 最终：tasks.update(最终状态) + save_plan + task_finished
```

**禁止**（计划书 §7.1）：V5Agent 自存任务；Flask 路由另存；前端维护任务事实；新建独立 V5 TaskStore；绕过 TaskService 直写 tasks 表的新代码路径。

**A1 实施项（当前缺口，D5）**：V5Agent 目前不调用 TaskService（handle 返回 dict 即结束）。A1 在 agent_core 内接入 start()（V5Plan 的 TaskPlan 结构与 V4 兼容——planner_v5 复用 TaskPlan/PlanStep，"JSONL 兼容"设计使直通成为可能，planner_v5.py:16-17）。

## 3. 任务创建原子性（计划书 §7.4）

现状：create 与 add_event 为两次独立事务（store.py:243-263）。

| 失败场景 | 现状行为 | 契约策略 |
|---|---|---|
| Task 创建成功，Plan 写入失败 | 不可能分离——plan_json 在 create 同一 INSERT 内 | ✅ 天然原子 |
| create 成功但 task_created 事件失败 | 事件缺失，任务存在 | 接受（事件是轨迹非权威）；_retry_write 已重试 |
| Task 创建成功但后续执行崩溃 | _run 兜底 FAILED + task_failed（:186-196） | ✅ 不存在孤立假 RUNNING |
| Plan 写入成功但 Event 写入失败 | 同第二行 | 同上 |
| Task 创建成功但消息保存失败 | A1：消息层失败不回滚任务（chat_messages 与 tasks 职责分离）；回复缺失如实呈现 | conversation 契约 §4 |
| 用户重复提交 | 现状无防重（每次生成新 task_id） | **A1 防重**：以 client_msg_id 幂等（conversation 契约 §4）拦截同消息重复建任务；plan_snapshots UNIQUE(plan_id,version) 防重复快照 |
| 服务中途崩溃 | 重启 _recover_stale → INTERRUPTED | ✅ |
| 孤立 Task（无有效计划、无失败解释） | 不可能出现：plan_json 与 status 同事务写入；崩溃走 FAILED | 兜底：_recover_stale 对无产物 CREATED/PLANNING 任务标记 INTERRUPTED 并留 detail 说明 |

事务边界决策：**维持现状（两次事务 + 顺序纪律 + 兜底）**，不引入跨表大事务——SQLite 单文件库上收益有限且增加锁竞争；一致性靠"状态权威 + 事件轨迹 + 异常落库"三原则保证。

## 4. 状态更新与事件记录规则（引用）

细见 state_contract §3 矩阵与 event_contract §4：先状态后事件；_run 兜底；manifest 核验（_verify）失败 → FAILED。

## 5. 旧接口兼容（冻结）

| 项 | 决策 |
|---|---|
| `/api/tasks`（:631） | **零改动**：SQLite 优先 + JSONL 回退（query_tasks）双来源结构保持 |
| `/api/tasks/<id>`、`/confirm`、`/cancel`、`/events`（:505-534） | 零改动；V5 任务同库自动可见 |
| 旧响应结构 | 冻结（display 映射 app.py:648-660 不动） |
| V5 新接口访问 TaskService | 经同一 service 实例（app 装配层 `_get_task_service()` 单例），不复制资源 |
| 兼容层重复查询 | 无新增兼容层——V5 复用 payload/list，不二次包装 |
| 旧调用方 | teeth_viewer_web.html 的 900ms 轮询与 V4 页面行为零变化 |

## 6. TaskService 是唯一任务事实入口（红线汇总）

1. SQLite（agent_context.db tasks 表）= 任务事实唯一存储。
2. TaskService = 唯一读写编排入口（创建/确认/取消/状态推进）。
3. tasks.jsonl = AgentRouter 专用历史（V5 不碰，P3 收敛）。
4. plans/ 目录 = 完成态快照存档（兼容保留）。
5. 任何绕过 TaskService 的 tasks 表写入 = 违约（代码评审检查项）。

## 7. 测试方案（A1 执行）

| # | 用例 | 验收 |
|---|---|---|
| S1 | V5Agent.handle → TaskService.start 全链 | task_id 返回、tasks 表落库、task_created 事件 |
| S2 | confirm 状态机 | WAITING_FOR_CONFIRMATION → RUNNING → COMPLETED |
| S3 | cancel 幂等 | 终态 cancel 返回当前 payload 不报错 |
| S4 | 异常兜底 | 模拟执行异常 → FAILED + task_failed 事件 |
| S5 | 重复提交 | 相同 client_msg_id 只建一个任务 |
| S6 | 旧接口回归 | /api/tasks 响应结构与测试前快照一致 |
| S7 | 重启恢复 | RUNNING 任务重启后 INTERRUPTED，detail 含产物检测结果 |
| S8 | 双来源列表 | SQLite 任务 + JSONL 历史并存可见 |

**冻结确认**：经用户审查确认后冻结。
