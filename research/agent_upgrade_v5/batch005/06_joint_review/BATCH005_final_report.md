# BATCH005 最终报告

**批次**：`V5-BATCH-20261107-005`
**名称**：关键技术决策收敛、异常恢复验证审批与 G1 隔离验收准备
**基线**：`main@83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3`（未提交、未合并、未打 tag）
**权限实际使用**：R0 只读 + R1 文档台账｜**R2/R3/R4 一次未用**
**报告时间**：2026-11-07（GMT+8）
**状态**：**`NEEDS_REVIEW` —— 等待用户审查与授权。本报告不是验收。**

---

## 一、本批次完成情况

### 1.1 任务完成表

| ID | 任务 | 状态 | 证据等级 | 交付 |
|---|---|---|---|---|
| `PRE-005` | 启动核查（4 项） | **`VERIFIED`** | 有执行证据 | 4 份 + 任务板 |
| `A005-01` | Adapter 契约收敛（六项决策） | **`IMPLEMENTED`** | 文档编制 | 3 份 |
| `A005-02` | 权限与审计方案 | **`IMPLEMENTED`** | 文档编制 | 3 份 |
| `A005-03` | Adapter 冻结申请（三分法） | **`READY_FOR_REVIEW`** | 待用户裁定 | 1 份 |
| `A005-04` | E1-E4 复核 + R2 申请 | **`NEEDS_REVIEW`** | 待用户批准 | 2 份 |
| `B005-01` | SSE 契约冻结 | **`IMPLEMENTED`** | 文档编制 | 3 份 |
| `B005-02` | G1 隔离验收准备 | **`IMPLEMENTED`** | 文档编制 | 4 份 |
| `C005-01` | 旧功能迁移准备 | **`IMPLEMENTED`** | 文档编制 | 5 份 |
| `D005-01` | 测试体系准备 | **`IMPLEMENTED`** | 文档编制 | 5 份 |
| `REVIEW-005` | 联合审查（10 项） | **`IMPLEMENTED`** | 文档编制 | 4 份 |
| — | **合计** | — | — | **35 份** |

> **状态词纪律**：全部为 `IMPLEMENTED` / `VERIFIED` / `READY_FOR_REVIEW` / `NEEDS_REVIEW`。
> **无一条 `ACCEPTED`**（未获用户验收）；**无一条 `PASS`**（未执行验证）。
> `IMPLEMENTED` 在本批次＝「文档编制完成」，**不含实现、不含验收**。

### 1.2 五项工作完成度

| 指令要求 | 完成情况 | 关键产出 |
|---|---|---|
| ① 冻结 Adapter 稳定契约 + 处理六项未决决策 | ✅ 12 项可冻结 + 15 项待裁定 + 8 项待测 | `A005_01`~`A005_07` |
| ② E1-E4 执行前审查 + 可审批 R2 申请 | ✅ 十要素核对，**发现 5 处缺陷**，新增 E3b | `A005_08`、`A005_09` |
| ③ SSE 协议收敛为前后端一致契约 | ✅ 契约 + 映射 + 18 条用例，**发现 3 缺陷** | `B005_01`~`B005_03` |
| ④ G1 隔离运行验收环境与方案 | ✅ 方案 + 12 项清单 + 数据盘点，**发现 P0 级阻塞** | `B005_04`~`B005_07` |
| ⑤ 迁移与测试体系前置准备 | ✅ 23 项 LEG + 24 条回归 + 10 层测试架构 | `C005_*`、`D005_*` |

### 1.3 本批次最重要的五个发现

