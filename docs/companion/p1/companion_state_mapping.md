# Companion P1-C：状态映射设计（companion_state_mapping.md）

> RE0-COMPANION-P1 · 交付物 3/10 · 设计文档（不构成实施授权）
> 输入：RE.0 真实 15 事件词（event_contract §1）× Character 10 态（feature 分支实测）× 桌宠六态（源码核验）

---

## 1. 三层状态体系（职责分离）

```
层1 任务状态（tasks.status，SQLite，8 态实现/12 态契约）—— RE.0 业务事实源，Companion 只读
层2 角色状态（CharacterState，10 态）—— Character System 语义层，事件驱动
层3 表现状态（桌宠六态）—— 纯展示，无业务语义
```

Companion 的映射链：**事件 → 层2（CharacterManager.map_event，已有实现）→ 聚合 → 层3（本文件定义）**。
层1 与层2 的映射**不做新设计**——直接采用 feature 分支 state_mapper.py 已实现并测试的表（见 §2），避免两套映射漂移。

## 2. 层1→层2 映射（现状采纳，非本阶段新造）

以 `D:\RE.0_v5_impl\src\character\state_mapper.py`（92 行）为准，摘要：

- SIMPLE_MAP 12 条：task_created→THINKING；task_started/step_started/step_succeeded/task_confirmed→EXECUTING；step_needs_confirmation→WAITING_CONFIRMATION；step_failed/task_failed→ERROR；task_cancelled/task_interrupted/cancel_requested→WARNING；task_rejected→IDLE。
- TASK_FINISHED_STATUS_MAP 9 条：按 status 消歧（COMPLETED→COMPLETED、WAITING_*→WAITING_CONFIRMATION、FAILED→ERROR、CANCELLED/INTERRUPTED→WARNING、RUNNING/READY→EXECUTING、CREATED→THINKING；缺失/未知→保持当前）。
- HOLD_EVENTS={step_skipped}；未知词→保持当前，不降级 ERROR。
- 已知缺口（P2 修复项，映射设计必须容忍）：**WAITING_CONFIRMATION 无粘性**（任何 SIMPLE_MAP 事件会冲掉它）。

## 3. 层2→层3 映射（本阶段定义的规范表）

| RE.0 角色状态 | 桌宠 state | 表现语义 | 通知效果（桌宠侧真实行为） |
|---|---|---|---|
| IDLE | `idle` | 空闲 | 待机动画；若前一状态属 busy 集（working/thinking），桌宠自动发"干完活啦"完成通知+done 音效 |
| LISTENING | `thinking` | 接收/处理用户输入（前端本地态，当前后端不可达，预留） | 联动动作池 |
| THINKING | `thinking` | 思考/规划中 | 联动动作池 + 可选"开始干活"气泡 |
| PLANNING | `thinking` | 规划中（当前不可达死态，预留一致性） | 同上 |
| EXECUTING | `working` | 执行中（可附 tool 名） | 动作池轮换 + 工具过程气泡（"正在跑命令"等） |
| WAITING_CONFIRMATION | `attention` | 主工作台需要用户处理 | **纯提示常驻气泡"需要你看一眼～"——不是确认入口**（红线见 security 文档） |
| COMPLETED | `idle` | 本轮任务全部成功结束 | 依赖 busy→idle 边沿的完成通知（自然获得，无需额外机制）；**完成语义只由该边沿表达，后续持续 idle 不再重复通知** |
| WARNING | `attention` | 需要注意（取消/中断/恢复） | 提示气泡。**不用 idle**——取消/中断映射 idle 会触发"干完活啦"，构成"中断伪装成成功"，明确禁止 |
| ERROR | `error` | 出错 | 错误气泡"好像遇到报错了…"+ error 音效 |
| OFFLINE | `sleeping`（仅优雅退出时写出一次） | RE.0 已正常关闭 | 视觉同待机；语义="RE.0 不可用"（规划书 6.4 候选采纳） |

## 4. 冲突与边界裁定（规划书 6.5 六问逐条）

### 4.1 执行中新对话（THINKING 插入）
聚合层规则：单任务内状态机按事件序演进（THINKING→EXECUTING 自然流）；**聚合状态取"最高活跃态"**（§5 优先级），新对话的 THINKING 不会把正在 EXECUTING 的其他任务拉回 thinking。桌宠表现为持续 working，符合直觉。

### 4.2 工具执行中出现 WARNING
WARNING 语义 = 任务级取消/中断。若被取消的是当前执行任务：任务级状态机进 WARNING → 聚合层因无其他活跃任务输出 attention；工具线程的迟到 step_succeeded 属过期事件（任务已终态），由"终态后事件丢弃"规则（§6.3）过滤，不会回退状态。

### 4.3 ERROR 状态下旧任务完成事件迟到
ERROR 是黏性终态（§6.2）。迟到的 task_finished(COMPLETED) 若属**另一任务**：聚合层把该任务记为 COMPLETED，但只要存在未解除的 ERROR 展示态，输出保持 error（优先级表 §5），ERROR 经超时或新事件解除。若属**同一任务**（ERROR 后又来 COMPLETED = 矛盾序列，现实中 finish_task 单写一次，理论不发生）：按"终态后事件丢弃"过滤。

