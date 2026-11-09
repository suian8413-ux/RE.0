# SSE 专项验收矩阵（D004-01）

**批次**：`V5-BATCH-20261107-004`｜日期 2026-11-07
**任务**：D004-01（子件 5/7）｜权限 R0/R1｜状态 **IMPLEMENTED（设计）/ NEEDS_REVIEW**｜证据等级 VERIFIED（协议事实）/ UNVERIFIED（未验收）
**目标**：继续处理 `P0-R2-SSE`；优先研究 EventSource 方案但必须核查认证/重连/去重/顺序/终止/刷新/补齐/错误
**执行内容**：只读 `app.py:539-569`、`api_client.js:23,67`、`phase0_v2/sse_protocol_remediation_design.md`、`api_contract_implementation_matrix.md` C13
**测试命令**：无｜**证据路径**：本文件 + 批次 002 SSE 设计
**风险**：`API-DEC-D05` 未裁定、`CF-001` BLOCKING｜**未完成**：方案裁定 + 实跑｜**权限使用**：R0/R1｜**生产数据前后核对**：零变化｜**下一步**：用户裁定方案

> **不得只证明浏览器能收到一个事件就宣布 SSE 完成**（指令 §9.3）。本矩阵全部用例在方案裁定前为 BLOCKED。

## 1. 真实协议事实（VERIFIED）

| 方 | 事实 |
|---|---|
| 后端 | `app.py:539-569` `Response(stream_with_context(_stream()), mimetype="text/event-stream")`；`event: <event_type>` + `data: JSON` 帧，`event: done` 终止；0.8s 轮询；600s 超时；`?limit=` **未读取** |
| 前端 | `api_client.js:67` `taskEvents()` 经 `request()` → `resp.json()`（`:23`），15s 超时（`:4`）→ 与 SSE 长连接必然冲突，返回 `null` 或 TIMEOUT |
| 契约 | `A1U3_api_contract_final.md:29` 列为「已有、零改动」时间线；`:88` 却写「明确不引入 SSE」→ **自相矛盾** |
| 结论 | `P0-R2-SSE` = OPEN / BLOCKING；`CF-001` = BLOCKING |

## 2. 方案 B 验证项（11 项，指令 §9.3 + Batch 003 B003-03）

| # | 项目 | 验收要点 | 当前结论 |
|---|---|---|---|
| 1 | EventSource 认证方式 | 全仓无认证中间件（`phase0_api_inventory.md` §4）；若未来引入 `Authorization` 自定义头，EventSource **不支持**，需 cookie/query/token 方案；**不得为 SSE 降低认证安全要求** | 需 `sse_auth_compatibility_analysis`（003-B 未产出）；当前登记 UNKNOWN |
| 2 | 断线自动重连 | 指数退避至 30s 上限、UI 提示、恢复后全量拉取 | 设计，未验 |
| 3 | Last-Event-ID | 后端**无 `id:` 帧、无 `retry:` 帧**（`:556-558`）→ 需后端补或前端按 `event_id` 自行去重 | **后端能力缺失** |
| 4 | 重复事件去重 | 首次连接推送**全部**历史事件（`last=0`），重连会重放 → 前端按 `event_id` 去重 | 设计，未验 |
| 5 | 事件顺序 | `event_id` 严格递增、无乱序 | 设计，未验 |
| 6 | 任务终止 | 4 终态（COMPLETED/FAILED/CANCELLED/INTERRUPTED）后 `event: done` 并 `close()` | 设计，未验 |
| 7 | 完成后连接关闭 | 页面离开/任务切换必须 `close()`，防多流并存 | 设计，未验 |
| 8 | 页面刷新历史事件补齐 | 用 `GET /api/tasks/<id>` 全量对账 + `messages?after_seq` | 设计，未验 |
| 9 | 连接超时 | 后端 600s；前端需显式 `onerror` 而非 15s `AbortController` | 设计，未验 |
| 10 | 服务端异常 | 404 用旧 `{code:1,msg}` envelope（`:542-545`），与 V5 envelope 不同 → 错误结构差异 | 已登记 |
| 11 | 代理/网络中断 | `X-Accel-Buffering:no` 已有；断网重连与全量对账 | 设计，未验 |

## 3. 测试矩阵（T1~T11，来自批次 002 设计）

| ID | 用例 | 预期 | 状态 |
|---|---|---|---|
| T1 | 正常请求 `Accept: text/event-stream` | 收到事件帧 + `done` | BLOCKED |
| T2 | 事件顺序 | `event_id` 递增 | BLOCKED |
| T3 | 任务不存在 | 404 旧 envelope | BLOCKED |
| T4 | 终态推送 | `done` 且连接关闭 | BLOCKED |
| T5 | `?limit=300` | 明确被忽略，契约如实说明 | BLOCKED |
| T6 | EventSource 解析 | 每帧正确 JSON.parse、类型分派 | BLOCKED |
| T7 | 断线重连 | 退避 + 全量对账 + UI 提示 | BLOCKED |
| T8 | 页面离开/任务切换 | `close()` 生效、无残留连接 | BLOCKED |
| T9 | 并发 | N 流并存无串扰 | BLOCKED |
| T10 | 旧前端回归 | `teeth_viewer_web.html` 900ms 轮询不受影响（不消费 SSE） | BLOCKED |
| T11 | 契约一致性 | 修订版契约 §2:29 与 §6:88 无矛盾 | BLOCKED |

## 4. 阻断规则（沿用批次 002 BR-1~BR-5）

1. 关闭前，任何使用 `api.taskEvents()`/任务事件时间线/实时进度推送的功能，验收状态**不得高于 `TESTING`**
2. G7 门禁条件含「SSE 阻断项已关闭」
3. 不得以「禁用前端调用」方式关闭本项
4. 修复不得改动 `app.py` 既有 24 路由行为（A0 §一:10 红线）；方案 A/C 需红线豁免 + R3
5. 修复后必须补 HTTP 层测试并写入证据索引

## 5. 与 D 线其它测试的关系

L2 HTTP 的 `/api/tasks/<id>/events` 用例、L4 浏览器「任务进度」用例、L5 恢复「SSE 重连」用例三者均依赖本矩阵；**未裁定前一律标 BLOCKED，不得用轮询结果冒充 SSE 通过**。

## 6. 风险与未完成

- `API-DEC-D05` 未裁定 → 全部用例 BLOCKED
- 认证兼容性分析（`sse_auth_compatibility_analysis.md`）属 003-B 未产出 → UNKNOWN
- 后端无 `id:`/`retry:` 帧，`Last-Event-ID` 需明确替代方案
- 全部实施需 R3；本批次仅设计
- 生产数据前后核对：零变化