| # | 发现 | 影响 | 出处 |
|---|---|---|---|
| **1** | **在 `D:\RE.0` 直接启动服务 = 写生产库**：`PROJECT_ROOT` 由 `v5_agent_api.py:33-34` 硬编码推导，**无环境变量可重定向**；`ChatStore.__init__` 即 `executescript` | 一次 G1 验收就会重演 `P0-R1`（该事故已于 2026-11-06 17:52:17 真实发生） | `B005_04 §1` |
| **2** | **E1-E4 原设计漏掉第三方写**：Checkpoint + TaskService 是双写，但幂等台账是**第三写**，「handler 成功 → 落账前崩溃」窗口（I3）**完全未覆盖** | 最危险的重复执行场景无测试；新增 E3b | `A005_08 §X1` |
| **3** | **`confirmation_token` 全仓零校验点** + `executor_v5.py:108` 硬编码 `confirm=True` | 「确认」当前不存在；前端确认 UI 构成「信任假象」 | `A005_04`、`A005_05` |
| **4** | **恢复权威「先到先得」**：`_recover_stale()` 在 `TaskService.__init__` 同步执行，而 LangGraph 恢复在首个请求 | TaskService 恒定先赢，是构造顺序的偶然；E4 按「独立协调层」假设测的是不存在的架构 | `联合审查 J-05` |
| **5** | **`plan_version` 是 `CT-1` 必填字段却无数据来源**（无 snapshot 表、无哈希规则） | 确认协议**必填字段无法填充** → D-06 即使裁定通过也无法实现 | `联合审查 J-06` |

---

## 二、交付物路径清单（35 份）

根目录：`D:/RE.0/research/agent_upgrade_v5/batch005/`

### 2.1 `00_preflight/`（5 份）

| # | 路径 | 内容 |
|---|---|---|
| 1 | `00_preflight/PRE005_environment_report.md` | 环境基线：`main@83c2897`、4 worktree、端口空、1 项既有 M + 27 项未跟踪 |
| 2 | `00_preflight/PRE005_protection_check.md` | 四文件哈希 + plans 198 全 OK |
| 3 | `00_preflight/PRE005_delivery_inventory.md` | Batch003=25 份、Batch004=40 份、`B004-I01~I10` 逐项保留 |
| 4 | `00_preflight/PRE005_risk_baseline.md` | P0 五项 + S05-R01~R11 + 5 UNKNOWN + CF-001~008 |
| 5 | `00_preflight/batch005_task_board.md` | 10 任务 + 依赖图 + 状态词表 |

### 2.2 `01_agent_line/`（7 份）

| # | 路径 | 内容 |
|---|---|---|
| 6 | `01_agent_line/A005_01_adapter_final_contract.md` | 12 请求 / 12 响应 / 10 异常 / `retryable` 表 / 三边界 |
| 7 | `01_agent_line/A005_02_type_mapping_matrix.md` | 主仓 vs 隔离侧逐字段对照 + 5 陷阱 T1~T5 |
| 8 | `01_agent_line/A005_03_operation_id_idempotency_design.md` | `stable_operation_id` + I3 窗口披露 + W1 方案 |
| 9 | `01_agent_line/A005_04_permission_matrix.md` | 14 工具全表（10 READ / 4 SAFE_ACTION / 0 DANGEROUS） |
| 10 | `01_agent_line/A005_05_confirmation_protocol.md` | `CT-1` 协议 8 字段 binding + 6 项校验 |
| 11 | `01_agent_line/A005_06_audit_event_contract.md` | `audit.jsonl` 8 字段 + `task_events` 7 列 + **实测 12 事件词** |
| 12 | `01_agent_line/A005_07_unresolved_decisions.md` | F-01~F-12 / D-01~D-15 / T-01~T-08 |

### 2.3 `02_recovery/`（2 份）

| # | 路径 | 内容 |
|---|---|---|
| 13 | `02_recovery/A005_08_E1_E4_review.md` | 十要素核对，**5 处缺陷** X1~X5 |
| 14 | `02_recovery/A005_09_R2_execution_approval_request.md` | 5 场景（含 E3b）+ 三闸门 + 6 判定 + R2-1~R2-4 |

### 2.4 `03_sse_g1/`（7 份）

