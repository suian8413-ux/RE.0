# Batch006 前置核查报告

**批次**：`V5-BATCH-20261107-006`
**权限**：**R0 只读 + R1 文档**｜**R2 / R3 / R4 一次未用**
**核查时间**：2026-11-07（GMT+8）
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`

---

## 1. 环境基线（实测）

| 项 | 值 | 与基线比对 |
|---|---|---|
| `HEAD` | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` | ✅ 一致 |
| 分支 | `main` | ✅ |
| `git status -- src/` | **空** | ✅ 零改动 |
| worktree 数 | **4** | ✅ 未新增 |
| 端口 8000/8021/8031 | **全部无监听** | ✅ |
| 新目录 `RE.0_v5_g1` / `RE.0_v5_fault_injection` | **不存在** | ✅ 未创建 |

### 1.1 生产四文件

| 文件 | SHA256 前缀 | 大小 | 状态 |
|---|---|---|---|
| `output/agent/tasks.jsonl` | `38ea250927a5` | 48,167 B | ✅ |
| `output/agent/agent_context.db` | `46805f36c421` | 503,808 B | ✅ |
| `src/ui/teeth_viewer_web.html` | `c223d521f649` | 170,454 B | ✅ |
| `src/inference/predictor.py` | `f8d6fd2997c1` | 97,803 B | ✅ |
| `output/agent/plans/` | — | **198 个文件** | ✅ |

**全部与 Batch005 登记值一致。本批次未发生任何生产写入。**

---

## 2. 交付物盘点

| 批次 | 份数 | 目录 |
|---|---|---|
| Batch005 | 35 | `batch005/`（7 个子目录） |
| Batch005R | **16** | `batch005R/`（4 个子目录） |
| **Batch006 本轮** | **11** | `batch006/`（待最终统计） |

### 2.1 Batch005R 修订情况

本轮对 `batch005R/04_review/` 的 3 份文件做了统计勘误（见 `07_acceptance/review_stats_correction.md`）：

| 文件 | 修订内容 |
|---|---|
| `D005R_01` | 表头 10→**15** 项，中 6→**7**，低 4→**3**，待修正 4→**6** |
| `D005R_02` | 表头 10→**11** 项，高 3→**2**，待修正 4→**6**，记录 3→**2** |
| `D005R_03` | §6.1 中 6→**7**，低 4→**3** |
| `batch005R_task_board` | 待修正 11→**12** 项，补入 `R2-J-13` |

**修订后三处口径全部自洽**（`5+7+3=15`、`8+6+1=15`、`2+6+3=11`、`3+6+2=11`）。

---

## 3. 生产数据库只读实测

> **方法**：`sqlite3.connect('file:...?mode=ro', uri=True)`。**只读连接，零写入。** 生产库哈希在查询前后未变（§1.1 已核）。

### 3.1 任务状态分布（38 条任务）

| `tasks.status` | 条数 | 占比 |
|---|---|---|
| `COMPLETED` | 20 | 52.6% |
| **`WAITING_FOR_CONFIRMATION`** | **12** | **31.6%** |
| `INTERRUPTED` | 3 | 7.9% |
| `FAILED` | 3 | 7.9% |

**只有 4 个状态值。** 其中 31.6% 的任务处于一个**前端不认识的词**上（见 §5.1）。

### 3.2 事件类型分布（454 条）

| `event_type` | 条数 |
|---|---|
| `step_started` | 135 |
| `step_succeeded` | 93 |
| `task_started` | 60 |
| `task_finished` | 58 |
| `task_created` | 38 |
| `step_needs_confirmation` | 36 |
| `task_confirmed` | 24 |
| `task_interrupted` | 3 |
| `step_skipped` | 3 |
| `step_failed` | 2 |
| `task_failed` | 1 |
| `diagnostic_write` | 1 |

**12 个事件词。无 `task_cancelled`** —— 代码里有 `CANCELLED` 状态，但没有任何事件词对应它。

### 3.3 `status` 列：两套词汇混存

| 值 | 条数 | 词汇系 |
|---|---|---|
| `running` | 135 | **step**（小写） |
| `succeeded` | 93 | step |
| `RUNNING` | 60 | **task**（大写） |
| `CREATED` | 38 | task |
| `needs_confirmation` | 36 | step |
| `WAITING_FOR_CONFIRMATION` | 36 | task |
| `COMPLETED` | 20 | task |
| `skipped` | 3 | step |
| `INTERRUPTED` | 3 | task |
| `FAILED` | 3 | task |
| `failed` | 2 | step |

**同一列承载两种语义，只靠大小写区分。** 任何按 `status` 列判断的逻辑都必须同时看 `event_type` 前缀。

