# RE.0 后端能力审计

> 口径：完整实现 / 有限制 / 部分实现 / 仅接口 / 开发中 / 废弃。
> 证据均来自 `src/` 真实代码；未运行验证的能力在“限制”中标注。

## 1. HTTP API 全量清单

### 1.1 V5（`src/server/v5_agent_api.py`，Blueprint）

| 方法 | 路径 | 请求 | 响应关键字段 | 状态 |
|---|---|---|---|---|
| POST | `/api/v5/chat` | JSON `{message, session_id, client_msg_id, file_ids[], action(confirm/replan/reject), confirmation_token}` | `{ok, type, session_id, message{role,text,seq,type}, plan{plan_id,version,status,steps}, task_id, task_status, data{plan,report,confirmation,capabilities}, error}` | 完整实现（L97-226） |
| POST | `/api/v5/files` | multipart `files[]` + `session_id` | `{ok, files[{file_id,original_filename,file_type,file_size,sha256}], errors[]}` | 完整实现（L229-281） |
| GET | `/api/v5/sessions` | — | `{ok, sessions[]}` | 完整实现（L284） |
| GET | `/api/v5/sessions/<sid>/messages` | `after_seq, limit` | `{ok, session_id, messages[]}` | 完整实现（L289） |
| GET | `/api/v5/plans/<plan_id>` | — | `{ok, task_id, plan, plan_version}` | 完整实现（L301） |
| GET | `/api/v5/capabilities` | — | `{ok, capabilities[14 工具状态]}` | 完整实现（L313） |
| GET | `/api/v5/health` | — | `{ok, layers{flask_process,api_reachable,agent_core,model_loaded,tools_registered,gpu}}` | 部分：模型/GPU 明确 `not_monitored`（L320） |
| GET | `/v5`, `/v5/<path>` | — | 静态前端 | 完整实现（L342-349） |

### 1.2 V4 兼容/遗留（`src/server/app.py`）

| 方法 | 路径 | 说明 | 状态 |
|---|---|---|---|
| POST | `/segment` | 直接上传分割，返回逐牙 `glb_url` + `cut` 元数据；**同步阻塞**推理，绕过任务库 | 完整但遗留（L921-1027） |
| POST | `/segment-enhanced` | 返回原始网格顶点/面片/顶点标签，前端着色 | 完整但遗留（L1030-1123） |
| POST | `/preprocess-view` | 归一化网格 + 128³ 体素线性索引（模型真实输入） | 完整（L1203-1290） |
| POST | `/cut-preview` | 牙冠域切割预览 + `download_url` | 完整（L1306-1384） |
| GET | `/api/samples` | 扫描 `output/` 下含 `.stl` 的目录，返回 `{name,tooth_count}` | 完整（L1130-1151） |
| GET | `/api/teeth/<sample>` | 返回该样本 `.glb` 列表 `{name,glb_url}` | 完整（L1154-1175）；无 manifest/QC 字段 |
| GET | `/api/tasks` | 任务列表（V4.3.1 优先，状态映射为 `succeeded/running/...`），支持 status/sample_id/limit | 完整（L794-849） |
| GET | `/api/tasks/<task_id>` | 任务详情 payload（见 §3） | 完整（L668） |
| POST | `/api/tasks/<task_id>/confirm` | 按 task_id 确认（V4 语义，`WAITING_FOR_CONFIRMATION` 才可） | 完整（L677-685） |
| POST | `/api/tasks/<task_id>/cancel` | 取消（安全点停止） | 完整（L688-694） |
| GET | `/api/tasks/<task_id>/events` | SSE 事件流（600s 上限，终态结束） | 完整（L697-727） |
| GET | `/api/qc/<sample_id>` | 四态 QC 报告 | 完整（L730-738） |
| GET | `/api/mcp/status` | MCP 注册工具 + 本地工具最近调用（审计日志） | 完整（L741-791） |
| GET | `/api/identity` | 助手身份 + 能力清单 | 完整（L491-503） |
| POST | `/api/files` | 上传 → 网格校验 → file card | 完整（L544-571） |
| GET | `/api/files/<file_id>` | 文件卡 | 完整（L574-581） |
| POST | `/agent/chat` | V4 规则/VLM 聊天（无任务确认语义） | 完整但遗留（L412-488） |
| POST | `/agent/v3/chat` | V4.3.1 管道（文件→计划→任务） | 完整但被 V5 取代（L584-665） |
| GET | `/agent/vlm/status` | VLM 自检（不加载模型） | 完整（L852-895） |
| GET | `/api/v5/character` | Character 快照 + 适配器 + 最近事件 + 隔离测试 | 完整（L170-206） |
| POST | `/api/v5/character/test` | 隔离测试状态驱动 | 完整（L222-268） |
| GET | `/output/<path>` | 产物静态下载（含 `manifest.json`） | 完整（L1391-1394） |
| POST | `/api/download-to-desktop` | 单牙 STL 复制到**服务器桌面** | 遗留/本机专用（L1411） |
| POST | `/api/download-all-to-desktop` | 全部 STL 复制到服务器桌面 | 遗留/本机专用（L1438） |
| GET | `/`、`/viewer` | 健康 JSON / 旧查看器 | 完整（L902-914） |

