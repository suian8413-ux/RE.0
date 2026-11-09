# 后端能力 ↔ 前端映射矩阵

> 状态口径：A=前端已真实接入；B=页面存在但未接；C=无入口；D=无后端支持。
> “目标入口”是本轮重构的落点，不是新造能力。

## 1. 核心业务链路

| 后端能力 | 真实 API | 当前前端 | 现状 | 目标入口 | 改造要求 |
|---|---|---|---|---|---|
| 会话上传 | `POST /api/v5/files` | workbench 拖拽区 | A | 分割工作区 / 工作站 | 保留；补文件卡、大小/类型校验、上传中状态 |
| 对话与意图 | `POST /api/v5/chat` | workbench 聊天列 | A | Agent 工作区 / 全局 Agent 浮层 | 展示 intent、plan、tools、task 状态 |
| 计划生成 | `/api/v5/plans/<id>`、chat.data.plan | workbench 计划卡 | A（有限） | Agent 工作区 | 完整步骤、依赖、可选/必选、预计写操作标注 |
| 授权确认 | `data.confirmation` + `action:"confirm"` | workbench 确认卡 | A | 关键确认模态 | 保留 token 机制；补过期倒计时、拒绝/重规划 |
| 任务执行 | `POST` 确认后异步执行 | 轮询 `/api/tasks/<id>` | A（有限） | 任务中心 + 工作站进度条 | 状态机完整映射、进度、错误、刷新恢复 |
| 任务列表 | `GET /api/tasks` | 无 | C | 任务中心 | 状态筛选、分页、耗时、样本跳转 |
| 任务详情 | `GET /api/tasks/<id>` | 轮询 | A | 任务详情抽屉 | 计划/结果/QC/产物/错误全量展示 |
| 事件流 | `GET /api/tasks/<id>/events`（SSE） | 无 | C | 任务详情时间线 | 优先 SSE，失败降级轮询 |
| 取消任务 | `POST /api/tasks/<id>/cancel` | 无 | C | 任务中心 / 进度浮层 | 协作式取消提示“安全点停止” |
| 重启恢复 | 任务加载时自动标记 INTERRUPTED | 无 | C | 任务中心 | 展示“已中断”，允许重新规划 |
| QC 四态 | `GET /api/qc/<sample_id>` | 牙位图谱为假数据 | B（假） | 工作站 + QC 面板 | **删除假图谱**，按 reports 渲染真实状态 |
| Manifest | `GET /output/<sample>/manifest.json` | 无 | C | 病例详情 | FDI、jaw/mode、模型哈希、警告 |
| 病例列表 | `GET /api/samples` | 无 | C | 病例管理 | 真实目录扫描结果；补 jaw/QC（前端聚合） |
| 逐牙模型 | `GET /api/teeth/<sample>` + `/output/*.glb` | 无 | C | 三维工作区 | GLB 加载、FDI 着色、隔离、显隐 |
| 逐牙下载 | `/output/<sample>/tooth_<fdi>.stl` | 无 | C | 产物面板 | `<a download>` 直连，不用桌面复制 |
| 整例下载 | `/api/download-all-to-desktop` | 无 | C | —（不推荐） | 浏览器场景隐藏；标注本机限制 |
| 自动判颌 | 工具 `detect_jaw` / `jaw:"auto"` | 无 | C | 分割参数面板 | 经 Agent 流程展示判颌来源/置信度；不新增直连 API |
| 牙齿分割 | 工具 `run_segmentation`（需确认） | 经 Agent | A（间接） | 分割工作区 | 参数→计划→确认→进度→结果 |
| 快速分割（遗留） | `POST /segment` | 无 | C | 快速分割（明确标注遗留） | 同步阻塞、绕过任务库；仅作兜底并提示 |
| 增强分割预览 | `POST /segment-enhanced` | 无 | C | —（旧查看器保留） | 本轮不接，避免与任务语义冲突 |
| 预处理体素视图 | `POST /preprocess-view` | 无 | C | 高级诊断（可选） | 低优先；不承诺 CBCT |
| 切分预览 | `POST /cut-preview` | 无 | C | 高级诊断（可选） | 低优先 |
| 指标 | 工具 `get_metrics` | 无 | C | 病例详情 / Agent | 经对话或结果 payload |
| 渲染摘要 | 工具 `get_render_summary` | 无 | C | 病例详情 | 同上 |
| 渲染多视图 | 工具 `render_sample`（需确认） | 无 | C | 报告中心 | 经 Agent 计划触发 |
| 报告 | 工具 `prepare_report` / `export_report` | 无 | C | 报告中心 | 经 Agent 计划触发，产物下载 |
| 样本信息 | 工具 `get_sample_info` | 无 | C | 病例详情 | 可经 Agent 调用 |
| 网格检查 | 工具 `check_mesh` | 无 | C | 上传校验反馈 | 前端展示 validation |
| FDI 解释 | 工具 `explain_fdi` | 无 | C | 牙位图谱 tooltip | 静态语义即可 |
| 知识检索 | 工具 `search_docs`（BM25） | 无 | C | 知识库页 | **无 HTTP 端点**，经 Agent 对话触发并渲染引用 |
| 能力清单 | `GET /api/v5/capabilities` | 无 | C | 系统设置 | 14 工具状态/版本 |
| 身份 | `GET /api/identity` | 无 | C | 系统设置 / Agent 页眉 | 真实返回 |
| MCP 状态 | `GET /api/mcp/status` | 无 | C | 系统设置 | 协议级状态如实展示 |
| VLM 状态 | `GET /agent/vlm/status` | 无 | C | 系统设置 | 不加载模型的自检 |
| 六层健康 | `GET /api/v5/health` | settings | A（简） | 顶部状态 / 设置 | 区分应用层与模型层 |
| Character | `GET/POST /api/v5/character*` | character 页 + 全局组件 | A | 保留 | 视觉统一 |
| 文件列表 | 无（`/api/files/list` 404） | 404 兜底 | D | — | 不伪造；仅展示当前会话 file_ids 与产物 |