### 3.4 事件重复：`task_started` 的实证

| 指标 | 值 |
|---|---|
| `task_started` 总条数 | **60** |
| 有 `task_started` 的任务数 | **38** |
| 每任务最多 `task_started` 次数 | **2**（Top5 均为 2） |

**结论：22 个任务被记录了 2 次 `task_started`。**

这是 `B005-R03`（幂等 I3 窗口）在生产数据里的**实证**——不是理论推演。虽然无法从事件表反推是"重复执行"还是"重复记录"，但**至少说明状态推进流程存在重入**。

> **诚实边界**：本报告**不能**断言这 22 次是"handler 被重复执行"。可能只是事件被重复写入而 handler 只跑一次。区分二者需要 `handler_calls` 级别的证据，生产库没有。**这一点必须保留为 `UNKNOWN`。**

### 3.5 单任务事件数（`SSE-D1` 影响面）

| 排名 | 事件数 |
|---|---|
| 1~8 名 | 均为 **16** |

**最大 16 条，远低于 `LIMIT 300`。**

**结论：`SSE-D1`（截断）当前尚未触发。** 它是**潜在缺陷**，不是已发生故障。等级：**P2**。

**但**：一个真实分割任务的 step 数若增加到 20+，每 step 产生 5~6 条事件，300 的上限在**单任务 50~60 步**时会被突破。这不是当前风险，是**扩容风险**。

### 3.6 任务时间跨度（`SSE-D2` 影响面）

| 排名 | 时间跨度 | 任务 |
|---|---|---|
| 1 | **193.8 分钟** | `task_20261105_090106_77b9fa9e` |
| 2 | **12.7 分钟** | `task_20261105_131622_ae479e1b` |
| 3 | 5.5 分钟 | `task_20261105_122356_41f9e3d2` |
| 4 | 1.7 分钟 | `task_20261105_123815_61ede371` |
| 5 | 1.1 分钟 | `task_20261105_084826_c88066de` |

| 指标 | 值 |
|---|---|
| > 10 分钟的任务 | **2** |
| > 1 分钟的任务 | **5** |

**`SSE-D2`（600s 硬超时）的条件已满足**：第 2 名任务跨度 762s > 600s，第 1 名 11,628s。

**但需注明**：时间跨度 = 首末事件的 `ts` 差，可能包含**长时间挂起**（等待用户确认），不等于连续执行时长。第 1 名 193.8 分钟极可能是一个挂起任务。

**结论**：`SSE-D2` 是 **P1**——条件已满足，一旦接入 SSE 订阅就会断流。但当前**前端从未使用 SSE**，故无实际故障记录（因为该功能从未工作过，见 `sse_contract.md` §1.1）。

---

## 4. SSE 缺陷的实际影响面（汇总）

| 缺陷 | 条件是否满足 | 是否有实际故障 | 等级 | 依据 |
|---|---|---|---|---|
| `SSE-D1`（LIMIT 300 截断） | ❌ 最大 16 事件 | 无 | **P2**（潜在） | §3.5 |
| `SSE-D2`（600s 硬超时） | ✅ 2 个任务 > 10 min | 无（前端未接入） | **P1** | §3.6 |
| `SSE-D3`（404 返 JSON） | ✅ 代码即判 | 无（前端未接入） | **P2** | 代码 |
| `id:` 帧缺失 | ✅ 代码即判 | 无 | **P0**（阻断断线续传） | 代码 |
| `last = 0` 重放 | ✅ 代码即判 | 无 | **P0**（状态回退） | 代码 |

**这五个缺陷的共同点：它们全部被"前端从来没有真正用过 SSE"掩盖了。** 一旦 A 线接通前端，五个会同时暴露。

---

## 5. 本轮新发现的缺陷

### 5.1 `B006-R01`：`WAITING_FOR_CONFIRMATION` vs `WAITING_CONFIRMATION`（P1）

| 位置 | 词 |
|---|---|
| `service.py:24,160,296` | `WAITING_FOR_CONFIRMATION` |
| `agent_core.py:162` | `WAITING_FOR_CONFIRMATION` |
| `app.py:661` | `WAITING_FOR_CONFIRMATION` |
| **生产库实际** | **`WAITING_FOR_CONFIRMATION`** |
| **`v5_agent_api.py:204`** | **`WAITING_CONFIRMATION`** |
| **`states.js:9`** | **`WAITING_CONFIRMATION`** |

**影响面：12 个任务（占 31.6%）在 v5 工作台中无法渲染状态、无确认/拒绝按钮。**

