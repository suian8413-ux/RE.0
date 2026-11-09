# API 契约与实现差异矩阵（P0-R2）

**批次**：`V5-BATCH-20261106-002`　**依据**：G0 审查决策 §三（双重权威原则）
**双重权威**：**现有代码 = 当前实现事实的权威**；**修订并冻结的业务契约 = 后续目标行为的权威**
**取证**：`A1U3_api_contract_final.md` v2.0 全文、`A0_http_api_design.md` v1.0 全文、`src/server/app.py`(1338 行)、`src/server/v5_agent_api.py`(343 行)、`src/ui/v5/js/api_client.js`(78 行) 逐行核对
**状态词**：`已实现` / `部分实现` / `未实现` / `契约废弃` / `待决策`

---

## 一、契约 URL 逐项对照表（A1U3 v2.0 冻结版全部 20 条）

| # | 契约 URL | 方法 | 契约状态声明 | 真实实现位置 | 五态判定 | 差异说明 |
|---|---|---|---|---|---|---|
| C01 | `/api/v5/chat` | POST | A1 新建 | `v5_agent_api.py:94-217` | **部分实现** | 请求未读 `plan_id`；响应多 `data`/`message.seq`/`message.type`；`plan.steps[]` 无 `requires_confirmation`（实际用 `step.status=="needs_confirmation"`，`executor_v5.py:79-82`）；`task_status` 用 `WAITING_CONFIRMATION` 而 TaskService 用 `WAITING_FOR_CONFIRMATION` |
| C02 | `/api/v5/sessions` | GET | A1 新建 | `v5_agent_api.py:275-278` | **已实现** | 返回 `ChatStore.conversations()` |
| C03 | `/api/v5/sessions/<sid>/messages` | GET | A1 新建 | `v5_agent_api.py:280-289` | **已实现** | `after_seq`/`limit`(1-200) 已实现 |
| C04 | `/api/v5/plans/<plan_id>` | GET | A1 新建（含**版本列表 plan_snapshots**） | `v5_agent_api.py:292-301` | **部分实现** | 仅返回 `{ok,task_id,plan,plan_version}`；**无版本列表**（`plan_snapshots` 表代码中不存在）；只在 `tasks.list(limit=200)` 倒序查找，超 200 条查不到 |
| C05 | `/api/tasks` | GET | 已有，零改动 | `app.py:636-691` | **已实现** | SQLite 优先 + JSONL 回退；响应 `{code,available,total,tasks,note}`，**非** V5 envelope |
| C06 | `/api/tasks/<id>` | GET | 已有，零改动 | `app.py:510-517` | **已实现** | 同上 |
| C07 | `/api/tasks/<id>/confirm` | POST | 已有，零改动 | `app.py:519-528` | **已实现** | 409 状态不符；契约要求的幂等「重复确认 200 不双跑」在**步骤级**端点(C09)，任务级为 409，属契约表述与实现语义差异 |
| C08 | `/api/tasks/<id>/steps/<step_id>/confirm` | POST | A1 新建 | **无** | **未实现** | 实际确认走 `/api/v5/chat` 的 `action:"confirm"` + `confirm_step`（`v5_agent_api.py:149-154`）。**不得为凑数量创建空壳** |
| C09 | `/api/tasks/<id>/pause` | POST | A1 新建（NOT_IMPLEMENTED 直到状态位合并） | **无** | **契约废弃**（建议） | 契约自标 NOT_IMPLEMENTED；`state_contract.md` 中 `PAUSED=NOT_IMPLEMENTED`。建议修订契约明确「不实施，保留 `待决策` 至 G7 动态工作流验收」 |
| C10 | `/api/tasks/<id>/resume` | POST | 同上 | **无** | **契约废弃**（建议） | 同 C09 |
| C11 | `/api/tasks/<id>/replan` | POST | A1 新建 | **无** | **未实现** | 实际重规划走 `/api/v5/chat` `action:"replan"`（`v5_agent_api.py:155-157` → `agent_core.py:121-144`）；非 REST 端点 |
| C12 | `/api/tasks/<id>/cancel` | POST | 已有，零改动 | `app.py:530-537` | **已实现** | 协作式取消 `cancel_requested` |
| C13 | `/api/tasks/<id>/events` | GET | 已有，零改动（时间线 event_id ASC 游标增量） | `app.py:539-569` | **部分实现（协议冲突）** | 真实为 **SSE 流** `text/event-stream`（`event:`/`data:` 帧、0.8s 轮询、600s 超时），不支持 `?limit=` 游标；前端 `api_client.js:67` 当普通 JSON 消费。**见 `sse_protocol_remediation_design.md`，列为阻断项** |
| C14 | `POST /api/files` | POST | 已有，零改动 | `app.py:386-413` | **已实现** | 白名单 + trimesh 校验 + DB 登记 |
| C15 | `GET /api/files/<file_id>` | GET | 已有，零改动 | `app.py:416-423` | **已实现** | 前端 0 消费；`api_client.js:69` 调的 `/api/files/list` 会落入本规则返回 404 |
| C16 | `GET /output/<path>` | GET | 已有，零改动 | `app.py:1233-1236` | **已实现** | `send_from_directory` |
| C17 | `POST /api/download-to-desktop` | POST | 已有，零改动 | `app.py:1253-1277` | **已实现** | 写用户桌面 |
| C18 | `GET /api/v5/samples/<sid>/artifacts` | GET | A1 新建（产物追溯链 + QC 报告） | **无** | **未实现** | 真实 QC 走 `GET /api/qc/<sample_id>`（`app.py:572-580`），该端点**契约表格未列** |
| C19 | `GET /api/v5/capabilities` | GET | A1 新建 | `v5_agent_api.py:304-308` | **部分实现** | 无 `checked_at`（硬编码 `null`）、无「15=14+1」数量口径断言；字段为 `capability_report()` 原样 |
| C20 | `GET /api/v5/health` | GET | A1 新建（六层分离） | `v5_agent_api.py:311-330` | **已实现** | 6 层齐备；`gpu`/`model_loaded` 如实 `not_monitored`（符合 R-LEG2） |

