# CURRENT_FRONTEND_AUDIT.md — 现有前端审计（Phase 0/§3.2）

- 框架：无框架原生 ES Module；页面 = workbench(518 行主工作台)/index(门户)/settings/tasks(占位)/viewer(占位)；js = api_client(单出口)/states(状态单一出口)/store(轮询基建)；css = tokens(设计令牌)+components(组件)。
- 布局：workbench = 顶部导航(wb-tabs)+左导航(wb-nav)+中央 3D 视口+右聊天栏+底部三面板；**无路由系统**（页面间 href 跳转）。
- 主题：薄荷绿-青医疗科技令牌（--teal/--mint/--st-* 语义色）；徽标 12 态；v5-devtag 占位纪律。
- 事件通道：fetch 轮询（900ms/2s），SSE 后端闲置；无全局状态管理（store 单例+subscribe 未广泛使用）。
- 医学影像视口：wb-viewport（深青渐变占位，three.js 未接入）。
- 结论：Character 组件应作为**独立浮动层 + 独立页面**叠加于现有结构，零侵入现有 JS 逻辑；样式全量复用令牌。
