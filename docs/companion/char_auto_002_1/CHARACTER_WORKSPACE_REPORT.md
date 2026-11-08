# CHARACTER_WORKSPACE_REPORT.md — 工作台报告（7 分区实测）

浏览器 DOM 级验收（IAB，真实 dev server，快照证据）：
1 总览：统计（Agent 1/工作 0/等待 0/异常 0/桌宠已连接）+ Agent 列表（思考中/re0）+ 角色舞台（💭 运行时在线徽标）+ 最近活动（真实 task_ws_* 事件 + run_segmentation）+ 当前执行 KV + 桌宠 KV + 诊断（轮询 2/事件 18/错误 0）✅
2 角色展示：profile/舞台/实时信息 ✅（占位形象如实标注 P5）
3 Agent 监控：列表/明细（counters 五项）/工具监控 ✅
4 事件时间线：过滤 chips（all/info/tool/success/warn/error）+ 真实事件 ✅
5 消息中心：事件→消息映射（"调用工具 run_segmentation"）✅
6 桌宠联动：health 全字段 + 启用指引 + 最近状态行 ✅
7 测试诊断：隔离 Agent 8 目标 + reset + tool 输入 + 事件环 + 诊断 ✅（testState=EXECUTING/testTool=run_segmentation 实证，真实状态零污染）
