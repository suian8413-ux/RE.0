# BATCH005 联合审查（十项交叉检查）

**批次**：`V5-BATCH-20261107-005`
**任务**：`REVIEW-005`
**权限**：R0 只读 + R1 文档｜**本文件未触发任何代码、数据、环境变更**
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`
**审查对象**：`batch005/` 下 31 份交付（preflight 5 + agent 7 + recovery 2 + sse_g1 7 + migration 5 + quality 5）
**结论级别**：`PASS` / `CONDITIONAL` / `DIVERGENT` / `BLOCKED` / `NOT_APPLICABLE`

---

## 0. 审查方法与结论词

**方法**：不采信各线自述，逐项回到源文件行号与实测命令复核；跨线交叉点必须两侧同时取证。

**结论词定义**：

| 词 | 含义 |
|---|---|
| `PASS` | 交叉点两侧一致，且本次实测无变化 |
| `CONDITIONAL` | 设计上一致，但存在未闭合缺口／未实现，或依赖用户裁定的决策 |
| `DIVERGENT` | 两侧实际不一致（当前必然错误） |
| `BLOCKED` | 结论无法在本批次得出（缺授权/缺能力） |
| `NOT_APPLICABLE` | 检查项不适用于当前阶段 |

**严重度**：`S1` 阻塞门禁｜`S2` 阻塞下一批次｜`S3` 需在对应阶段前修复｜`S4` 记录即可

---

## 1. Adapter 与 API 契约是否一致

**结论：`CONDITIONAL`（含 1 个 S2 缺口）**

### 1.1 字段级核对

| 核对点 | A 线（A005_01/02） | B 线（B005_01/02） | 一致？ |
|---|---|---|---|
| 请求 DTO | `AdapterRequest` 12 字段 | 无（不共享 DTO） | ✅ 无冲突（分层不同） |
| 响应 DTO | `AdapterResult` 12 字段 | 无 | ✅ 无冲突 |
| 错误码取值域 | 11 个 `V5_ERROR_CODES` + 3 个建议新增（D-03） | **未引用** | ❌ **断裂** |
| `detail` 语义 | 纯文本 `k=v; k=v`（A005_06） | 纯文本，禁止 JSON 解析（B005_01 §2.2） | ✅ 一致 |
| `operation_id` 位置 | 审计三键之一（A005_06 §2） | `data` 6 字段中**无** | ⚠ 靠 `detail` 文本承载（D-14） |
| 时间格式 | `ts`（A005_06） | `ts: "2026-11-06 10:15:03"` | ✅ 一致（字符串，非 ISO8601） |

### 1.2 核心缺口 `J-01`（S2）：工具错误码无通道到达前端

- A005_01 §4 定义 10 类异常、11 个 `error_code`（`PERMISSION_DENIED` / `TOOL_EXECUTION_FAILED` / `RESULT_INVALID` / `INVALID_ARGUMENT` / `TOOL_NOT_FOUND` / `CONFIRMATION_REQUIRED` / `TIMEOUT` / `CANCELLED` / `INTERNAL_ERROR` / `TOOL_UNAVAILABLE` 等）。
- B005_01 §2.2 的 `data` 结构**只有 6 个字段**（`event_id`/`task_id`/`ts`/`event_type`/`step_id`/`status`/`detail`），**无 `error_code`、无 `retryable`**。
- B005_01 全文中 `event: error` 仅出现在 `SSE-D3` 的修法建议里，**没有定义该帧的 data schema**。

**后果**：Agent 节点捕获 `ToolError` 后只能把 step 状态置 `FAILED`，前端至此只知「失败」，**无法区分「权限拒绝」→ 该让用户确认、「产物缺失」→ 该重跑、「超时」→ 该提示等待**。这与 A005_01 §5 精心构造的 `retryable` 判定表在端到端链路上**被丢弃**。

**建议修法（契约层，零代码）**：在 `SSE-1` 增补一帧：

```json
event: error
data: {"event_id":N,"task_id":"...","ts":"...","step_id":"s2",
       "error_code":"ARTIFACT_MISSING","error_message":"...",
       "retryable":false,"operation_id":"..."}
