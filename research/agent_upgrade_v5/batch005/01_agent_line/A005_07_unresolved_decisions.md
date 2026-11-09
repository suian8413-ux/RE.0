# A005-07 未决决策清单（三分法）

**批次**：`V5-BATCH-20261107-005`｜**任务**：A005-03 Adapter 冻结申请
**权限**：R0/R1｜**状态**：`READY_FOR_REVIEW`
**原则**：不为了让文档看起来完整而替用户决定业务规则
**冻结权**：**用户**。本文件只做「可冻结/需裁定/需测试」的三分，不自行冻结。

---

## 一、可冻结的稳定契约（12 项，建议直接冻结）

| # | 契约内容 | 出处 | 依据 |
|---|---|---|---|
| F-01 | 三条边界：B1 Registry 唯一入口 / B2 LangGraph 只经 Adapter / B3 TaskService 唯一任务事实源 | A005-01 §0 | 用户 Batch 004/005 指令 |
| F-02 | 唯一合法调用链：Adapter → `UnifiedToolService.call` → `ToolExecutor.execute_v5` → handler | A005-01 §1 | `unified.py:88`、`executor.py:131` |
| F-03 | `AdapterRequest` 12 字段（7 必需 / 3 可选 / 2 契约新增） | A005-01 §2 | `protocol.py:151-160` |
| F-04 | `AdapterResult` 12 字段（8 必需 / 4 可选） | A005-01 §3 | `protocol.py:163-177` |
| F-05 | 10 类异常语义与 `error_code` 对应 | A005-01 §4 | `protocol.py:112-124` |
| F-06 | `retryable` 判定表；**Adapter 不自动重试** | A005-01 §5 | 设计决策（保守） |
| F-07 | 取消传播：Adapter 不订阅取消，节点入口判定 | A005-01 §6 | 无状态原则 |
| F-08 | 四类型同名不同构的转换规则（含 5 个陷阱 T1~T5） | A005-02 §3/§4 | 两侧真实定义逐行比对 |
| F-09 | 「主仓失败 = 值语义；Adapter 失败 = 异常语义」分离原则 | A005-02 §4.3 | `executor.py:92-124` 返回而非抛出 |
| F-10 | `operation_id = graph_thread_id:step_id`（用户已定方向） | A005-03 §1 | 用户 Batch 005 指令 §三-4 |
| F-11 | 职责边界表（图/Checkpoint/TaskService/Plan Snapshot/台账/恢复协调） | A005-03 §6 | `S05-R02`、`batch003/02_agent_line/recovery_responsibility_matrix.md` |
| F-12 | 审计三键贯通（`task_id`+`step_id`+`operation_id`）+ 记录时机表 + 失败/拒绝/超时规则 + token 不落盘 | A005-06 §2/§4 | `audit.py:18-36`、`store.py:65-74` |

**冻结后变更需走契约变更流程**（影响调用方 + 测试 + 回滚方案）。

## 二、需要用户裁定的决策（15 项）

### 2.1 原六项未决（`A004-U01~U06` 继承）

| ID | 决策 | A 线建议 | 不决定的后果 | 影响 |
|---|---|---|---|---|
| **D-01** | `L0/L1/L2` 是否映射为 `READ/SAFE_ACTION/DANGEROUS` | 接受映射，并声明 L2 当前**空集**（14 工具 0 个 DANGEROUS） | 权限矩阵无法落地；Adapter 预检无分级依据 | 契约叙述层，无代码影响 |
| **D-02** | Adapter 是否接受 14 个**底层工具原名**（不只 7 个别名） | **接受**，需显式白名单。别名仅覆盖 **6** 个底层工具（`get_sample_info`/`detect_jaw`/`run_segmentation`/`run_quality_control`/`export_report`/`search_docs`），**未覆盖 8 个**：`list_samples`/`get_metrics`/`get_render_summary`/`check_mesh`/`explain_fdi`/`query_task_history`/`render_sample`/`prepare_report` | Agent 无法调用 8 个工具；或被迫放开全部名称（风险） | 契约字段，无代码影响 |
| **D-03** | 是否新增 3 个错误码 `ARTIFACT_MISSING`/`DUPLICATE_CALL`/`RECOVERY_CONFLICT`（+ 是否拆 `FS_PERMISSION_DENIED`） | **新增**。现有 11 码无法表达产物层/幂等命中/恢复冲突 | 产物缺失被压成 `TOOL_EXECUTION_FAILED`，不可对账 | 改 `protocol.py`（R3） |
| **D-04** | 是否批准后续 R3 校正 `executor_v5.py:108`（`task_id=plan.plan_id` + `confirm=True` 硬编码） | **批准**。这是实现缺陷，非设计选择 | 审计关联错位 + 确认门禁被绕过 | `executor_v5.py`（R3） |
| **D-05** | `task_events` 是否承载 `operation_id` | 见 D-14（两问应一起定） | 幂等台账与任务事件无法对账 | DDL（R4） |
| **D-06** | `confirmation_token` 校验位置 | **Adapter 侧唯一校验点 + 前端不持 token** | 「确认」形同虚设（当前即如此） | 新建 Adapter（R3） |

