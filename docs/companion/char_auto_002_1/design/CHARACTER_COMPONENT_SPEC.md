# CHARACTER_COMPONENT_SPEC.md — 组件规格

| 组件 | 文件 | 职责 | 数据 |
|---|---|---|---|
| character_client.js | js/ | createCharacterPoller(2s 退避轮询)/mapEventToMessage(15 词→人读消息)/characterState 重导出 | GET /api/v5/character |
| character_widget.js | js/ | 全局组件逻辑（渲染/收纳/隐藏记忆） | 同上 |
| character_page.js | js/ | 工作台页 7 分区渲染 + 过滤 + 测试面板 | 同上 + POST test |
| character.html/css | pages/css | 工作台布局与样式 | — |
| workbench.html | pages/ | +导航链接 +全局组件挂载点 | — |
| index.html | pages/ | +入口卡 | — |
| GET /api/v5/character | server/app.py | {snapshot, adapters, pet, events(80), test} | CharacterRuntime+TaskStore.recent_events |
| POST /api/v5/character[/test] | server/app.py | 隔离测试 Agent（8 目标/reset，事件环 50） | 独立 CharacterManager |