**统计**：已实现 10 / 部分实现 4 / 未实现 3 / 契约废弃（建议）2 / 待决策 1（见 §三）。
**契约非 URL 条目**：§2「无独立创建任务 REST 端点」✅ 与实现一致；§3「QC 报告随 artifacts 返回」❌ 未实现（真实走 `/api/qc/<sid>`）。

### A0 v1.0 设计文档的 8 个端点（路径冲突单独登记）

| A0 端点 | A1U3 对应 | 实现 | 判定 |
|---|---|---|---|
| `/api/v5/chat` | C01 | ✅ | 已实现 |
| `/api/v5/sessions/<sid>/messages` | C03 | ✅ | 已实现 |
| `/api/v5/plans/<plan_id>` | C04 | ✅ 部分 | A0 要求「含版本历史」，实现无 |
| `/api/v5/tasks/<task_id>/steps/<step_id>/confirm` | **C08（前缀不同）** | ❌ | **文档互相矛盾**：A0 用 `/api/v5/tasks/...`，A1U3 用 `/api/tasks/...`；两者皆无实现 |
| `/api/v5/tasks/<task_id>/replan` | **C11（前缀不同）** | ❌ | 同上；实际走 chat action |
| `/api/v5/tasks/<task_id>/pause`、`/resume` | C09/C10 | ❌ | 同上 |
| `/api/v5/capabilities` | C19 | ✅ 部分 | — |
| `/api/v5/samples/<sid>/artifacts` | C18 | ❌ | 未实现 |

A0 §二:25 明确「文件上传用 `/api/files`」，但 A1 阶段新增了 `/api/v5/files`（见 §二）。

---

## 二、实现中契约未列的 URL（19 条规则）

按契约 §7:94「未列入本契约的端点/字段不得在实施中擅自增加」逐项处置：

