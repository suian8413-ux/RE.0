# A005R-01 恢复权威归属分析

**批次**：`V5-BATCH-20261107-005R`｜**任务**：A005R-01
**权限**：R0 只读 + R1 文档｜**本文件未执行任何代码、未进入任何隔离环境**
**目标**：消除 E4 对「不存在的架构」的依赖，给出可裁定的两种恢复语义
**对应问题**：Batch005 联合审查 `J-05`（恢复权威「先到先得」）、`B005-R20`、`S05-R02`
**状态**：`READY_FOR_USER_REVIEW`

---

## 1. 只读核对结果（含行号）

### 1.1 实际调用顺序（从进程启动到可服务）

| 序 | 动作 | 代码位置 | 是否同步 | 写入 |
|---|---|---|---|---|
| ① | `import src.server.app` → `app = Flask(...)` | `app.py:49` | 模块级 | 否 |
| ② | `register_v5_blueprint(app, _get_task_service)` | `app.py:112` | 模块级 | 否（仅设 `_v5_state["root_dir"]`） |
| ③ | `create_app()` → `makedirs(OUTPUT_DIR)` | `app.py:1315-1318` | 调用时 | **建目录**（不建 DB） |
| ④ | `app.run(...)` 开始监听 | `run.py:200` / `app.py:1339` | 阻塞 | 否 |
| ⑤ | 首个 HTTP 请求到达 V5 路由 | `v5_agent_api.py:88-89` | 请求时 | 否 |
| ⑥ | `_get_task_service()` 首次调用 → `TaskService(root, registry)` | `v5_agent_api.py:35` / `app.py:108-110` | **lazy** | **是** |
| ⑦ | `TaskService.__init__` → `store.py:86` `mkdir` + `store.py:110` `executescript(_SCHEMA)` | `store.py:83-110` | **构造即执行** | **建表** |
| ⑧ | `TaskService.__init__` → `_recover_stale()` | `service.py:44` | **构造即执行** | **改任务状态** |
| ⑨ | `_get_chats()` 首次调用 → `ChatStore(root)` → `executescript(_CHAT_SCHEMA)` | `store.py:402-406` | **lazy** | **建表** |
| ⑩ | LangGraph 图恢复（若走 V5 执行链） | 阶段 0.5 侧，主仓未接入 | 请求时 | 是 |

**关键结论 1**：`TaskService` 与 `ChatStore` **都是 lazy 构造**，`import app` 本身不写数据库。这是好消息——但它同时意味着「**隔离是否生效取决于首个请求**」，而不是「启动时」。

**关键结论 2**：`_recover_stale()` 在 `TaskService.__init__` 内同步执行（`service.py:44`），而 `TaskService` 在**首个请求**时构造。因此恢复动作发生在：

```
首个请求 → 构造 TaskService → ① mkdir + executescript → ② _recover_stale() → ③ 处理该请求
```

**在 ③ 之前，LangGraph 尚未参与**。若未来 V5 执行链接入，图恢复只能在 ③ 之后发生 → **TaskService 的 `_recover_stale()` 恒定先执行**。

### 1.2 四个层的实际职责（读码确认，非文档推断）

| 层 | 实际承担 | 代码证据 | 是否持久 |
|---|---|---|---|
| **TaskService** | 任务状态机（8 态）、`task_events` 事件流、`plans/` 快照文件名、`tasks.jsonl` 追加 | `service.py:44`、`store.py:65-74`、`taskstore.py:27`、`planner.py:396` | 是（SQLite + JSONL + 文件） |
| **LangGraph** | 图的执行位置（`step_id` 级）、节点重放 | 阶段 0.5 侧 `workflow.py`；主仓未接入 | 是（Checkpoint） |
| **Checkpoint** | 图状态序列化（`thread_id` → 状态） | 阶段 0.5 `SqliteSaver` | 是（独立 SQLite） |
| **幂等台账** | `operation_id` 是否执行过 | **主仓不存在**（`A005_03 §3`）；E1-E4 拟新建 | 拟建（独立 SQLite） |

### 1.3 `_recover_stale()` 的实际判定条件（**本节的第一次版本有误，已按实读代码修正**）

