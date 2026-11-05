# V4.3.1 测试报告（核心业务执行链路）

- 测试日期：2026-11-05
- 基线：`main` / `b0e629b11ad2a8ba38a8bd2b96c4f7d89f122b1c`
- 环境：`D:/RE.0/.venv`（Python 3.11.3；flask/mcp/torch/pydantic/trimesh 齐全）
- 结论：**294 项单元/回归全部通过；HTTP 真实闭环 12/12；浏览器真实闭环通过（分割/进度/3D/QC）**

---

## 1. 测试环境

| 项 | 值 |
|---|---|
| GPU | NVIDIA GeForce RTX 5060 Laptop GPU（8 GB） |
| 主服务解释器 | `D:\RE.0\.venv\Scripts\python.exe`（V4.3.1 启动自检要求） |
| 测试服务 | `127.0.0.1:8021`，`RE0_VLM_AUTOSTART=0`（不加载 4B） |
| 浏览器 | 系统 Chrome（Playwright `channel=chrome`，headless，1440×1000） |
| 授权测试模型 | `00OMSZGW_lower.obj`（19.69 MB / 180,225 顶点 / 359,917 面片） |

> 说明：本轮不启动 4B；被测链路是"文件上下文 → 计划 → 确认 → 真实分割 → QC"，不依赖 VLM。

---

## 2. 单元 / 回归测试

运行方式：逐脚本执行（项目未引入 pytest），日志见 `docs/notes/v431_test_run.log`。

| 套件 | 覆盖 | 通过 |
|---|---|---:|
| `tests/test_task_planner.py` | 计划模板、缺参、失败即停、依赖跳过 | 11/11 |
| `tests/test_agent_router.py` | 三层路由、Skill 调度、确认、审计 | 29/29 |
| `tests/test_intent_routing.py` | 身份/能力/未命中/闲聊 | 17/17 |
| `tests/test_qc_module.py` | 四态 QC、工具注册（14） | 14/14 |
| `tests/test_task_store.py` | 任务记录、查询、端到端入库 | 10/10 |
| `tests/test_agent_skills.py` | 8 个 Skill 全量 | 122/122 |
| `tests/test_assistant_identity.py` | 身份、能力、限制 | 18/18 |
| `tests/test_v42_upload.py` | 文件上下文、校验、纯文件、file_id | 12/12 |
| `tests/test_v431_execution.py` | 超时、确认续跑、参数注入、能力不调度、唯一目录、事件 | 17/17 |
| `tests/test_mcp_server.py` | MCP 工具/越界 | 29/29 |
| `tests/test_mcp_status.py` | MCP 状态诚实性 | 9/9 |
| `tests/test_agent_rag.py` | 索引/检索 | 4/4 |
| `tests/test_agent_tools.py` | 工具注册/只读工具 | 2/2 |
| **合计** | | **294/294** |

关键新增用例（`tests/test_v431_execution.py`）：

- `ToolSpec.timeout_s` 超时返回 `timeout` 且不阻塞调用方；
- 未确认停在 SAFE_ACTION，确认后 `resume` 完成，已完成的 `detect_jaw` 不重复执行；
- `file_path` 进入计划步骤参数；
- 三条能力询问不产生 `调度 Skill`；
- 同名输入生成不同 `v431` 输出目录；
- TaskStore 持久化与事件顺序。

---

## 3. HTTP 真实分割闭环

脚本：`evals/v431_stage_e2e/http_e2e.py`
结果：`docs/notes/v431_http_e2e.json`（12/12 PASS，40.3s）

| 断言 | 结果 | 证据 |
|---|---|---|
| 上传合法 OBJ 并生成 file_id | PASS | `file_04a6b4d64ad1434e` |
| 文件卡带真实操作入口 | PASS | `segment / segment_and_check / check` |
| 计划引用真实文件路径 | PASS | `.../agent_uploads/v431/16d74d9b4983/00OMSZGW_lower.obj` |
| 判颌结果回填分割参数 | PASS | `jaw=lower` |
| 唯一输出目录（不覆盖） | PASS | `output/00OMSZGW_v431_20261105_085804` |
| 按 task_id 确认后后台执行 | PASS | `task_20261105_085800_c8fcf8b3` |
| 任务到达终态 | PASS | `COMPLETED` |
| `run_segmentation` 真实成功 | PASS | 4 步全部 succeeded |
| manifest 与产物核验 | PASS | output/manifest/tooth_count/stl_glb/no_wisdom/sample_id 全 true |
| QC 可读取且非 FAIL | PASS | `WARNING`，14 颗牙 |
| 输出目录与牙位真实存在 | PASS | 14 STL + 14 GLB |
| QC API 可读四态 | PASS | `/api/qc/00OMSZGW_v431_20261105_085804` → `WARNING` |

产物 manifest：

```
jaw=lower  mode=cut  status=success
fdi=[31,32,33,34,35,36,37,41,42,43,44,45,46,47]  （14 颗）
```

---

## 4. 浏览器真实闭环

脚本：Playwright（系统 Chrome，headless，1440×1000，`--no-proxy-server`）
结果：`research/agent_upgrade_v431/screenshots/browser_e2e.json`
截图：`research/agent_upgrade_v431/screenshots/01~08*.png`

