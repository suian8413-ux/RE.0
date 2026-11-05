# V4.3.1 最终验收清单（版本冻结）

- 日期：2026-11-05
- 冻结候选提交：`fafad56f7b4ca9fe8b90bf67ff088d002f8ade7b`（`fafad56`）
- 基线提交：`b652b8b8b7a6fff4e2ea9eb124558eade0f99952`
- 最终报告提交：见 `final_report.md` / `git log -1`
- 状态：`VERIFIED` / `IMPLEMENTED_UNVERIFIED` / `NOT_IN_SCOPE` / `BLOCKED`

---

## 1. Git 与现场

| 检查项 | 结果 | 状态 |
|---|---|---|
| 当前分支 | `main` | VERIFIED |
| 核心提交存在 | `b652b8b...`（代码） | VERIFIED |
| 最终报告提交存在 | `5def934...` | VERIFIED |
| 父子关系 | `5def934` 父 = `b652b8b`；`b652b8b` 父 = `b0e629b` | VERIFIED |
| 提交内容与报告一致 | `5def934` 仅新增 final_report.md | VERIFIED |
| 结项修复提交 | `fafad56...`（重启恢复/DB 重试/任务详情） | VERIFIED |
| 用户 `docs/notes/v43_flask.log` | 仅运行服务追加，未提交、未覆盖 | VERIFIED |
| 未解释代码修改 | 无；工作区仅用户日志 + 未跟踪测试服务日志/记忆 | VERIFIED |

---

## 2. 文件上传与上下文

| 检查项 | 实测 | 状态 |
|---|---|---|
| OBJ 上传 | 200 + `file_id` | VERIFIED |
| STL 上传 | 200 + `file_type=stl` | VERIFIED |
| PLY 上传 | 200 + `file_type=ply` | VERIFIED |
| 唯一 `file_id` | `file_<16hex>`，重复上传不同 ID | VERIFIED |
| 真实保存路径 | `data/processed/agent_uploads/v431/<token>/` | VERIFIED |
| `conversation_id` | 文件记录与会话最近文件均写入 | VERIFIED |
| 格式校验 | `.exe` → 400 "不支持" | VERIFIED |
| 空文件 | → 400 "为空" | VERIFIED |
| 网格解析 | 伪 OBJ（无面片）→ 400 "网格为空" | VERIFIED |
| 会话隔离 | 不同会话最近文件互不串 | VERIFIED |

---

## 3. 输入顺序与上下文

| 场景 | 实测 | 状态 |
|---|---|---|
| 先文字，再上传文件 | `needs_input` → 上传 → "分割这个文件" 生成计划 | VERIFIED |
| 先上传文件，再发文字 | 文件卡 → 点击牙齿分割 → 计划 | VERIFIED |
| 文件与文字同时发送 | multipart 上传 + 计划步骤带真实路径 | VERIFIED |
| 只上传文件、不发指令 | `waiting_for_user` + 文件卡，无 task | VERIFIED |
| 执行任务过程中补充文件 | 文件可上传并成为会话最新文件；不会修改正在运行的任务 | IMPLEMENTED_UNVERIFIED（V5 动态改计划） |

---

## 4. 分割入口

| 检查项 | 实测 | 状态 |
|---|---|---|
| 牙齿分割 | 文件卡按钮，调用真实 `run_segmentation` | VERIFIED |
| 检查后分割 | 计划含 `check_mesh` + 分割 + QC | VERIFIED |
| 模型检查 | `check_mesh` READ 工具 | VERIFIED |
| 不可用项真实原因 | QC 按钮："需要先完成一次分割" | VERIFIED |
| 装饰性按钮 | 无；所有按钮均有后端实现 | VERIFIED |

---

## 5. 确认机制

| 检查项 | 实测 | 状态 |
|---|---|---|
| 携带 task_id | `/api/tasks/<task_id>/confirm` | VERIFIED |
| 保留 file_id | 确认响应 `file_id` 与上传一致 | VERIFIED |
| 保留 plan_version | 任务记录 `plan_version=1` | VERIFIED |
| 从原任务恢复 | `resume=True`，跳过 succeeded 步骤 | VERIFIED |
| 已完成步骤不重复 | detect_jaw 仅执行一次（单元） | VERIFIED |
| 重复确认 | 第二次 409，不重复分割 | VERIFIED |

---

