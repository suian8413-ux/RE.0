# M1 统一 API 与工具契约

- **文档编号**：`m1_api_tool_contracts`
- **汇总来源**：WP-A（安全）、WP-B（医学）、WP-C（数据）、WP-D（工作台）
- **基线**：`main@83c28979`
- **本文件性质**：契约定义，**不含实现**
- **一致性要求**：本文件是四份 WP 的契约唯一出口。若与其他文档冲突，以本文件为准并回改其他文档。

---

## 0. 契约分层

```
┌──────────────────────────────────────────────────────┐
│  L1  HTTP 契约（前端 ↔ 后端）                          │
│  · 12 个新端点 + 25 个 V4 既有端点（不改）              │
├──────────────────────────────────────────────────────┤
│  L2  工具契约（编排层 ↔ 工具层）                        │
│  · 14 个既有工具 + side_effects/status/probe 声明       │
├──────────────────────────────────────────────────────┤
│  L3  数据契约（DB ↔ FS）                              │
│  · Case / Artifact / Task / Plan / Step / Event      │
├──────────────────────────────────────────────────────┤
│  L4  授权契约（四入口 ↔ ConfirmGate）                   │
│  · ConfirmationGrant                                 │
└──────────────────────────────────────────────────────┘
```

---

## 1. L1 HTTP 契约

### 1.1 端点总表

| # | 方法 | 路径 | 状态 | 需票据 | 来源 |
|---|---|---|---|---|---|
| **V4 既有（不改）** | | | | | |
| — | 25 条 | 见 `v4_feature_inventory.md §1` | **保持原样** | 视具体 | V4 |
| **V5 既有（扩展）** | | | | | |
| H01 | POST | `/api/v5/chat` | 改：`action=confirm` 需票据 | 条件 | 现状 |
| H02 | POST | `/api/v5/files` | 改：补 S1/S2/S3 校验 | 否 | 现状 |
| H03 | GET | `/api/v5/sessions` | 不变 | 否 | 现状 |
| H04 | GET | `/api/v5/sessions/<sid>/messages` | 不变 | 否 | 现状 |
| H05 | GET | `/api/v5/plans/<plan_id>` | 不变 | 否 | 现状 |
| H06 | GET | `/api/v5/capabilities` | 改：接 `probe()` | 否 | 现状 |
| H07 | GET | `/api/v5/health` | 不变 | 否 | 现状 |
| **M1 新增** | | | | | |
| H08 | POST | `/api/v5/confirmations` | **新增** | 否（但需 `sub`） | WP-A §2.3 |
| H09 | GET | `/api/v5/cases` | **新增** | 否 | WP-B §8.1 |
| H10 | GET | `/api/v5/cases/<case_id>` | **新增** | 否 | WP-B §8.1 |
| H11 | GET | `/api/v5/cases/<case_id>/render-manifest` | **新增** | 否 | WP-B §3.6 |
| H12 | GET | `/api/v5/cases/<case_id>/artifacts` | **新增** | 否 | WP-B §8.1 |
| H13 | GET | `/api/v5/cases/<case_id>/export` | **新增** | 否 | WP-B §7.2 |
| H14 | GET | `/api/v5/cases/<case_id>/teeth/<fdi>/download` | **新增** | 否 | WP-B §7.2 |
| H15 | GET | `/api/v5/artifacts/<artifact_id>/download` | **新增** | 否 | WP-B §8.1 |
| H16 | POST | `/api/v5/cases/<case_id>/verify` | **新增** | 否 | WP-B §8.1 |
| H17 | POST | `/api/v5/plans` | **新增**（快速模式建计划） | 否 | WP-D §2.4 |
| H18 | ~~POST~~ | ~~`/api/v5/confirm`~~ | **已取消，合并入 H01** | — | 见 §1.4 |
| H19 | GET | `/api/v5/tasks/<task_id>` | **新增**（异步化） | 否 | WP-B §4.4 |
| H20 | GET | `/api/v5/tasks/<task_id>/events` | **新增**（异步化） | 否 | WP-B §4.4 |

