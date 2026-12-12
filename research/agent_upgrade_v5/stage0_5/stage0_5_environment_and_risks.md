# 阶段 0.5 环境说明、清理规则与遗留风险

**批次**：`V5-BATCH-20261106-002`　**依据**：指令 §五（环境说明/清理规则/遗留风险）

---

## 一、环境说明

| 项 | 值 |
|---|---|
| 隔离 worktree | `D:\RE.0_v5_stage05_langgraph` @ `feature/v5-stage0.5-langgraph`（`main@83c2897`） |
| 独立 venv | `D:\RE.0_v5_stage05_langgraph\.venv_stage05`，Python 3.11.3 |
| Python 解释器（运行命令） | `D:\RE.0_v5_stage05_langgraph\.venv_stage05\Scripts\python.exe` |
| 依赖锁定 | `requirements-stage05.lock`（29 包）；安装源 `https://mirrors.cloud.tencent.com/pypi/simple/` |
| 验证入口 | `cd D:\RE.0_v5_stage05_langgraph && .venv_stage05\Scripts\python.exe stage0_5\run_all.py` |
| 单步驱动 | `.venv_stage05\Scripts\python.exe stage0_5\resume_driver.py start\|inspect\|resume\|reject\|badtoken\|crash\|recover` |
| 隔离数据 | `stage0_5/_isolated/`：`checkpoints.sqlite`、`operation_ledger.sqlite`、`task_root/run_*/output/agent/agent_context.db`、`logs/*.jsonl` |
| 证据输出 | `stage0_5/evidence/*.json` + `run_all_console.log`；主仓副本 `research/agent_upgrade_v5/stage0_5/evidence/` |
| 端口占用 | **无**（未启动任何 HTTP 服务，纯进程内验证） |
| 外部服务 | 无（不访问模型服务、不联网、无 API Key） |

## 二、隔离纪律（必须沿用到后续所有批次）

1. **所有测试必须使用隔离数据库**：`common.assert_isolated()` 强制校验路径；`IsolatedTaskAdapter(fresh=True)` 每次独立子目录
2. **不得导入** `src/server/v5_agent_api.py`：其 `v5_agent_api.py:35` 有无 provider 时用 `TaskService(PROJECT_ROOT)` 的兜底构造，会指向主仓生产库
3. 构造 `ChatStore` / `TaskService` 前必须显式检查 `root_dir`；二者 `__init__` 都会 `executescript` 或 `_recover_stale()`（P0-R1 根因）
4. 每次运行前后登记生产文件 SHA-256（`common.production_hashes()`，只读）
5. 生产数据写入必须重新获得明确授权

## 三、清理规则

| 对象 | 规则 | 原因 |
|---|---|---|
| `stage0_5/_isolated/` | **保留**（不删除） | 审计证据：checkpoint、幂等台账、日志、进程重启链 |
| `stage0_5/evidence/` | **保留** | 交付证据 |
| `.venv_stage05/` | 保留至用户审查结束；审查通过后可选删除（重建命令见 §一） | 可复现验证 |
| 隔离 worktree | **保留至用户审查结束**；不得自行 `git worktree remove` | 用户需复核代码与证据 |
| `stage0_5/_isolated/logs/*.jsonl` | 追加写，不覆盖 | 手册 §2.5 保留现场 |
| `reset_isolated()` | 只 `DELETE FROM` 清空台账表，**不删除文件、不 rmtree** | 沙箱 safe-delete 拦截 + 跨进程 SQLite 共享语义 |
| 清理前 | 必须先归档 `evidence/` 与 `logs/` 到主仓报告目录 | 证据不丢失 |

⚠ 本批次**未执行任何清理动作**，隔离 worktree、venv、数据、日志全部原样保留。

## 四、遗留风险登记

| ID | 风险 | 级别 | 影响 | 建议处置 | 状态 |
|---|---|---|---|---|---|
| `S05-R01` | Checkpoint 与 TaskService 双持久化无事务，异常注入未验证 | **P1** | 可能产生「图已完成但任务 RUNNING」等不一致 | 正式集成前补 4 类异常注入测试（适配建议 §六） | OPEN |
| `S05-R02` | `TaskService._recover_stale()` 在服务启动时把遗留 RUNNING/CREATED/PLANNING 标 INTERRUPTED，与 LangGraph 恢复可能冲突 | **P1** | 恢复流程状态冲突 | 集成前定义「谁负责恢复」；`service.py:44` 实例化副作用需显式化 | OPEN |
| `S05-R03` | `plan_snapshots` 历史版本表仍不存在；Checkpoint 不能替代 Plan 版本历史 | **P1** | G3/G7 Plan 版本追溯缺口 | 按 `api_contract_implementation_matrix.md` §五在 G7 交付，本批次未实施 | OPEN |
| `S05-R04` | 全部工具为模拟工具，未验证真实 `UnifiedToolService` / 分割 / QC 接入 | **P1** | 不得据此宣称医学业务闭环 | G3/G4 真实工具回归 | OPEN |
| `S05-R05` | `pydantic==2.14.3`（隔离）与生产 `.venv` 版本兼容性未核对 | P2 | 正式集成依赖冲突 | 集成前在隔离环境做依赖并存冒烟 | OPEN |
| `S05-R06` | LangGraph 0.2.x → 1.x API 变化（节点命名约束、interrupt/Command） | P2 | 升级需重跑 10 套验证 | 锁定 0.2.76，升级走变更流程 | OPEN |
| `S05-R07` | `finish_task()` 重复调用会重复写终态事件 | P2 | 事件序列冗余 | `service.py:459-471` 加幂等约束（需授权改代码） | OPEN |
| `S05-R08` | `operation_id` 当前用 `graph_thread_id` 派生，建议改 `task_id` | P2 | 跨图重建稳定性 | 适配建议 §四，G2 契约冻结时定稿 | OPEN |
| `S05-R09` | 首次 pip 默认源解析超时（7m26s 未完成） | P3 | 环境效率 | 已用国内镜像解决，记录于技术验证报告 §二 | MITIGATED |
| `S05-R10` | 沙箱 safe-delete 拦截 `Path.unlink()` | P3 | 隔离重置方式 | 已改为清空表，不删文件 | MITIGATED |
| `S05-R11` | 主仓未安装 langgraph/langchain，验证结论**不代表生产环境可运行** | **P1** | 禁止直接接入 | 正式集成需单独授权 + 隔离冒烟 | OPEN |

## 五、与四主线的关系

| 线 | 本阶段 0.5 的作用 | 下一步前置 |
|---|---|---|
| A | 主责，10 项验证完成 | 用户审查 + G2 契约冻结 + 异常注入补测 |
| B | 无代码改动；SSE 阻断项设计已产出 | `sse_protocol_remediation_design.md` 用户裁定 |
| C | 无代码改动；迁移矩阵已交付 | G2 统一 Adapter 契约冻结 |
| D | 隔离纪律、测试证据、风险登记 | 把 10 套验证纳入回归体系（需授权） |

## 六、未知项（不伪装成已解决）

1. 生产 `.venv` 的 `pydantic` 版本 → UNKNOWN（未读取，避免跨环境污染）
2. LangGraph 1.x 的具体 API 差异 → UNKNOWN（未安装测试）
3. 真实 `UnifiedToolService` 与 `IsolatedToolRegistry` 的接口重合度 → UNKNOWN（未做适配映射）
4. 23 个独立 PID 中部分来自失败轮次，去重后的最小必要进程数 → UNKNOWN（日志可查，未做精确归因）
5. `SqliteSaver` 在高并发 checkpoint 写入下的锁行为 → UNKNOWN（未做压力测试）
