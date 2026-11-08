# FRONTEND_REALTIME_SYNC_RESEARCH.md — 方向 D：实时数据同步

| 方案 | 桌宠/V5 现状支持 | 裁决 |
|---|---|---|
| 轮询（api_client + store.js） | ✅ V5 契约既定（A0：不引入 SSE） | ✅ REUSE（2s，退避/隐藏降频已内建） |
| SSE | 后端仅 V4 task events 有 SSE（app.py:539），前端零使用；V5 无 | 不引入（契约一致） |
| WebSocket | 后端无端点 | ❌ 引入=改后端通信+前端（重复建设） |

增量语义（§7.4）：快照（首次/轮询全量）+ 事件（recent_events 80 条滚动窗口）；页面刷新=重新拉快照；断网=轮询退避+连接徽标；重复/乱序由后端 rowid 排序保证。**不新建通信系统** ✅。