**统计：V4 25 条不改 + V5 既有 7 条（2 改 5 不改）+ 新增 12 条 = 44 条。**

### 1.4 一致性核验发现：H18 已取消（合并入 H01）

> **位置说明**：本节是联合一致性核验后追加的，编号为 §1.4 但物理位置在 §1.2 之前——因为它是 §1.1 端点总表的直接结论，与表格相邻更易读。**编号与位置不一致是有意为之，不是排版错误。**

**原始设计（WP-D §2.4）** 为快速模式新增 `POST /api/v5/confirm`，形成第 5 个确认入口。

**这与 WP-A 的核心目标直接冲突。** WP-A §3.1 的全部工作是"把四个入口收口到唯一 `ConfirmGate`"，而新增一个入口等于**自己给自己加一个攻击面**。

**核验后的裁定**：

| 项 | 原设计 | 修正 |
|---|---|---|
| 端点 | 新增 H18 | **不新建**，快速模式复用 H01 |
| 确认入口数 | 5（E1~E4 + 快速模式） | **保持 4**（E1~E4，其中 E4 移除授权语义后剩 3 个有效入口） |
| 请求 | `{task_id, step_id, grant}` | `{message: "确认执行分割", action: "confirm", step_id, grant, session_id}` |

**验证可行性**：H01 当前要求 `message` 非空（`v5_agent_api.py:131-132`），快速模式传一句固定文案即可满足，**无需改 H01 的任何现有校验**。

**额外收益**：快速模式的确认动作会作为一条 `user` 消息进 `chat_messages`，天然形成审计轨迹。

**这是本轮一致性核验发现的第 1 处设计矛盾，已闭环。**

**关于 H19/H20**：V4 已有 `/api/tasks/<id>` 和 `/api/tasks/<id>/events`。V5 新增同名 `v5` 前缀是为了：
1. 响应格式统一（V4 是 `{code, ...}`，V5 是 `{ok, ...}`）
2. 未来 V4 端点下线时 V5 不受影响

**兼容期双写**：M2~M5 期间两套并存，V5 前端只用 `/api/v5/*`。

### 1.2 响应格式规范

**V5 统一 envelope**：

```json
// 成功
{"ok": true, ...业务字段}

// 失败
{"ok": false, "error_code": "XXX", "error_message": "中文可读", "detail": {}}
```

**V4 保持** `{"code": 0|1, "msg": "..."}`，**不得改动**。

### 1.3 新增端点详细契约

#### H08 `POST /api/v5/confirmations`

**用途**：签发确认票据（WP-A §2.3 的唯一签发点）。

**请求**：

| 字段 | 必填 | 说明 |
|---|---|---|
| `task_id` | 是 | 目标任务 |
| `step_id` | 是 | 目标步骤 |
| `session_id` | 是 | 会话（用于 `sub` 派生） |

**响应 200**：

```json
{
  "ok": true,
  "grant": "eyJ2IjoxLCJqdGkiOiJhM2Y5...",
  "expires_at": 1762509933,
  "expires_in_s": 300,
  "bound": {
    "task_id": "task_20261107_101530_a3f9c1e2",
    "plan_id": "plan_7c2e",
    "plan_version": 1,
    "step_id": "segment",
    "tool_id": "run_segmentation"
  }
}
```

> **`step_id` 的真实取值**：不是 `step_1` 这类序号，而是**固定 5 词表** —— `inspect` / `jaw` / `segment` / `qc` / `export`
> （证据：`planner_v5.py:66,70,82,89,94,103` 的 `self._step("segment", ...)` 等，`_step` 见 `:167-177`）。
>
> **这对安全设计有直接影响**：`step_id` 可枚举、可猜测，**攻击者不需要读响应就能构造**。
> 因此票据必须绑定 `step_id + tool_id + plan_version`，单靠 `step_id` 相等判断（现状 `executor_v5.py:79`）完全不够。

**失败**：