| # | 路径 | 内容 |
|---|---|---|
| 15 | `03_sse_g1/B005_01_sse_protocol_contract.md` | 9 条现状 + `SSE-1` 契约 + `SSE-D1/D2/D3` + D-16/D-17/D-18 |
| 16 | `03_sse_g1/B005_02_sse_frontend_backend_mapping.md` | 逐字段映射 + 因果链 + 4 死键 + 2 缺失键 |
| 17 | `03_sse_g1/B005_03_sse_acceptance_cases.md` | 18 条用例全 `NOT_RUN` |
| 18 | `03_sse_g1/B005_04_g1_runtime_plan.md` | **P0 发现**：`PROJECT_ROOT` 硬编码 + `G1-ISO-1` + `G1-A1~A5` |
| 19 | `03_sse_g1/B005_05_u2_to_implementation_matrix.md` | 9 页六态：REAL 2 / 占位 2 / 缺失 4 / 静态 1；**Mock 0** |
| 20 | `03_sse_g1/B005_06_g1_acceptance_checklist.md` | 12 项：可验收 4 / 部分 3 / 必败 4 / 不授权 1 + 三证防伪 |
| 21 | `03_sse_g1/B005_07_g1_test_data_inventory.md` | GLB 677 / STL 678 / OBJ 1331 / 病例 33 / **CBCT 0** |

### 2.5 `04_migration/`（5 份）

| # | 路径 | 内容 |
|---|---|---|
| 22 | `04_migration/C005_01_legacy_migration_final_matrix.md` | 23 个 `LEG-*` + 保护规则 R1~R5 复核 |
| 23 | `04_migration/C005_02_quick_segmentation_preservation.md` | 两路径 15 维差异 + `QS-KEEP-1` 双模式共存 |
| 24 | `04_migration/C005_03_segmentation_tool_integration_design.md` | 真实调用链逐跳 + `RunSegmentationArgs` 5 参数 + `B005-R14` |
| 25 | `04_migration/C005_04_artifact_qc_migration_design.md` | `_verify` 6 项 + QC 4×4 + **L4 人工复核缺失** |
| 26 | `04_migration/C005_05_migration_regression_cases.md` | 24 条用例全 `NOT_RUN` |

### 2.6 `05_quality/`（5 份）

| # | 路径 | 内容 |
|---|---|---|
| 27 | `05_quality/D005_01_test_architecture.md` | 36 文件 / 无 pytest 配置 / 10 层 0 完整 |
| 28 | `05_quality/D005_02_test_isolation_rules.md` | 5 副作用 S1~S5 + 三闸门骨架 + T0~T3 |
| 29 | `05_quality/D005_03_http_sse_test_plan.md` | 24 路由 + 12 项检查模板 + 路径穿越测试 |
| 30 | `05_quality/D005_04_browser_3d_test_plan.md` | 22 条浏览器（15 可执行）+ 13 条 3D **全 BLOCKED** |
| 31 | `05_quality/D005_05_real_e2e_acceptance_plan.md` | 七步闭环 + 真实性判据 + 8 项阻断 |

### 2.7 `06_joint_review/`（4 份）

| # | 路径 | 内容 |
|---|---|---|
| 32 | `06_joint_review/BATCH005_joint_review.md` | 十项交叉检查 + `J-01~J-10` |
| 33 | `06_joint_review/BATCH005_risk_delta.md` | `B005-R01`~`R22` + `SSE-D1/D2/D3` |
| 34 | `06_joint_review/BATCH005_final_report.md` | 本文件 |
| 35 | `06_joint_review/batch005_task_board_final.md` | 四线任务板（终版） |

---

## 三、关键技术决策建议

### 3.1 建议直接冻结（F-01 ~ F-12，12 项）

