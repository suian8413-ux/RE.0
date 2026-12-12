# 批次 `V5-BATCH-20261106-002` 审查报告

**日期**：2026-11-06 21:55 (GMT+8)　**依据**：《阶段 0 G0 审查决策与后续执行指令》§八「完成后停止，提交审查报告」
**结论**：**10 项交付全部完成；阶段 0.5 真实执行通过（124/124）；G0 保持条件通过，4 项 P0 全部保留；本批次到此停止，未启动业务代码实施。**

---

## 一、10 项交付逐项核对（每项附真实路径与可复核证据）

| # | 交付要求 | 文件（相对 `research/agent_upgrade_v5/`） | 核心结论 | 证据 |
|---|---|---|---|---|
| 1 | G0 条件关闭计划 | `phase0_v2/g0_condition_closure_plan.md` | 4 条 P0 各定义关闭验收条件、关闭前禁止事项、责任人；**本批次不关闭任何 P0** | §关闭条件总表 |
| 2 | 数据库基线与变更事件补充报告 | `phase0_v2/db_baseline_change_event_report.md` | 旧 `247fc0a7…` 与新 `46805f36c421` **并列保留**；变更事件 `DB-CHG-20261106-175217`（17:52:17，服务重启）；代码路径 `v5_agent_api.py:42 → store.py:402-406`；`chat_messages` DDL/3 索引/0 行/读写调用点；**`_recover_stale()` 本次零记录写入实证** | `immutable=1` 只读查询：`tasks` 38 行分布与 R0 一致、`task_events.max(ts)=2026-11-05 13:35:29`、`task_interrupted` 3 条均为 11-05 |
| 3 | API 契约与实现差异矩阵 | `phase0_v2/api_contract_implementation_matrix.md` | 契约 20 URL 逐项五态：**已实现 10 / 部分 4 / 未实现 3 / 契约废弃建议 2 / 待决策 1**；实现中契约外 19 条规则分组处置；**无空壳接口**；四方交叉核对 10 项 | `A1U3_api_contract_final.md`、`A0_http_api_design.md`、`app.py`(1338)、`v5_agent_api.py`(343)、`api_client.js`(78) |
| 4 | SSE 协议修复设计 | `phase0_v2/sse_protocol_remediation_design.md` | 四方冲突事实；4 方案对比（推荐 B：后端零改动 + 前端 EventSource）；T1~T11 验收用例；**5 条阻断规则 BR-1~BR-5** | `app.py:539-569` 真实 SSE、`api_client.js:23,67` JSON 消费、契约 `:29` vs `:88` 自相矛盾 |
| 5 | G0-G8 门禁更新 | `phase0_v2/gate_g0_g8_definition.md` | 按用户新定义重建 9 门禁；阶段 0.5 降为 G7 前置验证；明确「占位页面/静态按钮/硬编码示意数据/契约声明」伪完成禁令 | §门禁总表 + 门禁变更记录 |
| 6 | V4.3.1 功能迁移矩阵 | `phase0_v2/v431_migration_matrix.md` | **20 个 feature × 20 字段全填**；五类分类（原样 3 / 适配 12 / 重构 2 / 暂缓 1 / 批准后才可废弃 2）；禁止因不美观/结构差删除功能；`LEG-TASK-002` 标 FAILED+BLOCKING | 每项第 3~20 项均带真实行号/函数名/API |
| 7 | 四主线任务板 | `phase0_v2/four_line_task_board.md`（批次 002 章节）+ `progress/task_board.md` | A 线 A-00~A-09 全部 `ACCEPTED`（真实证据）；B/C/D 线状态逐项更新；8 条并行约束落地 | 各表「当前状态」列 |
| 8 | LangGraph 隔离验证报告 | `stage0_5/stage0_5_technical_validation_report.md` + 4 配套（架构适配建议 / 环境与风险 / 代码清单 / 证据与锁文件） | **10 项验证真实执行，124 passed / 0 failed，退出码 0**；23 个独立 PID 的真实进程重启；生产哈希前后不变 | `stage0_5/evidence/test_results.json`、`T01~T10.json`、`run_all_console.log`、隔离 `logs/*.jsonl` |
| 9 | 文件所有权与冲突登记 | `phase0_v2/file_ownership_conflict_register.md` | 16 类路径所有权表；`app.py` 共享文件专项规则；8 项冲突登记（SSE 为 BLOCKING）；合并前 9 项检查清单；**本批次无并发写同一关键文件** | §一~§四 |
| 10 | 更新后的主进度台账 | `progress/master_progress.md` + 其余 7 份 | G0-G8 状态、P0 登记表、四主线进度、生产基线、10 项交付清单全部更新 | 8 份台账末尾批次 002 章节 |