## 2. 任务系统（核心）

**数据表**（`src/agent/context/store.py:22-75`）

- `files`：file_id、原始/存储文件名、真实路径、类型、大小、sha256、validation_status/detail、conversation_id、available_actions、mesh_json。
- `tasks`：task_id、conversation_id、file_id、goal、kind、status、plan_version、plan_json、error、worker_id、created_at、updated_at。
- `task_events`：event_id 自增、task_id、ts、event_type、step_id、status、detail。
- `chat_messages`：会话消息（role/content/message_type/task_id/seq/metadata）。

**任务状态词**（`TaskStore` + `service.py:20-29`）：`CREATED / READY / PLANNING / RUNNING / WAITING_FOR_CONFIRMATION / WAITING_FOR_INPUT / COMPLETED / FAILED / CANCELLED / INTERRUPTED`；V5 对外 12 态另含 `PAUSED / NEEDS_REVIEW`（`states.js`，其中暂停未实现）。

**事件词**（`service.py`、`executor.py`、`character_client.js` 映射）：`task_created / task_started / task_confirmed / task_finished / task_failed / task_cancelled / task_interrupted / task_rejected / cancel_requested / step_started / step_succeeded / step_failed / step_skipped / step_needs_confirmation`。

**Plan JSON**（`src/agent/planner.py:28-91`）：`{plan_id, goal, kind, steps[{step_id,action,args,description,depends_on,status,result,error,optional}], status, missing_inputs, created_at, file_id, plan_version}`。

**执行语义**：
- 确定性模板（不做自由规划）：检查 / 病例信息+指标+渲染摘要 / 分割+信息+QC / 报告 / 渲染（`planner.py:136-240`）。
- `run_segmentation` 只读工具外唯一写操作，`requires_confirmation=True`；首跑执行到该步暂停并落 `step_needs_confirmation`（`planner.py:370-374`）。
- 确认后 `resume=True` 跳过已成功步骤继续（`planner.py:265-275`）。
- 进度：`payload.progress={total,done}`；结果：`payload.result={sample_id,output_dir,tooth_count,fdi_ids,manifest_status,manifest,qc_overall,qc,jaw,mode}`（`service.py:256-285, 351-381`）。
- 完成时做 manifest 核验（目录/manifest/STL 数=FDI/STL-GLB 成对/无智齿），失败则置 FAILED（`service.py:383-428`）。
- 重启恢复：遗留 RUNNING/CREATED 任务不重跑，检查产物后置 `INTERRUPTED` 并记录事件（`service.py:46-86`）。
- 执行器 `max_workers=1`，取消为协作式安全点（`runtime/executor.py`）。

**确认授权（B005-R02）**：服务端 `ConfirmationLedger` 签发一次性 token，响应 `data.confirmation={token, plan_id, plan_version, step_id, expires_in_s}`；确认必须 `POST /api/v5/chat {action:"confirm", confirmation_token}`；客户端自报 step_id 不构成授权；reject/replan 会作废旧 token（`v5/confirmation.py`、`v5/agent_core.py:130-230`、`tests/test_b005_r02_confirmation.py`）。**状态：完整实现。**

## 3. 工具注册表（14 个真实工具）

`src/agent/tools/project_tools.py:134-202`，权限与确认标记：

| 工具 | 参数 | 权限 | 确认 | 产物 |
|---|---|---|---|---|
| list_samples | limit/offset | READ | 否 | 样本列表 |
| get_sample_info | sample_id | READ | 否 | manifest 摘要 |
| get_metrics | sample_id, tooth_id? | READ | 否 | metrics.json |
| get_render_summary | sample_id | READ | 否 | render_summary.json |
| detect_jaw | input_path | READ | 否 | 上下颌 + 置信度 |
| check_mesh | input_path | READ | 否 | 网格完整性 |
| explain_fdi | tooth_id | READ | 否 | FDI 语义 |
| search_docs | query, top_k, rebuild | READ | 否 | 文档引用（BM25） |
| run_quality_control | sample_id | READ | 否 | 四态 QC |
| query_task_history | status/sample_id/limit | READ | 否 | 任务记录 |
| run_segmentation | input_path, jaw(auto/lower/upper), mode(auto/cut/no_cut), output_dir, overwrite | SAFE_ACTION | **是** | STL/GLB/manifest |
| render_sample | sample_id, force, size | SAFE_ACTION | **是** | 多视图 PNG |
| prepare_report | sample_id | SAFE_ACTION | 否 | 三视图报告 |
| export_report | sample_id, include_renders | SAFE_ACTION | 否 | zip 包 |

> `prepare_report` / `export_report` 标记 SAFE_ACTION 但不需要确认，属于既有设计，前端不得擅自改变。

## 4. 分割与判颌