### 4.4 等待确认时收到普通 THINKING 事件
两个来源都可能：(a) 同任务的新对话轮（task_created→THINKING）——现实语义：用户在等待确认时又提了新请求，任务进入新一轮，confirmation 被顶掉是**合理**的（V5 确认挂在 step 上，replan 会重置）；(b) 其他任务的 THINKING——聚合层不改变本任务 WAITING_CONFIRMATION，但若唯一活跃态是另一任务的 thinking，输出为 thinking。**层2 粘性缺口（D5）在 P2 修复后，同任务场景由粘性规则兜底**；P2 修复前接受"可能提前离开 attention"的降级表现（错向安全：提前离开不产生虚假权限，只是提示消失）。

### 4.5 重复完成事件
去重三道防线（event_contract §4）：内部 dedup_key → Writer 状态变化检测（COMPLETED→idle 只在边沿写一次）→ 桌宠 2s 换帧节流。**完成通知不会重复**：桌宠完成通知绑定 busy→idle 边沿，持续 idle 不再触发。

### 4.6 多任务并行表现哪个任务
- **聚合状态**（桌宠看到的）：任一任务 EXECUTING/THINKING → working/thinking；否则任一 WAITING_CONFIRMATION → attention；否则未解除 ERROR → error；否则未解除 WARNING → attention；否则 idle。（优先级次序与超时见 §5）
- **工具归属**（working 时附带的 tool 名）：**最近活跃任务**（最后一条 step_started/task_started 的任务）的工具。
- **单任务详情感**（第一期明确不做）：桌宠协议无 task_id 概念，多任务详情只能在主工作台看；Companion 不尝试在气泡里塞多任务摘要（避免内容白名单复杂化）。

## 5. 展示态优先级与超时（聚合层规范）

```
优先级（高→低）：
  P1 ERROR（黏性）
  P2 WAITING_CONFIRMATION（黏性，P2 后由层2 粘性支撑）
  P3 EXECUTING / THINKING（活跃态，取最新）
  P4 WARNING（黏性至超时）
  P5 COMPLETED 边沿 → idle（完成通知依赖此边沿）
  P6 IDLE（基线）
```

| 规则 | 定义 |
|---|---|
| ERROR 解除 | 任一新事件（任何任务的新 task_* / step_* 事件）或 30 分钟超时 → 回落到当前应处状态（有活跃任务则 working，否则 idle）。依据：error 是提示态，不解除会永久占用 |
| WARNING 解除 | 10 分钟超时或新活跃事件。取消/中断后用户若不开新任务，attention 常驻会退化成噪音；10 分钟足够阅读气泡 |
| WAITING_CONFIRMATION 解除 | 仅由真实事件解除（task_confirmed/新轮次/任务终态）。**不设超时**——等待用户是真实业务状态，超时假装没事才是错误 |
| 过期事件 | seq 落后于已消费最大 seq → 丢弃计数；同任务已终态（COMPLETED/FAILED/CANCELLED/INTERRUPTED/WAITING_FOR_CONFIRMATION）后的迟到 step_* → 丢弃 |
| 状态重演（RE.0 重启） | Adapter 启动时经 TaskService 查询活跃任务（RUNNING/WAITING_FOR_CONFIRMATION）与最近终态，按 §5 重算聚合态并写出一行（无论与文件最后状态是否相同——这是 keepalive 例外的一部分） |
| 优雅退出 | RE.0 正常 shutdown → 写一行 `sleeping`；**异常退出不写任何东西**（残留状态风险见 §7） |

## 6. 非法/危险映射的显式禁止清单

1. 中断（INTERRUPTED/CANCELLED）**禁止**映射 idle 或 COMPLETED（防"中断伪装成功"——桌宠会放完成音效说"干完活啦"）。
2. `idle` **不证明**任务成功；成功语义只存在于 COMPLETED→idle 边沿的完成通知。
3. `attention` **不授予**桌宠任何确认能力；气泡文案不得出现"确认/执行/同意"类动词（桌宠侧文案是固定的"需要你看一眼～"，RE.0 侧无权也无需定制）。
4. 事件缺失**不推断**任务完成；RE.0 进程死亡不产生任何"收尾"输出。
5. `sleeping` 只在优雅退出写出一次；**不**用于"RE.0 忙但无事件"的任何场景。
6. 层3 不得出现六态之外的自造词（桌宠 normalize 直接忽略，等于状态卡死）。

## 7. 残余风险（与 risk_register 联动）

| 风险 | 场景 | 缓解 |
|---|---|---|
| 异常退出残留 | RE.0 崩溃/断电时桌宠停留在 working 状态直至下次 RE.0 启动重演或桌宠重启 | 接受（无进程死亡通知通道）；文档明示；P3 可选：桌宠侧未来若支持 dead-writer 探测（DSH 桥已有 `_DEAD_WRITER_PROBE` 机制，:2204），可申请为 custom channel 增加同款机制——属桌宠侧改造，超出 P3 |
| RE.0 重启后桌宠不在线 | 重演事件写进文件，桌宠启动时 backfill 跳过历史 → 错过重演 | keepalive 重申（10 分钟）兜底；最坏延迟 10 分钟 |
| 粘性缺口期（P2 前） | WAITING_CONFIRMATION 被同任务新事件冲掉 | 错向安全（提示消失 ≠ 虚假授权）；P2 修复 |
| 多 RE.0 实例 | 理论上两个 RE.0 进程同时写同一文件 → 行交错 | 单实例是当前部署事实（service.py:42-44 自述单进程）；Writer 以进程锁文件防双写（adapter_design §5.3）；残余风险登记 |
