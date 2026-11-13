# M3-B 预检报告（Gate 0）

- **计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-002
- **执行阶段**：M3-B Step B0（强制前置门禁）
- **执行时间**：2026-11-08
- **隔离工作区**：`D:/RE.0_imaging_migration`
- **分支**：`feature/v5-imaging-migration`
- **核查方式**：全部为只读 Git / 源码命令，未修改任何文件

---

## 1. Git 提交链（真实核验，非引用报告）

```
$ git -C /d/RE.0_imaging_migration branch --show-current
feature/v5-imaging-migration
$ git -C /d/RE.0_imaging_migration rev-parse HEAD
af42dcf76a637a70d4bd9646b12d0757df5ce28c
$ git status --porcelain=v1
(empty)
```

| 标识 | 实际提交 | 内容 |
|---|---|---|
| `M2_FINAL_COMMIT` | `680b618` | feat(m2): 医学影像核心隔离适配 |
| `M2_REPORT_FILL` | `1344b45`、`76106c1` | M2 报告回填 |
| `M3A_BASE_COMMIT` | `76106c1` | M3-A 起点（= M2 末态） |
| `M3A_FIX_COMMIT` | `2fa8245` | feat(m3-a): 八项 P0 安全根因修复 |
| `M3A_EVIDENCE_COMMIT` | `af42dcf` | test(m3-a): 回归证据更新 |
| `CURRENT_HEAD` | **`af42dcf`** | 与报告一致，工作区干净 |

**结论**：报告中「M3-A 基线 `af42dcf`」与实际 HEAD 完全一致；提交链线性、无缺失、无未提交修改。

### 分叉状态

| 引用 | 提交 |
|---|---|
| 本分支 HEAD | `af42dcf` |
| `main` | `6ee87e2` |
| `origin/main` | `b0e629b` |

`git rev-list --left-right --count origin/main...HEAD` → `0	19`
即：本分支领先 `origin/main` 19 个提交、落后 0；`main` 领先 `origin/main` 若干（含并行线）。**未 push、未 merge main。**

### worktree 清单（9 个，均未改动）

```
D:/RE.0                      6ee87e2 [main]
D:/RE.0_b005_security        8f93292 [feature/b005-r02-security]
D:/RE.0_character_migration  cdaf9ae [feature/character-system-migration]
D:/RE.0_imaging_migration    af42dcf [feature/v5-imaging-migration]
D:/RE.0_p3_channel           17b11dd [feature/p3-pet-jsonl]
D:/RE.0_v5_impl              6732625 [feature/v5-r3-impl]
D:/RE.0_v5_phase1_1          dbfd555 [feature/v5-phase1.1-task-source]
D:/RE.0_v5_phase1_2          83c2897 [feature/v5-phase3-implementation]
D:/RE.0_v5_stage05_langgraph 83c2897 [feature/v5-stage0.5-langgraph]
```

---

## 2. 阻断级发现：`main` 已合并第二套授权账本

### 2.1 事实

`main` 新增提交（相对迁移基线 `83c2897`）：

```
6ee87e2 docs(character): CHAR-AUTO-001 final deliverables
17cb4e1 test(acceptance): Phase 6 full-chain e2e
9dbbd8d merge: B005-R02 confirmation security remediation   ← 关键
8f93292 fix(security): B005 adversarial review fixes
17b11dd feat(character): P3 desktop-pet JSONL channel
1e3ec1b fix(security): B005-R02 server-side confirmation authority
...
```

`main` 现在包含 `src/agent/v5/confirmation.py`（`ConfirmationLedger`），与本分支 `src/agent/v5/authorization.py`（`GrantAuthority`）**是两套独立授权账本**，且两侧都修改了同一批文件：

