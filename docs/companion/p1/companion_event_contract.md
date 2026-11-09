# Companion P1-B：事件协议契约（companion_event_contract.md）

> RE0-COMPANION-P1 · 交付物 2/10 · 设计文档（不构成实施授权）
> 事实基础：本次只读核查的 RE.0 真实事件出口（§1）× 桌宠官方协议源码核验（§6）

---

## 0. 双层协议总览（本文核心结构）

```
RE.0 内部事件（富字段，本仓自治）          桌宠输出事件（瘦字段，官方协议）
┌────────────────────────────┐          ┌──────────────────────────┐
│ companion.event/v1         │  白名单   │ 桌宠 agent-events 协议    │
│ event_id/event_type/ts/    │ ──映射──▶ │ {"ts":<float>,           │
│ task_id/step_id/tool/      │  转换     │  "agent":"re0",          │
│ status/source              │  脱敏     │  "state":"working",      │
│                            │          │  "tool":"run_segmentation"}│
└────────────────────────────┘          └──────────────────────────┘
  消费者：CharacterManager /               消费者：桌宠 CustomAgentMonitor
  Companion Adapter / 审计日志             （只读 tail，1.5s 轮询）
```

**红线：桌宠输出行只允许出现官方协议字段（ts/agent/state/tool），不得夹带任何内部字段。**
内部关联信息（task_id/step_id/event_id）只存在于 RE.0 内部事件层与审计日志，绝不进桌宠文件。

## 1. RE.0 真实事件源（本次只读核查结论）

### 1.1 唯一全量咽喉点

`TaskStore.add_event(task_id, event_type, *, step_id="", status="", detail="")`
（src/agent/context/store.py:311-322）→ `INSERT INTO task_events (task_id, ts, event_type, step_id, status, detail)`，detail 截断 2000 字符。

**三代链路的所有事件最终都经过这一个方法**（V4 service 直接调用 `self.tasks.add_event`，V5 经 `service.record_event` 委托同一方法）——这是 P3 挂钩的物理事实基础。

### 1.2 实际产生的事件词（15 个，写入点逐一核查）

| 事件词 | 写入点 | 载荷字段 |
|---|---|---|
| task_created | TaskStore.create（store.py:243-263） | — |
| task_started | service.py:207（status="RUNNING"） | status |
| task_confirmed | service.py:149, :165 | status |
| task_finished | service.py:243, finish_task :466-471 | **status（COMPLETED/WAITING_FOR_CONFIRMATION/WAITING_FOR_INPUT）** |
| task_failed | service.py:196, :251, finish_task | status="FAILED", detail=error |
| task_cancelled | service.py:182, finish_task | status |
| task_interrupted | finish_task（重启恢复） | status="INTERRUPTED" |
| cancel_requested | service.py:177 | — |
| step_started | V5 emit→agent_core.py:195-201→record_event | step_id, detail=tool 名 |
| step_succeeded | 同上 | step_id, detail=tool/reason |
| step_needs_confirmation | 同上 | step_id |
| step_skipped | 同上 | step_id |
| step_failed | 同上 | step_id, detail=reason |
| diagnostic_write | 源码 0 命中，生产库实测 1 条 | —（词不封闭实证） |

**要点**：
1. **没有独立的 tool.started/tool.completed/tool.failed 事件**——工具粒度信息在 step_started 的 `detail` 字段里（agent_core.py:201 `detail=str(event.get("reason") or event.get("tool") or "")`）。规划书 5.2 的 tool.* 三事件在当前代码**不存在**，内部契约以 step_* + tool 字段近似承载（见 §3.2）。
2. `task_finished` 是多义词，必须按 status 消歧（COMPLETED / WAITING_FOR_CONFIRMATION / WAITING_FOR_INPUT）——这是 Character System 已固化的裁定（state_mapper.py docstring "最大陷阱"）。
3. `detail` 字段可能携带错误消息文本（task_failed 的 detail=str(exc)）——**脱敏重点**（见 security 文档 §3）。