```

`error_code` 取值域**必须**引用 A005_01 §4 全集，不得另立枚举。

### 1.3 次级缺口 `J-02`（S3）：`done` 帧无法区分成功与失败

B005_01 §2.2 现状 `event: done\ndata: {}`，同表建议「补 `status`」但未定稿。若 `done` 只是「流结束」而不带终态，前端在无 `error` 帧时无法判定任务最终是 `COMPLETED` 还是 `FAILED`。

**建议**：冻结为 `data: {"task_id":"...","status":"COMPLETED|FAILED|CANCELLED|INTERRUPTED"}`。

---

## 2. SSE 后端事件与前端消费是否一致

**结论：现状 `DIVERGENT`；契约态 `CONDITIONAL`**

### 2.1 现状（必然错误）

| 环节 | 实测 | 结果 |
|---|---|---|
| 后端输出 | `mimetype="text/event-stream"`，`yield "event: ...\ndata: ...\n\n"`（`app.py:539-569`） | SSE ✅ |
| 前端消费 | `api_client.js:67` `request('GET', ...) → resp.json()` | 用 JSON 解析 SSE 文本 → 抛错或得 `null` |
| 前端 API 面 | 全 `src/ui/v5/` Grep `EventSource` | **零命中** |
| 方法活性 | `taskEvents()` | 定义但**从未调用**（死方法） |
| 实际刷新 | `workbench.html:443` `api.task(taskId)` 轮询 | 只能算轮询，不是事件流 |

→ 结论：**后端从未被前端按 SSE 消费过**；`taskEvents()` 一旦被调用必然失败。

### 2.2 契约态映射覆盖度 `J-03`（S3）

| 项 | 数量 | 已映射 | 缺口 |
|---|---|---|---|
| B005_01 §2.3 实测事件词 | 12 | B005_02 明示映射 **3**（`task_created`/`task_started`/`step_started`） | **9 个未映射** |
| A005_06 D-15 建议新增词 | 5（`tool_call_started/finished/denied/timeout`、`recovery_conflict`） | **0** | 若 D-15 通过，缺口扩至 **14** |

**后果**：`EventSource.addEventListener(name, ...)` 对未注册的 `event:` 名**静默丢弃**（不报错）。若按现状实现前端，任务流转中 9~14 类事件全部看不见，界面表现为「开始后无进展」——比报错更难排查。

**处置**：D-15 裁定后，B005_02 映射表必须同步扩展至 12 或 17 条，且**建立「后端事件词 ⊆ 前端监听器」的自动校验**（L2 契约测试）。

### 2.3 状态词交叉（与 `B005-R04` 同一问题）

`states.js:5-18` 12 态 vs `service.py` 8 态 vs `taskstore.py` 4 态：4 个死键（`PAUSED`/`PLANNING`/`QUEUED`/`NEEDS_REVIEW`）+ 2 个缺失键（`READY`/`WAITING_FOR_INPUT`）。事件词 ≠ 状态词，中间必须有一层映射；当前该映射层**不存在**（B005_01 §? 只给表，未落地）。

---

## 3. TaskService 与 LangGraph 的状态责任是否冲突

**结论：`CONFLICT-UNRESOLVED`（S2，非「已解决」）**

### 3.1 冲突机制（可复现）

| 时序 | 动作 | 出处 |
|---|---|---|
| T0 | 任务进入 `RUNNING`，Checkpoint 写入 step 状态 | LangGraph Checkpointer |
| T1 | 进程崩溃 | — |
| T2 | 新进程启动 → `TaskService.__init__` → `_recover_stale()` 把 `RUNNING/CREATED/PLANNING` 全部标 `INTERRUPTED` | `service.py:44` |
| T3 | LangGraph 从 Checkpoint 恢复 → 认为该 step 未完成 → **重放** | `S05-R02` |
| T4 | 结果：TaskService 说「已中断」，Checkpoint 说「继续执行」 | **两权威并存** |

### 3.2 本批次做了什么 / 没做什么

- **做了**：A005_01 §0 立边界 B3「TaskService 是任务事实唯一源，Checkpoint 不取代 Plan Snapshot」；A005_03 §6 出职责边界表。
- **没做**：**未指定冲突仲裁者**。A005_09 §9 `L5` 原文承认「恢复协调层方案未定（TaskService 主导 vs 独立协调层），E4 按独立协调层假设执行」。

### 3.3 关键洞察 `J-05`（S2）

`_recover_stale()` 在 **`__init__` 中同步执行**，而 LangGraph 恢复发生在**首个请求到达时**。因此**在实现层面 TaskService 恒定先赢**——这不是设计选择，而是构造顺序的偶然。

**后果**：
1. 若 E4 按「独立协调层」假设编写测试，测的是一个**代码里不存在**的架构；
2. 若按现状测，则测的是「先到先得」的偶然行为，无法证明恢复正确性；
3. `S05-R02` 无法关闭。

**处置建议**：E4 执行前必须先由用户裁定「恢复权威归属」（并入 D-07 一起定，因为二者都关乎「谁是持久真相」）。**在此之前 E4 的结论不可信。**

---

## 4. Plan Snapshot 与 Checkpoint 是否被混为一谈

**结论：设计 `PASS`（三份文档一致）；落地 `BLOCKED`**

### 4.1 文档一致性（正面）

| 文档 | 表述 | 是否混淆 |
|---|---|---|
| A005_01 §0 B3 | 「TaskService 是任务事实唯一源，Checkpoint 不取代 Plan Snapshot」 | 否 |
| A005_03 §6 | 职责边界表分列 图/Checkpoint/TaskService/Plan Snapshot/台账/恢复协调 | 否 |
| PRE005_risk_baseline `S05-R03` | 「`plan_snapshots` 表不存在」 | 否（如实登记） |

→ **三处表述互相一致，无混淆。这是本批次文档质量较好的部分。**

### 4.2 落地为零（`S05-R03` 仍 OPEN）

- `plan_snapshots` 表**不存在**（无 DDL、无 ORM、无读写代码）。
- `executor_v5.py:106-109` `task_id=plan.plan_id` 说明 Plan 是**内存对象**，任务落库时未附带 Plan 快照。
- 因此「Plan Snapshot」目前是**纯概念**，无任何存储实体。

### 4.3 由此暴露的阻塞缺口 `J-06`（S2）：`plan_version` 无数据来源

A005_05 `CT-1` 的 binding 8 字段含 **`plan_version`（必填）**，用于「确认时校验计划未被篡改」。但：

- 无 `plan_snapshots` 表 → 无「版本号」字段；
- 无版本计算规则 → 无 `sha256(canonical_json(plan))` 之类定义；
- `plans/` 目录下 198 个 JSON 是**历史任务产物**，非当前 Plan 版本源。

**后果**：`CT-1` 协议**必填字段无法填充** → D-06（令牌校验）即使裁定通过也无法实现。

**建议**：立即冻结 `plan_version = sha256(canonical_json(plan_steps))[:12]`（确定性哈希，零存储），或裁定建 `plan_snapshots` 表（R4）。**这是 D-06 的前置，必须在同一轮裁定。**

---

## 5. 迁移矩阵是否覆盖全部旧功能

**结论：登记覆盖 `PASS`；实现覆盖 `CONDITIONAL`**

| 维度 | 数据 | 判定 |
|---|---|---|
| `LEG-*` 枚举数 | **23**（C005_01；原 20 + 3 细分：`FILE-002`/`CASE-002`/`MODEL-002`） | ✅ 全量枚举 |
| 计数一致性 | 批次 003 记 20，本表 23 → `B005-R11` 已登记 | ⚠ 需定版 |
| 实现状态 | `B005_05`：9 页中 REAL **2** / PLACEHOLDER 2 / 缺失 4 / 静态 1；17 项六态 = REAL 9 / NOT_IMPL 6 / PLACEHOLDER 1 | ⚠ 实现率 ≈ 9/23 |
| 回归用例 | `C005_05` 24 条 **全 `NOT_RUN`** | ⚠ 零验证 |
| 保护规则 | `C005_01` R1~R5 逐条复核通过 | ✅ |

**关键区分（写入结论）**：「矩阵覆盖」= 是否有条目登记；「功能迁移」= 是否在新 UI 可用。**前者 100%，后者约 9%。不得用前者冒充后者。**

`J-07`（S4）：`B005-R11` 的 20 vs 23 差异必须在矩阵冻结前定版（建议以 23 为准，原 20 编号保留），否则后续 REG 用例与 LEG 项对不上号。

---

## 6. G1 验收是否存在 Mock 冒充真实能力

**结论：`PASS`（无 Mock 数据）／`CONDITIONAL`（存在视觉冒充风险）**

### 6.1 正面事实

| 检查 | 结果 |
|---|---|
| 前端 Mock 数据量 | **0**（`B005_05` 实测，全 `src/ui/v5/` 无 mock/fixture/stub 数据集） |
| 假数据注入点 | 无 |
| 接口调用 | 均为真实 `fetch` 到真实后端 |

→ **不存在「Mock 冒充真实能力」这一项。这一点必须明确写出来，避免后续审查误伤。**

### 6.2 但存在「非 Mock 的视觉冒充」两类

| 类型 | 表现 | 防伪规则 | 状态 |
|---|---|---|---|
| 深青色块像 3D 视口 | `workbench.html:194`「待接入」占位用 `#0f3d33→#1e4a34` 渐变，与 `viewer.html` 视口**同色**，截图极像已加载 | 三证缺一判 FAIL（Console 有 Three.js 初始化 / Network 有 `.glb` 200 / 交互后画面变化）——`B005_06 §3.1` | 规则已立，**未执行** |
| 轮询像实时 | `workbench.html:443` 轮询 3s，界面「看起来在动」 | Network 面板必须出现 `text/event-stream` 才算 #8 通过——`B005_06 §3.2` | 规则已立，**未执行** |