| 文件 | main 侧改动 | 本分支改动 | 冲突性质 |
|---|---|---|---|
| `src/agent/v5/agent_core.py` | ConfirmationLedger 签发/消费 | GrantAuthority 签发/消费 | **语义冲突** |
| `src/agent/v5/executor_v5.py` | `confirmed_steps: set[str]` + `confirm=step_confirmed` | 票据上下文 `grant_context` | **接口冲突** |
| `src/server/v5_agent_api.py` | `confirmation_token` → ledger.consume | `confirmation_token` → grant.consume | 签名相似、内核不同 |
| `src/server/app.py` | 未修下载接口 | 改 `artifact_id` + 根约束 | 我方单边 |
| `src/agent/tools/executor.py` | **仍接受裸 `confirm=True`** | 票据门禁 | 我方单边 |
| `src/ui/v5/pages/workbench.html` | Character P3 接线 | M1 真实三维视口 | **双方都改** |

### 2.2 逐项能力对比

| 维度 | main `ConfirmationLedger` | 本分支 `GrantAuthority` | 计划书 §5.4 要求 |
|---|---|---|---|
| 随机熵 | `token_urlsafe(16)` 128 bit | `token_urlsafe(32)` 256 bit | 不可预测 ✓/✓ |
| 主体绑定 | `conversation_id` | `principal`（会话派生）+ `conversation_id` | 需绑定主体 → **仅本分支** |
| 计划绑定 | `plan_id` + `plan_version` | `plan_id` + `plan_version` | ✓/✓ |
| 步骤绑定 | `step_id` | `step_id` | ✓/✓ |
| 工具绑定 | ❌ 无 | ✅ `tool_id` | 需绑定具体操作 → **仅本分支** |
| 参数摘要绑定 | ❌ 无 | ✅ `arguments_digest` | §5.4「参数变化必须重新确认」→ **仅本分支** |
| TTL | 600s | 600s | ✓/✓ |
| 撤销 | `invalidate_plan` | `revoke_plan` + `revoke_all` | ✓/✓ |
| 单次消费 | ✅ | ✅ | ✓/✓ |
| 审计 | ❌ 无 | ✅ `audit_log()` | 需审计 → **仅本分支** |
| 工具层门禁 | 裸 `confirm=True` 仍放行（P0-06 未修） | 票据强制 | 需统一 Executor → **仅本分支** |

**判定**：`main` 的账本**不满足**计划书 §5.4 三项硬要求（主体绑定、工具绑定、参数摘要绑定）与 §5.2 审计要求；且 `main` 的 `tools/executor.py:98` 仍以 `confirm` 布尔为唯一门禁，P0-06 根因在 main 侧仍存在。

### 2.3 处理决定（本阶段）

**不做合并、不做重构、不 cherry-pick。** 理由与依据：

1. 本分支内**只存在一套账本**（`authorization.py`），当前不违反 §9.2「禁止两套账本并存」。
2. 账本统一属 **M6 §9.2** 的显式范围，计划书要求「逐项比较后合并」，不是 M3-B 的前置。
3. M3-B/M3-C 必须以**票据门禁**为前提（§4.5「所有高风险工具必须经过统一授权门禁」、§5.4「票据必须绑定参数摘要」），只有本分支满足。
4. 现在改造成 main 的弱账本，会使 M3-C 的参数绑定验收无法通过。

**M6 统一方案（已预先确定，写入 `M6_INTEGRATION_REPORT` 待执行）**：

- 以 `authorization.py` 为唯一实现（它是 `ConfirmationLedger` 的严格超集）；
- 新增 `confirmation.py` 兼容适配层，暴露 main 的 `issue/consume/invalidate_plan/pending` 同名 API，内部委托 `GrantAuthority`，使 main 的 `agent_core.py` 调用方零改动；
- main 的 `confirmed_steps` 接口映射为「逐步骤消费票据后取 `grant.step_id`」，语义等价且更严；
- 删除 main 侧 `ConfirmationLedger` 实例化，确保账本实例唯一。

---

## 3. 当前真实架构（M3-B 依赖图）

### 3.1 装配路径（实测）