### 1.3 TaskService 现状

- 无任何 observer/callback/subscribe 机制（全文件 grep=0）——P3 需新增最小挂钩面（方案见 adapter_design 文档 §4）。
- `finish_task`（service.py:459-471）是终态归一化点：COMPLETED/FAILED/CANCELLED/INTERRUPTED → 对应事件词 + status。
- `payload(task_id)`（service.py:256-284）返回 plan+events+progress 单一视图——重启恢复的状态重演数据源。
- 事件顺序保证：task_events 按 SQLite rowid 单调；同进程内 add_event 串行（_retry_write + 会话锁）。**ts 是 ISO 文本非单调时钟**，事件排序应以 rowid/到达序为准，不得按 ts 排序（见 §5）。

## 2. 内部事件契约：`companion.event/v1`

内部事件是 Companion 管道的第一层（业务事实 → Character/Adapter），自留审计，不出仓。

```jsonc
{
  "schema_version": "companion.event/v1",
  "event_id": "cevt_<uuid4hex16>",        // 唯一标识（uuid4 截断即可，无需全局有序）
  "ts": 1762483200.123,                    // time.time() 浮点秒（单调性不保证，仅展示用）
  "seq": 42,                               // 进程内单调序号（Adapter 生成，用于乱序过滤）
  "source": "task_events",                 // 固定 "task_events"（第一期唯一来源）
  "event_type": "task_finished",           // 原 15 词之一，不改名不改义
  "task_id": "task_...",                   // 关联任务（可空——task_created 前的事件）
  "step_id": "step_...",                   // 关联步骤（可空）
  "status": "COMPLETED",                   // 原样透传 DB status 列（消歧必需）
  "tool": "run_segmentation"               // 仅当 detail 可无损解析出工具名时填充；解析失败留空，绝不猜测
}
```

规则：
- **R1 透传不改义**：event_type/status 与 task_events 完全一致，禁止在内部层改写事件词。
- **R2 tool 提取是"尽力而为"**：detail 含工具名是 V5 实现细节（agent_core.py:201），非契约承诺；Adapter 解析失败必须容忍（tool=""），桌宠侧 tool 缺省即无过程播报。P2 若在 executor emit 中结构化 tool 字段（1 行改动），可升级为契约——列入实施计划可选项。
- **R3 内部事件禁止携带**：detail 原文（可能含异常文本/路径）、消息正文、文件路径、患者数据（详见 security 文档 §3；内部层只保留白名单字段，detail 不进内部事件）。
- **R4 版本**：schema_version 变更必须升级主版本号并同步本文档；旧版本事件按"未知版本拒收"处理（对齐 RE.0 agent_event_protocol 同款纪律，若未来引入）。

## 3. 事件分类与命名（对规划书 5.2 的落地修订）

| 规划书候选事件 | 现实承载 | 分类 |
|---|---|---|
| agent.started | **无对应真实事件**。第一期以"RE.0 进程启动 + 状态重演"实现（adapter_design §6），内部事件 `companion.session_started`（Adapter 自产，event_type 不进 15 词集合，标记 source="companion"） | 系统（内部） |
| agent.idle | 无真实事件；由 Adapter 聚合逻辑推导（全部任务终态且无新任务 → idle 状态输出）。**不新造内部事件词**，避免第二事实源 | 派生 |
| task.started / step.started | task_started / step_started（真实词） | 执行 |
| tool.started / tool.completed / tool.failed | **当前不存在**；以 step_started(detail=tool) / step_succeeded / step_failed 近似；工具名仅作展示属性不作独立事件 | 执行（近似承载） |
| task.completed / task.failed / task.cancelled | task_finished(status=COMPLETED) / task_failed / task_cancelled（真实词，**不改名**——规划书命名是候选，落地必须用真实词，否则与 Character 15 词协议断裂） | 任务 |
| confirmation.required | step_needs_confirmation / task_finished(status=WAITING_*)（真实词） | 交互 |
| companion.offline / companion.recovered | **Adapter 自产内部诊断事件**（source="companion"），只进 RE.0 审计日志，**不发给桌宠**（桌宠六态无此语义；桌宠侧离线由其自身探活处理） | 系统（内部） |
| 任务中断 | task_interrupted（真实词；中断绝不映射为成功——见 state_mapping §4） | 任务 |

