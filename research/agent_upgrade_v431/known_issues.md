# V4.3.1 已知问题与功能边界

- 日期：2026-11-05
- 原则：只有具备真实测试证据的功能进入 A；缺少证据的进入 B；V5 需求进入 C。
- 状态定义：`VERIFIED` / `IMPLEMENTED_UNVERIFIED` / `NOT_IN_SCOPE` / `BLOCKED`

---

## A. 已完成并验证

| 功能 | 证据 | 状态 |
|---|---|---|
| OBJ/STL/PLY 上传与持久化 | `test_v42_upload` 16/16；PLY 真实上传；网格校验拒绝空壳 | VERIFIED |
| `file_id` / 真实路径 / `conversation_id` | FileStore；HTTP 上传；不同会话隔离用例 | VERIFIED |
| 格式/空文件/损坏网格错误 | 400 + 明确 detail；伪 OBJ "网格为空" | VERIFIED |
| 先文字后文件 / 先文件后文字 | 先文字 → `needs_input`；上传后"分割这个文件" → 计划；浏览器文件卡 | VERIFIED |
| 文件+文字同时发送 | multipart 上传 + 计划步骤带真实路径 | VERIFIED |
| 纯文件不触发 RAG/4B | `waiting_for_user` + 文件卡，无 task_id | VERIFIED |
| 上传后动态功能入口 | 牙齿分割 / 检查后分割 / 模型检查；QC 不可用显示原因 | VERIFIED |
| 确认携带 task_id / file_id | `/api/tasks/<id>/confirm`；E6b 响应保留 file_id | VERIFIED |
| 确认从原任务恢复、不重跑已完成步骤 | `test_resume`；4 步计划 4/4；detect_jaw 只执行一次 | VERIFIED |
| 重复确认不重复分割 | 第二次确认 HTTP 409；`confirm` 只允许 WAITING | VERIFIED |
| 真实分割调用链 | 前端 → Agent → Planner → ToolRegistry → SegmentationBackend → predict_single | VERIFIED |
| `input_path` / `jaw` / 唯一 `output_dir` | 计划参数；jaw=lower 回填；`v431` 唯一目录 | VERIFIED |
| 不覆盖既有结果 | `output/00OMSZGW` mtime 仍为 2026-10-23；新结果全部新目录 | VERIFIED |
| manifest 与产物核验 | 14 STL = 14 GLB = 14 FDI；无 18/28/38/48 | VERIFIED |
| 3D 查看器加载真实结果 | `07_3d_viewer.png`；彩色单牙网格 | VERIFIED |
| QC 四态展示 | `08_qc_report.png`；result/task PASS，output 仅 reports WARNING | VERIFIED |
| 基础任务管理 | 任务卡、事件、历史、详情、刷新后恢复 | VERIFIED |
| 身份与能力认知 | 身份 18/18；三条能力询问不调度工具 | VERIFIED |
| 服务重启恢复（单进程） | `restart_recovery_report.md`；RUNNING→INTERRUPTED；无重复/残留 | VERIFIED |
| 分割时其他会话聊天/上传 | 并发专项：聊天 0.02s、上传 0.08s，主任务仍 RUNNING 后完成 | VERIFIED |
| ToolSpec.timeout_s | 单元测试：超时返回 `timeout`，调用方不被阻塞 | VERIFIED |
| 任务失败落库 | 故障注入 `readonly` → FAILED + task_failed 事件 | VERIFIED |
| DB 瞬时 readonly 重试 | TaskStore `_retry_write`；故障注入后任务不再假 RUNNING | VERIFIED（行为） |

---

## B. 已实现但尚未充分验证