```
v5_agent_api._get_task_service()
  └─ TaskService(root, ProjectToolbox(root_dir=root).registry)
        └─ ProjectToolbox.__init__
              ├─ ToolRegistry(audit_logger=AuditLogger(output_root))
              ├─ _executor = ToolExecutor(self._lookup, audit_logger)   ← 统一门禁
              └─ _register_tools()   → 14 个 V4 工具

v5_agent_api._get_agent()
  └─ V5AgentService(registry=getattr(task_service, "registry", None))
        ├─ self._registry = registry or _default_registry(root)
        ├─ self.unified   = UnifiedToolService(registry)
        ├─ self.resolver  = CapabilityResolver(registry)
        └─ self.executor  = V5Executor(unified, on_event)
```

**关键事实**：`ToolRegistry` 在 `__init__` 内构造 `ToolExecutor`，因此**所有路径（`registry.call` / `UnifiedToolService.call` / `V5Executor` / `ChatAgent`）最终汇聚到同一个 `ToolExecutor.execute`**。M3-A 的集中门禁覆盖完整，M3-B 新工具自动继承该门禁。

### 3.2 授权内核调用链（本分支实测）

```
v5_agent_api  action=confirm  → agent.confirm_and_continue(context, token)
  → GrantAuthority.consume(token, principal, conversation_id, plan_id,
                           plan_version, step_id, tool_id, arguments, task_id)
       ├─ 过期/已用/未知/绑定不匹配 → None → 返回 confirmation_invalid
       └─ 成功 → ConfirmationGrant(step_id)
  → V5Executor.execute(plan, context, grant_context={..., tool_id, arguments_digest})
       → UnifiedToolService.call(ToolCallRequest(confirmation_token=..., grant_context=...))
            → ToolExecutor.execute(...)
                 └─ requires_confirmation → authority.consume(...) 二次校验（含 args digest）
```

**双重校验**：Agent 层消费一次用于取 `step_id`，Executor 层再消费一次用于放行——同一 token 因此只能放行一个步骤，且参数摘要不一致即拒。这是 M3-A 的既有设计，M3-B 不改。

### 3.3 ToolSpec 现状

`src/agent/tools/registry.py`：

```python
@dataclass
class ToolSpec:
    name, description, permission, arguments_model, handler,
    requires_confirmation, timeout_s, tags,
    version, status, status_reason, side_effects, dependencies
```

`specs()` 输出冻结字段：`name / description / permission / requires_confirmation / arguments_schema / tags`。
`capability_report()` 输出：`tool_id / version / status / status_reason / permission / requires_confirmation / timeout_s / side_effects / dependencies`。

### 3.4 现有 14 个工具（V4 内部资产，已注册）

| 工具 | 权限 | 需确认 | 超时 | tags |
|---|---|---|---|---|
| `list_samples` | READ | ✗ | — | project, read |
| `get_sample_info` | READ | ✗ | — | project, read |
| `get_metrics` | READ | ✗ | — | qc, read |
| `get_render_summary` | READ | ✗ | — | qc, read |
| `detect_jaw` | READ | ✗ | — | mode, read |
| `check_mesh` | READ | ✗ | — | qc, read |
| `explain_fdi` | READ | ✗ | — | knowledge, read |
| `search_docs` | READ | ✗ | — | knowledge, read |
| `run_quality_control` | READ | ✗ | — | qc, read |
| `query_task_history` | READ | ✗ | — | project, read |
| **`run_segmentation`** | SAFE_ACTION | **✓** | 900s | segmentation, write |
| `render_sample` | SAFE_ACTION | ✓ | 600s | render, write |
| `prepare_report` | SAFE_ACTION | ✗（R-2 风险） | 300s | report, render, write |
| `export_report` | SAFE_ACTION | ✗（R-2 风险） | 120s | report, write |

---

## 4. V4 内部资产复用清单（不外部搜索）