这是**当前就存在的功能性缺陷**，不需要任何新代码触发。等级 **P1**。

### 5.2 `B006-R02`：`task_events.ts` 无时区（P3）

`now_text()` 格式 `%Y-%m-%d %H:%M:%S`，无时区。角色事件需补 `+08:00`。同机部署无风险，跨时区会错。等级 **P3**。

### 5.3 `B006-R03`：`operation_id` 双源（P2）

`Ids.operation_id` 与 `ToolCallRequest.operation_id` 重复。若两处不一致，幂等台账与图状态恢复会错配 → 重复执行。等级 **P2**。

---

## 6. 本批次权限使用情况

| 权限 | 申请 | 实际使用 | 说明 |
|---|---|---|---|
| R0 只读 | ✅ | ✅ 大量使用 | 源码、文档、生产库只读查询 |
| R1 文档 | ✅ | ✅ | 11 份交付 + 4 份勘误 |
| **R2 隔离测试** | ❌ | **0** | 未申请 |
| **R3 主仓代码** | ❌ | **0** | 未申请 |
| **R4 生产数据** | ❌ | **0** | 未申请 |

### 6.1 绝对禁止项执行情况（16 项）

| # | 禁止项 | 状态 |
|---|---|---|
| 1 | 创建 Git worktree | ✅ 未做（仍 4 个） |
| 2 | 创建 Python venv | ✅ 未做 |
| 3 | 安装依赖 | ✅ 未做（`pip` 调用 0 次） |
| 4 | 编写/运行 E1-E4 测试 | ✅ 未做 |
| 5 | 启动 Flask 服务 | ✅ 未做（端口全空） |
| 6 | 浏览器自动化 | ✅ 未做 |
| 7 | 修改主仓业务代码 | ✅ 未做（`src/` 干净） |
| 8 | 修改 `predictor.py` | ✅ 未做（哈希不变） |
| 9 | 修改 `teeth_viewer_web.html` | ✅ 未做（哈希不变） |
| 10 | 修改生产 SQLite | ✅ 未做（哈希不变；§3 为只读连接） |
| 11 | 修改 `tasks.jsonl` | ✅ 未做（哈希不变） |
| 12 | 修改 `output/agent/plans/` | ✅ 未做（198 个不变） |
| 13 | 复制生产数据库 | ✅ 未做 |
| 14 | 复制生产任务历史 | ✅ 未做 |
| 15 | 合并阶段 0.5 代码 | ✅ 未做 |
| 16 | 清理/删除操作 | ✅ 未做 |

> **关于生产库只读查询的说明**：§3 的查询使用 `mode=ro` 打开。SQLite 的 `mode=ro` **不会创建 `-wal`/`-shm`**，也不修改文件 mtime 之外的内容。查询后哈希未变（§1.1），可证零写入。

---

## 7. 风险基线

沿用 `batch005R/03_governance/C005R_01_risk_register_delta.md` 的 **46 项**（S05-R01~R11、B005-R01~R22、SSE-D1~D3、J-05/J-06 等）。

**本轮新增 3 项**（`B006-R01/R02/R03`）→ 合计 **49 项**。

| 等级 | 新增 |
|---|---|
| P1 | `B006-R01` |
| P2 | `B006-R03` |
| P3 | `B006-R02` |

**关闭 0 项。** 本批次性质是设计与勘误，不产生关闭。

---

## 8. 本轮交付清单

| 目录 | 文件 | 状态 |
|---|---|---|
| `00_plan/` | `batch006_task_board.md` | 待写 |
| `00_plan/` | `batch006_authorization_matrix.md` | 待写 |
| `01_preflight/` | **`preflight_report.md`** | ✅ 本文件 |
| `01_preflight/` | `g1_isolation_plan_v3.md` | ✅ |
| `02_g1_isolation/` | `g1_stage1_execution_request.md` | 待写 |
| `03_agent/` | `sse_contract.md` | ✅ |
| `03_agent/` | `adapter_contract.md` | ✅ |
| `06_character/` | `character_architecture.md` | ✅ |
| `06_character/` | `character_state_model.md` | ✅ |
| `06_character/` | `character_event_protocol.md` | ✅ |
| `06_character/` | `character_manager_boundary.md` | ✅ |
| `06_character/` | `desktop_companion_investigation.md` | ✅ |
| `07_acceptance/` | `review_stats_correction.md` | ✅ |

---

## 9. 状态

| 项 | 值 |
|---|---|
| 报告状态 | `COMPLETED` |
| 生效范围 | 本批次全部结论的事实基础 |
| 是否宣布任何门禁通过 | **否** |
| `ACCEPTED` 计数 | **0** |
