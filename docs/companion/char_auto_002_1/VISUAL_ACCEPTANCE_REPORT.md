# VISUAL_ACCEPTANCE_REPORT.md — 视觉验收（如实口径）

| 项 | 结果 |
|---|---|
| IAB 截图 | ❌ 三次尝试均 3s surface 超时（环境限制；DOM 快照一切正常）——**视觉截图 NEEDS_RUNTIME_VERIFICATION** |
| 替代验证 | DOM 快照 + Computed 布局几何：① 全局组件左下浮动与 3D 视口/聊天/底部面板无交叠；② 工作台 7 分区真实数据渲染（总览统计/时间线 18 事件/桌宠健康全字段）；③ 合并后 main 上生产 DB 真实等待任务驱动 ✋ 等待确认态（网页徽标+组件 pill+桌宠通道 attention 三端同源）；④ 状态 glyph 随态切换（💭/✋/⚙️） |
| 用户自查通道 | dev server 已交付：`python scripts/dev_server.py`（端口 8124/RE0_DEV_PORT 可配）→ 浏览器打开 /v5/pages/character.html 与 /v5/pages/workbench.html 自行截图 |
