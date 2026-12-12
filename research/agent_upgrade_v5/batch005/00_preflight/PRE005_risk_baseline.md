# PRE-005 风险基线核查

**批次**：`V5-BATCH-20261107-005`｜**任务**：PRE-005 启动核查（4/4）
**权限**：R0 只读｜**状态**：`VERIFIED`（逐项实读权威台账，非复制历史结论）
**原则**：风险登记表存在 ≠ 风险已解决；`MITIGATED` ≠ `CLOSED`

---

## 1. P0 风险（5 项 + 1 别名，全部保留）

| ID | 事项 | 状态（v3 台账） | 本批次实测复核 | 是否因本批次文档关闭 |
|---|---|---|---|---|
| `P0-R1` | 生产 DB 变更（`247fc0a7…` → `46805f36c421`） | **OPEN** | 当前哈希仍 `46805f36c421`；旧基线在 `db_baseline_change_event_report.md:17` **保留** | **否** |
| `P0-R2` | 契约与实现差异 | **OPEN** | `api_contract_implementation_matrix.md` 20 URL 五态矩阵仍在；无 v2.1 冻结 | **否** |
| `P0-R2-a` | API 契约一致性 | **OPEN** | 修订版 API 契约 **未冻结** | **否** |
| `P0-R2-b` | **SSE 协议冲突** | **OPEN / BLOCKING** | 见 §5 实证 | **否**（本批次只出契约，不改代码） |
| `P0-R3` | 阶段顺序与门禁 | **OPEN** | G1 `NOT_STARTED`；门禁纪律生效中 | **否** |
| `P0-R4` | 阶段 0.5 授权与审查 | **IN_PROGRESS** | 验证完成，技术报告已交，**用户审查未进行** | **否** |
| `P0-R2-SSE`（别名） | 同 `P0-R2-b` | **OPEN / BLOCKING** | 同 | **否** |

**关闭条件（未变）**：关闭条件 + 原始证据 + 实际验证 + 交叉复核 + 用户确认。五项缺一不可。

## 2. 阶段 0.5 风险（S05-R01 ~ S05-R11，全部保留）

| ID | 事项 | 级别 | 状态 | 本批次关联 |
|---|---|---|---|---|
| `S05-R01` | 双持久化无事务，异常注入未验证 | P1 | **OPEN** | A005-04 复核 E1-E4 申请（只复核） |
| `S05-R02` | `_recover_stale()` 与 LangGraph 恢复可能冲突 | P1 | **OPEN** | A005-01 §六 职责边界 |
| `S05-R03` | `plan_snapshots` 表不存在 | P1 | **OPEN** | A005-01 明确 Checkpoint ≠ Plan Snapshot |
| `S05-R04` | 全部工具为模拟，未验证真实接入 | P1 | **OPEN** | C005 迁移设计；D005 真实 E2E |
| `S05-R05` | 隔离侧 `pydantic 2.14.3` 与生产版本兼容性未核对 | P2 | **OPEN** | **仍 UNKNOWN**（未读生产 venv） |
| `S05-R06` | LangGraph 0.2.x → 1.x API 变化 | P2 | **OPEN** | 锁定 0.2.76 不动 |
| `S05-R07` | `finish_task()` 重复调用写重复终态事件 | P2 | **OPEN** | A005-03 幂等设计引用（**未改代码**） |
| `S05-R08` | `operation_id` 派生键选择 | P2 | **OPEN**（方向已定） | **用户 Batch 005 指令 §三-4 明确：保留 `graph_thread_id:step_id`，不得擅自改 task_id**；本批次按此冻结，**但状态仍 OPEN**（未经真实幂等测试） |
| `S05-R09` | pip 默认源解析超时 | P3 | **MITIGATED** | 镜像源解决 |
| `S05-R10` | 沙箱拦截 `unlink()` | P3 | **MITIGATED** | 改清空表 |
| `S05-R11` | 主仓未装 langgraph，验证结论不代表生产可运行 | P1 | **OPEN** | 本批次**未安装任何依赖** |

> `S05-R08` 特别说明：用户指令已就「键选择」给出方向（保留 `graph_thread_id:step_id`），但这**只关闭了「选哪个键」的决策**，不关闭「幂等性是否真实成立」的验证。故状态维持 **OPEN**，关闭条件改为「E1/E2/E4 幂等断言在隔离环境实测通过」。

## 3. 历史 5 项 UNKNOWN（全部保持 UNKNOWN）

| # | UNKNOWN | 本批次是否新增可判定事实 |
|---|---|---|
| 1 | 生产 `.venv` 的 `pydantic` 版本 | **否**（避免跨环境污染，未读） |
| 2 | LangGraph 1.x 具体 API 差异 | **否**（未安装 1.x） |
| 3 | 真实 `UnifiedToolService` 与 `IsolatedToolRegistry` 接口重合度 | **部分推进**：`A005-02_type_mapping_matrix.md` 已完成逐项对照，但「重合度」作为兼容性结论仍需真实接入验证 → **仍 UNKNOWN** |
| 4 | 23 个 PID 的精确归因 | **否**（批次 003 已降级为「3 轮累计」事实，精确归因仍 UNKNOWN） |
| 5 | `SqliteSaver` 高并发锁行为 | **否**（未做压力测试） |