| 场景 | 结果 | 证据 |
|---|---|---|
| 打开专业版 | PASS | `02_professional_mode.png` |
| 上传 OBJ → 文件卡 | PASS | `03_file_card.png`；19.69 MB / 180,225 顶点 / 359,917 面片 |
| 文件卡真实操作入口 | PASS | 牙齿分割 / 检查后分割 / 模型检查 / 在 3D 中查看 |
| 点击牙齿分割 → 计划 | PASS | 4 步，等待确认 |
| 等待确认卡 | PASS | `04_plan_waiting_confirmation.png`；无内部 `confirm=True` 文案 |
| 点击确认 → 执行 | PASS | `05_running.png` |
| 任务完成 | PASS | `06_completed.png`；4/4，14 颗牙，manifest=success，QC WARNING |
| 3D 查看器加载真实结果 | PASS | `07_3d_viewer.png`；彩色单牙网格 |
| QC 报告 | PASS | `08_qc_report.png`；整体 WARNING + result/output/task 明细 |
| 请求超时/异常清理 | 代码级 | `AbortController` + `finally` 恢复输入框；本轮未触发超时 |
| 控制台错误 | 仅 1 条 | favicon 404；无失败网络请求（`failed_requests=[]`） |

浏览器任务：

```
task_id = task_20261105_123815_61ede371
sample  = 00OMSZGW_v431_20261105_123826
tooth_count = 14
manifest = success / lower / cut
qc = WARNING
3d_loaded = true, qc_rendered = true
```

---

## 5. 核心指标对照（任务书 §12.5）

| 指标 | 目标 | 本轮实测 |
|---|---:|---|
| 能力询问误触发工具 | 0 | 0（3/3 只回答能力，无 `调度 Skill`） |
| 缺少文件时错误执行分割 | 0 | 0（`needs_input`，无 `run_segmentation`） |
| 文件上传后会话关联成功率 | 100% | 100%（12/12，file_id + conversation_id） |
| 已上传文件 input_path 传递成功率 | 100% | 100%（计划参数 + E2E） |
| 单独上传文件正常结束率 | 100% | 100%（`waiting_for_user`，不建任务） |
| 无无限加载场景 | 100% | 100%（前端超时 + 任务终态；一次 300s 真实超时已定位并调整） |
| 任务状态真实可追踪率 | 100% | 100%（`task_events` + 卡片步骤） |
| 核心功能入口真实可用率 | 100% | 100%（3 个操作来自真实工具/权重） |
| 动态任务调整测试通过率 | ≥95% | N/A（本轮未实现） |
| 多轮上下文测试通过率 | ≥95% | 部分（最近文件指代可用；任务指代未实现） |
| 虚构功能和执行结果 | 0 | 0（操作来自 registry，结果来自 manifest/QC） |
| 危险操作绕过人工确认 | 0 | 0（`run_segmentation` 必须 confirm） |
| 核心业务端到端测试 | 100% | 100%（HTTP 1/1 + 浏览器 1/1） |

---

## 6. 测试过程中发现并修复的缺陷

| # | 现象 | 根因 | 修复 |
|---|---|---|---|
| 1 | 首次真实分割后 `get_sample_info` 报"病例不存在：000MSZGW" | `SegmentationBackend` 的 `sample_id` 与自定义 `output_dir` 名不一致 | 自定义目录时 `sample_id = output_dir.name`；计划侧再以目录名回填 |
| 2 | 刚完成的分割 QC 必然 FAIL | `run_output_qc` 把可选的 `agent/reports/` 当必需 | 改为 WARNING（"尚未导出报告"） |
| 3 | 一次真实分割在 300s 被超时判失败，随后产物才写完 | 默认 `timeout_s=300` 对 CPU/GPU 争用场景过紧 | 默认 900s，可用 `RE0_SEG_TIMEOUT` 覆盖 |
| 4 | 服务被中断后任务永久 RUNNING | 无启动恢复 | TaskService 启动时把 >30 分钟无更新的执行中任务标记 FAILED |
| 5 | 任务卡结果被输入框遮挡 | 卡片增高后未重新滚动 | 布局完成后 `requestAnimationFrame` + 120ms 二次滚动 |
| 6 | QC 面板展开后只显示第一行 | 折叠容器 `max-height` 在异步内容前计算 | 内容渲染后重算 `maxHeight` 并滚动到面板 |
| 7 | 欢迎语一直"加载中" / 可能覆盖后续卡片 | 异步回调改 `lastChild` | 捕获 welcome 元素并只更新它；失败时给降级文案 |
| 8 | 上传文件后查病例被"最近文件"劫持 | 后端无条件复用 session 最近文件 | 只在显式 file_id / "这个文件"指代 / action 时复用 |
| 9 | 浏览器因代理加载不到 unpkg，整个模块不执行 | Three.js 走 CDN | 测试用 `--no-proxy-server`；产品离线化列为遗留风险 |

---

## 7. 未覆盖 / 阻塞项

| 项 | 状态 | 说明 |
|---|---|---|
| 运行中修改计划 / 暂停 / 恢复 | NOT_TESTED | 本轮未实现；字段与接口已预留 |
| SSE 前端消费 | NOT_TESTED | 后端 `/events` 已实现，前端用轮询 |
| 多会话并发压力 | NOT_TESTED | 设计上按会话锁 + 单 worker，未做并发压测 |
| 4B/RAG 路径回归 | NOT_TESTED | 本轮 `RE0_VLM_AUTOSTART=0`，未加载 4B |
| 浏览器无网/代理环境 | BLOCKED（产品风险） | unpkg CDN 不可达时页面模块不启动 |
| 真实分割的固定耗时 | 波动 | 本轮 40.3s / 40s 级；开发中出现过一次 ~300s（已放宽超时） |

---

## 8. 结论

- 核心业务执行链路已经打通：**上传 → file_id → 计划 → task_id 确认 → 真实 run_segmentation → manifest 核验 → QC → 3D 加载**。
- 没有任何一步使用伪造路径、假进度或模拟成功；分割产物、manifest、QC 均可复核。
- 本轮未实现的能力已明确列出，未把它们标记为 VERIFIED。
