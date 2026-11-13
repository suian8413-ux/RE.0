# 03 数据库迁移报告

## 架构（融合后）

- 事实库 `output/agent/agent_context.db`：imaging m4 版本化迁移框架
  （v1→v6 特征探测、构造期迁移、备份 `backups/`、WAL、事务、`_strict_write`）
  + main 事件监听器五件（post-commit 旁路通知）。
- 派生库 `artifacts/artifact_registry.sqlite3`：可重建、不备份。
- 票据账本：进程内 GrantAuthority（不落盘，重启失效=有意设计）。

## 回归证据（融合树实测，logs/phase2_regression.log）

| 套件 | 结果 |
|---|---|
| A1 版本化迁移链（旧库自动升级） | PASS |
| A2 samples/task_artifacts 数据模型 | PASS |
| A3 reconcile 与「文件先于库」写序列 | PASS |
| A4 启动恢复与实例标识 | **PASS=155 FAIL=0** |
| A5 路径安全（注入/越界/符号链接） | PASS |
| 十项故障注入（锁竞争/断电窗口/并发首建等 77 场景） | PASS |
| B1 产物查询 API | PASS |
| D1 工作台 / E1 启动恢复 UI | PASS（13+12 项） |
| M5-B 功能完整性 36 场景 | **PASS=36 FAIL=0** |
| 真实链路 G3（写入真实库+registry） | 41/41 |

## 事件通知融合验证

- store 监听器：幂等注册/异常不外溢/post-commit 顺序——
  test_character_workspace_api（19/19，W8/W9 真实事件时间线）+
  test_char_full_chain L12（毒监听器不阻断写库）。
- 跨任务 recent_events(80)（Character 工作台数据源）实读验证。
- keepalive/resync/实例标识：A4 155 项 + 浏览器启动恢复横幅实测。

## 故障注入边界

不允许只凭正常启动认定可靠 → test_fault_injection（77 场景，十类：
并发首建抢写锁/迁移中断/备份损坏/写库中断电窗口/reconcile 补偿等）全过。
历史坑（WAL 抢锁、CRLF、3.11 f-string）已由 imaging 线修复并随框架继承。

## 融合树特有验证

- 真实业务库在多轮服务重启（20:51/20:59/21:05 三次）后启动恢复横幅
  状态正确（待重新确认 3→4），任务/事件零丢失。
- 同库上 8 次真实任务完成写入（truth×3/g3/browser×3/recover×2），
  task_artifacts 边与产物登记一致（G3-40 无「有边无行」断裂）。

结论：**数据库统一架构 PASS**（已知限制见 12）。
