# M3-B 最终报告：医学影像工具接入

- **计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-002
- **阶段**：M3-B（B0 预检 / B1 契约 / B2 接入 / B3 安全测试）
- **起始 HEAD**：`af42dcf`
- **执行日期**：2026-11-08
- **结论**：**M3-B PASS**

---

## 1. 阶段门禁（§4.6）

| §4.6 验收项 | 结果 | 证据 |
|---|---|---|
| ToolSpec 契约完整 | ✅ 12/12 可机器读取 | `M3B_TOOL_SPEC_CONTRACT.md`；`contracts_complete(domain="medical_imaging")=True` |
| 工具注册与实际实现一致 | ✅ 21 个工具，7 个影像工具均有真实 handler | `tests.json` 用例 01–02、34–69 |
| 所有工具输入输出可验证 | ✅ 输入由 pydantic 模型校验；输出声明 `output_schema` 并执行时强制 | 用例 45/69/70/71 |
| 所有工具经过统一 Executor | ✅ 单一 `ToolExecutor` 实例 | 用例 74–76 |
| 高风险工具无法绕过授权 | ✅ 无票据 / 跨计划 / 跨步骤 / 参数篡改 / 过期 / 撤销 / 伪造 全部拒绝 | 用例 26–33 |
| 所有执行具有审计信息 | ✅ `AuditLogger` 统一记录（含 `audit_metadata`） | 代码路径 + 用例 75 |
| 所有失败路径状态一致 | ✅ 8 类失败均返回明确错误码，无「失败当成功」 | 用例 18–25、55–60、66–70 |
| 不破坏 M1/M2 已有能力 | ✅ 46/46、8/8、16/16、7/7、4/4 | §5 回归表 |
| 测试通过率 100% | ✅ 76/76 | `logs/tests.json` |

---

## 2. 交付物清单

| 交付物 | 路径 | 状态 |
|---|---|---|
| 预检报告 | `docs/migration/v4_to_v5/M3B_PREFLIGHT_REPORT.md` | ✅ |
| ToolSpec 契约 | `docs/migration/v4_to_v5/M3B_TOOL_SPEC_CONTRACT.md` | ✅ |
| 工具注册报告 | `docs/migration/v4_to_v5/M3B_TOOL_REGISTRY_REPORT.md` | ✅ |
| 安全测试报告 | `docs/migration/v4_to_v5/M3B_SECURITY_TEST_REPORT.md` | ✅ |
| 最终报告 | 本文件 | ✅ |
| 实现 | `src/agent/tools/imaging_tools.py`（7 工具）<br>`src/agent/tools/v5_registry.py`（单一装配） | ✅ |
| 契约增强 | `src/agent/tools/registry.py`、`src/agent/tools/executor.py` | ✅ |
| 测试与样本 | `m3b_isolated/prepare.py`、`tests/run_all.py`、`logs/`、`sample_registry.json` | ✅ |
| 失败记录 | `m3b_isolated/failure_log.md`（F-M3B-01~05） | ✅ |

---

## 3. 真实实现清单（不是设计文档）

### 3.1 新增代码

| 文件 | 行数级 | 内容 |
|---|---|---|
| `src/agent/tools/imaging_tools.py` | ~640 行 | `ImagingToolbox`：7 个工具的参数模型、输出 Schema、handler、注册函数 |
| `src/agent/tools/v5_registry.py` | ~50 行 | `build_v5_registry()`：V4 工具 + 影像工具的单一装配入口 |

### 3.2 修改代码

| 文件 | 改动 | 是否保护文件 |
|---|---|---|
| `src/agent/tools/registry.py` | `ToolSpec` +3 可选字段 +5 方法；`contracts_complete()`；`contract_report()`；`call()` 加 2 个关键字参数 | 是（新增，非改语义）→ 已在报告中说明理由 |
| `src/agent/tools/executor.py` | `_check_json_schema()` + 输出契约强制校验 | 是（M3-A 已在此文件） |
| `src/server/app.py` | 装配点改用 `build_v5_registry`（3 行） | — |
| `src/server/v5_agent_api.py` | 兜底装配同上 | — |
| `src/agent/v5/agent_core.py` | `_default_registry` 同上 | — |

### 3.3 明确未修改

- `src/agent/tools/project_tools.py`（V4 14 个工具声明）
- `src/inference/predictor.py`
- `src/ui/teeth_viewer_web.html`
- `src/imaging/**`（复用，不改）
- `src/agent/backends/segmentation.py`
- `src/agent/schemas.py`
- `src/agent/qc.py`

---

## 4. 工具能力矩阵

