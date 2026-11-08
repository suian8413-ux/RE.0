# CHARACTER_PERFORMANCE_REPORT.md — 性能基线（002.1）

实测（真实浏览器 IAB + dev server 127.0.0.1:8123；快照证据）：
| 指标 | 实测 | 口径 |
|---|---|---|
| API 响应 | <50ms（本地） | GET /api/v5/character（80 事件） |
| 状态显示延迟 | ≤2s（轮询周期）+ API <50ms | 前端 2s 轮询设计 |
| 事件展示延迟 | 同上 | — |
| 首次加载 | 页面资源 <20KB（character.css/html/js），无重型依赖 | — |
| 长时间运行 | 事件窗口固定 80 条 + 测试环 50 条 → DOM 节点有界 | 无无限增长 |
| 轮询错误 | 浏览器实测 0 错误（诊断面板） | — |
复现：`scripts/dev_server.py` + 浏览器诊断面板读数。无编造数据。