| # | 契约 | 一句话理由 |
|---|---|---|
| F-01 | 三边界 B1/B2/B3 | 用户指令已定，无争议 |
| F-02 | 唯一调用链 Adapter → `UnifiedToolService.call` → `execute_v5` → handler | 实读代码确证，无第二条路径 |
| F-03 | `AdapterRequest` 12 字段 | 与 `protocol.py:151-160` 对齐 |
| F-04 | `AdapterResult` 12 字段 | 与 `protocol.py:163-177` 对齐 |
| F-05 | 10 类异常语义 | 覆盖现有 11 `error_code` + 条件 |
| F-06 | `retryable` 判定表 + **Adapter 不自动重试** | 保守但有据：重试决策应由图节点做 |
| F-07 | 取消传播：Adapter 不订阅，节点入口判定 | 无状态原则 |
| F-08 | 四类型同名不同构转换规则（含 T1~T5） | 两侧真实定义逐行比对结果 |
| F-09 | 「主仓失败=值语义 / Adapter 失败=异常语义」 | `executor.py:92-124` 返回而非抛出 |
| F-10 | `operation_id = graph_thread_id:step_id` | 用户已定方向，且 `task_id` 含时间戳+随机，**用它必击穿幂等** |
| F-11 | 职责边界表 | 五种存储职责分离 |
| F-12 | 审计三键贯通 + token 不落盘 | `audit.py` 8 字段 + `task_events` 7 列实测 |

### 3.2 建议采纳的裁定（18 项中的高优先 7 项）

| ID | 建议 | 理由 | 若否决的后果 |
|---|---|---|---|
| **D-07** | **P1**：`conversation_id+task_id → graph_thread_id` 映射落库 | P2 确定性派生看似优雅但**无法处理 thread 重建**；P3（goal_hash）**必然误幂等，禁止** | 重启后 `operation_id` 变 → 幂等全失效 → **重复执行副作用** |
| **D-06** | Adapter 侧唯一校验点 + **前端不持 token** | token 在前端＝可被 XSS 读取；前端只需展示「待确认」状态 | 「确认」形同虚设（现状即如此） |
| **J-06 / `R21`** | **立即冻结** `plan_version = sha256(canonical_json(plan_steps))[:12]` | 零存储、确定性、可校验；建表需 R4，哈希不需要 | `CT-1` 必填字段为空 → 协议不可实现 |
| **D-02** | 接受 14 个**底层工具原名** + 显式白名单 | 7 个别名只覆盖 **6** 个底层工具，**8 个无法调用** | Agent 能力残缺 8/14 |
| **D-03** | 新增 `ARTIFACT_MISSING`/`DUPLICATE_CALL`/`RECOVERY_CONFLICT` + 拆 `FS_PERMISSION_DENIED` | 现 11 码无法表达产物层/幂等/恢复冲突，全被压成 `TOOL_EXECUTION_FAILED`，不可对账 | 故障无法归因 |
| **D-17** | `SSE-D1` 用**游标** `WHERE event_id > ?` 而非去 LIMIT | 去 LIMIT 在万级事件下打爆内存 | 长任务事件截断 |
| **D-18** | `SSE-D2` 改**空闲超时 + 心跳**，而非提高总超时 | 900s 分割若提到 3600s 只是把问题推后；空闲超时才语义正确 | 分割必断流 |

### 3.3 建议「不改代码」的三项（避免无谓 R3）

| ID | 建议 | 依据 |
|---|---|---|
| **D-09** | `run_quality_control` **不改** `SAFE_ACTION`，契约层归 L1 即可 | 实测 `qc.py` Grep `write_text\|open(w)\|json.dump\|mkdir` **零命中** → 纯计算 |
| **D-10** | `prepare_report`/`export_report` **不加** `requires_confirmation` | 日常导出不应打断；L2 场景（覆盖既有产物）由 Adapter 拦截 |
| **D-14** | `task_events` **不改 DDL**，`operation_id` 走 `detail` 的 `k=v; k=v` 文本 | 零 DDL 即可对账；结构化查询需求上升后再加列 |

### 3.4 建议拒绝的一个方案

| 方案 | 结论 | 理由 |
|---|---|---|
| **P3 `goal_hash` 作为 `graph_thread_id`** | **禁止** | 同目标不同会话会撞同一 thread → **误幂等**，比不幂等更危险（静默跳过应执行的操作） |

---

## 四、需要用户裁定的事项（18 项）

### 4.1 决策清单（A 线 15 + B 线 3）

