# CHARACTER_INFORMATION_ARCHITECTURE.md — 信息架构（实测路由后落点）

```
RE.0（实测页面结构）
├── index.html 门户（新增：Character 工作台入口卡）
├── workbench.html 主工作台（新增：全局 Character 组件·左下浮动·可收纳可隐藏）
│   ├── AI 对话（既有）  ├── Plan 卡（既有）  ├── 3D 视口（既有）
│   └── 底部三面板（既有，Character 组件避开）
├── character.html 工作台（新增）
│   ├── 总览：概览统计/Agent 列表/角色状态舞台/最近活动/当前执行/桌宠/诊断
│   ├── 角色展示：profile/舞台/实时信息
│   ├── Agent 监控：列表/明细/工具监控
│   ├── 事件时间线：过滤（all/info/tool/success/warn/error）
│   ├── 消息中心：事件→消息映射
│   ├── 桌宠联动：健康/启用指引/最近状态行
│   └── 测试诊断：隔离测试 Agent 8 目标+reset/事件环/诊断
└── settings/tasks/viewer（现状保留）
```
状态来源统一：`CharacterRuntime → GET /api/v5/character → 全局组件 ∥ 工作台页`（§2.3 契约，e2e 已验证两处读同一快照）。