### 6.3 结论

「无 Mock」成立；「无冒充」**靠规则约束、未靠验收证据**。因此 **G1 不可宣称通过**，且当前连「具备验收条件」都不成立（P0-1~P0-4 未满足）。

---

## 7. 测试是否真正隔离

**结论：`ISOLATED-BY-LUCK`（S2）**

### 7.1 本轮新增实测（D005_02 之外）

```bash
$ grep -rn "ChatStore(" tests/ src/ --include=*.py
src/agent/context/store.py:382:class ChatStore(_BaseStore):
src/server/v5_agent_api.py:42:        _v5_state["chats"] = ChatStore(root)
```

**`tests/` 内 `ChatStore(` 零命中** → 当前 36 个测试中**没有任何一个**触发 `ChatStore.__init__` 的 `executescript`（`store.py:402-406`）。

结合 D005_02 已核实的「2 个测试构造 `TaskService`，均用 `TemporaryDirectory`」：

| 危险构造点 | 测试内出现次数 | 隔离方式 | 风险 |
|---|---|---|---|
| `TaskService(...)` | 2（`test_v431_recovery.py:92`、`test_v431_execution.py:167`） | `TemporaryDirectory` | ✅ 无 |
| `ChatStore(...)` | **0** | — | ✅ 无 |
| `PROJECT_ROOT` 推导 | 0（未 import `v5_agent_api`） | — | ✅ 无 |