## 6. 真实分割执行

| 检查项 | 实测 | 状态 |
|---|---|---|
| `input_path` 真实路径 | `.../agent_uploads/v431/.../00OMSZGW_lower.obj` | VERIFIED |
| `jaw` | detect_jaw → `lower` 回填 | VERIFIED |
| `output_dir` 唯一安全 | `output/<base>_v431_<timestamp>` | VERIFIED |
| `overwrite` | `False`；不覆盖 | VERIFIED |
| 真实模型执行 | `predict_single` → 14 颗牙 | VERIFIED |
| 状态与耗时 | `task_events`；HTTP 25.2s / 浏览器约 30s | VERIFIED |

---

## 7. 真实结果核验

### HTTP 闭环

```
task_id  = task_20261105_133343_d1e27654
sample   = 00OMSZGW_v431_20261105_133345
tooth    = 14
manifest = success / lower / cut
FDI      = 31-37, 41-47
QC       = WARNING（result PASS / output 仅 reports WARNING / task PASS）
断言     = 14/14
```

### 浏览器闭环

```
task_id  = task_20261105_132920_5d9f3dfc
sample   = 00OMSZGW_v431_20261105_132922
tooth    = 14
3D       = 加载成功
QC       = 渲染成功（WARNING）
```

### 既有结果保护

- `output/00OMSZGW/manifest.json` mtime 仍为 `2026-10-23 20:21:49`；
- 新结果全部写入新目录；
- 未出现 18/28/38/48；
- 14 STL + 14 GLB + manifest 一致。

状态：VERIFIED。

---

## 8. 重启恢复专项

| 检查项 | 实测 | 状态 |
|---|---|---|
| 创建真实任务并进入 RUNNING | 13:05:43 | VERIFIED |
| 中途终止服务 | 13:05:48，PID 40388 | VERIFIED |
| 停服后 DB 状态 | `RUNNING`（未假完成） | VERIFIED |
| 重启后状态 | `INTERRUPTED` | VERIFIED |
| 产物检查 | 目录存在、0 STL/0 GLB、无 manifest | VERIFIED |
| 是否自动重跑 | 否 | VERIFIED |
| 是否重复输出 | 否（快照一致） | VERIFIED |
| 是否残留 worker | 否（8022 监听 1 个） | VERIFIED |
| 真实异常任务（DB readonly） | 重启后 `INTERRUPTED`；代码已加重试与 FAILED 兜底 | VERIFIED |

限制：单进程 `worker_id` 假设；多进程需 V5 心跳/租约。

---

## 9. 并发、超时、异常

| 检查项 | 实测 | 状态 |
|---|---|---|
| 分割时另一会话聊天 | 0.02s 返回能力回答 | VERIFIED |
| 分割时另一会话上传 | 0.08s 返回 file_id | VERIFIED |
| 主任务是否被阻塞 | 仍 RUNNING，随后 COMPLETED | VERIFIED |
| ToolSpec.timeout_s | 超时返回 `timeout`，0.15s 不阻塞 | VERIFIED |
| 超时后后台写入 | 单元桩证明会写迟到文件 | VERIFIED（风险已记录） |
| 真实 900s 超时 / 队列恢复 | 未跑真实超时 | IMPLEMENTED_UNVERIFIED |
| 前端异常清理 loading | 代码路径完整，未做浏览器断网注入 | IMPLEMENTED_UNVERIFIED |
| 任务失败落库 | 故障注入 → FAILED + task_failed | VERIFIED |
| 错误信息明确 | 步骤 error / 任务 error 均有 | VERIFIED |

---

## 10. 全量测试

| 套件 | 结果 |
|---|---:|
| `test_task_planner` | 11 |
| `test_agent_router` | 29 |
| `test_intent_routing` | 17 |
| `test_qc_module` | 14 |
| `test_task_store` | 10 |
| `test_agent_skills` | 122 |
| `test_assistant_identity` | 18 |
| `test_v42_upload` | 16 |
| `test_v431_execution` | 18 |
| `test_v431_recovery` | 13 |
| `test_mcp_server` | 29 |
| `test_mcp_status` | 9 |
| `test_agent_rag` | 4 |
| `test_agent_tools` | 2 |
| **合计** | **312/312** |
| HTTP 闭环 | 14/14 |
| 浏览器闭环 | 10 步通过 |
| 重启专项 | 通过（单进程） |
| 并发专项 | 通过 |

