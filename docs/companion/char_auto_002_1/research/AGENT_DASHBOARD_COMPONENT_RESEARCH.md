# AGENT_DASHBOARD_COMPONENT_RESEARCH.md — 方向 B：Agent 监控组件

内部优先核验：V5 已有 taskBadge/Plan 卡/stepper/12 态徽标——Agent 监控所需组件 80% 已存在。

外部候选（确实缺失的聚合视图部分）：
| 候选 | 许可 | 裁决 |
|---|---|---|
| Grafana/监控面板类 | AGPL/重 | 引入即巨依赖，违反"不引入大型依赖" → 淘汰 |
| React 状态仪表盘模板 | 各异 | RE.0 无 React → 淘汰（§14.3 不换框架） |
| 自建轻量 kv/列表/时间线（复用 v5 组件） | 0 依赖 | **✅ BUILD_IN_HOUSE**（POC：工作台页实测渲染真实数据） |
