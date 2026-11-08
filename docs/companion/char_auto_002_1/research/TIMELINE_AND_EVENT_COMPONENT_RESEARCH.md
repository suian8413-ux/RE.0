# TIMELINE_AND_EVENT_COMPONENT_RESEARCH.md — 方向 C：时间线与事件组件

内部核验：无现成时间线组件（V4 时间线在旧 UI 内嵌）。数据源 task_events 结构化（ts/event_type/step_id/status/detail/task_id）。
外部候选：Timeline 组件库（如 vis-timeline，Apache-2.0，但为甘特/区间场景，重量 600KB+）；日志查看器（无匹配）；Activity Feed（CSS 模式无库必要）。
裁决：**BUILD_IN_HOUSE 轻量时间线**（tl-row + 类型过滤 chips，~40 行）——POC 实测渲染真实事件（工作台时间线展示 task_ws_* 真实序列）。过滤按 kind（info/tool/success/warn/error）。
