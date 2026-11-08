# CHARACTER_INTERACTION_SPEC.md — 交互规格

| 交互 | 行为 | 边界 |
|---|---|---|
| 点击 pill | 展开/收起卡片 | 不阻塞页面任何操作（fixed 层 z-990） |
| 点击 ✕ | 隐藏组件（localStorage 记忆） | 刷新后保持隐藏 |
| 点击"打开工作台" | href 跳转 character.html | — |
| 时间线 chips | 过滤 kind | 单页内存过滤，无重查询 |
| 测试面板按钮 | POST /api/v5/character/test（target/tool/reset） | 隔离 Manager；非法目标 400 |
| 确认提醒（attention） | 仅提示"到工作台确认"，无按钮 | 高风险授权 100% 走 B005-R02 服务端账本 |
| 页面隐藏 | 轮询降频 1.5s 保活 | 恢复可见即恢复 2s |
| 刷新 | 快照自愈（重新拉取） | 不依赖浏览器内存旧状态 |
