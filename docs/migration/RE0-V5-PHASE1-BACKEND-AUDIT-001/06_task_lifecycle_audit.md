# 06 任务生命周期审计（Phase 3）

## 状态机覆盖（代码路径 + 真实库 + 套件三重验证）

| 状态/迁移 | 代码落点 | 证据 |
|---|---|---|
| 创建 | TaskService.create_task / V5Agent._ensure_task | M5-B 36 场景；真实库 18 任务 |
| 等待确认 | _await_confirmation（chat 步骤级）+ 详情端点（任务级） | 今日复验：双路径签发/消费 |
| 执行中 | confirm → RUNNING；事件流 step_started（D3 渲染） | 浏览器 + truth_e2e |
| 成功 | 全步 succeeded + _verify 通过 → COMPLETED | 真实库 8 例全对账（见 07） |
| 失败 | 步骤失败/_verify 不过/异常 → FAILED（_run 兜底必落库，绝不假 RUNNING） | 合成复验：manifest 核验失败→FAILED |
| 中断 | INTERRUPTED + artifact_state（五类启动分流） | A4 155 项 |
| 取消 | cancel（运行中=安全点停止；终态=幂等返回） | service.cancel + m5 场景 |
| 恢复 | 重启 resync/实例归属判定/重签票 | A4 + 浏览器两度闭环 |
| 终态保护 | TaskStore.TERMINAL + 终态凭据作废 + cancel 幂等 | 单测 11/11 |

## 事件系统

- task_events 持久化：真链每步 task_created/needs_confirmation/started/
  succeeded/finished 全落库（truth_e2e 事件序列逐条核对）。
- 事件顺序/完整性：event_id 自增；recent_events 时间正序；D3 增量去重。
- SSE：/api/tasks/<id>/events 流式端点在位（600s deadline + done 帧）；
  前端当前用 2s 轮询（payload 自带 events），SSE 为升级路径——
  「SSE 降级=轮询可用」成立。
- 刷新恢复：浏览器实测事件重放 + 恢复确认闭环（两度）。

## Task / Manifest / QC / task_artifacts 一致性（真实库对账）

- COMPLETED 6 例抽查：**边数=27 全一致、manifest.json 全部在盘**；
- FAILED/INTERRUPTED：边=0（无虚假关联）；
- G3-40 断言「无有边无行断裂」今日复跑通过；
- task↔产物关联端点 27/27（今日真链）。

## 已知边界（登记不阻断）

- 启动恢复报告为进程级缓存（运行中新 WAITING 任务不在报告内，
  ?recheck=1 可强查）——R-03。
- SSE 端点无 Last-Event-ID 断线续传（前端走轮询故未触发）——既有设计。

结论：**任务生命周期完整，状态与产物一致**。
