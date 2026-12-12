# FILE-TIMEOUT-M0-BASELINE · 环境与代码基线审计

> 任务：RE0-FILE-REQUEST-TIMEOUT-AND-BUG-AUDIT-001 阶段 M0。日期：2026-11-15。
> 结论先行：用户故障文件已定位（s_b84d067b / 20MB obj，09:06:58 上传）；生产实例（8000）
> 与当前代码（8950 隔离实例）的代码版本差异已精确指纹；两实例共享磁盘持久化存储。

## 1. Git 基线

| 项 | 值 |
|---|---|
| 分支 | `feature/v5-ui-morphicons-001` |
| HEAD | `68ec5f0`（灵动岛卡顿治理） |
| worktree | 22 个（D:/RE.0_* 并行线，均未触碰） |
| 工作区 modified | 9 个文件（见下） |
| 保护声明 | 未执行 reset/clean/checkout；未提交成果完整保留 |

工作区未提交修改（两批来源）：
- **全局助手整合线（上一任务，本人成果）**：`router.js`、`shell.js`、`app.py`（部分）、`integration.py`（untracked 目录内）、新增 `js/assistant/`、`css/assistant_panel.css`、`tests/test_assistant_api.py`、`evals/assistant/`
- **其他线成果（禁改）**：`v5_agent_api.py`（1463 行 diff）、`liquid.css`、`agent_console.js`、`character_page.js`、`character.html`、`settings.html`、`src/voice/**`、`src/character/avatar/**`

## 2. 运行服务

| 端口 | PID | 进程 | 启动时间 | 代码版本指纹 |
|---|---|---|---|---|
| 8000 | 7208 | 生产 Flask | **2026-11-14 20:58:25** | avatar/reset=200、voice/status=404、avatar/state=404 → 有 avatar 接线、无 voice 注册、无本任务新路由 = 昨晚 20:58 时点的未提交快照 |
| 8950 | 29748 | 隔离 E2E Flask（evals/assistant/e2e_server.py） | 2026-11-15 ~00:40 | 当前全量工作区代码（含助手整合 + voice + avatar/state） |
| 8010 | 38508 | 4B VLM 服务（Qwen3-VL-4B-Instruct, cuda, RTX 5060） | 早于 11-14 | /health ok |
| 8020 | 42152 | Voice Provider（kokoro-zh, cpu） | 早于 11-14 | queue=0 健康 |
| 8797 | 49532 | RuiC-2D 渲染器 | 早于 11-14 | /avatar-control.html 伺服正常 |

**关键差异**：8000 与 8950 共享磁盘持久化存储（sessions/files/tasks 同库），但 Python 代码版本不同
（8000 缺 voice 路由与本任务新增路由）；**前端静态文件两者都从同一磁盘实时伺服（no-store）**
——因此前端修复（api_client.js）对两实例同时生效。

## 3. 故障文件定位

`data/processed/v5_uploads/s_b84d067b/df768b00_00OMSZGW_lower.obj`（20,644,191 bytes，2026-11-15 09:06 落盘）
——会话 s_b84d067b 的消息记录（seq1 09:06:58 带 attachments 元数据）与其完全对应。
原始故障文件仍在，本任务使用其**只读副本**复现（不改用户数据）。

## 4. 超时预算链（源码实证）

| 层 | 预算 | 位置 |
|---|---|---|
| 前端 chat | **40s（修复前）** | api_client.js:5 CHAT_TIMEOUT |
| 前端 upload | 120s | api_client.js:78 |
| 前端 confirm | 25min（同型问题已修的历史先例） | api_client.js:10 |
| 后端 brain client | **300s** | src/agent/v5/brain/client.py:34 |
| VLM HTTP client | 180s（默认，被 brain client 覆写） | src/agent/vlm/http_client.py:19 |
| VLM 服务端 | 无超时（ThreadingHTTPServer + 全局 Lock 串行生成） | scripts/vlm_service.py:49,148 |
| Flask MAX_CONTENT_LENGTH | 200MB | app.py:52 |
| 上传单文件上限 | 512MB | v5_agent_api.py:31 |
| 上传白名单 | 仅 .obj/.stl/.ply | v5_agent_api.py:540 |