**命名规范**：内部事件词 = task_events 真实词（15 词）+ `companion.` 前缀的系统自产词（session_started/channel_offline/channel_recovered，仅审计用）。桌宠输出无事件词概念（只有六态 state）。

## 4. 重复事件语义

| 层 | 机制 | 依据 |
|---|---|---|
| 内部层 | CharacterManager dedup_key 幂等（event_id 优先，缺失时 (task_id, step_id, event_type, ts) sha1），有界 FIFO 200 | manager.py:97-157 |
| 输出层（Writer） | **状态变化检测**：仅当聚合状态与上次写出状态不同才追加行（对齐桌宠桥接插件 aggregateWrite 同款规则；"连续相同状态不要重复落盘"是官方写方注意事项 #2，因桌宠端 2 秒换帧节流会吞掉真实状态切换） | 桌宠 AGENT_LINK_PROTOCOL.md §2.5 |
| 桌宠层 | ByteOffsetTailer 不回放历史 + 状态切换抖动容忍 | agent_link/__init__.py:1431+ |

**例外——状态重申（keepalive）**：桌宠重启后 backfill 防护会跳过文件中的历史内容（agent_link/__init__.py:3124 "出现后自动开始增量读取（backfill 防护跳过历史内容）"），且 RE.0 异常退出后桌宠会停留在最后状态。因此 Writer 允许一类受控的重复：**每 10 分钟重申一次当前聚合状态**（且仅在状态无变化期间）。这是对官方写方去重建议的**有意偏离**，理由：状态恢复正确性 > 节流位损耗（10 分钟 1 行的成本可忽略）；在 P3 实施时可配置关闭。

## 5. 事件顺序与乱序

- **输出层单调性**：Writer 为每行维护 seq（进程内单调），写前检查"新事件的判定时间不早于上次写出状态时间"——乱序迟到事件（如旧任务的 task_finished 迟到）不得把已进入的新状态拉回旧状态。判定依据是**聚合状态机的当前值**而非 ts 比较（ts 是墙钟，NTP 校正会回跳）。
- **过期事件过滤**：内部事件 seq < 已消费 max_seq → 直接丢弃并计数（excluded_stale），不进映射。
- **多任务并发**：聚合规则见 state_mapping 文档 §5（任一忙=working 的桥接同款规则）。

## 6. 桌宠官方协议兼容性（本次源码级核验，非仅文档转述）

核验对象：桌宠仓库 `pet/agent_link/__init__.py`（6303 行，MIT）+ `docs/AGENT_LINK_PROTOCOL.md`。