| 组 | ID | 决策 | A 线建议 |
|---|---|---|---|
| **权限** | D-01 | L0/L1/L2 → READ/SAFE_ACTION/DANGEROUS 映射 | 接受，声明 L2 空集 |
| | D-02 | 是否接受 14 个底层工具原名 | **接受 + 白名单** |
| | D-09 | `run_quality_control` 是否改 SAFE_ACTION | **不改** |
| | D-10 | 导出类是否加确认 | **不加** |
| **错误码** | D-03 | 新增 3 码 + 拆 `FS_PERMISSION_DENIED` | **新增** |
| **幂等** | D-07 | `graph_thread_id` 持久化方案（P1/P2/P3） | **P1**（P3 禁止） |
| | D-08 | 同 step 多调用是否加 `call_index` | 启用 `{thread}:{step}:{call_index}` |
| **确认协议** | D-06 | `confirmation_token` 校验位置 | **Adapter 唯一校验点** |
| | D-11 | 单步 vs 整单确认 | **整单** |
| | D-12 | token TTL | **600s**（与 SSE 一致） |
| | D-13 | 密钥管理 | 环境变量 → 文件 → KMS |
| **审计** | D-05 | `task_events` 是否承载 `operation_id` | 与 D-14 一起定 |
| | D-14 | 结构化字段方案 | **仅 `detail` 文本约定**（零 DDL） |
| | D-15 | 是否接受 5 个新事件词 | **接受** |
| **R3 授权** | D-04 | 是否批准修 `executor_v5.py:108` | **批准**（实现缺陷，非设计选择） |
| **SSE** | D-16 | 认证方案（无认证 / Cookie / 握手换票） | 需架构决策，A 线不代决 |
| | D-17 | `SSE-D1` 修法（去 LIMIT / 游标） | **游标** |
| | D-18 | `SSE-D2` 修法（空闲超时 / 3600s） | **空闲超时** |

> **注**：A005_07 标题写「15 项」是 A 线子集；全批次共 **18 项**（含 B 线 D-16~D-18）。

### 4.2 补充需裁定（联合审查新增 2 项）

| ID | 决策 | 建议 |
|---|---|---|
| **J-05 / `R20`** | **恢复权威归属**：TaskService 主导 vs 独立协调层 | 建议明确「TaskService 在 `__init__` 恢复为**唯一权威**，LangGraph 只做 step 重放且必须先查 TaskService」→ 这样 E4 才有可测的确定语义 |
| **J-06 / `R21`** | `plan_version` 计算规则 | `sha256(canonical_json(plan_steps))[:12]` |

### 4.3 冻结申请

**请对 F-01~F-12 给出「冻结 / 修改」，对 D-01~D-18 给出「采纳 / 另定」。**
在此之前 Adapter 契约状态维持 `READY_FOR_REVIEW`，**不是 `FROZEN`**；Adapter 实现状态 `NOT_STARTED`。

---

## 五、R2 独立审批申请

**文件**：`02_recovery/A005_09_R2_execution_approval_request.md`
**状态**：`NEEDS_REVIEW`｜**未执行任何测试代码（0 字节）**

### 5.1 申请范围

| 项 | 内容 |
|---|---|
| 事项 | 在**全新 worktree + 独立 venv + 三套独立 SQLite** 中执行 5 个异常注入场景 |
| 权限 | **仅 R2** |
| 不申请 | R3（主仓代码）、R4（生产数据）、生产依赖、真实分割、受保护文件 |
| 预计产物 | 5 份结果 JSON + 5 份控制台日志 + 注入前后 DB 哈希 + 对账矩阵 + 清理报告 |
| **主仓修改数** | **0** |

### 5.2 五个场景（含新增 E3b）

