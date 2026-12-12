# HTTP 测试矩阵（D004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：D004-01（子件 2/7）｜权限 R0/R1｜状态 **IMPLEMENTED（设计）/ NEEDS_REVIEW**｜证据等级 VERIFIED（端点事实）/ UNVERIFIED（未运行）
**目标**：覆盖旧 24 路由、V5 9 handler、envelope、SSE、任务/Plan/Step/文件/产物/QC/错误
**执行内容**：只读 `phase0_v2/phase0_api_inventory.md`（34 规则 / 33 端点）、`app.py`、`v5_agent_api.py`
**测试命令**：无｜**证据路径**：`phase0_api_inventory.md`、`api_contract_implementation_matrix.md`
**风险**：V5 HTTP 零覆盖；两套 envelope 不兼容｜**未完成**：实施需 R2/R3｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：R2 批准后建 L2 测试

## 1. 端点覆盖清单

| 组 | 端点 | 真实位置 | 当前测试 |
|---|---|---|---|
| 旧 24 路由 | `/agent/chat`、`/api/identity`、`/api/files`(POST)、`/api/files/<id>`、`/agent/v3/chat`、`/api/tasks*`、`/api/qc/<sid>`、`/api/mcp/status`、`/api/samples`、`/api/teeth/<s>`、`/segment`、`/segment-enhanced`、`/preprocess-view`、`/cut-preview`、`/output/<path>`、`/viewer`、`/`、2 个下载、`/agent/vlm/status` | `app.py:254-1308` | 部分（旧端点散见 `test_jaw_interface.py`、`test_mcp_status.py`、`test_v42_upload.py`） |
| V5 9 handler | `/api/v5/chat`、`/api/v5/files`、`/api/v5/sessions`、`/api/v5/sessions/<sid>/messages`、`/api/v5/plans/<id>`、`/api/v5/capabilities`、`/api/v5/health`、`/v5/`+`/v5`、`/v5/<path>` | `v5_agent_api.py:94-340` | **零 HTTP 测试** |
| SSE | `/api/tasks/<id>/events` | `app.py:539-569` | 零（且协议冲突，见 `sse_acceptance_matrix.md`） |

## 2. 每个接口 10 类请求（统一模板）

| # | 类别 | 预期 |
|---|---|---|
| 1 | 正常请求 | 200 + 正确 envelope + 预期副作用 |
| 2 | 缺少必需参数 | 400 `INVALID_PARAM` / 旧 `{code:1,msg}` |
| 3 | 参数错误（类型/范围/格式） | 400 + 明确错误 |
| 4 | 无权限 | 403 `PERMISSION_DENIED`（`v5_agent_api.py:108-127` 跨会话 `file_ids`） |
| 5 | 不存在资源 | 404 `FILE_NOT_FOUND`/`TOOL_NOT_FOUND` |
| 6 | 依赖失败 | 502/503 + 可重试标记 |
| 7 | 超时 | 504/网关 + `retryable=true` |
| 8 | 重复请求 | `client_msg_id` 幂等（`store.py:408-416` + 部分唯一索引 `:375-376`） |
| 9 | 幂等 | 任务 `cancel` 终态幂等（`service.py:171-184`）；`confirm` 重复 → 409（契约要求 200 的差异已登记） |
| 10 | 错误返回结构 | 旧 `{code:1,msg}` vs 新 `{ok:false,error_code,error_message,detail}`（`v5_agent_api.py:66-68`） |

**不得仅检查 HTTP 200**：必须校验响应体、状态码、副作用（DB/文件/事件）、错误结构。

## 3. 关键专项用例

| ID | 场景 | 断言 |
|---|---|---|
| H-01 | `POST /api/v5/chat` 带 `client_msg_id` 重复 3 次 | `chat_messages` 仅 1 行、返回同一 `seq` |
| H-02 | `POST /api/v5/files` 8 类异常 | 空文件/不支持格式/过大/文件名异常/重复/路径异常/读取失败/上传中断；全拒 400 `UNSUPPORTED_FORMAT`(`v5_agent_api.py:269-270`) |
| H-03 | `file_ids` 跨会话引用 | 403 `PERMISSION_DENIED`（`:117-120`） |
| H-04 | `GET /api/files/list` | **后端无此路由**，落入 `/api/files/<file_id>` 返回 404 —— 登记为 `CF-002`，测试须如实记录而非吞错 |
| H-05 | `GET /api/v5/plans/<id>` | 返回 `{ok,task_id,plan,plan_version}`，**无版本列表**（契约差异 C04） |
| H-06 | `GET /api/v5/capabilities` | `checked_at:null`（`:308`）；四态字段齐全 |
| H-07 | `GET /api/v5/health` | 六层分离，`gpu`/`model_loaded` 如实 `not_monitored`（`:321-326`） |
| H-08 | `/api/tasks/<id>/confirm` 重复 | 409；不得双跑任务 |
| H-09 | `/api/tasks/<id>/cancel` 终态 | 幂等返回 payload |
| H-10 | `/output/<path>` 越界 | `..` 被拒（`app.py:249-251`） |
| H-11 | `/api/qc/<sid>` | `output/00OMSZGW/` vs `output/01343APK/`（无 manifest → FAIL） |
| H-12 | 下载端点 | 文件真实生成、不覆盖其他病例 |

## 4. 两套 envelope 兼容策略（不得擅自统一）

旧 24 路由用 `{code,msg}`，V5 用 `{ok:false,error_code,error_message,detail}`。A0 §一:10 红线「不修改既有 24 条路由行为」→ 测试分别断言两套结构；**不得为了统一结构改变旧 API**。待用户裁定（`CF-003`）。

## 5. SSE 专项

见 `sse_acceptance_matrix.md`；当前 `api_client.js:67` 当 JSON 消费、`app.py:539-569` 为 SSE → `P0-R2-SSE` BLOCKING，相关用例在方案裁定前标 BLOCKED。

## 6. 证据要求与失败判定

每用例：请求原文（脱敏）、响应体、状态码、DB 前后快照、日志文件、时间、HEAD。失败判定：结构不符 / 副作用缺失或多余 / 错误被吞 / 幂等失效 / 跨会话越权成功 / 生产哈希变化。

## 7. 风险与未完成

- 所有 V5 handler 零 HTTP 测试；`test_client` 不支持 `files=` 关键字（旧 Flask 版本，需用 `data` 字典，见批次 001 经验）
- 涉及写库端点必须用隔离 root，禁止连生产 `agent_context.db`
- 全部实施需 R2；本批次仅设计，未运行
- 生产数据前后核对：零变化