## 4. 文件所有权冲突（CF-001 ~ CF-008）

| ID | 事项 | 状态 | 本批次动作 |
|---|---|---|---|
| `CF-001` | `api_client.js:67` JSON 消费 vs 后端 SSE | **BLOCKING** | B005-01 出契约；**不改 `app.py`、不改 `api_client.js`** |
| `CF-002` | `/api/files/list` 不存在 + `/api/v5/files` 契约外 | OPEN | B005-01 纳入契约归属 |
| `CF-003` | 两套错误 envelope | OPEN | A005-01 错误映射统一 |
| `CF-004` | 两套状态词/映射表 | OPEN | B005-01 给单一映射表 |
| `CF-005` | `ChatStore.__init__` 实例化即 `executescript` | OPEN（关联 P0-R1） | D005-02 隔离规则 |
| `CF-006` | `v5_agent_api.py:35` 兜底 `TaskService(PROJECT_ROOT)` | OPEN | D005-02 隔离规则 |
| `CF-007` | `run.py` 默认新工作台 / 旧 UI `/viewer` | MONITORED | 旧 UI 退出**未授权**，不动作 |
| `CF-008` | worktree 共用对象库 | **CLEARED（仅批次 002）** | 本批次已重新 `git worktree list`（4 个）→ 本批次内无新冲突，**结论不延伸到后续批次** |

## 5. SSE 阻断实证（本批次复核，非引用）

| 事实 | 代码位置 | 实测 |
|---|---|---|
| 后端确实是 SSE | `src/server/app.py:539-569` | `mimetype="text/event-stream"`，逐事件 `yield "event: ...\ndata: ...\n\n"` |
| 无 `id:` 帧 | `app.py:552-556` | 只 `event:` + `data:`，**无 `id:`、无 `retry:`** |
| 无 `Last-Event-ID` 读取 | `app.py:549` | 用局部 `last = 0` 内存变量，**不读请求头** |
| 前端按 JSON 消费 | `src/ui/v5/js/api_client.js:67` | `request('GET', .../events, {params:{limit}})` → `resp.json()` 解析 SSE 文本 → `data = null` → 返回 `null` |
| 前端无 `EventSource` | 全 `src/ui/v5/` Grep | **零命中**；`taskEvents()` 为「定义但未调用」的死方法 |
| 终态帧 | `app.py:558-562` | 终态后 `event: done\ndata: {}\n\n` 并 `return` |
| 超时 | `app.py:550` | `deadline = time.time() + 600`（10 分钟硬超时） |
| 404 行为 | `app.py:543-546` | 任务不存在返回 **JSON** `{"code":1,"msg":"任务不存在"}` 404（非 SSE 帧） |
| 认证 | `src/server/app.py` 全文件 Grep `Authorization\|auth\|token` | **零命中 → 当前无任何认证机制** |

**结论：`P0-R2-SSE` 仍 `OPEN / BLOCKING`，`CF-001` 仍 `BLOCKING`。本批次只产出协议契约，不修改任何代码。**

## 6. 权限执行缺陷实证（`B004-I01/I02` 复核）

| 事实 | 代码位置 | 影响 |
|---|---|---|
| 主仓运行期无 `PermissionLevel` 分级放行 | `src/agent/tools/executor.py:22,64,98-101`；`registry.py:72-77` 仅注册期 DANGEROUS 拒绝 | Adapter 不能依赖现有运行期权限检查 |
| `confirmation_token` 无校验点 | `protocol.py:160` 定义、`unified.py:105` 透传 | 「确认」实际不可验证 |
| `executor_v5.py:108` 硬编码 `confirm=True` | `src/agent/v5/executor_v5.py:106-109` | 确认门禁可被绕过 |
| V5 未传 `audit_logger` | `agent_core.py:38` → `unified.py:58-59` None → `executor.py:60` 不写 `audit.jsonl` | 工具调用无审计留痕 |

**四项全部保留，本批次**只做契约与方案设计，**不改任何代码**（R3 未授权）。

## 7. 新增风险（本批次）

本批次新增风险统一登记于 `06_joint_review/BATCH005_risk_delta.md`，编号 `B005-R01` 起。**不删除任何旧风险。**

## 8. 结论

| 检查 | 结果 |
|---|---|
| P0 五项 | 全部保留，**零关闭** |
| S05-R01~R11 | 全部保留（2 项 MITIGATED，9 项 OPEN） |
| 5 项 UNKNOWN | 全部保持 UNKNOWN |
| CF-001~008 | 7 项 OPEN/ BLOCKING + 1 项限批次 CLEARED |
| `B004-I01~I10` | 10 项全部保留 |
| 新增风险编号规则 | `B005-R*`，见风险增量报告 |

**PRE-005-04 风险门禁：`PASS`（基线清楚、无误关闭）**。
