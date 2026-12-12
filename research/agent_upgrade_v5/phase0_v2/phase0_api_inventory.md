# 操作 0-3｜Flask API 全量盘点

**批次**：`V5-BATCH-20261106-001`　**性质**：只读　**方法**：不只搜 `@app.route`，同时核对 Blueprint、动态注册、方法、参数、请求/响应、文件上下行、错误处理、权限、消费者，并沿调用链追踪至业务函数。

## 一、注册机制总览

| 事实 | 位置 |
|---|---|
| `app = Flask(__name__, static_folder=None)` 模块级单例，禁用默认 `/static` | `src/server/app.py:49` |
| `MAX_CONTENT_LENGTH = 200*1024*1024` | `app.py:50` |
| 24 条 `@app.route` 在 import 期注册 | `app.py:254 … :1280` |
| `from src.server.v5_agent_api import register_v5_blueprint` / `register_v5_blueprint(app, _get_task_service)` | `app.py:114-115` |
| `bp = Blueprint("v5_agent", __name__)`、`app.register_blueprint(bp)`（**无 url_prefix**） | `v5_agent_api.py:83,91,342` |
| `create_app()` 非真工厂：`os.makedirs(OUTPUT_DIR)` 后 `return app` | `app.py:1315-1318` |
| 全仓 **无** `errorhandler` / `before_request` / `after_request` / `add_url_rule` / 动态注册 | 全量 Grep 验证 |
| 独立非 Flask 服务：`scripts/vlm_service.py` = `ThreadingHTTPServer`（默认 8010），`GET /health`、`/model`，`POST /generate` | `vlm_service.py:34,71,107,188,234`；`run.py:81-88,97-150` |

**总量**：34 条 URL 规则 / 33 个唯一端点（`app.py` 24 + `v5_agent_api.py` 10 规则 / 9 handler，`/v5/` 与 `/v5` 双装饰器共用一个 handler）。

## 二、路由总表（API-001 ~ API-034）

> 缩写：`APP`=`src/server/app.py`，`V5`=`src/server/v5_agent_api.py`。旧路由响应 `{code:0|1,msg,...}`；V5 响应 `{ok:true,...}` / `{ok:false,error_code,error_message,detail}`（`V5:66-68`）。

### 2.1 既有路由（`APP`）