| 能力 | V4 实现位置 | 复用方式 | M3-B 是否新建 |
|---|---|---|---|
| 牙齿分割算法 | `src/inference/predictor.py::predict_single` | **只读调用**，不修改 | ✗ 复用 |
| 分割业务编排 | `src/agent/backends/segmentation.py::SegmentationBackend.run` | 直接调用 | ✗ 复用 |
| 分割请求/结果契约 | `src/agent/schemas.py::SegmentationRequest/SegmentationResult` | 直接复用 | ✗ |
| Manifest schema | `src/agent/schemas.py::Manifest` | 直接复用 | ✗ |
| 上下颌识别 | `src/agent/tools/jaw_classifier.py::JawClassifier` | 已由 `detect_jaw` 暴露 | ✗ |
| FDI 映射 | `src/inference/predictor.py::FDI_MAP_*` + `src/imaging/fdi.py` | 直接复用 | ✗ |
| 网格完整性检查 | `project_tools._check_mesh` | 已由 `check_mesh` 暴露 | ✗ |
| QC 四态 | `src/agent/qc.py::QCReport` + `run_result_qc` | 经 `src/imaging/qc_adapter.py` 复用 | ✗ |
| 文件解析/校验 | `src/agent/context/upload.py::validate_mesh` + `src/imaging/inputs.py` | 复用 | ✗ |
| 产物导出 | `project_tools._export_report` | 复用打包思路，**新增 artifact 粒度安全导出** | ✓ 部分 |
| 三视图渲染 | `project_tools._prepare_report` | 复用 | ✗ |

## 5. M2 适配层复用清单（真实签名）

| 模块 | 公开接口 | M3-B 用法 |
|---|---|---|
| `paths.py` | `resolve_root / safe_join / ensure_within / rel_to / is_inside`、`IsolationError` | 所有工具做根约束 |
| `inputs.py` | `validate_input(path, root) -> InputDescriptor`（`ok/rel_path/abs_path/format/size_bytes/sha256/vertices/faces/extents/error_code/detail`）、`ALLOWED_INPUT_SUFFIXES={.obj,.stl,.ply}` | `validate_imaging_input` 主体 |
| `fdi.py` | `fdi_map / is_supported / validate_fdi / class_to_fdi / expected_fdi`、`WISDOM_FDI`、`SUPPORTED_FDI` | FDI 合法性校验 |
| `artifacts.py` | `ArtifactStore(db_path)`：`register / save_qc / qc_reports / records / verify_consistency / clear`；`scan_sample(sample_dir, root, url_builder)` | `list_artifacts / get_artifact / get_qc_report` 数据源 |
| `qc_adapter.py` | `run_all_qc(input_path, sample_id, root) / qc_summary / assert_no_downgrade` | `collect_imaging_result` 内 QC |
| `manifest_adapter.py` | `SCHEMA="re0.viewport.manifest/v1"`、`build_viewport_manifest(...)`、`validate_viewport_manifest(...)` | `get_viewport_manifest` |
| `adapter.py` | `ImagingAdapter(root, db_path, url_builder=, sample_kind=)`：`validate()`、`process_sample(sample_id, input_path=None) -> ImagingResult` | `collect_imaging_result` 主体 |
| `contracts.py` | `Artifact / QCReportRecord / ImagingResult` | 返回结构 |

### 关键限制（实测，影响设计）

`ImagingAdapter.process_sample()` 要求 `output/<sample_id>/manifest.json` **已存在**——它是**后处理适配器**（扫描 → 登记 → QC → viewport manifest），**不负责跑分割**。因此 `run_segmentation`（V4 已有）与 `collect_imaging_result`（后处理）必须是**两个原子工具**，由 Agent 编排成链。这是设计决定 `D-M3B-01`，不是工具拆分凑数。

---

## 6. ToolSpec 差距矩阵（§4.3 十二项）

| §4.3 要求 | 现状 | 判定 | 处理 |
|---|---|---|---|
| `tool_id` | `name`；`capability_report()` 已输出 `tool_id` | **语义等价** | 不新增同义字段，文档标注 |
| `name` | ✅ | 具备 | — |
| `description` | ✅ | 具备 | — |
| `input_schema` | `arguments_model.model_json_schema()`（`specs()` 内 `arguments_schema`） | **语义等价** | 新增 `schema_contract()` 显式输出 |
| `output_schema` | ❌ 无 | **缺失** | 新增字段 `output_schema: dict \| None` |
| `requires_confirmation` | ✅ | 具备 | — |
| `risk_level` | `permission`（`PermissionLevel.READ/SAFE_ACTION/DANGEROUS`） | **语义等价** | 文档标注映射表 |
| `permission_tags` | `tags` + `permission` | **语义等价** | 文档标注 |
| `timeout` | `timeout_s` | 具备 | — |
| `idempotency` | ❌ 无 | **缺失** | 新增字段 `idempotency` |
| `audit_metadata` | ❌ 无 | **缺失** | 新增字段 `audit_metadata` |
| `version` | ✅ | 具备 | — |