### 2.2 本批次新增（9 项）

| ID | 决策 | A 线建议 | 不决定的后果 | 影响 |
|---|---|---|---|---|
| **D-07** | `graph_thread_id` 生产持久化方案（P1 存映射表 / P2 确定性派生 / P3 goal_hash） | **P1**（`conversation_id+task_id → graph_thread_id` 映射落库）。P3 会误幂等，**禁止** | 重启后 `operation_id` 变化 → 幂等全失效 → **重复执行副作用** | `tasks` 表加列或新表（R4） |
| **D-08** | 同 step 多工具调用是否加 `call_index` 后缀 | 启用 `{thread}:{step}:{call_index}`，首版可恒为 1 省略 | 复合调用（`model.inspect`）撞键 → 误幂等 | 契约字段 |
| **D-09** | 是否将 `run_quality_control` 从 `READ` 改为 `SAFE_ACTION` | **不改代码**，契约层归 L1 即可（已核实 `qc.py` 无写文件） | 语义偏差轻微（计算型 READ） | `project_tools.py`（R3） |
| **D-10** | 是否为 `prepare_report`/`export_report` 加 `requires_confirmation` | **不加**（日常导出不应打断），仅在 L2 场景（覆盖既有产物）由 Adapter 拦截 | 无确认下写文件（风险低） | `project_tools.py`（R3） |
| **D-11** | 单步确认 vs 整单确认 | **整单确认**（一次确认覆盖 Plan 全部 step，`step_id` 绑为空表示整单） | 多步任务需多次点击，体验差；单步粒度安全但繁琐 | 契约字段 |
| **D-12** | 令牌 TTL | **600s**（与 SSE 超时一致） | 过短误过期/过长重放窗口 | 配置项 |
| **D-13** | 密钥管理方式 | 环境变量（短期）→ 密钥文件（中期）→ KMS（长期） | 密钥硬编码风险 | 部署（R3） |
| **D-14** | `task_events` 如何承载结构化字段（含 `operation_id`） | **仅在 `detail` 用 `k=v; k=v` 文本约定**（零 DDL），结构化查询需求上升后再加列 | 无法 SQL 查询 `operation_id`；只能正则 | 零 DDL vs R4 |
| **D-15** | 是否接受 5 个新增事件词（`tool_call_started/finished/denied/timeout`、`recovery_conflict`） | **接受**。现有粒度无法区分「一个 step 多工具」与「拒绝 vs 失败」 | 幂等与拒绝无法对账 | 前后端消费方 |

### 2.3 决策依赖关系

```
D-01 ──→ F-05 / A005-04 §5 预检规则可落地
D-02 ──→ Agent 可调用工具全集
D-03 ──┬→ A005-01 §4 异常表完整
       └→ D-14（错误码是否需结构化查询）
D-05 ══ D-14   （同一张表，必须一起定）
D-06 ──→ D-11 / D-12 / D-13 （令牌协议四要素）
D-07 ──→ A005-03 幂等可成立（**最关键**）
D-08 ──→ 复合调用幂等
```

> **最关键的两项：D-07（thread 持久化）与 D-06（令牌校验）**。前者决定幂等是否真成立，后者决定「确认」是否真存在。

## 三、必须通过真实测试才能确认的事项（8 项）

| # | 事项 | 为何不能靠文档确认 | 对应测试 |
|---|---|---|---|
| T-01 | 幂等 I3 窗口（执行成功/落账未完成）是否真的重复执行 | 需注入该精确窗口的崩溃 | E3（专项） |
| T-02 | 恢复是否可重复（二次崩溃） | 需真实二次崩溃 | E4 |
| T-03 | 两侧状态最终一致 | 需真实双向对账 | E1/E2/E4 |
| T-04 | `graph_thread_id` 重启后是否可重建 | 需真实进程重启 | E3 + G3 |
| T-05 | 并发同 `operation_id` 的唯一性 | 需并发测试（**不在 E1-E4 范围**） | 新增 E5 |
| T-06 | 超时边界（`run_segmentation` 900s） | 需真实长任务 | G4（真实分割） |
| T-07 | `artifact_refs` 提取规则对真实产物的适配 | 需真实产物 | C 线/真实 E2E |
| T-08 | `permission` 语义映射在真实调用下无 `ValueError` | 需真实接入 | Adapter 单测 |

## 四、冻结申请结论

| 项 | 数量 | 状态 |
|---|---|---|
| 可冻结契约 | **12** | 建议用户直接冻结 |
| 需用户裁定 | **15** | 本批次**不自行决定** |
| 需真实测试 | **8** | 依赖 R2/R3 授权 |

**申请：请用户对 F-01~F-12 给出「冻结 / 修改」裁定，对 D-01~D-15 给出「采纳建议 / 另行决定」，然后本契约方可标记 `FROZEN`。**

**当前状态：`READY_FOR_REVIEW`（不是 `FROZEN`）。Adapter 实现状态 = `NOT_STARTED`。**
