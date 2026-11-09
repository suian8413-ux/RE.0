# RE.0 前端 API 接入清单

> 代码入口：`src/ui/v5/js/api_client.js`（唯一网络出口）。页面不得自行 `fetch` 业务端点。
> 所有状态词、结果字段来自后端原样响应；前端只做展示映射。

## 1. 已接入端点

| 方法 | 端点 | 使用页面/模块 | 用途 | 状态 |
|---|---|---|---|---|
| POST | `/api/v5/chat` | Agent 控制台（工作台 / Agent / 分割） | 对话、计划、confirm/reject/replan | 真实 |
| POST | `/api/v5/files` | Agent 控制台、分割工作区 | multipart 上传 `.obj/.stl/.ply` | 真实 |
| GET | `/api/v5/sessions` | `api.sessions()` | 会话列表（预留） | 真实 |
| GET | `/api/v5/sessions/<sid>/messages` | Agent 控制台、文件与产物 | 历史消息、附件元信息 | 真实 |
| GET | `/api/v5/plans/<id>` | `api.plan()` | 计划读取（预留） | 真实 |
| GET | `/api/v5/capabilities` | Agent 工作区、系统设置 | 14 工具权限/确认/状态 | 真实 |
| GET | `/api/v5/health` | 全局外壳、设置 | 六层健康 | 真实（模型/GPU 未监测） |
| GET | `/api/tasks` | 任务中心、分割工作区、Agent | 任务列表、状态筛选 | 真实 |
| GET | `/api/tasks/<id>` | 任务中心、Agent 轮询 | 任务 plan/result/events/verification | 真实 |
| GET | `/api/tasks/<id>/events` | 任务中心 | SSE 事件流；失败降级 2.5s 轮询 | 真实 |
| POST | `/api/tasks/<id>/cancel` | 任务中心 | 安全点协作式取消 | 真实 |
| GET | `/api/samples` | 工作台、病例、查看器、QC、产物 | `output/` 目录扫描 | 真实 |
| GET | `/api/teeth/<sample>` | 工作台、三维工作站 | 逐牙 GLB/STL 清单 | 真实 |
| GET | `/api/qc/<sample>` | 工作台、查看器、QC、病例 | 四态 QC 报告 | 真实 |
| GET | `/output/<sample>/manifest.json` | 病例、查看器、QC、产物 | jaw/mode/FDI/哈希/warnings | 真实 |
| GET | `/output/<sample>/agent/metrics.json` | 病例、查看器、QC | 逐牙网格指标摘要 | 真实 |
| GET | `/output/<sample>/agent/render_summary.json` | `api.renderSummary()` | 渲染摘要（预留） | 真实 |
| GET | `/output/<sample>/tooth_<fdi>.stl` | 三维视口 | 逐牙模型加载 | 真实 |
| GET | `/output/<sample>/tooth_<fdi>.glb` | 文件与产物 | 逐牙下载 | 真实 |
| GET | `/output/<sample>/agent/renders/overview/*.png` | 病例、查看器、产物 | 三视图/正面/咬合/侧面 | 真实（缺失自动隐藏） |
| GET | `/api/identity` | Agent、设置 | 身份、能力状态统计 | 真实 |
| GET | `/api/mcp/status` | 设置 | MCP 协议状态与最近审计调用 | 真实 |
| GET | `/agent/vlm/status` | 设置 | VLM 自检；8s 超时降级 | 真实/可降级 |
| GET | `/api/v5/character` | Character、全局组件、设置 | 只读状态快照 | 真实 |
| POST | `/api/v5/character/test` | Character 测试面板 | 隔离测试状态驱动 | 真实 |

## 2. 状态映射（前后端一致）

| 后端状态 | 前端展示 | 徽标 |
|---|---|---|
| CREATED | 已创建 | 中性 |
| READY / QUEUED | 待执行 / 排队中 | 中性 |
| PLANNING | 规划中 | 蓝色 |
| RUNNING | 执行中 | 蓝色 |
| WAITING_FOR_CONFIRMATION | 待授权 | 黄色 |
| WAITING_FOR_INPUT | 待补充 | 黄色 |
| COMPLETED | 已完成 | 绿色 |
| FAILED | 失败 | 红色 |
| CANCELLED | 已取消 | 灰 |
| INTERRUPTED | 已中断 | 灰 |
| PAUSED / NEEDS_REVIEW | 已暂停 / 待复核 | 紫色（前端兜底；后端未产出 PAUSED） |

`/api/tasks` 列表返回旧展示词（`succeeded/failed/needs_review/running/pending/needs_input`），`ui.js` 同时映射两套词，不把 `needs_review` 误显示为“待复核”（其真实语义是待授权）。

## 3. 明确未使用（避免语义冲突 / 伪造）

| 端点 | 原因 |
|---|---|
| `POST /api/tasks/<id>/confirm` | V4 旧确认语义，绕过 V5 服务端一次性凭据；主路径禁用 |
| `POST /segment`、`/segment-enhanced` | 同步阻塞、绕过任务库；仅旧查看器 `/viewer` 保留 |
| `POST /preprocess-view`、`/cut-preview` | 遗留诊断端点；本轮不接入 |
| `POST /api/files`、`/agent/chat`、`/agent/v3/chat` | V4 旧链路；V5 使用 `/api/v5/*` |
| `/api/download-to-desktop*` | 复制到服务器桌面，不是浏览器下载 |
| `/api/files/list` | 后端不存在（404）；`api.files()` 返回 `null`，页面如实展示“无列表端点” |

## 4. 请求/错误约定

- JSON 请求自动 `Content-Type: application/json`；上传使用 `FormData`。
- 超时：默认 15s，chat 40s，上传 120s，QC 40s，samples 25s。
- HTTP 非 2xx → `{code, message, retriable, detail}`。
- V4 端点 HTTP 200 + `code:1` 也按错误抛出，避免假成功。
- `AbortError` → `TIMEOUT`；网络异常 → `NETWORK`；均标记可重试。
- 任务轮询只在活跃状态继续；终态停止；SSE `done` 后关闭连接。

## 5. 安全边界

- 写操作确认必须携带 `data.confirmation.token`；前端不构造、不缓存跨计划 token，过期/拒绝后清空。
- 上传文件类型白名单与后端一致：`.obj/.stl/.ply`。
- 产物只通过后端给出的 `/output/...` URL 访问，不拼服务器绝对路径。
- 本机单用户：UI 不宣称登录、多用户、角色权限。
