# 05 数据库持久化审计（Phase 3）

对象：output/agent/agent_context.db（融合树真实业务库）+ persistence 框架。

## 实测状态

| 项 | 实测 | 结论 |
|---|---|---|
| journal_mode | **wal** | ✅（并发读写前提） |
| user_version | **6**（迁移链顶端） | ✅ |
| 表结构 | tasks(plan_json/sample_id/worker_id/issuer_instance_id…)/task_events/task_artifacts/samples/files/conversations | ✅ 与 M4-A2/A4 契约一致 |
| backups/ 目录 | 空 | 本树无旧库升级发生（新建即 v6）；备份机制由 A1（迁移链 116 项）+ 故障注入覆盖 |
| 构造期迁移先于监听器 | store.py `super().__init__`（迁移）先于 listener 容器 | ✅ |

## 套件证据（2026-11-09 复跑）

- A1 版本化迁移链 **116/116**（含旧库特征探测逐级升级、备份、失败回滚）
- A3 reconcile 与「文件先于库」写序列 **73/73**
- A4 启动恢复与实例标识 **155/155**（五类启动分流/跨实例诊断/keepalive/resync）
- A5 路径安全 **85/85**（2 SKIP=Windows 文件级 symlink 特权，登记项）
- 故障注入 **77/77**（并发首建抢锁/迁移中断/断电窗口/reconcile 补偿等）

## 事务与并发

- _strict_write + 事务内行数校验（COMMIT 前失败即回滚，M4-A 审查修复继承）
- 迁移链 locked/busy/readonly 有界重试（WAL 抢锁历史坑已修）
- _retry_write 四次退避；监听器通知严格 post-commit（重试期间不通知）

## 进程重启持久性（真实库取证）

- 融合树服务历经 3 次重启（11-08）+ 今日 1 次重启：任务/事件/边零丢失；
  启动恢复横幅状态与库一致。
- 任务状态分布实测：COMPLETED 8 / CREATED 1 / WAITING 4 / INTERRUPTED 5
  （workflow 测试夹具）/ FAILED 0。

## 版本兼容性

- v1→v6 特征探测（M1.1 的 4 表旧库→v6）由 A1 覆盖；生产切换前建议
  按切换申请书先做一次生产库演练（14 章前置条件 2）。

结论：**数据库持久化可靠（工程面）**。
