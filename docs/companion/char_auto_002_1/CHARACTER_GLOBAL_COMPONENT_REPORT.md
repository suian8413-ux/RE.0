# CHARACTER_GLOBAL_COMPONENT_REPORT.md — 全局组件报告

实测（浏览器，真实 dev server）：
- workbench 页组件在位且可见（widgetPresent/Visible=true）；glyph 💭、状态"思考中"、任务 task_ws_*、工具"-"、桌宠"已连接"、最近消息"调用工具 run_segmentation"——全部来自真实 API 轮询；
- 医学工作区兼容：组件左下浮动，与 .wb-viewport/.wb-chat 无几何交叠；不遮挡上传/任务/下载（底部三面板区域左侧）；
- 收纳/展开/隐藏记忆已实现（pill toggle + localStorage）；
- 页面切换后状态不丢失：轮询与组件同页常驻（workbench 单页常驻形态）。