| 组 | URL | 位置 | 处置建议 |
|---|---|---|---|
| 既有 24 条路由（A0 §一:10 明确承认「不修改」，非新增） | `/agent/chat`、`/api/identity`、`/agent/v3/chat`、`/segment`、`/segment-enhanced`、`/api/samples`、`/api/teeth/<s>`、`/preprocess-view`、`/cut-preview`、`/api/qc/<sid>`、`/api/mcp/status`、`/agent/vlm/status`、`/`、`/viewer`、`/api/download-all-to-desktop` 等 | `app.py` | **保留，纳入修订契约「既有兼容端点」附录**，不视为违规新增 |
| **A1 阶段新增且两份契约均未列** | `POST /api/v5/files` | `v5_agent_api.py:220-272` | **待决策 → 建议纳入修订契约**（见 §四） |
| V5 静态资源 | `/v5/`、`/v5`、`/v5/<path:filename>` | `v5_agent_api.py:333-340` | 纳入修订契约「静态资源」章节，说明 `_UI_V5_DIR=src/ui/v5` |
| 独立非 Flask 服务 | `GET /health`、`/model`，`POST /generate`（默认 8010） | `scripts/vlm_service.py:34,71,107,188,234` | 纳入修订契约「外部依赖服务」附录，明确不在 Flask 契约范围 |

> **数量口径澄清**：`a1u3_impl/A1U3_phase1_delivery_report.md:65` 的「33」是**唯一端点数**，实际 **34 条 URL 规则**（`/v5/` 与 `/v5` 双装饰器共用 `v5_index`）。修订契约须写明口径。

---

## 三、待决策项（不得擅自判定）

| ID | 事项 | 选项 | 建议 | 决策者 |
|---|---|---|---|---|
| D-01 | C09/C10 pause/resume 端点 | ① 修订契约标注「不实施」；② 保留至 G7 动态工作流验收 | ① + 在契约中写「`PAUSED=NOT_IMPLEMENTED`，前端不得渲染按钮」 | 用户 |
| D-02 | C08 步骤级确认 REST 端点 | ① 以 `/api/v5/chat action=confirm` 为权威，契约删 REST；② 补 REST 实现 | ①（避免两套确认入口） | 用户 |
| D-03 | C11 重规划 REST 端点 | 同上 | ①（以 chat action 为权威） | 用户 |
| D-04 | C18 artifacts 端点 | ① 保留契约并排期实现；② 降级为 `/api/qc/<sid>` + 新增产物查询 | ① 但需明确排期，不创建空壳 | 用户 |
| D-05 | C13 SSE 协议 | 见 `sse_protocol_remediation_design.md` | 方案 B（契约对齐实现：SSE 为权威，前端改 EventSource） | 用户 |
| D-06 | `plan_id` 请求字段（`v5_agent_api.py:96-106` 未读取） | ① 契约删除；② 实现补读 | ①（现有 `confirm_step` 已承担） | 用户 |
| D-07 | 统一错误 envelope 是否 retroactive 到 24 条旧路由 | ① 仅 V5 端点用新 envelope（现状）；② 全局统一 | ①（A0 §一红线：不修改既有 24 条路由行为） | 用户 |

---

## 四、`/api/v5/files` 的业务用途、契约归属与兼容要求（指令 §三第 5 条）

| 项 | 内容 |
|---|---|
| 真实位置 | `src/server/v5_agent_api.py:220-272`，`v5_upload_files()` |
| 业务用途 | V5 新工作台聊天框**文件拖拽/选择上传**（`workbench.html` 的 `uploadPending()`）。multipart 字段名 `files`（复数，兼容单 `file`）+ `session_id`；白名单 `.obj/.stl/.ply`（`:230`）；写 `data/processed/v5_uploads/<清洗sid>/<uuid8>_<safe>`（`:243-253`）；经 `_get_task_service().files.add()` 登记 `files` 表（`:254-264`，`validation_status="not_validated"`）；返回 `{ok,files:[{file_id,original_filename,file_type,file_size,sha256}],errors}` |
| 与 `POST /api/files` 的区别 | ① 支持**批量**（`getlist("files")`）而 `/api/files` 单文件；② 上传目录不同（`v5_uploads/` vs `agent_uploads/v431/`）；③ `/api/files` 会做 trimesh `validate_mesh()` 与 `available_actions` 计算，`/api/v5/files` 标 `not_validated` 且不做几何校验；④ `/api/v5/files` 有 `file_ids` 跨会话归属校验（`v5_agent_api.py:108-127` → 403） |
| 下游链路 | `file_ids` → `POST /api/v5/chat` → `context.attach_file(path)`（`WorkspaceContext`）→ 规划上下文 `context.files[-1]`；**不污染对话文本** |
| 契约归属 | ❌ 两份契约均未列，**违反** `A1U3_api_contract_final.md:94`；A0 §二:25 明确「文件上传用 `/api/files`」 |
| 建议归属 | 纳入**修订版 API 契约 §3「文件与产物接口」**，标注「V5 批量上传专用端点，A1 新增，需补契约」；同时在一致性矩阵登记该差异已闭环 |
| 兼容要求 | ① 不得删除（新工作台拖拽功能依赖）；② 不得改变 `files` 复数/单 `file` 双兼容；③ 保留 403 跨会话归属校验；④ 旧 `POST /api/files` 行为**零改动**；⑤ 前端 `api_client.js:69` 的 `/api/files/list` 是**无效调用**，须改为本端点或新增真实列表端点（不得静默 `.catch(()=>null)` 吞错）；⑥ 补 8 类异常测试（空文件/不支持格式/过大/文件名异常/重复/路径异常/读取失败/上传中断），不得仅凭 HTTP 200 判成功 |

