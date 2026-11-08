# CHARACTER_SECURITY_REVIEW.md — 安全审查（002.1）

| 面 | 结论 |
|---|---|
| 新端点 GET /api/v5/character | 只读聚合（快照/事件/健康）；无患者数据/无绝对路径（事件行 detail 已含——登记：detail 为工具名/原因摘要，与 task_events 既有口径一致，非新增暴露） |
| 新端点 POST /test | 仅隔离 Manager；不触真实状态/库/产物；输入校验（目标白名单/tool ≤64 字符） |
| C3 守卫 | 保持：character import 仅 app.py 且 AST 校验位于 try 内（mjs/测试复核） |
| 前端授权 | 确认提醒无按钮；授权 100% 走 B005-R02 账本（C7/C9/C10 守卫测试固化） |
| XSS | 全部动态文本经 esc() HTML 转义渲染 |
| 新增依赖 | 0 |
| 残余 | 工作台页为本地单用户服务页面，与 V5 同一暴露面（无认证背景不变，部署门槛已登记） |