| 场景 | 注入点 | 核心断言 |
|---|---|---|
| E1 | Checkpoint 已写、`update_task_plan` 前 | 工具 1 次；任务不永久 RUNNING |
| E2 | `on_execute_done` 后、Checkpointer `put` 前 | 已持久化操作不被回滚；不一致被**发现** |
| E3a | 工具成功后、两次写入之间 | 中断位置可识别；收敛确定态 |
| **E3b（新增）** | **`record_operation` INSERT 之前** | ⭐ 若实现无「预写意图」→ **必然重复执行**，如实记录为 FAIL 以证明缺口 |
| E4 | 恢复层「补写事件后、终态前」 | 恢复可重复；终态事件 ≤1 次 |

### 5.3 相对批次 004 的 5 处修订

| # | 修订 | 原因 |
|---|---|---|
| R-1 | 新增 E3b | 原设计漏第三方写（`A005_08 §X1`） |
| R-2 | 修正 venv 命令为 `"D:/RE.0/.venv/Scripts/python.exe" -m venv ...` | 原文用被创建对象的 python 创建自身，**必然失败**（`§X2`） |
| R-3 | E1/E2 改用**真实** `TaskService` + monkey-patch | 替身会导致真实 `finish_task` 缺陷永不被执行（`§X3`） |
| R-4 | 新增注入前基线 `before.json` | 十要素第 3 项要求「前后状态」（`§X4`） |
| R-5 | 明确不覆盖并发，登记独立 E5 | 避免范围膨胀（`§X5`） |

### 5.4 请批准四项

| ID | 决策 |
|---|---|
| **R2-1** | 是否批准本申请（含 E3b、修正 venv、真实 TaskService） |
| **R2-2** | E3b 若证明「I3 窗口必然重复执行」，是否接受为**已知缺陷**并进入 R3 修复，而非视为测试失败中止 |
| **R2-3** | 是否允许新建 worktree `D:\RE.0_v5_fault_injection` + 新建 venv |
| **R2-4** | 完成后是否授权清理隔离库（证据先保留到主仓） |

### 5.5 如实声明的限制（6 项）

`L1` 不覆盖并发幂等（独立 E5）｜`L2` 不覆盖真实工具｜`L3` 不覆盖 LangGraph 1.x｜`L4` 超时线程不可强杀｜`L5` **恢复协调层方案未定，E4 按「独立协调层」假设执行（该假设与代码现状不符，见 `R20`）**｜`L6` `finish_task` 幂等整改属 R3

---

## 六、G1 实跑授权申请

**文件**：`03_sse_g1/B005_04_g1_runtime_plan.md`、`B005_06_g1_acceptance_checklist.md`
**状态**：`READY_FOR_REVIEW`｜**本批次未启动任何服务、未截图、未上传**

### 6.1 必须先说清楚的前提（P0 级）

> **当前在 `D:\RE.0` 直接 `python run.py` = 写生产库。**
> `TaskService` 的 root 由 `v5_agent_api.py:33-34` 从 `__file__` 硬编码推导，**无环境变量可重定向**；`ChatStore.__init__` 即 `executescript`；`TaskService.__init__` 即 `_recover_stale()`。
> 这个后果已于 **2026-11-06 17:52:17** 真实发生一次（`agent_context.db` `247fc0a7…` → `46805f36c421`，即 `P0-R1`）。

因此 G1 必须先在 `D:\RE.0_v5_g1` 建隔离环境，且**必须运行该 worktree 内的 `run.py`**（root 跟随 `__file__`，不跟随 cwd——若从隔离目录调用主仓 `run.py` 仍会写生产）。

### 6.2 申请五项授权

| ID | 授权项 | 说明 |
|---|---|---|
| **G1-A1** | 新建 worktree `D:\RE.0_v5_g1`（分支 `feature/v5-g1`，自 `main@83c2897`） | git 操作，不改主仓代码 |
| **G1-A2** | 在隔离目录启动服务（端口 **8031**） | 不触碰生产 |
| **G1-A3** | headless 浏览器访问 + 截图 | 需 Chrome/Edge |
| **G1-A4** | 从生产 `output/` **只读复制** 2~3 个病例目录（**不含 `output/agent/`**） | 复制后须核验生产哈希不变 |
| **G1-A5** | 上传真实样本（如 `data/raw/inference/0Y047OQK_lower.stl`） | 写隔离库 |