**附加交付**：`phase0_v2/V5-BATCH-20261106-002.md`（批次记录）、`stage0_5/requirements-stage05.lock`（29 包纯净锁定）、`stage0_5/evidence/` 13 个证据文件。

---

## 二、阶段 0.5 真实执行摘要（非文档推演）

| 项 | 结果 |
|---|---|
| 独立 worktree | `D:\RE.0_v5_stage05_langgraph` @ `feature/v5-stage0.5-langgraph`（自 `main@83c2897`） |
| 独立 venv | `.venv_stage05`，Python 3.11.3，`include-system-site-packages=false` |
| 依赖 | `langgraph==0.2.76`、`langchain-core==0.3.29`、`langgraph-checkpoint-sqlite==2.0.1`（纯净重建 + 锁定） |
| 验证 | T01 环境 / T02 模型 8 项 / T03 StateGraph / T04 Tool Registry / T05 Interrupt / T06 Checkpoint 进程重启 / T07 TaskService 同步 / T08 幂等 / T09 动态重规划 / T10 门禁 |
| 断言 | **124 passed / 0 failed** |
| 关键实证 | ① `start → crash(os._exit(7)) → recover` 跨 **23 个独立 PID**，同 `thread_id` 恢复，3 个 operation 各 **1 次** handler 调用（无重复工具执行）；② 独立 `inspect` 进程读 `get_state()` 仍见等待确认状态；③ 错误 token / 用户拒绝均 0 工具执行；④ `plan_version 1→2` 且已成功步骤不重跑；⑤ 真实 `TaskService` 隔离落库、事件序列完整、单事实源 |
| 三条边界 | LangGraph 不取代 TaskService ✅ / Checkpoint 不取代 Plan Snapshot ✅ / 模型不绕过 Tool Registry ✅ |
| 失败处理 | 3 轮（49/15 → 109/3 → 124/0），根因与修复逐项记录；**未跳过测试、未删断言、未改测试预期** |

---

## 三、P0 问题登记表（指令 §一第 4 条：全部保留）

| ID | 状态 | 本批次是否关闭 |
|---|---|---|
| P0-R1 生产 DB 变更 | **OPEN** | ❌ 否（仅补齐证据与隔离纪律，关闭需用户确认控制生效） |
| P0-R2 契约与实现差异 | **OPEN** | ❌ 否（矩阵/设计已交付，关闭需契约冻结 + SSE 阻断项通过） |
| P0-R3 阶段顺序与门禁 | **OPEN** | ❌ 否（门禁已发布，关闭需 G1 真实运行验收） |
| P0-R4 阶段 0.5 授权 | **IN_PROGRESS** | ❌ 否（验证完成，待用户审查报告） |

**G0 保持 `PASS WITH CONDITIONS`，未升级无条件 PASS；未因条件通过自动启动全部业务代码实施。**

---

## 四、授权边界与合规声明（指令 §九）