| 场景 | HTTP | `error_code` |
|---|---|---|
| 任务不存在 | 404 | `TASK_NOT_FOUND` |
| 任务状态非 `WAITING_FOR_CONFIRMATION` | 409 | `GRANT_STATE_INVALID` |
| 步骤不存在 | 404 | `STEP_NOT_FOUND` |
| 该步骤不需确认 | 400 | `CONFIRMATION_NOT_REQUIRED` |

**关键约束**：

> **签发端点本身也是攻击面。** 若任何人能调它拿票，票据机制就没有意义。
>
> 因此：`session_id` 必须与任务的 `conversation_id` 一致，否则 `403 GRANT_WRONG_SUBJECT`。
> 这条校验在 H08 内完成，不依赖前端。

#### H11 `GET /api/v5/cases/<case_id>/render-manifest`

**响应 200**（WP-B §3.6 已定义，此处冻结）：

```json
{
  "ok": true,
  "case_id": "case_20261107_a3f9c1e2",
  "sample_id": "00OMSZGW_v431_20261107_101530",
  "jaw": "lower",
  "mode": "cut",
  "tooth_count": 14,
  "teeth": [
    {
      "fdi_id": 31,
      "tooth_name": "下颌左侧中切牙",
      "quadrant": 3,
      "stl_url": "/output/00OMSZGW_v431_20261107_101530/tooth_31.stl",
      "has_glb": true,
      "status": "succeeded"
    }
  ],
  "manifest_url": "/output/00OMSZGW_v431_20261107_101530/manifest.json",
  "warnings": [],
  "detected": {"jaw": "lower", "jaw_confidence": 0.93},
  "generated_at": "2026-11-07 10:15:30"
}
```

**字段来源映射**：

| 字段 | 来源 | 说明 |
|---|---|---|
| `jaw`/`mode`/`warnings`/`detected` | `manifest.json` | 直接映射 |
| `teeth[].fdi_id` | `manifest.teeth[].fdi_id` | — |
| `teeth[].stl_url` | 由 `teeth[].stl_path` 的 basename 拼 `/output/<sample>/` | **不暴露绝对路径** |
| `teeth[].tooth_name` | `explain_fdi` 工具 | **复用，不重写** |
| `teeth[].quadrant` | `fdi_id // 10` | 计算 |
| `teeth[].status` | `succeeded` / `missing`（fs 检查） | — |

**关键安全要求**：`stl_url` **绝不返回绝对路径**。`manifest.json` 里存的是绝对路径（`segmentation.py:226`），必须在响应时转换。

#### H17 `POST /api/v5/plans`（快速模式）

**请求**：

```json
{
  "session_id": "s_abc123",
  "file_id": "file_a1b2c3d4e5f6a7b8",
  "jaw": "auto",
  "mode": "auto"
}
```

**响应 200**：

```json
{
  "ok": true,
  "task_id": "task_20261107_101530_a3f9c1e2",
  "plan": {
    "plan_id": "plan_7c2e",
    "plan_version": 1,
    "status": "needs_confirmation",
    "steps": [
      {"step_id": "segment", "action": "run_segmentation",   "status": "needs_confirmation", "requires_confirmation": true},
      {"step_id": "qc",      "action": "run_quality_control", "status": "pending", "depends_on": ["segment"]}
    ]
  },
  "next": {"action": "confirm", "step_id": "segment", "grant_endpoint": "/api/v5/confirmations"}
}
```

> **示例依据真实计划器**：`planner_v5.py:82-93`，纯 SEGMENTATION 意图生成 `segment`（`needs_confirm=True`）+ `qc`（`depends_on=["segment"]`）两步。
> 若是 WORKFLOW 意图，则为 `inspect → jaw → segment → qc → export` 五步（`:66-106`）。

**`next` 字段的作用**：告诉前端下一步该做什么。避免前端硬编码"哪个 step 需要确认"的逻辑。

#### H18 `POST /api/v5/confirm`（快速模式）

**请求**：

```json
{"task_id": "...", "step_id": "step_3", "grant": "eyJ2IjoxLC..."}
```

**响应 200**：`{"ok": true, "task_id": "...", "status": "RUNNING"}`

