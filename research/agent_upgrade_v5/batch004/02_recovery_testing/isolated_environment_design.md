# 隔离环境设计（A004-02 R2 申请配套）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：A004-02（子件 3/5）｜权限 R1（设计）｜状态 **NEEDS_REVIEW**｜证据等级 VERIFIED（依据）/ UNVERIFIED（未实施）
**目标**：定义全新隔离目录、独立数据库、副作用拦截与证据保留，满足指令 §6.3
**执行内容**：只读参考 `stage0_5/common.py:26-34,40-53`、`store.py:402-406`、`service.py:44`、`v5_agent_api.py:35`
**测试命令**：无｜**证据路径**：`r2_authorization_request.md` §3~§5
**风险**：构造有副作用对象前必须完成路径隔离检查｜**未完成**：环境创建需 R2 批准｜**权限使用**：R1｜**生产数据前后核对**：零变化｜**下一步**：用户批准 R2

## 1. 目录与数据库（全新，不复用任何历史库）

```text
D:\RE.0_v5_fault_injection\            ← 新 worktree，新分支自 main@83c2897
  .venv_fi\                            ← 独立 venv（Python 3.11.x）
  fault_injection\
    common.py / adapters.py / workflow.py / driver.py / run_all.py
    evidence\
  fi_data\                            ← 全新隔离数据根
    checkpoints.sqlite                ← LangGraph Checkpointer（独立）
    operation_ledger.sqlite           ← 幂等台账（独立）
    task_root\output\agent\agent_context.db   ← TaskService/ChatStore（独立）
    logs\*.jsonl                      ← 追加写，不覆盖
```

**三条硬约束**：
1. **不得复用** `D:\RE.0_v5_stage05_langgraph\stage0_5\_isolated\` 的历史数据库（指令 §6.3）
2. **不得复用**生产 `root_dir`（`D:\RE.0`）
3. 三个 SQLite **物理分离**（`batch003/02_agent_line/langgraph_taskservice_consistency_design.md` §1 已论证混用会产生锁竞争）

## 2. 副作用拦截（关键）

| 风险源 | 真实行为 | 拦截设计 |
|---|---|---|
| `ChatStore.__init__` | `store.py:402-406` `connection.executescript(_CHAT_SCHEMA)` —— **实例化即 DDL** | 构造前断言 `root_dir` 在隔离根内；由 `assert_isolated()` 统一检查 |
| `TaskService.__init__` | `service.py:44` 无条件调 `_recover_stale()`（`:46-86`，可能 UPDATE/INSERT） | 同上；且不在生产进程内构造 |
| `v5_agent_api.py:35` | 无 provider 时 `TaskService(PROJECT_ROOT, ...)` 兜底指向生产库 | **禁止导入** `src/server/v5_agent_api.py`；测试代码只导入 `src.agent.*` 中显式受控模块 |
| `store.py:85` | `db_path = root/"output"/"agent"/"agent_context.db"` | 用隔离 `task_root` 作为 root，路径可静态推导并断言 |
| 测试写 JSONL | `taskstore.py:35-66 record_task` 会追加 `tasks.jsonl` | 隔离 root 下允许；生产路径由白名单拒绝 |
| 真实分割 | `run_segmentation` 会加载权重、写 `output/` | 测试只用 mock 工具；**禁止导入 `ProjectToolbox` 生产装配** |

**统一检查函数（设计）**：`assert_isolated()` 校验 `sys.prefix`、所有可写路径前缀、生产路径黑名单，失败即 `AssertionError` 终止；参照 `stage0_5/common.py:26-34` 并在本批次加强（增加生产路径黑名单显式表）。

## 3. 生产数据保护（只读核对）

| 项 | 设计 |
|---|---|
| 运行前 | 记录 `tasks.jsonl`、`agent_context.db`、`predictor.py`、`teeth_viewer_web.html` SHA-256 + plans 数量 |
| 运行后 | 再次记录并比对；不一致立即停止并报告 |
| 覆盖范围 | 扩展到 4 文件 + plans（改进阶段 0.5 仅 2 文件 × 2 时刻的不足，`B003-U10`） |
| 时区 | 全部用本地 GMT+8 并显式标注（改进 `production_integrity_evidence_review.md` 的 UTC/GMT+8 换算推断） |
| 禁止 | 连接生产 SQLite、写生产 JSONL、修改 `plans/`、数据库恢复/迁移 |

## 4. 证据保留（吸取 `B003-OBS-04` 教训）

| 证据 | 保存方式 |
|---|---|
| 测试代码 | 保留在隔离 worktree `fault_injection/`（不删除） |
| 测试命令 | 写入 `evidence/commands.txt`（含解释器绝对路径） |
| 控制台日志 | **追加写**，每轮独立文件名带轮次/时间戳，**绝不覆盖**（阶段 0.5 前两轮 console 被覆盖的教训） |
| DB 前后哈希 | `evidence/db_hashes_before.json` / `after.json` |
| 故障注入记录 | `logs/injection.jsonl`（注入点、异常类型、时间、PID） |
| 测试结果/恢复结果 | `evidence/e1~e4_result.json`、`evidence/recovery_result.json` |
| 清理报告 | `evidence/cleanup_report.md`（说明保留了什么、未删除什么） |
| 主仓归档 | 建议把 `logs/` 与 `evidence/` 复制一份到主仓 `batch004/evidence/`（需 R2 批准后执行，避免阶段 0.5「隔离日志未归档主仓」重演） |

## 5. 进程模型

`driver.py` 每个子命令为**独立进程**（参照 `stage0_5/resume_driver.py:124-125` 记录 PID），支持 `e1/e2/e3/e4/recover`；crash 用硬退出模拟（参照 `workflow.py:185 os._exit(7)`）。日志必须记录**退出码与退出时间**（改进阶段 0.5 `resume_driver.jsonl` 只有 `process_start`、无 exit 事件的不足 → `B003-U04`）。

## 6. 环境状态

| 项 | 状态 |
|---|---|
| 设计 | 完成（本文件） |
| 实际创建 worktree / venv / 数据库 | **未创建**（需 R2 批准） |
| 依赖安装 | **未执行**；如需安装仅允许在隔离 venv，且不得安装到生产环境（用户严格禁止第 7 条） |
| 生产依赖影响 | 零（设计上完全隔离） |

## 7. 风险与未完成

- 若 `assert_isolated()` 实现有漏洞，最坏情况可能误写生产库 → 需代码审查 + 运行前 dry-run 校验
- `os._exit` 硬退出可能使 SQLite WAL 未 checkpoint，恢复读取需容错
- 全部环境创建与测试执行需 **R2 明确批准**；本批次仅设计