| 检查 | 结果 |
|---|---|
| 主仓业务代码改动 | **0**（`src/` 零改动；验证代码仅在隔离 worktree） |
| 生产 SQLite 写入 | **0**；`agent_context.db 46805f36c421…` 运行前后完全一致 |
| 生产 JSONL 写入 | **0**；`tasks.jsonl 38ea250927a5…` 前后一致 |
| 生产 `plans/` | 198 个未变 |
| `predictor.py` / `teeth_viewer_web.html` | 哈希 `f8d6fd2997c1` / `c223d521f649`，零改动 |
| 删除旧前端 / 改核心算法 / 改牙位·产物·QC 语义 | 未发生 |
| 调用真实分割工具 | **0 次**（全部 `mock_*` 隔离模拟工具） |
| 隔离结果接入生产服务 | **未接入**；未启动 Flask（8000/8021 全程无监听） |
| 删除历史哈希 / 异常记录 | 未删除；旧基线 `247fc0a7…` 与变更事件记录并列保留 |
| 把本次变化描述为纯只读 | **未**；DB 补充报告明确声明「不是纯只读操作」 |
| Git 提交 / 合并 | 0（新增为未跟踪，交用户审查） |

---

## 五、需用户审查/裁定的事项（后续全部阻塞于此）

| # | 事项 | 建议 | 关联门禁 |
|---|---|---|---|
| 1 | **审查阶段 0.5 技术验证报告**，决定是否关闭 P0-R4 | 建议通过；但明确「不代表生产可运行、不代表医学业务闭环」 | G7 前置 |
| 2 | 裁定 7 项契约待决策 D-01~D-07（**尤其 SSE 方案 D-05**） | 建议方案 B（后端零改动 + 前端 EventSource） | G2/G7 |
| 3 | 冻结修订版 API 契约（v2.1）与一致性矩阵 | 以代码为实现事实权威、修订契约为目标行为权威 | G2 |
| 4 | 冻结统一 Adapter 契约（迁移矩阵各节第 17 项草案） | 冻结后方可启动 B/C 线代码实施 | G2 |
| 5 | 授权 G1 重新验收（启动服务 + 浏览器证据） | 历史首屏已追认但不认定通过 U3 | G1 |
| 6 | 确认「任何生产 DB 写入需重新授权」控制生效 → 关闭 P0-R1 | 建议先补隔离纪律的运行时强制（如 `ChatStore` 显式 `ensure_schema()`） | G0 |
| 7 | 受保护文件 4 项旧缺陷修复（需单独授权） | 提交证据+影响+方案+回滚后再申请 | C-10 |
| 8 | 是否补做 A-11 异常注入测试（checkpoint↔TaskService 双写不一致） | 建议正式集成前必做 | G7 |

---

## 六、未决未知项（不伪装成已解决）

1. 生产 `agent_context.db` +20480 B 的精确页级 diff（需 R0 快照副本）→ UNKNOWN
2. `diagnostic_write` 事件（生产库 1 条）写入者 → UNKNOWN
3. 生产 `.venv` 的 `pydantic` 版本与隔离环境兼容性 → UNKNOWN（未读取，避免跨环境污染）
4. 全部 36 个主仓测试当前通过/失败全貌 → UNKNOWN（按隔离纪律仅跑已证明隔离者）
5. 旧 UI 4 项缺陷、3D dispose 缺口、弹窗 resize → 静态推断，未浏览器实跑 → UNKNOWN
6. `plan_snapshots` 是否在其他 worktree 实现 → UNKNOWN
7. 真实工具链接入 LangGraph 的适配重合度 → UNKNOWN（本批次全为模拟工具）

---

## 七、结论

本批次按指令完成 **10 项交付**，其中阶段 0.5 为**真实隔离执行**并通过 124 项断言。所有结论均附真实文件路径、函数位置、测试结果或其他可复核证据；所有 P0 保留；未越权执行任何禁止项。

**按指令「完成后停止，提交审查报告」——本批次到此停止，不自动推进下一阶段业务代码实施。**