| 项 | 当前实现 | 缺少的证据 |
|---|---|---|
| 多会话并发压力 | 单 worker 队列 + 按会话锁 | 只做了 1 个分割 + 1 聊天 + 1 上传；未做 N 会话、长时间、连续任务压测 |
| 真实 900s 超时 / 迟到产物 | `timeout_s` 生效；单元桩证明超时后线程仍写文件 | 未让真实分割跑到 900s 超时；未核对真实 GPU 任务的迟到产物 |
| 一个任务超时后其他任务继续 | 单 worker 会等待超时任务返回后才执行下一个 | 未做真实超时后的队列恢复测试 |
| 前端网络异常清理 loading | `AbortController` + `finally` 恢复按钮/输入框 | 未在浏览器中注入断网/500 验证 |
| 取消执行中的分割 | `cancel` 只在步骤边界生效 | 未验证分割工具内部的取消（当前不可中断） |
| 多进程部署 | `worker_id` 识别上个进程遗留任务 | 假设单进程；多进程会误判另一进程的活跃任务 |
| SQLite readonly 根因 | 写重试 + FAILED 兜底 | 未完全定位瞬时 readonly 的触发条件（Windows/WAL/文件锁） |
| CDN 离线兼容 | 页面从 unpkg 加载 Three.js | 代理阻断时页面模块不执行；测试用 `--no-proxy-server` 绕过 |
| 有头浏览器/跨浏览器 | 系统 Chrome headless 1440×1000 | 未做有头手工点验、Edge/Firefox 兼容 |
| 报告导出 | `agent/reports/` 为可选；缺失 QC WARNING | 未自动导出报告，用户需手动 `export_report` |

---

## C. 明确留给 V5.0

1. 动态任务重新规划（运行中改计划、依赖重算）。
2. 暂停 / 恢复 / 计划版本递增。
3. SSE 前端消费（后端 `/api/tasks/<id>/events` 已提供）。
4. 多轮任务指代（"刚才那个任务/上一个结果"）。
5. 完整界面认知地图（面板/按钮/显示条件的结构化索引）。
6. 完整项目知识系统（代码索引、模块职责、增量更新）。
7. 缺牙识别、牙齿状态分析。
8. 修复候选设计、修复结果 QC。
9. 进程级任务取消 / 可中断执行器。
10. 多进程/多租户任务租约与心跳。
11. 前端 Three.js 本地化（去 CDN 依赖）。
12. 自动报告导出与更完整的 QC 解释。

---

## D. 本轮发现并已修复的问题

| # | 问题 | 根因 | 修复 |
|---|---|---|---|
| 1 | 任务永久 RUNNING | 执行线程写事件遇 SQLite readonly，异常被 executor 吞掉 | 写重试；`_run` 全流程异常兜底 FAILED |
| 2 | 重启后任务仍 RUNNING | 旧恢复只看 30 分钟时间阈值 | `worker_id` 识别上个进程；立即 INTERRUPTED |
| 3 | 中断任务无法判断产物 | 无产物检查 | `_artifact_state` 检查目录/manifest/STL/GLB |
| 4 | 轮询看不到 running 步骤 | 执行中不落计划快照 | `_on_event` 同步 plan_json |
| 5 | 任务历史详情点不开 | 用 `toggleCollapse` 展开无图标 div | 独立 `toggleTaskDetail` |
| 6 | 任务历史只显示一行 | 折叠容器高度在异步数据前计算 | 渲染后重算 `maxHeight` |
| 7 | QC/任务/MCP 刷新按钮无效 | module 函数未挂 `window`，内联 onclick 找不到 | 显式挂载 `window.load*` |
| 8 | 首次真实分割 sample_id 不一致 | backend 自定义目录未用目录名 | `sample_id = output_dir.name` |
| 9 | 新分割 QC 必然 FAIL | `agent/reports/` 当必需 | 改为可选 WARNING |
| 10 | 300s 超时误杀 | 默认超时过紧 | 默认 900s，可配 `RE0_SEG_TIMEOUT` |

---

## E. 非缺陷说明

- 浏览器控制台唯一的 404 是 `favicon.ico`，不影响功能。
- QC `WARNING` 不是分割失败：result/task 全部 PASS，仅可选 `agent/reports/` 未导出。
- 旧样本 `output/00OMSZGW` 的 QC 为 PASS，因为它已有历史报告目录；新样本没有，属预期差异。
