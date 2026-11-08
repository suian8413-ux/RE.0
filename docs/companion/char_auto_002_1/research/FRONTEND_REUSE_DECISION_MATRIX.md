# FRONTEND_REUSE_DECISION_MATRIX.md — 复用决策矩阵

| 功能 | 决策 | 依据 |
|---|---|---|
| 设计令牌/组件/徽标 | DIRECT_ADOPTION（tokens+components.css） | 现成且与医学定位一致 |
| 轮询基建 | DIRECT_ADOPTION（store.js） | 退避/隐藏暂停内建 |
| API 单出口 | INTEGRATION（api_client.js +3 方法） | 契约"所有页面经此访问" |
| 状态映射 | INTEGRATION（states.js +CHARACTER_STATES） | 单一出口原则 |
| 事件时间线/消息中心/监控面板 | BUILD_IN_HOUSE | 数据私有、轻量自建（三份 research 论证） |
| 角色占位动画 | BUILD_IN_HOUSE（CSS 状态驱动） | 素材缺口不阻塞（§8.2） |
| 实时通信 | REUSE 轮询 | 不重复建设 |
| Live2D/Rive/Lottie/组件库 | DEFERRED/淘汰 | 许可/素材/框架约束 |

BUILD_IN_HOUSE 五问（角色组件）：①内部无 Character 展示端（F4 缺口）；②外部无匹配（数据私有）；③成本 = 页面+组件 ~600 行；④维护责任 = Character 前端线；⑤无重复架构（共享同一 /api/v5/character 权威）。