### 6.3 若批准，预期结果（提前如实告知）

| 项 | 预期 |
|---|---|
| 可验收（4 项） | #1 服务启动、#2 浏览器访问、#3 上传、#6 Agent 消息 → **预期 PASS** |
| 部分（3 项） | #7 Plan 状态（状态词缺 2 键）、#10 产物展示（无 3D 加载器）、#12 四态（缺取消入口）→ **PARTIAL** |
| **必然失败（4 项）** | **#4 3D 加载、#5 旋转缩放、#8 事件实时、#11 QC 展示** |
| 不授权（1 项） | #9 真实工具调用（需 R3 + GPU） |
| **G1 总体** | **不通过（12 项最多 4 PASS）** |

### 6.4 我的建议

**G1 实跑应推迟到「3D 共享模块接入 + SSE 前端改造」之后。** 现在批准，等于花一次授权去证明「4 项必败」——这 4 项从代码即可判定（全前端 `EventSource` 零命中、无 Three.js 初始化），不需要实跑来确认。

**若用户希望先验证「隔离方案本身是否安全」**，可只批准 `G1-A1 + G1-A2`（建 worktree + 启动 + 校验生产哈希不变），不批准 A3/A4/A5 —— 这是**性价比最高的一步**：用最小成本验证「隔离真的隔离」。

---

## 七、下一批次建议

### 7.1 建议的 Batch 006 范围（按优先级）

| 优先级 | 内容 | 前置 | 预期关闭风险 |
|---|---|---|---|
| **P0-1** | **执行 E1-E4**（含 E3b） | `R2-1`~`R2-4` 批准 + D-07 裁定 | `R03`、`R16`、`R22` |
| **P0-2** | **修 `executor_v5.py:108` + Adapter 权限预检** | `R3` 授权 + D-04/D-01 裁定 | `R01`、`R02`（2 项 P0） |
| **P1-1** | **SSE 三缺陷同批修复 + 前端 `EventSource` 接入** | `R3` + D-16/D-17/D-18 裁定 | `R19`、`SSE-D1/D2` |
| **P1-2** | **3D 共享模块接入**（这是 G1 #4/#5/#10 的唯一前置） | `R3` | 使 G1 具备验收条件 |
| **P2** | 冻结 `plan_version` 规则 + `conftest.py` 隔离机制 | 契约 + `R2` | `R21`、`R22` |

### 7.2 明确不建议现在做的事

| 不建议 | 理由 |
|---|---|
| **先做 G1 全量实跑** | 4 项从代码即判必败，浪费授权 |
| **先接 SSE 前端而不修 D1/D2** | 修完仍会在长任务断流，等于把「静默失败」换成「另一种静默失败」 |
| **先做 3D 而不做 SSE** | 3D 与 SSE 无依赖，但 3D 工作量更大；SSE 是「任务可见性」的基础 |
| **先合并阶段 0.5 代码** | `P0-R4` 用户审查未进行，不合规 |
| **先补 L4 人工复核** | 需 R3+R4，且业务规则未定 |

### 7.3 建议的批次划分

```
Batch 006：异常恢复实测 + 权限/确认最小闭环（R2 + 有限 R3）
    ↓ 产出：E1-E4 结果 + 权限拦截生效 + 确认校验生效
Batch 007：SSE 端到端接通（R3）
    ↓ 产出：真实事件流 + 前端 EventSource + 三缺陷修复
Batch 008：3D 共享模块接入（R3）
    ↓ 产出：G1 具备验收条件
Batch 009：G1 全量验收（R2 + G1-A1~A5）
    ↓ 产出：G1 结论（此时才有意义）
```

**不要合并 006 与 007**：E1-E4 会改恢复逻辑，SSE 会改事件语义，两者同时动会让失败无法归因。

---

## 八、最终停止声明

### 8.1 本批次做了什么

