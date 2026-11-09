# D005-03 HTTP 与 SSE 测试计划

**批次**：`V5-BATCH-20260707-005`｜**任务**：D005（指令 §七）
**权限**：R1 文档（**全部未执行**）｜**状态**：`NOT_RUN`
**实测基数**：`app.py` **24 个 `@app.route`**（23 条唯一路径）+ `v5_agent_api.py` **7 个 `/api/v5/*`** 端点

---

## 1. HTTP 测试矩阵（31 个端点分组）

### 1.1 核心业务端点（P0）

| 端点 | 方法 | 测试项 | 状态 |
|---|---|---|---|
| `/segment` | POST | 正常/格式非法/缺文件/坏 jaw/无标注/`assume_crown`/未检出 | **NOT_RUN** |
| `/segment-enhanced` | POST | 正常/参数错误/大文件 | **NOT_RUN** |
| `/api/tasks` | GET | 列表/过滤/limit/空 | **NOT_RUN** |
| `/api/tasks/<id>` | GET | 存在/不存在 404 | **NOT_RUN** |
| `/api/tasks/<id>/cancel` | POST | 取消运行中/取消终态/不存在 404 | **NOT_RUN** |
| `/api/tasks/<id>/confirm` | POST | 确认/重复确认/不存在 | **NOT_RUN** |
| `/api/tasks/<id>/events` | **GET (SSE)** | 见 §2 专表 | **NOT_RUN** |
| `/api/qc/<sample_id>` | GET | 四态/不存在 | **NOT_RUN** |
| `/api/files` | GET/POST | 列表/上传/格式 | **NOT_RUN** |
| `/api/files/<file_id>` | GET | 存在/不存在 | **NOT_RUN** |

### 1.2 V5 端点（P0）

| 端点 | 方法 | 测试项 | 已知风险 |
|---|---|---|---|
| `/api/v5/chat` | POST | 正常/`action=confirm`/`action=reject`/`file_ids`/缺参 | ⚠ confirm 无 token 校验（`A005-05`） |
| `/api/v5/files` | POST | 白名单 3 格式/空文件/超限/跨会话 403 | 大小上限 **UNKNOWN** |
| `/api/v5/sessions` | GET | 列表/空 | — |
| `/api/v5/sessions/<id>/messages` | GET | `after_seq`/`limit`/不存在 | — |
| `/api/v5/plans/<plan_id>` | GET | 存在/不存在 | — |
| `/api/v5/capabilities` | GET | 14 工具四态 | 数量口径 11/13/14 冲突（`B004-I08`） |
| `/api/v5/health` | GET | 6 层状态 | — |

### 1.3 其余端点（P1/P2）

`/`、`/viewer`、`/agent/chat`、`/agent/v3/chat`、`/agent/vlm/status`、`/api/download-to-desktop`、`/api/download-all-to-desktop`、`/api/identity`、`/api/mcp/status`、`/api/samples`、`/api/teeth/<sample_name>`、`/api/tasks/<id>/events`、`/cut-preview`、`/output/<path>`、`/preprocess-view`

**`/output/<path:filepath>` 特别测试项**：路径穿越（`../../etc/passwd`）必须 403/404，**不得**返回文件。

## 2. 每个端点的 12 项检查模板

| # | 检查 | 要求 |
|---|---|---|
| 1 | 正常请求 | 200 + 预期结构 |
| 2 | 缺参数 | 400 + 明确 msg |
| 3 | 参数错误 | 400 |
| 4 | 资源不存在 | 404 |
| 5 | 方法不允许 | 405 |
| 6 | **响应 envelope** | 旧路由 `{code,msg}` **或** V5 `{ok,...}`——**必须与所属体系一致** |
| 7 | 数据副作用 | 查隔离库/磁盘，不只查 200 |
| 8 | 错误结构 | `error_code` 可机读 |
| 9 | 幂等 | 重复请求不产生重复副作用 |
| 10 | 权限 | 越权返回 403（当前**无认证**，此项只能验证「不存在越权入口」） |
| 11 | 超时 | 长任务不挂死连接 |
| 12 | 日志 | 无敏感信息泄漏（路径/病例 ID 可接受，影像内容不可） |

> **硬规则：不得只检查 HTTP 200。** 至少同时校验 envelope + 副作用。

## 3. SSE 测试（18 条，详见 `B005_03`）

| 组 | 用例 | 关键判定 |
|---|---|---|
| 连接 | T01 首帧 / T04 404 | 5s 内收帧；404 不重连 |
| 顺序 | T02 顺序 | `event_id` 严格递增 |
| 终态 | T03 关闭 / T18 取消 | `done` 后不重连 |
| 恢复 | T05 重连 / T06 `Last-Event-ID` / T07 去重 / T08 刷新 | 不丢事件、不重复渲染 |
| 边界 | **T09 >300 事件** / **T10 >600s** | **当前必失败**（`SSE-D1`/`SSE-D2`） |
| 异常 | T11 500 / T12 认证 / T13 未知事件 | 不崩、不误报 |
| 数据 | T14 `detail` 纯文本 | 原样展示 |
| 降级 | T15 无 EventSource / T16 代理缓冲 | 轮询降级且标注 |

**前置**：后端补 `id:`/`Last-Event-ID`（R3）+ 前端 `EventSource`（R3）+ 隔离服务（G1-A2）。

## 4. 旧路由回归（`REG-*` 联动）

`C005_05` 的 24 条 `REG-*` 用例全部属于 HTTP 层。**特别保护 6 条语义用例**：
`REG-SEG-07`（`assume_crown`）、`REG-SEG-09`（命名）、`REG-SEG-10`（无 manifest）、`REG-FDI-01/02`（FDI 范围）、`REG-QC-02`（不编造 PASS）。

## 5. 执行环境与隔离

| 项 | 要求 |
|---|---|
| 服务 | **隔离环境** `D:/RE.0_v5_g1`（见 `B005_04`），端口 8031 |
| 数据库 | 隔离 `output/agent/agent_context.db`（自动新建空库） |
| 生产哈希 | 运行前后比对（`38ea250927a5` / `46805f36c421` / 198） |
| 上传样本 | `B005_07` U1/U3/U4 + 7 类负向 |
| 禁止 | 在 `D:/RE.0` 内启动服务跑测试 |

## 6. 覆盖度目标 vs 当前

| 层 | 目标 | 当前 |
|---|---|---|
| 31 端点 | 每端点 ≥4 项检查（正常/缺参/不存在/副作用） | **0** |
| SSE 18 条 | 全跑 | **0** |
| 路径穿越 | 至少 3 种 payload | **0** |
| envelope 一致性 | 31/31 | **0** |

## 7. 结论

| 项 | 结果 |
|---|---|
| 计划是否完整 | ✅ 31 端点 + 18 SSE + 24 回归 |
| 是否执行 | **0 条** |
| 阻塞 | 隔离服务未授权（G1-A2）、SSE 后端未修（R3）、无 pytest（R3） |
| 当前 API 可信度 | **未验证**（除批次 003 的 3 次手工 curl 冒烟） |