### 7.2 但这是「运气」不是「机制」

| 缺失 | 后果 |
|---|---|
| 无 `conftest.py` | 无 autouse fixture 可强制重定向 root |
| 无 `pytest.ini`/`pyproject.toml` 配置 | 无 `--rootdir`、无 marker 约束 |
| 无 `assert_isolated()` 实现 | 三闸门只有骨架（D005_02 §?） |
| 无生产路径黑名单断言 | 新写测试可直接 `TaskService()` 默认参数 |

`J-08`（S2）：**下一个人写测试时若写 `TaskService(PROJECT_ROOT)`，无需任何恶意就会写生产库。** 这不是理论风险——`P0-R1` 已于 2026-11-06 17:52:17 真实发生过一次。

**处置**：`conftest.py` + autouse 路径断言必须作为 **L1 测试体系的第一行代码**，先于任何新测试。

### 7.3 另一发现 `J-09`（S4）：路径描述订正

受保护文件 `teeth_viewer_web.html` 实际路径为 **`src/ui/teeth_viewer_web.html`**（本轮 `find` 实测），此前部分文档写作 `src/ui/v5/pages/teeth_viewer_web.html`。哈希 `c223d521f649` 一致，仅路径描述需统一，避免后续校验脚本找不到文件。

---

## 8. 生产文件保护是否完整

**结论：`PASS`（零变化）**

### 8.1 四文件 + plans 实测（本轮，2026-11-07）

| 文件 | 大小 | SHA256 前 12 | 登记值 | 判定 |
|---|---|---|---|---|
| `output/agent/tasks.jsonl` | 48,167 B | `38ea250927a5` | `38ea250927a5` | ✅ |
| `output/agent/agent_context.db` | 503,808 B | `46805f36c421` | `46805f36c421` | ✅ |
| `src/ui/teeth_viewer_web.html` | 170,454 B | `c223d521f649` | `c223d521f649` | ✅ |
| `src/inference/predictor.py` | 97,803 B | `f8d6fd2997c1` | `f8d6fd2997c1` | ✅ |
| `output/agent/plans/` 文件数 | **198** | — | 198 | ✅ |