| ID | Path | Method | Handler:行 | 输入 | 输出 | 副作用 | 主要消费者 |
|---|---|---|---|---|---|---|---|
| 001 | `/agent/chat` | POST | `agent_chat:254` | multipart `file`+`message`/`session_id`/`agent_mode`；或 JSON | reply/intent/tool_calls/citations/pending_action/sample_name/images | 写 `data/processed/agent_uploads/<sid>/`；可触发分割写 `output/`+`audit.jsonl` | 旧 UI `TVW:3103` |
| 002 | `/api/identity` | GET | `api_identity:333` | 无 | identity/capability_summary/by_status/capabilities | 只读配置 | `TVW:2308` |
| 003 | `/api/files` | POST | `api_upload_file:386` | multipart `file`；`conversation_id`/`session_id` | file(card)/available_actions | **写** `data/processed/agent_uploads/v431/` + **写生产 DB** `files` 表 | `TVW:2650`；`test_v42_upload.py:49` |
| 004 | `/api/files/<file_id>` | GET | `api_get_file:416` | path | file(card) / 404 | 只读 DB | 契约声明；前端 0 消费 |
| 005 | `/agent/v3/chat` | POST | `agent_v3_chat:426` | JSON `{message,session_id,conversation_id,file_id,action,confirm}` 或 multipart | status/reply/task_id/plan/plan_version/file/available_actions | **写生产 DB** `tasks`/`task_events` + `output/agent/plans/` + 工具产物 | `TVW:3052`；大量 evals |
| 006 | `/api/tasks/<task_id>` | GET | `api_task_detail:510` | path | status/goal/plan/plan_version/events/progress/result/verification | 只读 DB | `TVW:2799`；`api_client.js:66` |
| 007 | `/api/tasks/<id>/confirm` | POST | `api_task_confirm:519` | path | payload / 404 / **409 状态不符** | **写 DB** + `executor.submit` 启动后台任务 | `TVW:2827` |
| 008 | `/api/tasks/<id>/cancel` | POST | `api_task_cancel:530` | path | payload | 写 DB；运行中置 `cancel_requested`（协作式） | `TVW:2842`；`api_client.js:68` |
| 009 | `/api/tasks/<id>/events` | GET | `api_task_events:539` | path；`?limit=` 传了但**后端未读** | **SSE 流** `text/event-stream`，`event:`/`data:` 帧，600s 超时，0.8s 轮询 | 只读 DB | `api_client.js:67`（当普通 JSON 消费，**不兼容**） |
| 010 | `/api/qc/<sample_id>` | GET | `api_qc:572` | path | overall/note/reports[] | 只读（4 子检测） | `TVW:2883` |
| 011 | `/api/mcp/status` | GET | `api_mcp_status:583` | 无 | service/transport/connection_state/工具清单/最近调用 | 读 `output/_agent/audit.jsonl`；`asyncio.run` 拉起 MCP 枚举 | `TVW:2971` |
| 012 | `/api/tasks` | GET | `api_tasks:636` | `status`/`sample_id`/`limit`(1-50) | available/total/tasks[]/note | 只读：SQLite 优先，无记录回退 `tasks.jsonl` | `TVW:2914`；`api_client.js:65` |
| 013 | `/agent/vlm/status` | GET | `agent_vlm_status:694` | 无 | available/service_url/model_path/device/...（失败也 200） | 只读；可能 HTTP 探活 | 无前端/测试调用（UNKNOWN） |
| 014 | `/` | GET | `index:744` | 无 | `{"status":"ok","message":"Teeth Segmentation Server"}`（docstring 称重定向，**实际非**） | 无 | `TVW:2132` 探活 |
| 015 | `/viewer` | GET | `viewer:750` | 无 | `send_file(src/ui/teeth_viewer_web.html)` | 只读 | `run.py:76`；`v5/index.html:54` |
| 016 | `/segment` | POST | `segment:763` | multipart `file`/`jaw_type`/`assume_crown` | teeth[{name,glb_url}]/sample_name/cut/msg | **调用推理** `get_model`+`predict_single`；写 `output/<sample>/` | `TVW:3327` |
| 017 | `/segment-enhanced` | POST | `segment_enhanced:872` | 同 016 | verts/faces/vertex_labels/teeth_info/cut | 调用 `predict_single_enhanced`；写 `output/` | `TVW:3727` |
| 018 | `/api/samples` | GET | `list_samples:972` | 无 | samples[{name,tooth_count}] | 只读 `OUTPUT_DIR`（数 `.stl`） | `TVW:3379` |
| 019 | `/api/teeth/<sample_name>` | GET | `get_sample_teeth:996` | path | teeth[{name,glb_url}] | 只读 `OUTPUT_DIR` | `TVW:3415` |
| 020 | `/preprocess-view` | POST | `preprocess_view:1045` | multipart `file`/`jaw_type`/`cut` | verts/faces/voxel_lin/pitch/min_bound/fg_ratio/n_voxels | 调用推理（无标注时 `run_inference`）；临时目录 finally 清理 | `TVW:4338` |
| 021 | `/cut-preview` | POST | `cut_preview:1148` | 同 020（无 cut） | verts/faces/kept_frac/z_cut/anchor/download_url | 调用推理；**写** `output/cut_preview/<base>_cut_preview.obj` | `TVW:4338` |
| 022 | `/output/<path:filepath>` | GET | `serve_output:1233` | path（可含 `/`） | GLB/STL/OBJ 文件内容（`send_from_directory`） | 只读 | `TVW:3483,3598,3951,4459` |
| 023 | `/api/download-to-desktop` | POST | `download_to_desktop:1253` | form `sample_name`+`tooth_name` | `{code,msg}` | **写用户桌面** `~/Desktop/牙齿分割结果/<sample>/` | `TVW:4027` |
| 024 | `/api/download-all-to-desktop` | POST | `download_all_to_desktop:1280` | form `sample_name` | `{code,msg:"已保存 N 个文件"}` | 写用户桌面，批量复制 `.stl` | `TVW:4053` |