| 工具 | 来源 | 权限 | 确认 | 幂等 | 真实依赖 |
|---|---|---|---|---|---|
| `validate_imaging_input` | 新增 | READ | ✗ | pure | `src/imaging/inputs` |
| `collect_imaging_result` | 新增 | SAFE_ACTION | ✓ | idempotent | `ImagingAdapter` + `ArtifactStore` + `qc.py` |
| `list_artifacts` | 新增 | READ | ✗ | pure | `ArtifactStore` |
| `get_artifact` | 新增 | READ | ✗ | pure | `ArtifactStore` + SHA-256 |
| `get_qc_report` | 新增 | READ | ✗ | pure | `ArtifactStore` + `qc_adapter` |
| `get_viewport_manifest` | 新增 | READ | ✗ | pure | `manifest_adapter` |
| `export_artifacts` | 新增 | SAFE_ACTION | ✓ | non_idempotent | `ArtifactStore` + zip |
| `run_segmentation` | V4 既有 | SAFE_ACTION | ✓ | unknown | `SegmentationBackend` |
| `detect_jaw` | V4 既有 | READ | ✗ | unknown | `JawClassifier` |
| `check_mesh` | V4 既有 | READ | ✗ | unknown | `qc.run_input_qc` |
| `run_quality_control` | V4 既有 | READ | ✗ | unknown | `qc.run_full_qc` |

（其余 10 个 V4 工具不变，见 `M3B_TOOL_REGISTRY_REPORT.md`）

---

## 5. 测试结果（原始日志）

| 套件 | 命令 | 结果 | 日志 |
|---|---|---|---|
| M3-B 工具安全 | `python m3b_isolated/tests/run_all.py` | **76/76 PASS** | `m3b_isolated/logs/tests.{log,json}` |
| M3-A 八项 P0 | `python m3_security/run_all.py` | **7/7 PASS** | `logs/reg_m3a.log` |
| M3-A HTTP | `python m3_security/test_http_regression.py` | **4/4 PASS** | `logs/reg_m3a_http.log` |
| M2 隔离单元 | `python m2_isolated/tests/run_all.py` | **8/8 PASS** | `logs/reg_m2_unit.log` |
| M2 浏览器 | `node m2_isolated/tests/e2e_m2.mjs` | **16/16 PASS** | `logs/reg_m2_e2e.log` |
| M1 浏览器全量 | `node .../m1_evidence/e2e_m1.mjs --phase=all` | **46/46 PASS** | `logs/reg_m1_e2e.log` |

全部 `EXIT=0`。

---

## 6. 遗留问题

| 编号 | 内容 | 等级 | 归属 |
|---|---|---|---|
| R-M3B-06 | V4 14 个工具未声明 `idempotency`；`run_segmentation` / `render_sample` 无 `output_schema` | 中 | M3-D §6.2 |
| R-M3B-05 | `prepare_report` / `export_report` 带 `write` 标签但 `requires_confirmation=False`（M3-A R-2 未决） | 中 | M3-D §6.2 R-2 |
| R-M3B-09 | 既有 `check_mesh` / `detect_jaw` / `run_segmentation` 的 `input_path` 未做根约束（`_validate_input_path` 只 resolve，不限制在 root 内） | **中高** | M3-D 专项 |
| R-M3B-02 | `collect_imaging_result` 依赖已存在的 `manifest.json`，调用顺序错时报 `manifest_missing` | 低 | M3-C 用依赖声明保证顺序 |
| R-M3B-07 | `main` 的 `workbench.html` 与 M1 视口冲突 | 中 | M6 |
| R-M3B-08 | 真实牙颌几何 / FDI 语义 / 分割质量仍 `NOT_VERIFIED` | 高 | M5（需合规样本） |
| C-01 | 双授权账本（本分支 `authorization.py` vs `main` `confirmation.py`） | 高 | M6 §9.2 |

### R-M3B-09 补充说明（本轮新发现）

`project_tools._validate_input_path()` 只做 `Path(input_path).resolve()` + 扩展名白名单，**不校验路径是否在项目根内**。这意味着 `run_segmentation` / `check_mesh` / `detect_jaw` 可以读取磁盘上任意 `.obj/.stl/.ply` 文件。

- 这不是本轮引入的，属 V4 既有行为。
- 新增的 7 个影像工具**全部**经 `safe_join` 做根约束，不存在同类问题。
- 处置：不在 M3-B 擅自改 V4 工具（会改变既有调用契约），登记为 M3-D 安全专项，方案候选：① 在 `_validate_input_path` 内加 `is_relative_to(root_dir)`；② 在 Registry 层加声明式路径守卫。

---

## 7. 与 M3-A / M2 的边界

- **未重写 M3-A**：`authorization.py` 一行未改，票据语义、消费逻辑、审计格式全部保持。
- **未改 M2 适配层**：`src/imaging/**` 零改动，只作为工具的真实实现被调用。
- **未碰 V4 算法**：`predictor.py`、`segmentation.py`、`qc.py`、`schemas.py` 零改动。
- **未碰前端**：本阶段零前端改动。

---

## 8. 下一步

**M3-C：Agent 完整调用链**。

前置已就绪：7 个工具可经统一 Executor 调用，票据门禁可用。
需要新增：意图识别扩展（医学影像意图）、参数收集与澄清、文件引用解析、依赖顺序编排、十类场景测试。

M3-B 未完成的**不**伪装完成：真实分割的医学正确性、FDI 医学语义、`cut` 模式效果仍为 `NOT_VERIFIED`（无合规样本）。
