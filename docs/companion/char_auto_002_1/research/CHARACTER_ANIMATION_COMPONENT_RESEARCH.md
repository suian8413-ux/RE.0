# CHARACTER_ANIMATION_COMPONENT_RESEARCH.md — 方向 A：角色展示与动画

| 候选 | 许可 | 评估 | 裁决 |
|---|---|---|---|
| Live2D Cubism SDK for Web | 专有（免费起步+营收阈值） | 表现力最强；需模型资产+渲染端改造；素材未制作 | DEFERRED（P5） |
| Rive | 免费运行时/付费协作 | 需 Rive 编辑器制作 .riv | 不采用（素材缺口） |
| Lottie (lottie-web) | MIT | 需 AE 制作 JSON | 不采用（同上） |
| Spine | 付费（$69+ 编辑器） | 骨骼动画需美术 | 不采用 |
| CSS/SVG 状态动画 | 无 | 零依赖、状态驱动、与令牌体系一致；占位→正式素材可平滑替换（资源接口已预留 profile.asset_ref） | **✅ 本阶段采用（BUILD_IN_HOUSE）** |

§5.4 POC：工作台"角色展示"舞台 = CSS 状态驱动（EXECUTING 脉冲动画/六态 glyph/气泡），浏览器实测渲染正常（见 E2E 报告）。占位形象如实标注，不冒充正式立绘。