- 分割后端：`src/agent/backends/segmentation.py`，支持 `jaw="auto"`；真实模型 3D U-Net（15 类，上下颌各一）。
- 牙冠域切割：有同名标注则标注锚定；无标注则模型锚定，并给出“锚点偏 3.5~15mm”警告（`app.py:115-135, 1203-1290`）。
- 自动判颌：分类器 `models/agent/jaw_classifier_latest.pth`，经工具 `detect_jaw` 与 `SegmentationBackend(jaw="auto")` 使用；**没有独立 HTTP 端点**。状态：完整实现（限本地模型）。
- 无 CBCT/DICOM 体数据处理代码：**确认不存在**。

## 5. QC 与 Manifest

- `GET /api/qc/<sample_id>` → `{sample_id, overall, note, reports[]}`；`overall ∈ PASS/WARNING/FAIL/NOT_EVALUATED`，含 result/output/task 三类报告（`src/agent/qc.py:234-246`；`tests/test_qc_module.py`）。
- `manifest.json`（真实实例）：`schema_version, sample_id, jaw, mode, status, input{path,sha256}, model{path,sha256}, re0_git, fdi_ids[], teeth[{fdi_id,stl_path,glb_path}], warnings[], detected{jaw,jaw_confidence,jaw_probabilities,jaw_source,mode,mode_source,low_confidence}`。
- manifest 可通过 `/output/<sample_id>/manifest.json` 直接读取（静态目录）。
- **限制**：QC 是程序性质检，代码与文案都明确“PASS ≠ 医学正确”（`qc.py:245`）。

## 6. 病例/历史/文件/产物

- 病例 = `output/` 样本目录；`/api/samples` 只统计 `.stl` 数，`/api/teeth/<sample>` 只列 `.glb`；没有分页、时间、jaw、QC 状态字段。
- 任务历史 = `tasks` 表（真实），`/api/tasks` 做状态映射。
- 上传文件 = `files` 表；`/api/v5/files` 只返回本次上传项；**没有文件列表接口**（前端 `api.files()` 请求 `/api/files/list` → 404 → catch null，`api_client.js:74`）。
- 产物下载：`/output/*` 通用；`download-to-desktop` 是服务器本机桌面复制，浏览器场景应改用 `<a href="/output/...">`。
- 状态：主链路完整；病例检索/聚合字段有限制。

## 7. 知识库 / 身份 / MCP

- 知识库：`docs/project_kb/*.md`（7 篇，约 19.5KB）+ `src/agent/retrieval`（BM25，带 path/heading/lines 引用）+ 工具 `search_docs`；**没有独立 HTTP 搜索端点**，只能经 Agent 对话或 `/agent/chat` 间接使用。状态：部分实现（能力真实，缺前端直连接口）。
- 身份：`/api/identity`（助手身份 + 能力清单）；能力状态：`/api/v5/capabilities`（14 工具 status/version）。
- MCP：`src/agent/mcp_server/server.py`，stdio 按需拉起；`/api/mcp/status` 如实返回 `not_applicable`，并提供注册工具与本地审计日志最近调用。状态：完整实现（协议级调用不可从 Flask 侧观测）。

## 8. 上传与下载

| 能力 | 端点 | 限制 |
|---|---|---|
| 会话上传（V5） | `POST /api/v5/files` | 仅 `.obj/.stl/.ply`；必须带 session_id；单文件 200MB 上限（Flask `MAX_CONTENT_LENGTH`） |
| 文件上下文（V4） | `POST /api/files`、`GET /api/files/<id>` | FileStore 7 天/会话维度（见 `context/store.py` 实现） |
| 样本产物 | `GET /output/<path>` | 无鉴权（本机单用户定位） |
| 桌面复制 | `/api/download-to-desktop*` | 仅服务器本机；前端不应作为主下载方式 |

## 9. Character（旁路能力）

- `GET /api/v5/character` → `{ok, runtime_attached, snapshot, adapters[], pet, events[], test{snapshot,events}}`；snapshot 由 CharacterRuntime 生成，事件来自 `task_events`（只读）。
- 隔离测试 `POST /api/v5/character/test`（target/offline/reset），与真实任务零耦合。
- 状态：完整实现，前端已有工作台与全局组件。

## 10. 测试证据（与后端能力对应）

| 测试 | 覆盖 |
|---|---|
| `tests/test_b005_r02_confirmation.py` | 确认凭据签发/消费/伪造/重放/过期 |
| `tests/test_task_store.py`、`test_v431_execution.py`、`test_v431_recovery.py` | 任务落库、执行、重启恢复 |
| `tests/test_tool_executor_v5.py`、`test_agent_tools.py` | 工具权限/确认/超时 |
| `tests/test_qc_module.py` | 四态 QC |
| `tests/test_auto_jaw_backend.py`、`test_jaw_classifier.py`、`test_jaw_interface.py` | 自动判颌 |
| `tests/test_split_export.py`、`test_manifest` 相关 | 产物/manifest 一致性 |
| `tests/test_v5_agent_core.py`、`test_intent_routing.py`、`test_task_planner.py` | Agent 意图/规划 |
| `tests/test_character_*`、`test_char_full_chain.py` | Character 全链路 |
| `tests/test_ui_credential_flow.mjs` | 前端确认凭据流（Node） |

**未验证**：本轮未运行 pytest；状态判定来自代码与既有测试文件存在性，实际通过率见后续测试报告。
