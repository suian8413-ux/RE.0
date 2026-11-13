# G7-READY — 回滚方案

> 原则：正式切换不删除 V4；任何时点可 30 分钟内回到 V4 服务。

## 1. 回滚资产

| 资产 | 位置 | 说明 |
|---|---|---|
| V4 代码 | main 分支（1af17d0）+ V4 路由零修改 | V4 入口 `/segment`、`/api/files`、`/output` 在迁移分支中也原样保留 |
| V4 权重 | `lower_unet_best.pth` / `upper_unet_best.pth` / `jaw_classifier_latest.pth` | 共享，无版本分叉 |
| V5 数据库 | `output/agent/agent_context.db`（事实库）| 回滚时**保留不删**（历史可查） |
| V5 派生库 | `artifacts/artifact_registry.sqlite3` | 可由磁盘 reconcile 重建（ADR-001），回滚无依赖 |
| 备份演练 | `backups/rehearsal_20261108_164011/` | 本轮真实演练产物（integrity ok，行数与活库一致） |

## 2. 回滚触发条件（任一即回滚）

- V5 服务不可恢复性故障 > 15 分钟；
- 产物完整性校验出现无法解释的 FAIL；
- 数据库迁移后出现数据丢失；
- 医学方在观察期内提出安全性异议。

## 3. 回滚步骤（演练过数据库部分）

1. 停 V5 服务入口（进程级，已演练）；
2. 恢复 `agent_context.db`：从最近备份覆盖（演练：integrity_check ok、行数对账一致）；
3. 派生库无需恢复——`reconcile` 可从磁盘全量重建（A3 73 项验证）；
4. V4 入口从未被修改：直接重启 V4 服务即恢复原服务（无需代码回退）；
5. 观察期：V5 数据保留供事后分析，不清理。

## 4. 尚未演练、需在切换窗口执行的部分

- [ ] V4 服务在合并 main 后的生产环境启动验证；
- [ ] 端口/入口切换的实际操作（nginx/启动脚本层面，视部署形态）；
- [ ] 切换后 72 小时观察期流程。

## 5. 演练证据

`backups/rehearsal_20261108_164011/rehearsal_evidence.json`：
两库 integrity=ok；agent_context（files 123 / tasks 31 / events 234 / task_artifacts 170）、
registry（artifacts 286 / qc 44 / samples 10）与活库行数完全一致。