初稿曾写成「无条件把 RUNNING/CREATED/PLANNING 全标 INTERRUPTED」。**实读 `service.py:46-89` 后发现逻辑更精细**，必须按真实实现描述：

```python
def _recover_stale(self, minutes: int = 30) -> None:
    cutoff = now - 30min
    for task in self.tasks.list(limit=500):
        # ① 状态过滤
        if status not in ("RUNNING", "CREATED", "PLANNING"): continue
        # ② 本进程任务跳过
        if task.worker_id == self.worker_id: continue
        # ③ 旧库（worker_id 空）且 30 分钟内更新过 → 跳过
        if not worker and task.updated_at >= cutoff: continue
        # ④ 看产物
        artifact = self._artifact_state(task)     # manifest_ok / exists / 无产物
        # ⑤ 三选一 detail 文案
        # ⑥ plan 内 status=="running" 的 step → "interrupted"
        # ⑦ plan.status = "interrupted"
        # ⑧ tasks.update(status="INTERRUPTED", plan=..., error=detail)
        # ⑨ add_event("task_interrupted", detail=json(artifact))
```

**真实判定条件（四层）**：

| # | 条件 | 作用 |
|---|---|---|
| ① | `status ∈ {RUNNING, CREATED, PLANNING}` | 状态白名单 |
| ② | `worker_id != self.worker_id` | **进程归属判定**——本进程创建的任务不动 |
| ③ | `worker_id` 为空 且 `updated_at < now-30min` | **旧库宽限期**——刚更新的不动 |
| ④ | `_artifact_state(task)` | **产物感知**——决定错误文案，不决定是否恢复 |

**`worker_id` 的产生**：`service.py:43` `worker_id = f"worker_{uuid4().hex[:12]}"`，**每次进程启动都不同**；`create_task` 写入当前 `worker_id`（`service.py:444`）；`update_task_plan` 亦写（`:146`）。

**关键结论 3（修正版）**：`_recover_stale()` 是**「单侧 + 进程归属 + 产物感知」的终态化**，不是「无条件清理」：

- ✅ 它**已做**「有无完整产物」的判断（`_artifact_state` 返回 `manifest_ok`/`exists`），并据此给出不同文案；
- ✅ 它**已做**「进程归属」判断（`worker_id`），避免误伤本进程任务；
- ❌ 它**不读** Checkpoint（TaskService 不认识该层）；
- ❌ 它**不读**幂等台账（台账尚不存在）；
- ❌ 它**不决定「是否续跑」**——无论产物是否完整，最终状态都是 `INTERRUPTED`，只是文案不同。

**这个修正对 J-05 的结论是加强而非削弱**：现有实现已经具备「产物感知」和「进程归属」两块，方案 A 所需的新增能力只是第三块——「是否允许续跑的判定出口」。而方案 B 需要的三方对账，其中两方（Checkpoint、台账）当前完全未被触及。

---

## 2. 两种恢复策略

### 方案 A：TaskService 主导

**语义**：TaskService 的业务状态是**唯一恢复判据**。LangGraph 在恢复前必须先读业务状态，再决定继续或重放。

```
崩溃 → 重启 → TaskService.__init__ → _recover_stale()
                                      ↓
                            任务 = INTERRUPTED
                                      ↓
            图恢复请求到达 → 先查 TaskService.is_resumable(task_id)
                                      ↓
              ┌───────────────────────┴───────────────────────┐
        允许恢复（≤N 次）                              拒绝恢复
              ↓                                              ↓
    读 Checkpoint → 重放 step                    直接返回 INTERRUPTED
```