### 2.2 V5 蓝图（`V5`，无 url_prefix）

| ID | Path | Method | Handler:行 | 输入 | 输出 | 副作用 | 消费者 |
|---|---|---|---|---|---|---|---|
| 025 | `/api/v5/chat` | POST | `v5_chat:94` | JSON `message`(≤4000)/`session_id?`/`client_msg_id?`/`file_ids?`/`action?`(confirm\|replan\|reject)/`confirm_step?`/`step_id?`；**`plan_id` 契约声明但未读取** | `{ok,type,session_id,message:{role,text,seq,type},plan,task_id,task_status,data,error}` | **写 DB** `chat_messages`；V5Agent 可写 `tasks`/`task_events` + 工具产物 | `api_client.js:45-48` |
| 026 | `/api/v5/files` | POST | `v5_upload_files:220` | multipart `files`（或单 `file`）+ `session_id`；白名单 `.obj/.stl/.ply` | `{ok,files:[{file_id,original_filename,file_type,file_size,sha256}],errors}`；全拒 400 `UNSUPPORTED_FORMAT` | **写** `data/processed/v5_uploads/<sid>/` + **写 DB** `files` 表 | `api_client.js:51-56` |
| 027 | `/api/v5/sessions` | GET | `v5_sessions:275` | 无 | `{ok,sessions}` | 只读 `chat_messages` | `api_client.js:50` |
| 028 | `/api/v5/sessions/<sid>/messages` | GET | `v5_messages:280` | `after_seq`(默认0)/`limit`(1-200) | `{ok,session_id,messages}` | 只读 DB | `api_client.js:59` |
| 029 | `/api/v5/plans/<plan_id>` | GET | `v5_plan:292` | path | `{ok,task_id,plan,plan_version}`；**无版本列表**；404 `TOOL_NOT_FOUND` | 只读（倒序 `tasks.list(limit=200)`） | `api_client.js:61` |
| 030 | `/api/v5/capabilities` | GET | `v5_capabilities:304` | 无 | `{ok,capabilities,checked_at:null}` | 只读 `registry.capability_report()` | `api_client.js:62` |
| 031 | `/api/v5/health` | GET | `v5_health:311` | 无 | `{ok,layers:{flask_process,api_reachable,agent_core,model_loaded,tools_registered,gpu}}`；`gpu`/`model_loaded` 恒 `not_monitored` | 只读 | `api_client.js:63` |
| 032/033 | `/v5/`、`/v5` | GET | `v5_index:333-336` | 无 | `send_from_directory(_UI_V5_DIR,"index.html")` | 只读 | 各 V5 页返回链接 |
| 034 | `/v5/<path:filename>` | GET | `v5_static:338` | path | css/js/pages/*.html | 只读 | `v5/index.html`、`workbench.html`、`run.py:79` |

`_UI_V5_DIR = src/ui/v5`（`V5:18-19`）。

## 三、关键调用链（追踪至真实业务函数）

1. **分割**：`APP:763 segment()` → `APP:134 get_model()` → `predictor.py:95 load_model()` → `APP:807 predict_single()` → `predictor.py:1679` → `:1711-1713` 创建 `output/<sample>/` → `:1717 build_model_input` → 推理/导出 → `APP:826-838` 生成 `glb_url="/output/..."` → `APP:1233 serve_output()` 伺服。⚠ **此链绕过 ToolRegistry / TaskService / 审计**（`phase0/v5_migration_map.md:A25`、`v5_technical_debt.md:TD-26`）。
2. **上传**：`APP:386` → `src/agent/context/upload.py:66 save_uploaded_file()` → `:80-85` 落盘 → `:99 validate_mesh()`(trimesh 真实解析) → `:105 sha256` → `store.py:123 FileStore.add()` → 生产 `agent_context.db`。
3. **V5 对话**：`V5:94` → `:135 chats.add_message()` → `:177 _get_agent().handle()` → `src/agent/v5/agent_core.py:56` → `:61 classify()` → `:83 planner.build_plan()` → `:182 service.create_task()` → `runtime/service.py:434-445` → `v5/executor_v5.py:51 execute()` → `:106 self._unified.call()` → `tools/unified.py:88` → `tools/executor.py:46-63`（`AuditLogger` 写 `audit.jsonl`）→ `agent_core.py:206 _persist_task_state()` → `V5:183-217 _map_answer()`。
4. **专业版任务**：`APP:426` → `scripts/agent_pipeline.py:105 answer()` → `:115 router.route(..., defer_plan=True)`（恒 True）→ `src/agent/router/router.py:433-436` 返回 planned（**不写 tasks.jsonl**）→ `pipeline.py:129 service.start()` → `service.py:140-156` → `service.py:240 save_plan()` → `planner.py:395-401` 写 `output/agent/plans/`。
5. **QC**：`APP:572` → `src/agent/qc.py:234 run_full_qc()` → `run_result_qc:109` / `run_output_qc:175` / `run_task_qc:207`（有 input 时插 `run_input_qc:66`）→ `overall=min(...)`。
6. **导出**：`APP:1253` → 校验 `OUTPUT_DIR/<sample>/<tooth>` → `APP:1243 _get_desktop_path()` → `shutil.copy2` 到 `~/Desktop/牙齿分割结果/`。
7. **切割预览**：`APP:1148` → `APP:1024 _accept_mesh_upload()` → `predictor.py:136 preprocess_mesh()` → `:1188 run_inference` → `APP:1206-1209 _write_obj()` 写 `output/cut_preview/` → `download_url`。
8. **V5 上传**：`V5:220` → `:243-253` 写 `data/processed/v5_uploads/` → `:254-264 _get_task_service().files.add()` → `store.py:123`。

## 四、横向事实

**权限**：全仓无认证/鉴权中间件。唯一显式权限是 `/api/v5/chat` 的 `file_ids` 跨会话归属校验（`V5:108-127` → 403 `PERMISSION_DENIED`）。输入防护有 `MAX_CONTENT_LENGTH`、扩展名白名单、`secure_filename`、`_output_url` 防 `..` 越界（`APP:249-251`）。A0 文档声明的 `CONFIRMATION_REQUIRED` 错误码**实现中不存在**，确认门禁实际由 `executor_v5.py:79-82` 的 `needs_confirmation` 判定。

**幂等**：`client_msg_id` 唯一索引（`store.py:375-376`）+ `add_message` 命中即返回（`store.py:408-416`）；前端 `api_client.js:72-74` 生成 `cm_<uuid>`；`AbortController` 取消旧请求（`api_client.js:11-13,32`）。任务 `confirm` 用状态门禁，重复确认返回 **409**（契约要求的「200 不双跑」幂等端点未实现）；`cancel` 终态直接返回 payload，属幂等。

**错误结构**：旧 24 条 `{code:1,msg,...}`；V5 用 `{ok:false,error_code,error_message,detail}`，实际仅用 6 个码（`INVALID_PARAM`/`FILE_NOT_FOUND`/`PERMISSION_DENIED`/`INTERNAL_ERROR`/`UNSUPPORTED_FORMAT`/`TOOL_NOT_FOUND`），契约列 15 个码。**两套 envelope 不兼容**。

**生产数据写入映射**：

| 生产路径 | 写入路由 | 只读路由 |
|---|---|---|
| `output/agent/agent_context.db` | 003、005、007、008、025、026 | 004、006、009、012、027~029 |
| `output/agent/tasks.jsonl` | **无 HTTP 路由写入**（`defer_plan=True` 恒真） | 012 回退路径、010 间接 |
| `output/agent/plans/` | 005、007 间接（`service.py:240`） | — |
| `output/_agent/audit.jsonl` | 001、005、025 工具链 | 011 |
| `output/<sample>/`、`output/cut_preview/` | 016、017、021 + Agent 工具链 | 022 |
| `data/processed/*uploads/` | 001、003、005、026 | — |
| `~/Desktop/牙齿分割结果/` | 023、024 | — |

## 五、文档与实现差异（重点风险）

对照 `a1u3_contracts/A1U3_api_contract_final.md`（v2.0 冻结）与 `a0/A0_http_api_design.md`：

| # | 差异 | 证据 | 级别 |
|---|---|---|---|
| 1 | 契约列 20 个 URL，实现命中 15，**缺 5 个**：`/api/tasks/<id>/steps/<step_id>/confirm`、`/pause`、`/resume`、`/replan`、`/api/v5/samples/<sid>/artifacts`（pause/resume 契约自标 NOT_IMPLEMENTED） | 契约 `:22-29,41`；`APP`/`V5` 全量枚举 | **P0** |
| 2 | 实际重规划走 `/api/v5/chat` 的 `action:"replan"`（`V5:155-157`），**非 REST 端点**；A0 与 A1U3 对 confirm/replan 路径前缀还互相矛盾 | `A0:19-20` vs `A1U3:25,27` | P1 |
| 3 | 契约 §6:88「明确不引入 SSE」，但列为「已有，零改动」的 `/api/tasks/<id>/events` **真实就是 SSE**；前端 `api_client.js:67` 当普通 JSON GET 消费 → **前后端不兼容** | `APP:539-569`；`api_client.js:23,67`；契约 `:29,:88` | **P0** |
| 4 | `/api/v5/files`（`V5:220`）是 A1 新增且**两份文档都未列**，与契约 `:94`「未列入本契约的端点不得擅自增加」冲突 | A0 §二:25（上传用 `/api/files`）；A1U3 §3:37 | P1 |
| 5 | `plan_id` 请求字段未读取；`/api/v5/plans/<id>` 无版本列表、只查最近 200 条任务；`plan_snapshots` 表**代码中不存在** | `V5:96-106,294-301`；`store.py` 五表 | **P0** |
| 6 | 状态词两套：`WAITING_CONFIRMATION`（`V5:204`）vs `WAITING_FOR_CONFIRMATION`（`service.py:162`） | — | P1 |
| 7 | capabilities 契约要求 `checked_at`/15 工具口径，实现硬编码 `checked_at:None`、无口径断言 | `V5:306-308`；`registry.py:106-121` | P1 |
| 8 | 契约错误 envelope 与 24 条旧路由 `{code,msg}` 不兼容；`UNSUPPORTED_FORMAT`(400) 不在契约表（契约写 `FILE_TYPE_UNSUPPORTED` 415） | `V5:66-68,269`；契约 `:59-70` | P1 |
| 9 | 前端 `api_client.js:69` 调 `GET /api/files/list` → 后端无此路由，落入 API-004 返回 404，被 `.catch(()=>null)` 静默吞掉 | `APP:416-420` | P1 |
| 10 | V5 HTTP 端点**无 HTTP 层测试**（`test_v5_agent_core.py` 直接 import V5Agent，未用 `test_client`） | `tests/` 全量 Grep | P1 |
| 11 | 契约 6 层 health 实现符合（gpu/model 如实 `not_monitored`） | `V5:313-330` | ✅ |

## 六、未知项

1. `plan_id` 请求字段是遗漏还是被 `confirm_step` 取代 → UNKNOWN
2. `tasks.list(limit=200)` 之外的历史计划查询行为 → UNKNOWN
3. capabilities 四态枚举实际值与运行时工具数量（本次未运行服务验证）→ UNKNOWN
4. `tasks.jsonl` 是否存在非 HTTP 触发写入（CLI/REPL 路径 `agent_pipeline.py:341,353` 会写）→ UNKNOWN
5. `qc.py` 四个子检测是否纯只读（未逐行审计）→ UNKNOWN
6. `/api/tasks/<id>/events` 的 SSE 是否已在 `store.js`/`workbench.html` 另行适配 → UNKNOWN
7. `evals/v431_stage_e2e/*` 用 8020/8021 端口，是否自起实例 → UNKNOWN
8. `RE0_VLM_URL` 外部 VLM 服务契约不在本次范围 → UNKNOWN
9. 蓝图注册顺序对 `/api/files/list` 匹配的影响为静态高置信推断，未实跑 → 标注为推断

**盘点结论**：API 清单完整（34 规则）、关键调用链可追踪到业务函数；但**「契约已冻结」与代码实际状态存在 P0 级偏差**，G0 不可判定为无条件通过。
