# V4.3.1 测试报告（最终结项）

- 测试日期：2026-11-05
- 基线：`main` / `b0e629b11ad2a8ba38a8bd2b96c4f7d89f122b1c`
- 最终代码：`fafad56f7b4ca9fe8b90bf67ff088d002f8ade7b`
- 环境：`D:/RE.0/.venv`（Python 3.11.3；flask/mcp/torch/pydantic/trimesh 齐全）
- 结论：**312 项单元/回归全部通过；HTTP 真实闭环 14/14；浏览器 10 步通过；重启恢复与并发专项通过**

---

## 1. 测试环境

| 项 | 值 |
|---|---|
| GPU | NVIDIA GeForce RTX 5060 Laptop GPU（8 GB） |
| 主服务解释器 | `D:\RE.0\.venv\Scripts\python.exe` |
| 测试服务 | `127.0.0.1:8021`（常规）/ `8022`（重启专项） |
| 浏览器 | 系统 Chrome（Playwright，headless，1440×1000，`--no-proxy-server`） |
| 授权测试模型 | `00OMSZGW_lower.obj`（19.69 MB / 180,225 顶点 / 359,917 面片） |
| 4B/VLM | 关闭（`RE0_VLM_AUTOSTART=0`），本轮不测 RAG/4B |

---

## 2. 单元 / 回归测试（312/312）

日志：`docs/notes/v431_final_test_run3.log`

| 套件 | 覆盖 | 通过 |
|---|---|---:|
| `test_task_planner` | 计划模板、缺参、失败即停、依赖跳过 | 11/11 |
| `test_agent_router` | 三层路由、Skill、确认、审计 | 29/29 |
| `test_intent_routing` | 身份/能力/未命中/闲聊 | 17/17 |
| `test_qc_module` | 四态 QC、14 工具 | 14/14 |
| `test_task_store` | 任务记录、查询、入库 | 10/10 |
| `test_agent_skills` | 8 个 Skill | 122/122 |
| `test_assistant_identity` | 身份、能力、限制 | 18/18 |
| `test_v42_upload` | OBJ/STL/PLY、file_id、会话隔离、先文字后文件、纯文件 | 16/16 |
| `test_v431_execution` | 超时、确认续跑、参数注入、能力不调度、唯一目录、事件、迟到写入 | 18/18 |
| `test_v431_recovery` | RUNNING→INTERRUPTED、产物检查、不重跑、异常兜底 | 13/13 |
| `test_mcp_server` | MCP 工具/越界 | 29/29 |
| `test_mcp_status` | MCP 状态诚实性 | 9/9 |
| `test_agent_rag` | 索引/检索 | 4/4 |
| `test_agent_tools` | 工具注册/只读工具 | 2/2 |
| **合计** | | **312/312** |

新增/加强：

- PLY 真实上传；
- 不同会话最近文件隔离；
- 先文字（无文件）→ `needs_input` → 上传 → "分割这个文件" → 计划；
- `timeout_s` 超时 + 后台迟到写入（标记文件）；
- 故障注入 SQLite `readonly` → 任务 `FAILED`，不假 `RUNNING`；
- 重启恢复：完整产物 / 无产物两种中断场景，均 `INTERRUPTED` 且不调用工具。

---

## 3. HTTP 真实分割闭环（14/14）

脚本：`evals/v431_stage_e2e/http_e2e.py`
结果：`docs/notes/v431_http_e2e.json`

| 断言 | 结果 | 证据 |
|---|---|---|
| 上传合法 OBJ + file_id | PASS | `file_fc93216647db4a02` |
| 文件卡真实操作 | PASS | `segment / segment_and_check / check` |
| 计划引用真实路径 | PASS | `.../agent_uploads/v431/ee94961fb5af/00OMSZGW_lower.obj` |
| jaw 回填 | PASS | `lower` |
| 唯一输出目录 | PASS | `output/00OMSZGW_v431_20261105_133345` |
| 按 task_id 确认 | PASS | `task_20261105_133343_d1e27654` |
| 确认保留 file_id | PASS | E6b |
| 重复确认拒绝 | PASS | E6c HTTP 409 |
| 终态 | PASS | `COMPLETED` |
| run_segmentation 成功 | PASS | 4 步全 succeeded |
| manifest 核验 | PASS | 6 项全 true |
| QC 可读非 FAIL | PASS | `WARNING`，14 颗 |
| 产物存在 | PASS | 14 STL + 14 GLB |
| QC API 四态 | PASS | `/api/qc/...` → WARNING |

