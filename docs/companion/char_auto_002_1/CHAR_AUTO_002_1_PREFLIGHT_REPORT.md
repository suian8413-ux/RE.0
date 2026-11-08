# CHAR_AUTO_002_1_PREFLIGHT_REPORT.md — Phase 0 现场核查

## Git 现场（实测）
- main @ 6ee87e2；`feature/char-auto-002` @ 7a6e7b7 **未合并 main**（1 提交：tool 播报）。
- **基线裁定**：工作台依赖 tool 字段 → 本阶段分支 `feature/char-auto-002-1` 基于 `feature/char-auto-002`（叠加式，合并顺序：002 → 002.1 → main，待授权）。
- imaging 线（af42dcf，8 提交）独立零触碰；dirty 仅既有 flask.log。

## 前端源码盘点（实读）
无框架 ES Module；api_client/states/store 三件套；tokens/components 设计令牌；workbench 布局（顶导航/左导航/3D 视口/右聊天/底三面板）；占位纪律（v5-devtag/mock 横幅）。

## Character 后端契约盘点
CharacterRuntime.snapshot()（+tool）已具备；**缺口：无 HTTP 出口（F4）**→ 本阶段补 GET /api/v5/character + 隔离测试端点（组合根 app.py，C3 合规）。

## "网页端能否直接订阅 CharacterRuntime？"
进程内对象不可直接订阅（前端=HTTP）。方案：只读快照端点 + 轮询（复用 V5 轮询契约，不引入 SSE/WS）；事件历史复用 task_events（recent_events），不新建存储。

## 实施顺序
后端接口 → 共享客户端 → 全局组件 → 工作台页 → 测试面板 → 浏览器 E2E → 文档 → 回归。