## 2. 页面 → 能力落点（重构后）

| 页面 | 主要消费能力 | 明确不做 |
|---|---|---|
| 工作台总览 | health、samples、tasks、character、Agent 入口 | 不伪造趋势图/统计 |
| 病例管理 | `/api/samples`、manifest 聚合、QC 聚合、产物 | 不做患者 CRUD（后端没有） |
| 三维影像工作站 | GLB 加载、manifest、QC、下载、Agent 侧栏 | 不做 CBCT 体渲染 |
| 分割工作区 | 上传 → Agent 参数 → 计划 → 确认 → 进度 → 结果 | 不改确认语义 |
| 任务中心 | tasks 列表/详情/事件/取消 | 不新增任务类型 |
| QC 质控 | `/api/qc/<sample>` 四态、逐牙报告 | 不把 PASS 说成医学正确 |
| Agent 工作区 | chat/plan/confirm/replan/reject/tools/history | 不做“万能聊天框” |
| 文件与产物 | 当前会话文件、样本产物、下载 | 不伪造文件列表接口 |
| 知识库 | `search_docs`（经 Agent）、项目 KB 文档 | 不伪造检索 API |
| 系统设置 | capabilities/identity/mcp/vlm/health/character | 不做权限管理（无用户体系） |

## 3. 状态映射（必须前后端一致）

| 后端状态 | 前端文案 | 语义 |
|---|---|---|
| CREATED | 已创建 | 计划已入队 |
| READY | 待执行 | 等待执行器 |
| PLANNING | 规划中 | 生成步骤 |
| RUNNING | 执行中 | 安全点可取消 |
| WAITING_FOR_CONFIRMATION | 待授权 | 必须服务端 token |
| WAITING_FOR_INPUT | 待补充 | 缺文件/参数 |
| COMPLETED | 已完成 | 产物已核对 |
| FAILED | 失败 | 展示 error/失败步骤 |
| CANCELLED | 已取消 | 协作式停止 |
| INTERRUPTED | 已中断 | 重启恢复标记，不自动重跑 |
| PAUSED / NEEDS_REVIEW | 暂停 / 待复核 | 后端未产出；仅前端兜底，不得伪造 |

## 4. 真实业务链路（唯一主路径）

```
上传(api/v5/files) → 对话(api/v5/chat) → 计划(data.plan)
→ 授权(data.confirmation.token → action=confirm) → 任务执行(poll/SSE)
→ 结果 payload.result(sample_id/output_dir/fdi_ids/qc)
→ QC(api/qc/<sample>) → 产物(/output/*.glb|.stl) → 病例历史(api/samples)
```

## 5. 本轮前端实施状态（2026-11-09）

| 能力 | 实施页面 | 状态 | 说明 |
|---|---|---|---|
| 上传/对话/计划/授权 | Agent 控制台（工作台/Agent/分割） | 已接入 | 服务端一次性 token；授权条含倒计时 |
| 任务列表/详情/事件/取消 | 任务中心 | 已接入 | SSE 优先 + 轮询降级；INTERRUPTED 提示 |
| 病例目录/manifest/报告图 | 病例管理 | 已接入 | 真实目录 + manifest 聚合；默认 80 例 |
| 逐牙三维 | 工作台、三维工作站 | 已接入 | Three.js 本地 vendor；STL 13/13 验证 |
| QC 四态 | 工作台/查看器/QC/病例 | 已接入 | 四类报告逐项；PASS≠医学正确 |
| 产物下载 | 病例/查看器/产物 | 已接入 | `/output` 直连；不伪造文件列表 |
| 知识检索 | 知识库 | 已接入 | 经 Agent 调 `search_docs`，带引用 |
| 能力/身份/MCP/VLM | 设置、Agent | 已接入 | 未知/未监测如实显示 |
| Character | Character + 全局组件 | 已接入 | 只读旁路，视觉统一 |
| 失败但产物存在 | 任务中心/Agent 结果卡 | 前端救援 | 不改后端状态；显示“需人工复核” |
| 病例 CRUD/患者主数据 | — | 不实施 | 后端不存在 |
| CBCT/DICOM/MPR | — | 不实施 | 后端不存在 |
| 独立知识库 API | — | 不实施 | 后端不存在 |
| 源文件列表/下载 | — | 不实施 | 后端不存在 |

详细页面状态见 `docs/frontend_rebuild/page_completion.md`，测试证据见 `docs/frontend_rebuild/test_report.md` 与 `business_validation.md`。