- ✅ 完成 PRE-005 全量核查、四线 31 份分析、联合审查 4 份 → **共 35 份文档**
- ✅ 冻结申请 12 项契约、提出 18 项待裁定决策、8 项待真实测试事项
- ✅ 发现 5 个关键问题（含 1 个 P0 级阻塞：`PROJECT_ROOT` 硬编码）
- ✅ 建立 G1 隔离方案与 12 项验收标准、SSE 三证防伪规则
- ✅ 全程 R0/R1，零代码改动、零生产写入、零服务启动

### 8.2 本批次没做什么（逐条对照「17 项绝对禁止」）

| 禁止项 | 状态 |
|---|---|
| 改主仓业务代码 | ✅ 未做（`git status -- src/` 空） |
| 改生产 DB / `tasks.jsonl` / `plans/` | ✅ 未做（四文件 + 198 全一致） |
| 合并阶段 0.5 代码 | ✅ 未做 |
| 装生产依赖 | ✅ 未做（无新 venv、无 pip） |
| 改 `predictor.py` | ✅ 未做（`f8d6fd2997c1`） |
| 改 `teeth_viewer_web.html` | ✅ 未做（`c223d521f649`） |
| 改分割算法 / 牙位规则 / 产物语义 | ✅ 未做 |
| 删除旧前端 | ✅ 未做 |
| 执行 E1-E4 | ✅ 未做（只复核） |
| 宣布 G1/G2/G3 通过 | ✅ 未做（全部 `NOT_STARTED`） |
| 把文档完成记为 `IMPLEMENTED`/`ACCEPTED` | ⚠ **已注意**：本文档全部标 `IMPLEMENTED`（＝文档编制），**无一条 `ACCEPTED`** |
| 擅自改 `operation_id` 为 `task_id` | ✅ 未做（保持 `graph_thread_id:step_id`） |
| 只在文档定义权限、实际无条件执行 | ⚠ **风险已如实登记**（`R01`），未伪装为已解决 |
| 把普通字符串 token 当作已完成安全确认 | ✅ 未做（`R02` 明确「实现为零」） |

### 8.3 最终核验（本报告出具前实测）

| 检查 | 结果 |
|---|---|
| `git rev-parse HEAD` | `83c28979cd5d7d3bb80c605c42f3fb3f5c9180c3` |
| `git status -- src/` | **空** |
| `tasks.jsonl` | 48,167 B / `38ea250927a5` ✅ |
| `agent_context.db` | 503,808 B / `46805f36c421` ✅ |
| `src/ui/teeth_viewer_web.html` | 170,454 B / `c223d521f649` ✅ |
| `src/inference/predictor.py` | 97,803 B / `f8d6fd2997c1` ✅ |
| `output/agent/plans/` | 198 文件 ✅ |
| worktree | 4 个（无新增） |
| 端口 8000/8021/8031 | 无 LISTENING |
| 隔离目录 `D:\RE.0_v5_g1` / `_v5_fault_injection` | **不存在**（未擅自创建） |

### 8.4 状态

| 项 | 状态 |
|---|---|
| Batch 005 | **`NEEDS_REVIEW`** |
| Adapter 契约 | `READY_FOR_REVIEW`（**非 `FROZEN`**） |
| Adapter 实现 | `NOT_STARTED` |
| E1-E4 | `NOT_STARTED`（申请待批） |
| G1 | `NOT_STARTED`（申请待批） |
| G2 / G3 | `NOT_STARTED` |
| 生产环境 | **未变更** |

---

## 九、停止

**本批次到此结束。**

按指令要求：**不自动进入 Batch 006、不执行 E1-E4、不启动任何服务、不修改任何主仓代码、不宣布 G1/G2/G3 通过。**

等待用户：
1. 审查 35 份交付物
2. 对 F-01~F-12 给出「冻结 / 修改」
3. 对 D-01~D-18 + J-05/J-06 给出「采纳 / 另定」
4. 对 R2-1~R2-4 给出批准/否决
5. 对 G1-A1~A5 给出批准/否决（建议只批 A1+A2 做隔离验证）
6. 决定是否开启 Batch 006 及其范围

**在收到明确指令前，不进行任何后续动作。**