**差距汇总：3 项真实缺失（`output_schema` / `idempotency` / `audit_metadata`），4 项语义等价，5 项已具备。**
不引入 12 个全新字段——`specs()` 是冻结契约（VLM Router / system prompt 消费者），新增字段只加在 `ToolSpec` 与新的 `schema_contract()` 上。

---

## 7. 并行分支冲突清单（登记，M6 处理）

| 编号 | 冲突对象 | 类型 | 本阶段动作 |
|---|---|---|---|
| C-01 | `confirmation.py` vs `authorization.py` | 双授权账本 | 登记；M6 统一（§2.3 方案） |
| C-02 | `agent_core.py` 确认流程 | 语义冲突 | 登记；M6 逐函数合并 |
| C-03 | `executor_v5.py` 确认接口 | 接口冲突 | 登记；M6 用 `grant_context` 吸收 `confirmed_steps` |
| C-04 | `v5_agent_api.py` confirm action | 同签名异内核 | 登记；M6 合并 |
| C-05 | `workbench.html` | 双方均改（Character P3 vs M1 视口） | 登记；M6 分区合并，**不整文件覆盖** |
| C-06 | `api_client.js` | main 侧改（Character） | 登记；本阶段不动该文件 |
| C-07 | `tests/test_b005_r02_confirmation.py` 等 main 侧测试 | 依赖 main 账本 | 登记；M6 适配 |
| C-08 | `main` 未修 P0-01/06/08 | 安全缺口 | 登记；M6 以本分支实现为准 |

---

## 8. M3-B 实施顺序（依赖序）

```
B1  ToolSpec 契约完善
      └─ 新增 output_schema / idempotency / audit_metadata + schema_contract()
      └─ 不改 specs() 冻结输出 → 回归验证 VLM Router 零影响
B2  医学影像工具接入（6 新增，复用现有 1）
      ├─ validate_imaging_input     READ
      ├─ collect_imaging_result     SAFE_ACTION + confirm
      ├─ list_artifacts             READ
      ├─ get_artifact               READ
      ├─ get_qc_report              READ
      ├─ get_viewport_manifest      READ
      ├─ export_artifacts           SAFE_ACTION + confirm
      └─ run_segmentation           已存在，不重复注册
B3  工具安全测试（14 类）
      └─ 正常 / 错误参数 / 缺失文件 / 不支持格式 / 非法路径 / 重复请求 /
         未授权 / 过期票据 / 参数篡改 / 取消 / 后端失败 / 目录冲突 /
         登记失败 / QC 失败
B4  回归（M1 46/46、M2 8/8+16/16、M3-A 7/7+4/4）
B5  报告与提交
```

### 工具去重决定（§4.4「不得为凑齐八个工具而机械拆分」）

| 候选 | 决定 | 依据 |
|---|---|---|
| `validate_imaging_input` | **新建** | M2 `validate_input` 未暴露为工具 |
| `inspect_imaging_file` | **不新建** | 与既有 `check_mesh` + `validate_imaging_input` 字段重复 |
| `classify_jaw` | **不新建** | 与既有 `detect_jaw` 完全重复 |
| `run_segmentation` | **复用既有** | V4 已注册、已含确认、900s 超时 |
| `list_artifacts` | **新建** | ArtifactStore 无工具入口 |
| `get_artifact` | **新建** | 同上 |
| `get_qc_report` | **新建** | 持久化 QCReportRecord 无工具入口（`run_quality_control` 是即时 QC，非查询） |
| `export_artifacts` | **新建** | 既有 `export_report` 按 sample 打包，**无 artifact_id 粒度与根约束** |
| `collect_imaging_result` | **新建** | 分割后处理（登记+QC+manifest）缺工具入口 |
| `get_viewport_manifest` | **新建** | M4-C 后端生成 manifest 的前置 |