---

## 五、`plan_snapshots` 历史版本持久化方案（指令 §三第 6 条）

### 5.1 事实

| 声明 | 真实 |
|---|---|
| `A1U3_plan_version_contract.md:17-36` 给出 `plan_snapshots` 表 DDL、`list_plan_versions()`、`DROP TABLE` 回滚 | ❌ **代码中不存在该表**。`src/agent/context/store.py` 两个 schema 共 5 表（`files`/`conversations`/`tasks`/`task_events`/`chat_messages`），全仓 `*.py` Grep `plan_snapshots` 无命中 |
| `A1U3_api_contract_final.md:13,27` 要求 `/api/v5/plans/<id>` 返回版本列表 | ❌ 实现只返回 `{ok,task_id,plan,plan_version}`（`v5_agent_api.py:298-300`） |
| `A1U3_gate2_acceptance_report.md:51` 把 `list_plan_versions` 当作既有能力 | ❌ 设计态被误当实现态 |

### 5.2 现有（真实）的两种快照机制

1. **过程快照**：`tasks.plan_json` 列，`service.py:210-218` 的 `_on_event` 在每个 step 事件时同步写回含步骤状态的完整 Plan；`service.py:214-218` 每次 `tasks.update(... plan=...)` 覆盖式更新 → **只保留当前版，不保留历史**
2. **完成态存档**：`planner.py:395-401 save_plan(plan, root)` 写 `output/agent/plans/<plan_id>.json`（当前 198 个文件），调用点 `service.py:240`、`router.py:422,441` → **按 plan_id 分文件，但重规划是否产生新 plan_id 未验证**

### 5.3 建议方案（**契约目标行为，待冻结；本批次不实施**）

| 层 | 方案 | 理由 |
|---|---|---|
| 短期（G2 契约冻结时） | 修订契约**如实声明**：当前仅有 `tasks.plan_json`（当前版）+ `output/agent/plans/*.json`（完成态存档），`/api/v5/plans/<id>` **不提供版本列表**；契约中删除 `plan_snapshots` 表与 `list_plan_versions()` 的实现态描述，改列为「目标行为，G7 交付」 | 避免把设计态当既成事实；不创建空壳接口 |
| 目标（G7 动态工作流） | 若确需版本历史：在**隔离 worktree** 先验证 ① `plan_snapshots(task_id, plan_id, version, plan_json, source, created_at, superseded_by)` 表；② 重规划时写新版本、不覆盖旧版本；③ `GET /api/v5/plans/<id>` 返回 `versions[]`；④ 与 `tasks.plan_json` 的单一权威关系（**不得形成第三份计划事实源**） | 手册 §11.3「重规划不能覆盖历史版本」；须先解决与 TaskService 的状态一致性 |
| 三条边界 | LangGraph Checkpoint **不取代** Plan Snapshot；`plan_snapshots` **不取代** TaskService 任务状态；`plan_id/version` 必须能追溯到 `task_id` + `conversation_id` | 前序 v2.0 技术路线计划书 |

**当前验收结论**：`plan_snapshots` = **未实现**，且为 G7 目标行为。在此之前，任何依赖「版本列表」的功能不得标 `ACCEPTED`。

---

## 六、SSE 阻断项登记（指令 §三末段）

`SSE 协议冲突必须成为后续相关功能验收的阻断项`。已在以下位置登记：