### 8.2 环境侧

| 检查 | 结果 |
|---|---|
| `git status -- src/` | **空**（零代码改动） |
| `HEAD` | `83c28979…`（与 PRE-005 一致，未提交、未合并） |
| worktree 数 | **4**（无新增；`D:\RE.0_v5_g1`、`D:\RE.0_v5_fault_injection` 均**不存在**） |
| 端口 8000/8021/8031 | **无 LISTENING**（未启动服务） |
| 新增 venv | 无 |
| `pip install` | 未执行 |
| `fi_data/`（E1-E4 产物） | 不存在（未执行异常注入） |

### 8.3 既有变更归属说明

`git status` 显示 `M docs/notes/v43_flask.log` —— 该修改在 **PRE-005 已登记**（`PRE005_environment_report.md`），属批次 003 遗留的运行日志追加，**非本批次引入**。本批次全部新增文件均落在 `research/agent_upgrade_v5/batch005/`（31 份）与 `.workbuddy/memory/`（工作日志），属 R1 授权范围。

---

## 9. 四条工作线是否存在共享文件冲突

**结论：`PASS`（无文件冲突）／`CONDITIONAL`（2 处语义交叉）**

### 9.1 文件层面：零冲突

| 线 | 目录 | 文件数 | 是否写过他人文件 |
|---|---|---|---|
| A（Agent） | `01_agent_line/` + `02_recovery/` | 9 | 否 |
| B（SSE/G1） | `03_sse_g1/` | 7 | 否 |
| C（迁移） | `04_migration/` | 5 | 否 |
| D（质量） | `05_quality/` | 5 | 否 |
| 集成 | `00_preflight/`、`06_joint_review/` | 5 + 4 | 否 |

全部为**新增 Markdown**，分目录隔离，无同名文件、无并发写。

### 9.2 语义交叉 `J-10`（S3）：D 编号跨线分段

| 线 | 编号区间 | 数量 |
|---|---|---|
| A 线（A005_07） | `D-01` ~ `D-15` | 15 |
| B 线（B005_01） | `D-16` ~ `D-18` | 3（认证方案 / `SSE-D1` 修法 / `SSE-D2` 修法） |
| **合计** | — | **18** |

**风险**：A005_07 标题写「需要用户裁定的决策（15 项）」，若用户只读该文件会**漏掉 B 线的 3 项**（其中 D-16 认证方案是架构级约束）。编号本身不重复（分段使用），但**汇总口径必须统一**。

→ 处置：最终报告 `BATCH005_final_report.md` 统一列 **18 项**，并注明 A005_07 的 15 项是子集。

### 9.3 语义交叉 `J-03`（已在 §2.2 登记）

A005_06 的**事件词**（12+5）与 B005_02 的**状态词**（12 态）是两套正交体系，但前端必须在同一处消费。当前两线各自成文，中间映射层未落地。

---

## 10. 是否存在未经授权的代码、数据或环境操作

**结论：`PASS`**

| 授权边界 | 实测 | 判定 |
|---|---|---|
| R3（主仓业务代码） | `git status -- src/` 空；`HEAD` 未变 | ✅ 未越界 |
| R4（生产数据） | 四文件哈希 + plans 198 全一致 | ✅ 未越界 |
| R2（隔离测试执行） | 无 `fi_data/`、无新 worktree、无 `fault_injection/` 目录 | ✅ 未执行 |
| 环境（依赖安装） | 无新 venv、无 `pip install` 记录 | ✅ 未执行 |
| 服务启动 | 端口 8000/8021/8031 全空 | ✅ 未启动 |
| 受保护文件 | `predictor.py`、`teeth_viewer_web.html` 哈希一致 | ✅ 未改 |
| 旧前端删除 | 未删除任何文件 | ✅ 未越界 |
| 阶段门禁 | G1/G2/G3 未宣称通过 | ✅ 未越界 |

**唯一的写入**：`research/agent_upgrade_v5/batch005/`（31 份 + 本目录 4 份）与 `.workbuddy/memory/2026-11-07.md`。二者均属 R1「文档台账」授权范围。

---

## 11. 交叉发现汇总（J 系列）