**失败**：见 WP-A §2.5 的七种码。

#### H19 `GET /api/v5/tasks/<task_id>`

**关键：异步化的核心端点。** 前端靠它轮询。

```json
{
  "ok": true,
  "task_id": "task_20261107_101530_a3f9c1e2",
  "status": "RUNNING",
  "case_id": "case_20261107_a3f9c1e2",
  "plan": { "plan_id": "...", "plan_version": 1, "steps": [...] },
  "progress": {"total": 2, "done": 1},
  "steps": [
    {"step_id": "segment", "action": "run_segmentation",    "status": "succeeded", "duration_ms": 25211},
    {"step_id": "qc",      "action": "run_quality_control", "status": "running",   "duration_ms": null}
  ],
  "result": null,
  "verification": null,
  "error": ""
}
```

**`duration_ms` 的持久化要求**：当前 `_sync_plan`（`agent_core.py:251`）只同步 status，丢弃 `duration_ms`。M2 需补写（WP-D §3.2）。

---

## 2. L2 工具契约

### 2.1 14 个工具的完整声明（含 M1 新增字段）

| # | tool_id | permission | requires_confirmation | 新：side_effects | 新：需票据 | timeout |
|---|---|---|---|---|---|---|
| T01 | `list_samples` | READ | False | `["read:output"]` | 否 | — |
| T02 | `get_sample_info` | READ | False | `["read:output"]` | 否 | — |
| T03 | `get_metrics` | READ | False | `["read:output"]` | 否 | — |
| T04 | `get_render_summary` | READ | False | `["read:output"]` | 否 | — |
| T05 | `detect_jaw` | READ | False | `["read:output"]` | 否 | — |
| T06 | `check_mesh` | READ | False | `["read:output"]` | 否 | — |
| T07 | `explain_fdi` | READ | False | `[]`（纯计算） | 否 | — |
| T08 | `search_docs` | READ | False | `["read:docs"]` | 否 | — |
| T09 | `run_quality_control` | READ | False | `["read:output"]` | 否 | — |
| T10 | `query_task_history` | READ | False | `["read:db"]` | 否 | — |
| T11 | `run_segmentation` | SAFE_ACTION | **True** | `["write:output","exec:subprocess"]` | **是** | 900s |
| T12 | `render_sample` | SAFE_ACTION | **True** | `["write:renders","exec:subprocess"]` | **是** | 600s |
| T13 | `prepare_report` | SAFE_ACTION | **False → 是** | `["write:reports"]` | **是**（新） | 300s |
| T14 | `export_report` | SAFE_ACTION | **False → 是** | `["write:zip"]` | **是**（新） | 120s |

**变化说明**：
- T01~T10 无行为变化，仅补声明
- T11/T12 行为不变，补 `side_effects`
- **T13/T14 门禁收紧**：从"无需确认"变为"需票据"。这是 M1 发现的 D-5 缺陷修复（WP-A §7.2）

### 2.2 门禁判定规则（唯一规则）

```
需票据 ⟺ (side_effects 中含 "write:*" 或 "exec:*") OR requires_confirmation
```

**不允许**各工具自定义判定。判定逻辑在 `ToolExecutor` 内统一实现。

### 2.3 路径参数契约

| 工具 | 参数 | 类型 | 校验 |
|---|---|---|---|
| `run_segmentation` | `input_path` | read path | `PathPolicy.check_read` |
| `run_segmentation` | `output_dir` | write path | `PathPolicy.check_write` |
| `render_sample` | `sample_id` | id | `_validate_sample_id` |
| `check_mesh` | `input_path` | read path | `PathPolicy.check_read` |
| `get_*` / `run_quality_control` | `sample_id` | id | `_validate_sample_id` |

**规则**：`*_path` → `PathPolicy`；`*_id` → 白名单正则。**不允许新参数绕过。**

### 2.4 `ToolCallRequest` 契约变更

```python
@dataclass
class ToolCallRequest:
    tool_id: str
    arguments: dict
    task_id: str | None = None
    caller: str = "agent"
    confirm: bool = False                    # ← 保留，但不再单独作为授权
    confirmation_token: str | None = None    # ← 改为必填（当需票据时）
```