| 位置 | 内容 |
|---|---|
| `sse_protocol_remediation_design.md` | 专项修复设计、方案对比、验收用例、阻断规则 |
| `progress/risk_register.md` | P0-R2 子项，状态 OPEN，标记 `BLOCKING` |
| `gate_g0_g8_definition.md` | G7 门禁通过条件 ③「SSE 协议冲突阻断项已关闭」 |
| `g0_condition_closure_plan.md` | P0-R2 关闭条件 ④ |

**阻断规则**：在 SSE 冲突关闭前，任何使用 `api.taskEvents()`、任务事件时间线、实时任务进度推送的功能，**验收状态不得高于 `TESTING`**，不得标 `IMPLEMENTED`/`ACCEPTED`。

---

## 七、修订后文档交叉核对（指令 §三第 8 条）

| # | 核对对象 | 方法 | 结果 |
|---|---|---|---|
| 1 | 本矩阵 ↔ `A1U3_api_contract_final.md` 20 条 URL | 逐条比对 | ✅ 20/20 覆盖，五态标注齐备 |
| 2 | 本矩阵 ↔ `A0_http_api_design.md` 8 端点 | 逐条比对 | ✅ 8/8 覆盖，2 处路径前缀矛盾已登记 |
| 3 | 本矩阵 ↔ 真实代码 34 条 URL 规则 | `app.py`/`v5_agent_api.py` 全量枚举 | ✅ 契约内 15 命中 + 契约外 19 条已分组处置 |
| 4 | 本矩阵 ↔ 前端 `api_client.js` 12 方法 | 逐方法核对 URL | ⚠ 发现 `api.files()` 指向不存在的 `/api/files/list`；`api.taskEvents()` JSON 消费 SSE → 已登记 |
| 5 | 错误 envelope ↔ 实现 | `v5_agent_api.py:66-68` vs 契约 §5 | ⚠ V5 端点符合；24 条旧路由用 `{code,msg}` → D-07 待决策 |
| 6 | 错误码 ↔ 实现 | 契约 15 码 vs 实现 6 码 | ⚠ 差异登记，`UNSUPPORTED_FORMAT`(400) 与契约 `FILE_TYPE_UNSUPPORTED`(415) 冲突 |
| 7 | 轮询协议 ↔ 实现 | 契约 §6 差异化周期 vs `api_client.js` 15s/30s 超时 | ⚠ 契约「明确不引入 SSE」与 C13 实际 SSE 直接矛盾 → 专项设计 |
| 8 | `plan_snapshots` ↔ `store.py` | 全仓 Grep | ✅ 确证不存在 |
| 9 | `/api/v5/files` ↔ 契约 §7:94 | 逐条 | ⚠ 契约外新增，建议纳入修订契约 |
| 10 | 生产数据写入映射 | `phase0_api_inventory.md` §4 | ✅ 已交叉引用，无新增写入点 |

**核对结论**：矩阵与代码、契约、前端四方差异已全部显式登记，**无一项被掩盖或伪装为已实现**。

---

## 八、契约修订动作清单（待用户冻结，本批次不擅自改冻结版契约）

| # | 动作 | 目标文件 |
|---|---|---|
| 1 | 以代码为权威，逐条写入五态标注与真实响应结构 | `a1u3_contracts/A1U3_api_contract_final.md` → 升 v2.1 |
| 2 | 删除/降级 `plan_snapshots` 实现态描述，标为 G7 目标行为 | `A1U3_plan_version_contract.md` |
| 3 | 修正 C13 SSE 条款（契约 §6:88 与 §2:29 自相矛盾） | `A1U3_api_contract_final.md` |
| 4 | 新增 `/api/v5/files`、静态资源、外部 VLM 服务章节 | 同上 |
| 5 | 更新一致性矩阵 | `A1U3_contract_consistency_matrix.md` |
| 6 | 更新风险登记，SSE 标 BLOCKING | `progress/risk_register.md` ✅ 本批次已更新 |
| 7 | 用户冻结确认后生效 | 契约 §7:96 |

> ⚠ **本批次仅产出矩阵与设计，未修改任何冻结版契约正文**（指令 §九授权「文档和台账修订」，但冻结版契约的实质变更需用户确认冻结，按 §7:96 执行）。矩阵文件本身即为「后续目标行为权威」的待冻草案。