| ID | 发现 | 严重度 | 归属检查项 | 升级为风险 |
|---|---|---|---|---|
| `J-01` | SSE 缺 `event: error` 帧 data schema → 14 个 `error_code` 无通道到前端 | **S2** | §1 | `B005-R17` |
| `J-02` | `done` 帧 `data:{}` 无法区分成功/失败终态 | S3 | §1 | `B005-R18` |
| `J-03` | 前端事件映射仅覆盖 3/12（D-15 后 3/17）；未注册事件被静默丢弃 | **S2** | §2 / §9 | `B005-R19` |
| `J-04` | 状态词 4 死键 + 2 缺失键 + 无映射层 | S3 | §2 | 已登记 `B005-R04` |
| `J-05` | `_recover_stale()` 在 `__init__` 同步执行 → 恢复权威「先到先得」，非设计选择 | **S2** | §3 | `B005-R20` |
| `J-06` | `plan_version` 为 `CT-1` 必填字段但**无数据来源**（无 snapshot 表、无哈希规则） | **S2** | §4 | `B005-R21` |
| `J-07` | 迁移矩阵计数 20 vs 23 未定版 | S4 | §5 | 已登记 `B005-R11` |
| `J-08` | 无 `conftest.py`/`pytest` 配置 → 隔离靠自觉，非机制 | **S2** | §7 | `B005-R22` |
| `J-09` | 受保护文件路径描述有误（`src/ui/v5/pages/` → 实为 `src/ui/`） | S4 | §7 | 订正项（不升级） |
| `J-10` | D 编号跨线分段（A 15 + B 3），汇总口径需统一 | S3 | §9 | 流程项（不升级） |

**S2 级共 6 项**（`J-01`/`J-03`/`J-05`/`J-06`/`J-08` + `J-04` 的映射层部分）。

---

## 12. 十项检查结论表

| # | 检查项 | 结论 | 关键问题 |
|---|---|---|---|
| 1 | Adapter 与 API 契约一致 | `CONDITIONAL` | `J-01` 错误码断裂（S2）、`J-02` done 帧（S3） |
| 2 | SSE 前后端一致 | 现状 `DIVERGENT` / 契约 `CONDITIONAL` | `J-03` 映射仅 3/12（S2）、`J-04` 状态词 |
| 3 | TaskService vs LangGraph 状态责任 | `CONFLICT-UNRESOLVED` | `J-05` 恢复权威先到先得（S2） |
| 4 | Plan Snapshot vs Checkpoint | 设计 `PASS` / 落地 `BLOCKED` | `J-06` `plan_version` 无来源（S2） |
| 5 | 迁移矩阵覆盖度 | 登记 `PASS` / 实现 `CONDITIONAL` | `J-07` 计数未定版 |
| 6 | G1 是否 Mock 冒充 | `PASS`（零 Mock）/ `CONDITIONAL`（视觉冒充） | 三证规则已立未执行 |
| 7 | 测试是否真隔离 | `ISOLATED-BY-LUCK` | `J-08` 无强制隔离机制（S2）、`J-09` 路径订正 |
| 8 | 生产文件保护 | **`PASS`** | 四文件 + plans 198 全一致 |
| 9 | 四线共享文件冲突 | `PASS`（文件）/ `CONDITIONAL`（语义） | `J-10` D 编号汇总、`J-03` |
| 10 | 未授权操作 | **`PASS`** | 全部边界内 |

**总体：矩阵层面无越界、无污染、无 Mock；但存在 6 个 S2 级契约/机制缺口，全部为「设计已写、落地为零」型，不得因文档完成而视为已解决。**

---

## 13. 联合审查结论

| 项 | 结论 |
|---|---|
| 本批次是否可宣告完成 | **可以「文档阶段完成」，不可宣告「能力达成」** |
| 是否存在越权操作 | **否**（十项检查中第 8、10 项 `PASS`） |
| 是否存在伪造通过 | **否**（31 份交付中全部用例 `NOT_RUN`，无一条宣称 PASS） |
| 是否可进入 Batch 006 | **需用户裁定 18 项决策 + 批准 R2/G1 授权后方可** |
| 最大单项风险 | `J-05`（恢复权威未定）→ 使 E4 结论不可信；`J-06`（`plan_version` 无来源）→ 使确认协议不可实现 |

**审查人立场声明**：本审查**不构成验收**。所有 `PASS` 仅指「本次实测未发现变化/越界」，不代表功能可用、不代表门禁通过。G1/G2/G3 状态维持 `NOT_STARTED` / `NOT_PASSED`。