| 协议项 | 桌宠侧真实行为（源码行号） | 对 RE.0 Writer 的约束 |
|---|---|---|
| 状态词汇 | `VALID_STATES = {"idle","thinking","working","attention","sleeping","error"}`（:898） | 输出 state 只能是这六个词 |
| 显式 state 优先 | `normalize_event_state()`：explicit_state ∈ VALID_STATES 直接采用（:925-927） | **只发显式 state 形态，不发事件名形态**（避免依赖 DEFAULT_EVENT_STATE_MAP 的语义巧合） |
| 未知事件 | 返回空串 → 忽略，绝不默认 working（:929-931） | 发错词=静默失效（安全方向正确，但会卡状态），验收必须覆盖 |
| 文件位置 | `%APPDATA%\dsh-pet-standalone-webm-chat\agent-events\<agent>.jsonl`（协议文档 §2.1） | 固定路径；文件名 agent key 必须匹配 `^[a-z0-9][a-z0-9_-]{0,31}$` 且 ≠ dsh/claude/cursor/opencode → **用 "re0"** |
| 目录创建 | CustomAgentMonitor **不创建目录**（`_mkdir_on_start=False`，:3137-3147）| Writer 必须自建目录与文件（父目录不存在时以受控权限创建） |
| 文件不存在 | 静默空转等待（:3124） | Writer 先建后写，无需握手 |
| 历史内容 | backfill 防护跳过（:3124） | 状态恢复靠 keepalive 重申（§4） |
| 编码 | 逐行 `utf-8-sig` 解码，容忍 BOM（:1524-1535） | Writer 用 UTF-8 无 BOM 即可（BOM 只是兼容不是要求） |
| 轮询 | 1.5s（`_POLL_INTERVAL_S`，:1921） | 状态延迟上界 ≈ Writer 写出延迟 + 1.5s |
| 轮转 | 读方按文件身份识别自动适配（协议文档 §2.5；桥接 MAX_BYTES=1MB 保留 .1） | Writer >1MB 轮转为 re0.jsonl.1（只留一代） |
| 自定义 Agent 上限 | custom_agents 最多 8 条（协议文档 §4） | re0 占 1 条配额 |
| 行格式 | 每行一个 JSON 对象，UTF-8 追加写（§2.2） | `json.dumps(..., ensure_ascii=False, separators=(",",":"))` + "\n"；单行失败不得写半行（先序列化后写） |
| 桌宠输出行字段 | ts（秒，浮点）/ agent / state / tool（可选，小写工具名，用于"过程汇报"气泡） | **禁止附加字段**（§0 红线） |

**与规划书 5.3 示例的两处修订（如实登记）**：
1. `ts` 规划书示例为 ISO 字符串 → 实际必须用**浮点秒**（官方文档 §2.2 "秒，浮点"；桌宠当前不校验，但按契约写，防未来版本启用校验）。
2. `schema_version`/`event_id` 字段不进桌宠文件（官方行无此字段；加字段违反"不发送协议外字段"红线）→ 它们只存在于内部事件层。

## 7. 输出事件形态定义（桌宠文件唯一合法形态）

```jsonc
// 状态行（唯一形态；tool 仅在 working 且工具名已知时附加）
{"ts":1762483200.123,"agent":"re0","state":"working"}
{"ts":1762483205.456,"agent":"re0","state":"working","tool":"run_segmentation"}
{"ts":1762483210.789,"agent":"re0","state":"attention"}
{"ts":1762483215.001,"agent":"re0","state":"idle"}
```

写出触发条件（完整规则见 state_mapping §5 / adapter_design §5）：
1. 聚合状态变化（含 tool 归属变化）；
2. keepalive 重申（默认 10 分钟，可配置）；
3. RE.0 启动状态重演；
4. 优雅退出时写出 sleeping（OFFLINE 语义，见 state_mapping §4.6）。

## 8. 错误处理

| 故障 | Writer 行为 | 观测 |
|---|---|---|
| 目录/文件创建失败 | 静默放弃本次写出，置 channel_degraded，按退避重试（60s） | companion.channel_offline 内部审计事件 |
| 单行写入失败（磁盘满/权限） | 丢弃该行，计数器+1，不阻塞调用方 | errors 计数进审计 |
| 序列化失败（理论不可能：白名单标量） | 同上 | 同上 |
| 轮转失败 | 保留旧文件继续追加，下轮重试 | 同上 |
| 全部失败不抛异常 | **契约**：Writer 对外永远不抛（对齐桌宠桥接"绝不阻塞宿主"红线） | 审计日志 |

## 9. 官方协议版本风险

桌宠协议当前无版本号字段（未知事件词忽略的设计使其向前兼容）。RE.0 Writer 侧在内部审计记录 `pet_protocol_assumption="AGENT_LINK_PROTOCOL 2026-10 版"`；若桌宠未来改协议（如校验 schema），表现为桌宠状态停滞——验收场景 A-9 覆盖检测方法（keepalive 重申后仍无反应 → 视为通道失效，告警而非重试风暴）。