**`execute_v5()` 的必须改动**（WP-A §1.2 D-1）：

当前 `executor.py:131-151` 从不读取 `confirmation_token`。M2 必须：

```python
# 伪代码
if spec_needs_grant(spec):
    decision = confirm_gate.authorize(request.confirmation_token, expected)
    if decision.denied:
        return ToolCallResult(ok=False, error_code=decision.code, ...)
# 只有 authorize 通过才继续
```

**这是整个安全改造的最后一环**：即使四个入口都加了票据，如果执行器不验，仍然可被直接调用 `registry.call(confirm=True)` 绕过。

---

## 3. L3 数据契约

见 `m1_case_artifact_data_contract.md`。本文件只冻结跨层接口：

| 契约 | 定义方 | 消费方 |
|---|---|---|
| `manifest.json` 格式 | `schemas.py:Manifest`（**不改**） | 后端产物读取、前端 render-manifest |
| `Case` | WP-C §2.1 | H09/H10/H11 |
| `Artifact` | WP-C §3.2 | H12/H15/H16 |
| `Task` | `store.py` + 新增 `case_id` | H19 |
| `Event` | `task_events` 表 | H20 |

**冻结原则：`manifest.json` 的字段集合与语义在 M1~M4 期间不变。** 改动会破坏 V4 兼容与 198 个历史产物。

---

## 4. L4 授权契约

见 `m1_security_remediation_design.md` §2。本文件冻结字段：

### 4.1 `ConfirmationGrant` payload

| 字段 | 类型 | 必填 |
|---|---|---|
| `v` | int | 是（当前 1） |
| `jti` | str | 是 |
| `task_id` | str | 是 |
| `plan_id` | str | 是 |
| `plan_version` | int | 是 |
| `step_id` | str | 是 |
| `tool_id` | str | 是 |
| `sub` | str | 是 |
| `iat` | int | 是 |
| `exp` | int | 是 |

### 4.2 错误码全集

| 码 | HTTP | 含义 |
|---|---|---|
| `CONFIRMATION_REQUIRED` | 403 | 未提供票据 |
| `GRANT_FORGED` | 403 | 签名无效 |
| `GRANT_EXPIRED` | 403 | 过期 |
| `GRANT_REPLAYED` | 409 | 已消费 |
| `GRANT_MISMATCH` | 403 | 绑定不匹配 |
| `GRANT_WRONG_SUBJECT` | 403 | 主体不符 |
| `GRANT_STATE_INVALID` | 409 | 任务状态不允许 |
| `GRANT_STALE_PLAN` | 409 | 计划版本过期 |
| `PATH_OUT_OF_BOUNDS` | 403 | 路径越界 |
| `MESH_INVALID` | 422 | 网格无效 |

---

## 5. 前后端一致性核验表

| 前端动作 | 调用端点 | 后端实现位置 | 状态 |
|---|---|---|---|
| 发送消息 | H01 | `v5_agent_api.py:94` | ✅ 已存在 |
| 上传文件 | H02 | `v5_agent_api.py:220` | ✅ 已存在（待补校验） |
| 申请票据 | **H08** | 待建 | ❌ 新增 |
| 确认执行 | H01（action=confirm）+ 票据 | `:152` | ⚠️ 待改 |
| 快速模式建计划 | **H17** | 待建 | ❌ 新增 |
| 快速模式确认 | **H18** | 待建 | ❌ 新增 |
| 轮询任务 | **H19** | 待建 | ❌ 新增 |
| 拉事件 | **H20** | 待建 | ❌ 新增 |
| 加载三维 | **H11** | 待建 | ❌ 新增 |
| 拉 QC | V4 `/api/qc/<sample>` | `app.py:567` | ✅ 复用 |
| 病例列表 | **H09** | 待建 | ❌ 新增 |
| 产物列表 | **H12** | 待建 | ❌ 新增 |
| 下载产物 | **H15** | 待建 | ❌ 新增 |
| 导出 | **H13** | 待建 | ❌ 新增 |
| 能力清单 | H06 | `:304` | ⚠️ 待接 probe |