耗时 25.2s；FDI 31–37、41–47。

---

## 4. 浏览器真实闭环（10 步）

脚本：Playwright + 系统 Chrome
结果：`research/agent_upgrade_v431/screenshots/browser_e2e.json`
截图：`01`–`10`

| 场景 | 结果 |
|---|---|
| 打开系统 | PASS |
| 切换专业版 | PASS |
| 上传 OBJ + 文件卡/入口 | PASS |
| 点击牙齿分割 | PASS |
| 查看 4 步计划 | PASS |
| 确认执行/真实进度 | PASS |
| 完成：14 颗牙/QC | PASS |
| 3D 加载真实网格 | PASS |
| QC 面板 | PASS |
| 刷新后任务历史 | PASS |
| 任务详情（样本/QC 按钮） | PASS |

任务：`task_20261105_132920_5d9f3dfc`；样本 `00OMSZGW_v431_20261105_132922`；14 颗；3D/QC 成功。
控制台仅 favicon 404；`failed_requests=[]`。

---

## 5. 重启恢复专项

证据：`docs/notes/v431_restart_recovery.json`；详见 `restart_recovery_report.md`。

| 检查 | 结果 |
|---|---|
| 中断前 | `RUNNING` |
| 停服后 DB | `RUNNING`（未假完成） |
| 重启后 | `INTERRUPTED` |
| 产物检查 | 目录存在、0 STL/0 GLB、无 manifest |
| 是否重跑 | 否 |
| 重复输出 | 无 |
| 残留 worker | 无（1 个监听） |
| 事件 | 10 → 11（`task_interrupted`） |

另：真实异常任务 `task_20261105_131622_ae479e1b`（SQLite readonly）重启后同样 `INTERRUPTED`。

---

## 6. 并发专项

证据：`docs/notes/v431_concurrency.json`

```
主任务：task_20261105_130757_06888db5（分割中）
另一会话聊天：0.02s，completed
另一会话上传：0.08s，file_id 成功
主任务探针后：仍 RUNNING
主任务最终：COMPLETED，14 颗
```

结论：专业版无全局锁；分割不阻塞其他会话聊天/上传。

---

## 7. QC WARNING 核查

样本 `133345` / `132922` / `133139`：

- result：PASS；
- task：PASS；
- output：WARNING，仅 `agent/reports/` 缺失。

结论：**可选报告导出目录未生成，不影响分割结果有效性。** 未改为 PASS。

---

## 8. 核心指标

| 指标 | 目标 | 实测 |
|---|---:|---|
| 能力询问误触发工具 | 0 | 0 |
| 缺少文件时错误执行分割 | 0 | 0 |
| 文件会话关联成功率 | 100% | 100% |
| input_path 传递成功率 | 100% | 100% |
| 单独上传正常结束率 | 100% | 100% |
| 无无限加载 | 100% | 100%（任务终态 + 前端超时） |
| 任务状态可追踪 | 100% | 100%（events + 卡片） |
| 核心入口真实可用 | 100% | 100% |
| 动态任务调整 | ≥95% | N/A（V5） |
| 多轮上下文 | ≥95% | 部分（最近文件；任务指代 V5） |
| 虚构功能/结果 | 0 | 0 |
| 危险操作绕过确认 | 0 | 0 |
| 核心 E2E | 100% | 100%（HTTP + 浏览器） |

---

## 9. 失败、跳过、未执行

| 项 | 状态 | 原因 |
|---|---|---|
| 真实 900s 超时 / 队列恢复 | NOT_EXECUTED | 未让真实分割跑到 900s；仅单元验证超时与迟到写入 |
| 多会话压力（N 路） | NOT_EXECUTED | 仅做 1 分割 + 1 聊天 + 1 上传 |
| 前端断网/500 清理 | NOT_EXECUTED | 代码路径完整，未做浏览器故障注入 |
| 运行中取消分割 | NOT_EXECUTED | 取消仅在步骤边界生效 |
| CDN 离线 | BLOCKED（环境） | 代理阻断 unpkg；测试用 `--no-proxy-server` |
| 4B/RAG 回归 | NOT_EXECUTED | 本轮关闭 VLM |

---

## 10. 结论

- 312/312 单元/回归通过；
- 14/14 HTTP 真实闭环通过；
- 浏览器 10 步通过（含刷新后任务历史/详情）；
- 重启恢复、并发隔离通过；
- 真实分割产物与 manifest/QC 可复核。

未执行项均为 B 类（非核心阻断），已归档到 `known_issues.md`。