日志：`docs/notes/v431_final_test_run3.log`、`docs/notes/v431_test_run.log`。

---

## 11. QC WARNING 核查

| 检查类型 | 状态 | 说明 |
|---|---|---|
| result | PASS | 牙数、缺失、智齿、单牙可解析、STL/GLB 成对 |
| task | PASS | manifest success、模型路径、git、mode |
| output | WARNING | 仅 `agent/reports/` 不存在（可选导出目录） |

结论：**WARNING：可选报告导出目录未生成，不影响本次分割结果的有效性。**
未把 WARNING 改为 PASS。

---

## 12. 浏览器最终检查

| 步骤 | 结果 | 截图 |
|---|---|---|
| 打开系统 | PASS | `01_viewer.png` |
| 切换专业版 | PASS | `02_professional_mode.png` |
| 上传 OBJ | PASS | `03_file_card.png` |
| 文件卡/可用操作 | PASS | `03_file_card.png` |
| 点击牙齿分割 | PASS | `04_plan_waiting_confirmation.png` |
| 查看任务计划 | PASS | `04_plan_waiting_confirmation.png` |
| 确认执行 | PASS | `05_running.png` |
| 查看真实进度 | PASS（轮询步骤 4/4） | `05_running.png` |
| 等待完成 | PASS | `06_completed.png` |
| 查看 14 颗牙结果 | PASS | `06_completed.png` |
| 加载 3D | PASS（非空白） | `07_3d_viewer.png` |
| 查看 QC 面板 | PASS | `08_qc_report.png` |
| 查看任务详情 | PASS | `10_task_detail.png` |
| 刷新后任务历史 | PASS | `09_task_history.png` |
| 控制台 | 仅 favicon 404 | `browser_e2e.json` |
| Network | 无失败业务请求 | `browser_e2e.json` |
| 无限 loading | 无 | 任务终态可达 |

### 截图索引（真实名称）

任务书期望名 → 实际文件：

| 期望 | 实际 | 说明 |
|---|---|---|
| `01_upload.png` / `02_file_card.png` | `03_file_card.png` | 上传结果、文件卡、可用操作 |
| `03_segmentation_entry.png` | `03_file_card.png` | 牙齿分割/检查后分割/模型检查 |
| `04_task_plan.png` | `04_plan_waiting_confirmation.png` | 4 步计划、等待确认 |
| `05_execution.png` | `05_running.png` | 确认后执行中 |
| `06_result.png` | `06_completed.png` | 14 颗牙、manifest、QC、输出目录 |
| `07_3d_viewer.png` | `07_3d_viewer.png` | 3D 真实网格 |
| `08_qc_panel.png` | `08_qc_report.png` | QC 四态与明细 |
| （新增） | `09_task_history.png` | 刷新后任务历史 |
| （新增） | `10_task_detail.png` | 任务详情/样本/QC 按钮 |
| 打开系统 | `01_viewer.png` | 系统首页 |
| 切换专业版 | `02_professional_mode.png` | 专业版欢迎与身份 |

---

## 13. 功能边界

### A. 已完成并验证

见 `known_issues.md` A 表（文件、分割、确认、核验、3D、QC、任务、身份、重启、并发、超时机制、失败落库）。

### B. 已实现但未充分验证

并发压力、真实 900s 超时/队列恢复、前端断网清理、运行中取消、多进程 worker、CDN 离线、SQLite readonly 根因、有头/跨浏览器。

### C. V5.0

动态重规划、运行中改计划、暂停/恢复、SSE 前端、任务指代、界面地图、项目知识、缺牙识别、牙齿状态、修复设计、修复 QC、进程级取消、多进程租约、Three.js 本地化。

---

## 14. 结项判定

- 核心业务闭环：通过；
- 真实分割证据：完整；
- 浏览器真实闭环：通过；
- 重启恢复：通过（单进程）；
- QC WARNING：已解释；
- 用户文件：未丢失、未覆盖；
- 工作区：无未解释代码修改；
- 文档与代码：一致（以 `fafad56` 为准）。

**判定：V4 正式结项（B 类未充分验证项已归档，不阻断 V4）。**

最终宣布：

> **RE.0 V4.3.1 正式结项，V4 阶段结束，后续开发以 V5.0 Agent-first 总体架构方案为准。**
