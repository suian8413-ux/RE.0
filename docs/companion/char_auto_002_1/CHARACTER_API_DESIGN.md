# CHARACTER_API_DESIGN.md — 接口设计

| 端点 | 方法 | 说明 |
|---|---|---|
| GET /api/v5/character | GET | 快照+Adapter 报告+最近 80 事件+桌宠健康+测试 Agent 状态；首访自举装配 |
| POST /api/v5/character/test | POST | `{action:"reset"}` 或 `{target:<8 目标>, tool?}`；隔离 Manager；非法目标 400；未挂接 503 |

- 数据源权威：CharacterRuntime；事件历史复用 task_events（不新建存储，§7.5）。
- 实时性：前端 2s 轮询（复用契约"轮询为主"），事件时间线为滚动窗口 80 条（工作台口径），完整历史由既有 /api/tasks/<id>/events 承载。
- 安全：GET 全只读；POST 仅作用于隔离测试 Manager（不触真实状态/产物）；C3 守卫保持（character 引用仅 app.py 且受 try 保护）。
- SSE/WS：不引入（V5 契约）。
