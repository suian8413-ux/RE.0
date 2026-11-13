# 06 D3 进度反馈报告

## 契约落地（P5）

三层反馈全部真实数据驱动，**不伪造百分比**：

1. **步骤级事件**：workbench 轮询升级——每 2s 拉任务详情（payload 自带
   `events` 全量 + `progress{done,total}`），增量渲染 task_events
   （event_id 去重），15 词事件映射为人类可读行：
   `⏳ 开始：run_segmentation` / `✔ 完成：…` / `⏸ 等待确认：…` /
   `⛔ 授权被拒（未执行）：…` / `■ 任务结束：COMPLETED`。
   消除 step_started 后 91 秒长反馈空白。
2. **任务级徽标**：RUNNING → `运行中 · n/m 步 · 已耗时 Xs`（耗时自
   task_started 事件的服务器时间戳，非前端估计）；同步执行窗口内
   （任务行状态仍 WAITING）从事件流推断执行阶段（step_started 未闭合
   =执行中），徽标不再卡死「等待确认」。
3. **等待表现**：非确定性等待——真实阶段 + 已耗时 + 持续事件流；
   无模型内部进度源，不制造假百分比（`step_progress` 契约维持
   P5 默认关闭裁定）。

## 浏览器实测证据（8133 真实页面）

- 确认后事件行实时出现（[20:46:17] ⏳ 开始：run_segmentation →
  [20:46:40] ✔ 完成：segment）。
- 刷新后历史事件从持久化 task_events 完整重放（[20:45:54]→[20:46:40]
  四行），不丢不编。
- 恢复执行期事件行（[21:03:20] ⏳ 开始：登记分割产物 → ✔ → ⏳ 开始：
  分割结果质量检查 → ✔ → ■ 任务结束：COMPLETED）。
- 断线容错：单次轮询失败静默重试（try/catch，下轮恢复）。

## 字段统一

- 确认链双字段：前端统一 `confirmation_token`（main 的 `.token` 废除），
  UI 静态守卫 C4 锁定。
- 状态词双形（B006-R01）：`WAITING_CONFIRMATION`（chat 响应短形）与
  `WAITING_FOR_CONFIRMATION`（任务库长形）在 states.js 与 renderPlan
  门禁两形齐备——历史挂起任务不再「无状态无按钮」。

结论：**D3 真实进度反馈 PASS**。