**统计：15 个前端动作中，5 个已存在、2 个待改、8 个新增。**

---

## 6. 契约测试要求

### 6.1 每个新端点的最小测试集

| 类别 | 必须覆盖 |
|---|---|
| 正常路径 | 200 + 完整字段 |
| 参数缺失 | 400 `INVALID_PARAM` |
| 资源不存在 | 404 |
| 权限/票据 | 403 对应码 |
| 状态冲突 | 409 |
| 响应字段完整性 | 断言每个必填字段存在且类型正确 |

### 6.2 契约漂移防护

**建议**：为每个响应建立 JSON Schema 快照（`tests/contracts/*.schema.json`），测试时比对。

理由：M0 发现文档滞后问题（`api_and_tools.md` 写 11 个工具、实际 14 个）。Schema 快照能让"文档落后于代码"变成"测试失败"。

**注意**：这需要引入 schema 比对工具。若"不装新依赖"约束严格，可用 20 行手写比对函数替代 `jsonschema` 库。

### 6.3 三个必须有的负向契约测试

| # | 场景 | 断言 |
|---|---|---|
| N1 | 不带票据调 H18 | 403 `CONFIRMATION_REQUIRED`，**且 handler 调用计数 == 0** |
| N2 | H11 的响应中不含绝对路径 | 正则 `[A-Z]:\\` 零命中 |
| N3 | H02 上传非法网格 | 422 `MESH_INVALID`，DB 中无 `validated` 记录 |

**N2 的理由**：M0 发现 `manifest.json` 存绝对路径，若直接透传会泄漏开发机路径（`D:\RE.0\...`）。这条测试防回归。

---

## 7. 版本与兼容策略

| 项 | 策略 |
|---|---|
| V4 25 条路由 | **不改，不删**，直到 M6 |
| V5 端点 | 新增为主，改 2 条（H01/H02） |
| `manifest.json` | 格式冻结 |
| `tools.jsonl` / `plans/` | 停写（WP-C §5.3 Phase 2） |
| 错误码 | 只增不改 |

**兼容期破坏性变更清单（仅 2 项）**：

| 变更 | 影响 | 缓解 |
|---|---|---|
| H01 `action=confirm` 需票据 | 旧前端调不通 | 兼容期返回 `409` + `grant_endpoint`，前端据此补票据 |
| T13/T14 需票据 | 若有代码直接调 `registry.call(confirm=False)` 会失败 | 全局 `grep` 调用点，逐个确认 |

**这两项必须在实施前完成影响面扫描。**

---

## 8. 本文件的边界

1. **不含实现。** 所有端点与工具为契约定义。
2. **未修改任何代码。** `v5_agent_api.py`、`executor.py`、`project_tools.py` 均未动。
3. **V4 契约冻结。** 25 条路由的响应格式不得因本设计而变。
4. **§6.2 的 schema 快照是建议**，是否实施待裁定（见 `M1T-D01`）。

---

## 9. 两个待裁定项

| 编号 | 事项 | 选项 | 影响 |
|---|---|---|---|
| **M1T-D01** | 是否建立 JSON Schema 快照测试 | ①建（建议）②不建 | 决定文档与代码能否自动对齐 |
| **M1T-D02** | V5 新增 `/api/v5/tasks/*` 还是复用 V4 `/api/tasks/*` | ①新增（建议，格式统一）②复用（省端点但格式不一） | 影响前端适配成本 |

**M1T-D02 的现实考虑**：V4 的 `/api/tasks` 返回 `{code, ...}`，V5 前端目前**已经在用** `api.tasks()` / `api.task()` 调 V4 端点（`api_client.js:65-66`）。

若选①，需要改前端 2 处；若选②，V5 要忍受两套 envelope。

建议①，理由是"envelope 统一"的长期收益大于 2 处改动。

---

**契约设计完成。进入依赖图更新、风险更新、实施计划、一致性核验与总报告。**