| 维度 | 评估 |
|---|---|
| **实施复杂度** | **低**。`_recover_stale()` 已存在，只需增加「可恢复判定」出口 + 图侧增加一次查询 |
| **对当前代码改动范围** | `service.py`（新增方法，不改 `_recover_stale` 语义）+ Adapter 侧读状态。**不改 Checkpoint、不改恢复顺序** |
| **一致性风险** | **中**。TaskService 一旦标 `INTERRUPTED` 即为终局，无法表达「可续跑」；需新增 `resume_count` / `resume_token` 字段 |
| **重复执行风险** | **可控**。因为 TaskService 先落终态，图重放被显式门禁拦截；但**若拦截逻辑写错就是全局重跑** |
| **状态冲突风险** | 低。只有一个权威 |
| **测试可行性** | **高**。E4 可精确断言：「TaskService 标 INTERRUPTED 后，图恢复请求必须被拒绝」 |
| **是否需 DDL** | 需加 1~2 列（`resume_count`、`resume_token`）或新表 → **R4** |
| **与用户已定方向的一致性** | 与 F-11「TaskService 是任务事实唯一源」**完全一致** |

### 方案 B：独立恢复协调层

**语义**：新增一个协调器，同时读 TaskService、Checkpoint、幂等台账，三方对账后决定动作。

```
崩溃 → 重启 → 协调器启动
                ↓
      ┌─────────┼─────────┐
   读 DB      读 CP      读 台账
      └─────────┼─────────┘
                ↓
         三方对账（9 种组合）
                ↓
      CONTINUE / ROLLBACK / ABORT / REPAIR
```

| 维度 | 评估 |
|---|---|
| **实施复杂度** | **高**。需定义 3 源 × 3 态 = 9 种组合的决策矩阵，且每种的「修复」动作都需实现 |
| **对当前代码改动范围** | **大**。新增模块 + 修改 `TaskService.__init__`（移除或延后 `_recover_stale`）+ 修改图入口 |
| **一致性风险** | **低（若实现正确）**，但**实现正确的概率低**——9 种组合中至少 3 种（CP 有/DB 无、DB 有/CP 无、台账有/DB 无）需要业务判断，非机械规则 |
| **重复执行风险** | 最低（台账参与判定） |
| **状态冲突风险** | 最低 |
| **测试可行性** | **低**。E4 需构造 3 源不一致的 9 种组合，且每种的期望动作都需先被业务确认 |
| **是否需 DDL** | 需台账表 + 可能需 CP 元数据表 → **R4** |
| **与当前代码的关系** | **当前完全没有这个层**。Batch005 的 `A005_09 §9 L5` 承认「E4 按独立协调层假设执行」——即**测试假设了不存在的架构** |

---

## 3. 对比矩阵

| 判据 | 方案 A | 方案 B | 优势方 |
|---|---|---|---|
| 与 F-11 边界一致性 | 完全一致 | 引入第三权威，需重新定义边界 | **A** |
| 改动代码行数（估算） | ~60 行（新增方法 + 一列） | ~400 行（新模块 + 9 组合 + 改 `__init__`） | **A** |
| 可测试性 | 单点断言 | 需 9 组夹具 | **A** |
| 防重复执行 | 依赖门禁正确 | 台账直接参与 | **B** |
| 表达「可续跑」能力 | 弱（需加字段） | 强 | **B** |
| 与 E1-E4 现有设计的吻合度 | E1/E2/E3a/E3b 均适用 | E4 需重写 | **A** |
| 不能确定的业务规则数量 | 1（续跑上限） | 3+（9 组合中 3 种需业务判断） | **A** |

---

## 4. 推荐方案：A（TaskService 主导）

**理由（三条）**：

1. **它已经存在**。`_recover_stale()` 就是方案 A 的雏形，只是缺「可恢复判定」出口。方案 B 需要从零建一个层，而这个层一旦建错，故障模式比现在更隐蔽（多源对账错误比单源错误更难复现）。

2. **它可被 E4 精确验证**。方案 A 的 E4 断言是一句话：「TaskService 标 `INTERRUPTED` 后，图恢复必须被拒绝」。方案 B 的 E4 需要 9 组夹具，且其中 3 组的「正确动作」尚无业务定义——**测试会变成「验证我们的猜测」**。

3. **它符合用户已冻结的边界**。F-11 明确「TaskService 是任务事实唯一源」。方案 B 让 Checkpoint 和台账也成为「事实源」，与 F-11 冲突。

**但方案 A 有三个必须同时解决的问题（否则推荐不成立）**：

