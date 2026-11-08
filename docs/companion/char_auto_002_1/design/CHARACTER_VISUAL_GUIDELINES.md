# CHARACTER_VISUAL_GUIDELINES.md — 视觉规范

- 全部颜色/圆角/阴影/字体取自 tokens.css 既有令牌（未新增任何色彩常量）；状态色映射：THINKING/EXECUTING→b-running 蓝、WAITING/WARNING→b-warning 琥珀、COMPLETED→b-success 绿、ERROR→b-danger 红、IDLE/OFFLINE→b-neutral 灰。
- 占位形象：圆形 glyph（渐变底）+ 语义 emoji + EXECUTING 脉冲动画（1.4s）；正式立绘经 profile.asset_ref 接口替换（预留）。
- 动效克制：仅 EXECUTING pulse 与 hover 微移；工具替换动画时移除 glyph-anim 即可。
- 专业感红线：无二次元装饰、无弹窗轰炸、气泡仅单条最近消息。
