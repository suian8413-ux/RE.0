# CHARACTER_FRONTEND_TECHNOLOGY_LANDSCAPE.md — 前端技术全景（Phase 1）

先内部后外部核验结果：V5 前端**已具备全部基础设施**（设计令牌/组件/轮询/API 层/状态映射），Character 工作台不需要引入任何框架或组件库。

| 需求 | 内部能力 | 外部调研结论 |
|---|---|---|
| 角色展示/动画 | 占位 glyph + CSS 状态动画（P3 六态驱动）；P5 备选 Live2D/Rive/Lottie | Live2D Cubism：SDK 免费起步、营收超阈值付费（¥100k–3.6M）+模型各自许可——P5 评估；Rive/Lottie 免费运行时但需制作工具与素材——本阶段素材缺失无意义 |
| 实时状态 | store.js 轮询（退避/隐藏暂停） | SSE/WS：V5 契约明确"不引入 SSE，轮询为主"（A0 决策）；不重复建设 |
| 事件时间线 | task_events 事实源 + 新增 recent_events | React/Vue 组件库：RE.0 无框架，引入即违反 §14.3 |
| 消息气泡 | states 映射 + 事件→消息映射（自研，数据私有） | 无匹配通用组件 |
| 面板/布局 | tokens/components 现成 | 无缺口 |

**结论**：BUILD_IN_HOUSE 仅 2 小件（角色组件/工作台页面本身）；外部模块 0 引入；Live2D 等 P5 备选全部登记（来源见许可证审计）。