| # | 问题 | 处置 |
|---|---|---|
| A-1 | `_recover_stale()` 无条件把 `RUNNING` 标 `INTERRUPTED`，**无法区分「可续跑」与「真孤儿」** | 新增 `resume_count` 列（默认 0），`_recover_stale` 改为：`resume_count < N` → `INTERRUPTED_RESUMABLE`，否则 `INTERRUPTED`。**新增状态词需 D-15 一并裁定** |
| A-2 | 图侧「恢复前先查 TaskService」需要一次跨层调用，当前无此入口 | Adapter 增加 `query_task_state(task_id)` 只读方法（不改执行链） |
| A-3 | 若 TaskService 未构造（懒加载），图先跑起来就绕过了门禁 | 图入口**强制**先 `_get_task_service()`。这是**顺序约束**，需在 Adapter 契约中写死 |
| **A-4** | **Checkpoint 已存在、但 TaskService 判定 `INTERRUPTED` 时，Checkpoint 数据如何处置未定义** | 建议：**保留不删**，并在 `thread_id` 元数据上标 `abandoned=true`。理由：① 删除会丢失事后分析能力；② 保留不构成风险，因为门禁已拦截重放；③ 若将来改判为可续跑，数据仍在。**禁止**在同一 `thread_id` 上继续写（会造成新旧状态混叠） |

#### A-4 的三种候选处置

| 处置 | 优点 | 缺点 | 建议 |
|---|---|---|---|
| **保留 + 标 `abandoned`** | 不丢证据；可事后分析；可改判 | 磁盘累积 | **推荐** |
| 删除该 `thread_id` 的 Checkpoint | 干净 | **销毁唯一现场**；无法复盘 | 否决 |
| 保留但不标记 | 简单 | 后续可能被误当活跃 thread 恢复 | 否决（缺少隔离标记） |

---

## 5. 该推荐方案的证据边界（不夸大）

| 本文件能证明 | 本文件不能证明 |
|---|---|
| `_recover_stale()` 在 `__init__` 同步执行（行号） | 方案 A 落地后是否真的防住重复执行 |
| TaskService 与 Checkpoint 互不知晓 | `resume_count` 上限取多少合适 |
| 当前无恢复协调层 | 真实崩溃下三方状态的实际分布 |
| 方案 A 改动量小 | 方案 A 不会引入新的状态词混乱 |

**最后一项尤其重要**：方案 A-1 新增 `INTERRUPTED_RESUMABLE` 会**加剧 `B005-R04`（状态词已 4 套）**。若用户不希望新增状态词，方案 A 需退化为「用 `resume_count` + 独立字段表达，不改 status 枚举」——这会让前端无法直接展示「可续跑」。**这是真实的取舍，不由本文件代决。**

---

## 6. 与 J-05 的关系（本文件不代裁）

| 项 | 状态 |
|---|---|
| `J-05` 是否已裁定 | **否** |
| 本文件是否构成裁定 | **否**（仅提供两方案对比与推荐） |
| E4 当前可用性 | **不可用**。在 `J-05` 裁定前，E4 无论按 A 还是按 B 写，测的都是「我们假设的架构」 |
| 建议 | 将 `J-05` 与 `D-07`（`graph_thread_id` 持久化）**同批裁定**——二者共同决定「谁是持久真相」 |

---

## 7. 供裁定

| ID | 决策 | 本文件建议 |
|---|---|---|
| `J-05` | 恢复权威归属：方案 A（TaskService 主导）/ 方案 B（独立协调层） | **方案 A** |
| `J-05-a` | 若选 A：是否新增 `INTERRUPTED_RESUMABLE` 状态词 | 建议**不新增**，改用 `resume_count` 字段 + 前端按 `resume_count>0 && status=INTERRUPTED` 推导展示 |
| `J-05-b` | 若选 A：续跑上限 N | 建议 **1**（同一任务只允许自动续跑一次，二次崩溃转人工） |
| `J-05-c` | 是否接受「图入口必须先构造 TaskService」这一顺序约束 | 建议**接受**，写入 Adapter 契约 |

**状态：`READY_FOR_USER_REVIEW`。未裁定前 E4 不得执行。**