净增 6 个工具，覆盖全部 8 项业务职责（2 项由既有工具承担）。

---

## 9. 测试计划

| 层 | 内容 | 通过标准 |
|---|---|---|
| L1 契约 | ToolSpec 12 项字段完备性、`schema_contract()` 输出合法性、`specs()` 冻结不变 | 全项通过 |
| L2 单元 | 6 个新工具正常路径 + 每工具至少 3 类异常参数 | 全通过 |
| L3 安全 | 未授权调用 / 过期票据 / 已用票据 / 参数篡改 / 非法路径 / 路径穿越 / 符号链接 | 全部被拒且错误码正确 |
| L4 集成 | 注册后 `ToolRegistry` 工具总数、统一 Executor 汇聚、`UnifiedToolService` 可调用 | 全通过 |
| L5 回归 | M1 46/46、M2 8/8 + 16/16、M3-A 7/7 + 4/4 | 零退化 |

隔离要求：测试全部在 `m3b_isolated/` 独立根、独立 SQLite、`127.0.0.1`；不读 `output/`、不读 `data/raw/`、不碰生产库。

---

## 10. 风险清单

| 编号 | 风险 | 等级 | 处置 |
|---|---|---|---|
| R-M3B-01 | 在 `main` 已有弱账本的情况下继续建强账本，M6 合并成本上升 | 高 | 已定 M6 超集+适配层方案；本阶段冻结账本接口不再变动 |
| R-M3B-02 | `collect_imaging_result` 需要已存在的 manifest，若 Agent 顺序错会失败 | 中 | 工具内显式返回 `manifest_missing`，不伪造；M3-C 用依赖声明保证顺序 |
| R-M3B-03 | 新工具写入 `output_root` 下，测试若误用生产 root 会污染正式产物 | 高 | 工具强约束 `output_root`；测试用独立 root；`collect` 拒绝 `sample_kind` 非隔离样本以外的覆盖 |
| R-M3B-04 | `run_segmentation` 真实推理耗时长（M2 实测 11.54s / 合成样本） | 中 | 保留 900s 超时；测试不强制每次都跑真实推理，真实链路由 M5 承担 |
| R-M3B-05 | `prepare_report` / `export_report` 的 `write` 但 `requires_confirmation=False`（M3-A R-2 未决） | 中 | 本阶段登记，M3-D §6.2 R-2 专项处理，不擅自改产品策略 |
| R-M3B-06 | 注册新工具后 `specs()` 变大，可能影响 system prompt 长度与 Router 选择 | 中 | `specs()` 字段不变；新增工具 description 精简；L5 回归覆盖 |
| R-M3B-07 | `main` 的 `workbench.html` 与 M1 视口冲突 | 中 | 本阶段不碰前端；M6 分区合并 |
| R-M3B-08 | 真实牙颌样本缺失，`collect_imaging_result` 只能用合成产物验证 | 高 | 明确标 `NOT_VERIFIED`，不得声称医学验证通过 |

---

## 11. Gate 0 结论

| 检查项 | 结果 |
|---|---|
| Git 现场与报告一致 | ✅ `af42dcf`，工作区干净 |
| 提交链完整可追溯 | ✅ 5 个标识全部定位 |
| M3-A 实现可复核 | ✅ 票据门禁、双重消费、参数摘要绑定均实测在位 |
| M2 适配层接口明确 | ✅ 8 个模块签名已记录 |
| ToolSpec 差距明确 | ✅ 3 缺失 / 4 等价 / 5 具备 |
| 并行分支冲突已登记 | ✅ C-01~C-08 |
| 保护文件状态 | ✅ `predictor.py` / `teeth_viewer_web.html` / `project_tools.py` / `registry.py` 自 `83c2897` 起 **零改动** |
| 未访问生产数据 | ✅ 全程只读 Git / 源码 |

**Gate 0：PASS。** 允许进入 M3-B1。
