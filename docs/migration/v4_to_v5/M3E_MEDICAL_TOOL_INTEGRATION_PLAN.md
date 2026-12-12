# M3-E 医学工具接入清单与 Agent 集成方案

- 文档编号：`RE0-V5-M3E-MEDICAL-TOOL-INTEGRATION-PLAN-001`
- 关联审计：`M3E_AGENT_TOOLCHAIN_AUDIT.md`
- 基线：`feature/v5-ui-morphicons-001` @ `abf0e4d`（改动未提交）
- 备份：`ai_iteration_dental/old_versions/round_r09_m3e_agent_tool/`
- 约束：保持 V5 Agent-first；只经 `ToolRegistry` / `ToolExecutor`；不自建平行工具系统；
  不改授权内核；不启用真实执行/不可逆副作用；不使用真实患者数据做测试断言。

---

## 1. 医学工具清单（现状快照，29 工具中的医学相关部分）

图例：**权限**＝`ToolSpec.permission`；**确认**＝`requires_confirmation`（必须服务端票据）；
**状态**＝`capability_report()` 实测值；**→Agent**＝规则侧（`_ACTION_ALIASES`）是否可达。

### 1.1 影像域（`medical_imaging`，7 项，契约完备）

| 工具 | 职责 | 输入（pydantic） | 校验要点 | 输出结构（关键字段） | 权限 | 确认 | 状态 | 错误码 | 依赖 | →Agent |
|---|---|---|---|---|---|---|---|---|---|---|
| `validate_imaging_input` | 输入文件校验 | `path`(相对根), `max_mb≤8192` | `safe_join` 根约束、格式白名单、大小上限、真实网格解析、SHA-256 | `ok, rel_path, format, size_bytes, sha256, vertices, faces, extents` | READ | 否 | AVAILABLE | `path_escape/invalid_input/file_too_large` | — | ✅ `validate` |
| `run_segmentation`（V4 既有） | 分割 | `input_path, jaw, mode, output_dir` | 路径根约束 + 枚举 | 分割结果（`sample_id/output_dir/fdi_ids/detected`） | SAFE_ACTION | 是 | AVAILABLE | V4 原生码 | 模型权重 | ✅ `segment` |
| `collect_imaging_result` | 扫描→登记→QC→视口 manifest | `sample_id, input_path?` | `sample_id` 白名单、manifest 必须先存在、adaptor 判定 success、manifest 落盘 | `sample_id, status, artifact_count, qc{overall,types}, viewport_manifest{schema,object_count,validation_issues}, consistency` | SAFE_ACTION | 是 | AVAILABLE | `manifest_missing/imaging_adapter_error/viewport_manifest_missing` | `manifest.json,tooth_*.stl,glb` | ✅ `collect` |
| `list_artifacts` | 产物查询 | `sample_id?, kind?, fdi_id?, limit, offset` | FDI 合法性（契约层）、分页边界 | `count,total,has_more,artifacts[]` | READ | 否 | AVAILABLE | `invalid_fdi` | 产物库 | ✅ `artifacts` |
| `get_artifact` | 单产物元信息 + 完整性 | `artifact_id` | 登记记录存在、文件存在、SHA-256 一致 | `artifact,file_exists,sha256_matches` | READ | 否 | AVAILABLE | `artifact_not_found/artifact_file_missing/artifact_integrity_mismatch` | 产物库 | ✅ `artifact` |
| `get_qc_report` | 持久化 QC 报告 | `sample_id, overall?` | 样本白名单、四态不降级 | `overall,count,reports[],types` | READ | 否 | AVAILABLE | 查询空结果→`NOT_EVALUATED` | 产物库 | ✅ `qc_report` |
| `get_viewport_manifest` | 读视口 manifest | `sample_id` | 契约校验 `validate_viewport_manifest` | `schema,sample_id,object_count,manifest,validation_issues` | READ | 否 | AVAILABLE | `viewport_manifest_invalid` | collect | ✅ `manifest` |
| `verify_sample_artifacts` | 磁盘级结果自检 | `sample_id` | manifest FDI ↔ STL/GLB 成对、STL 结构、GLB magic、登记库双向一致（SHA-256）、牙数提示 | `ok,teeth_in_manifest,pairs_complete,stl_missing[],glb_missing[],consistency_ok,problems[]` | READ | 否 | AVAILABLE | `manifest_missing/manifest_invalid` | manifest+产物库 | ✅ `verify` |
| `export_artifacts` | 产物 zip 导出 | `artifact_ids[] 或 sample_id, dest_name?` | 二选一校验、限长、路径根约束、SHA-256 复核、拒绝覆盖 | `zip_rel_path,zip_sha256,size_bytes,count,items[]` | SAFE_ACTION | 是 | AVAILABLE | `export_exists/nothing_to_export/integrity_mismatch` | 产物库 | ✅ `export_artifacts` |

### 1.2 缺牙域（1 项）

| 工具 | 职责 | 输入 | 校验 | 输出 | 权限 | 确认 | 状态 | 依赖 | →Agent |
|---|---|---|---|---|---|---|---|---|---|
| `missing_tooth_analysis` | 七态证据链缺牙分析 | `sample_id, jaw(lower/upper/auto), save_report` | 样本目录存在、manifest 存在、jaw 可解析（auto 失败即报错） | `sample_id,jaw,findings[{fdi,state,confidence,rationale,position_estimate}],summary,report_path,warnings,model_info` | SAFE_ACTION | 是（写报告） | AVAILABLE | `manifest.json,tooth_*.stl` | ❌ 无别名 |

### 1.3 修复域（3 项）

| 工具 | 职责 | 输入 | 校验 | 输出 | 权限 | 确认 | 状态 | 备注 | →Agent |
|---|---|---|---|---|---|---|---|---|---|
| `restoration_status` | 修复现状/需求清单（只读） | `sample_id` | 样本目录存在 | `version,records{},needs{},capability,generated_at` | READ | 否 | AVAILABLE | 无 `output_schema` | ❌ 无别名 |
| `restoration_record` | 牙位修复记录写入 | `sample_id, fdi, restoration_type, need_status, material?, surfaces?, note?` | 枚举白名单（`HUMAN_WRITABLE_*`）、版本化写 | `sample_id,fdi,version,detector_status,note` | SAFE_ACTION | 是 | AVAILABLE | 无 `output_schema`（G8） | ❌ 无别名 |
| `restoration_plan` | 方案记录单生成 | `sample_id` | 必须有 `CONFIRMED_NEED` | `sample_id,plan_path,plan_items,check_items,treated_items` | SAFE_ACTION | 是 | AVAILABLE | 无 `output_schema`（G8）；非 CAD 指令 | ❌ 无别名 |

### 1.4 全链路域（1 项，试点）

| 工具 | 职责 | 输入 | 校验 | 输出 | 权限 | 确认 | 状态 |
|---|---|---|---|---|---|---|---|
| `dental_case_pipeline` | 复用已分割产物，一次给出缺牙判断 + 可用跨度 + 邻牙倾斜 + 修复几何建议 + 碰撞率 + UI 深链 | `sample_id, jaw(lower/upper/auto), include_findings` | 样本目录存在；jaw 解析（现状有静默兜底 → G9）；产物阶段失败由 `run_full_chain` 返回 error_code | `sample_id,jaw,mode,tooth_count,missing_summary{missing,suspected_missing,undetermined,out_of_scan,present},gaps[{fdi,state,span_state,available_mm,expected_mm,ratio,neighbor_tilt_deg}],restoration_plans[{fdi,prosthesis_type,recommendation,crown_width_mm,min_clearance_mm,occlusal_clearance_mm,warnings}],collision_rate,timings,ui_link,advisory_only,note,warnings` | READ | 否 | AVAILABLE（实测导入失败 → G4） |

### 1.5 预留（2 项，`NOT_IMPLEMENTED`，不得改为可执行）

`cbct_reader`（无 CBCT/DICOM 解析能力）、`dental_restoration`（CAD 修复设计未研发）。
二者必须保持「可发现、不可选、可解释」。

---

## 2. 试点选择：`dental_case_pipeline`（只读）

| 判据 | 结论 |
|---|---|
| 风险 | `READ` + `idempotency=pure` + 零副作用 + 无需票据 → 不触碰授权/确认路径 |
| 离线可验证 | 依赖已分割产物（合成夹具即可构造），不跑模型、不下载 |
| 覆盖面 | 一次调用覆盖 4 段真实算法，足以证明「意图→规划→执行→评估→呈现」全链路 |
| 复用 | 全部委托 `src/services/dental_chain` + `src/missing` + `src/restoration`，零复制 |
| 不完全性 | 不写任何文件；缺牙报告由后续 `missing_tooth_analysis`（需确认）承担 |

**明确的非目标（本轮不做）**：`restoration_record/plan`、`missing_tooth_analysis`（均需确认+写盘）、
CAD/检测器能力、多工具链编排、brain 通道强制启用。

---

## 3. 集成方案（只碰四处接线 + 两处缺陷修复）

### 3.1 目标调用链

```
用户："检查病例 X 有没有缺牙"
  → intent.classify            DENTAL_ANALYSIS（新意图，含 jaw 解析）
  → capability_resolver        dental_analysis → dental_case_pipeline（新别名）
  → planner_v5.build_plan      单步：action=dental_case_pipeline, args={sample_id, jaw, include_findings}
  → V5Executor.execute         UnifiedToolService.call → ToolExecutor（参数校验/能力门禁/审计/输出契约）
  → dental_case_pipeline       run_full_chain(reuse) → missing + span + restoration.geometry
  → executor_v5._evaluate      summary={tooth_count, missing_summary, gaps, plans, ui_link, advisory}
  → agent_core._summarize      中文答复：缺牙计数 + 跨度 + 建议条数 + 查看入口 + 免责声明
  → TaskService                task_events 落库（step_started / step_succeeded / task_finished）
```

### 3.2 变更清单（试点）

| # | 文件 | 变更 | 目的 |
|---|---|---|---|
| C1 | `src/services/dental_chain.py` | 模块顶部补 `src/` 到 `sys.path`（与 `src/config.py:24-26` 同一既有做法，含注释） | 修 G4：让工具在 pytest/CLI/Agent 直调进程可导入；不改任何算法 |
| C2 | `src/agent/tools/chain_tools.py` | jaw 解析 fail-closed（无 manifest.jaw 且未显式指定 → `jaw_unresolved`）；非法枚举报 `invalid_arguments`；返回 `jaw_source` 与 warning | 修 G9：绝不静默按「下颌」出结论 |
| C3 | `src/agent/v5/intent.py` | 新增 `DENTAL_ANALYSIS` 意图 + 高特异性正则（缺牙/缺失牙/全链路/跨度/邻牙/修复几何建议）；`is_task` 纳入；复用 `_detect_jaw` | 修 G1 |
| C4 | `src/agent/v5/capability_resolver.py` | `_ACTION_ALIASES["dental_analysis"] = "dental_case_pipeline"` | 修 G2（试点工具） |
| C5 | `src/agent/v5/planner_v5.py` | `build_plan` 增加 DENTAL_ANALYSIS 分支：能力不可用→`PlanningError`；无样本→可操作错误提示 | 生成真实步骤 |
| C6 | `src/agent/v5/executor_v5.py` | `_evaluate` 增加 `dental_case_pipeline` 分支：要求 `sample_id` 且 `tooth_count>0`；把真实计数/跨度/建议/`ui_link`/`advisory_only` 带进 summary；`problems` 不隐藏 | 修 G3 |
| C7 | `src/agent/v5/agent_core.py` | `_summarize` 增加牙科摘要分支；`RESTORATION` 直答改为**当前真实边界**（人工记录/方案汇编可用，CAD/检测器未接入，试点入口指引） | 修 G6；结果可读 |
| C8 | `src/agent/tools/unified.py` | `UnifiedToolService` 接受并透传 `AuditLogger`（默认从 registry 复用既有 `output/_agent/audit.jsonl`） | 修 G5 |
| C9 | `tests/test_m3e_dental_agent_integration.py` | 新增：合成夹具（manifest + 14 颗 STL）+ 干净 sys.path 子进程导入 + 意图/规划/执行/评估/汇总 + 授权零变更断言 | 自动化验收 |
| C10 | `ai_iteration_dental/gates/eval_agent_tool_gate.py` | 新增独立门禁：隔离端口起服务 → `/api/v5/chat` 真实问答 → 任务/事件落库核对 → 无头 Chrome 渲染 `agent.html` 验证答复真实出现 | UI 集成验证（不修改既有 `eval_ui_gate.py`） |

> C8 的取舍：`AuditLogger` 写 `output/_agent/audit.jsonl`（既有文件、既有格式），
> 不新建审计存储；若写盘失败按既有语义静默跳过（`executor.py:118-119`），不阻断执行。

### 3.3 安全边界核对（试点不改动）

| 门禁 | 试点行为 |
|---|---|
| 参数校验 | 由 `ToolExecutor` 用 `CasePipelineArgs` 校验（pydantic） |
| 能力门禁 | `NOT_IMPLEMENTED/UNAVAILABLE` 一律不执行（试点工具 AVAILABLE） |
| 确认票据 | 试点工具 `requires_confirmation=False`，不产生、不消费票据；授权内核零改动 |
| 路径守卫 | 工具内部 `safe_join` 约束 `output/<sample_id>`；`sample_id` 正则白名单 |
| 输出契约 | 试点工具未声明 `output_schema`（G8 同族）→ 由 `_evaluate` 的真实字段断言兜底 |
| 副作用 | 零写盘（`run_full_chain` reuse 模式不写文件） |
| 审计 | 任务事件（已有）+ 工具级 JSONL（C8 补齐） |

---

## 4. 测试与验收计划

### 4.1 自动化（离线、合成数据）

1. **导入独立性**：子进程 `cwd=repo_root`、不预置 `src/`，`import src.agent.tools.chain_tools` 成功。
2. **夹具构造**：临时目录 `output/<sample>/` 写 `manifest.json`（jaw=lower，fdi_ids 14 颗，含 `input.path`）+ `tooth_<fdi>.stl`（trimesh icosphere，质心按 `SLOT_T` 布位）。
3. **意图**：5 条牙科措辞 → `dental_analysis`；3 条非牙科措辞（质检/导出/分割）→ 原意图不变。
4. **规划**：有样本 → 1 步 `dental_case_pipeline`；无样本 → `PlanningError` 且提示可操作。
5. **执行**：`V5Agent.handle`（`RE0_AGENT_BRAIN=off`）→ `type=task_result`，报告 `status=completed`，摘要含真实牙数/缺牙计数。
6. **评估**：工具返回 `tooth_count=0` 的伪造结果 → 步骤 `failed`（不谎报成功）。
7. **jaw fail-closed**：manifest 无 jaw + `jaw=auto` → 工具 `ok=false, error_code=jaw_unresolved`。
8. **授权零变更**：试点计划中不含 `needs_confirmation` 步骤；`GrantAuthority.pending_count()` 前后不变。
9. **回归**：`pytest tests/` 全量 + 既有 node 守卫（`eval_ui_gate.py` 基线）对比，只允许既有失败。

### 4.2 真实浏览器（UI 集成验证）

`eval_agent_tool_gate.py`：隔离端口起 `run.py` → `POST /api/v5/chat`（含不确定样本/缺样本两种）
→ 无头 Chrome 渲染 `/v5/pages/agent.html` 并读取 DOM，断言答复文本中出现真实数字与
「不替代临床诊断」声明，且无 `NaN` / `undefined` / 错误面板。

### 4.3 回滚

```
python ai_iteration_dental/tools/snapshot.py rollback --round r09_m3e_agent_tool
```

只恢复「当前 SHA-256 == 本轮修改后 SHA-256」的文件；任何外部改动一律
`ROLLBACK_CONFLICT` 并停止，绝不覆盖他人成果。

---

## 5. 分阶段路线

| 阶段 | 内容 | 状态 |
|---|---|---|
| **M3-E1** | 审计 + 本方案 + 试点 `dental_case_pipeline` 接线（C1–C10） | 本轮执行 |
| M3-E2 | 契约卫生：牙科工具显式 `status`、`restoration_*` 输出契约、`contracts_complete` 覆盖 `dental_*` 域 | 待批 |
| M3-E3 | 需确认工具接入：`missing_tooth_analysis`（写报告）→ 票据与工作流授权全链验证 | 待批 |
| M3-E4 | 修复记录/方案 + 多工具链（缺牙 → 方案 → 导出）连续调用 | 待批 |
| M3-E5 | brain 通道牙科场景复评（4B 真实服务），与规则侧结论对齐 | 待批（需 GPU 服务） |

---

## 6. 风险登记

| 编号 | 风险 | 影响 | 缓解 |
|---|---|---|---|
| R1 | 新增意图误吞既有意图措辞 | 质检/检视请求被改派 | 正则高特异性 + 单元测试覆盖既有 15 类；意图判定顺序放在 QC/INSPECT 之前但仅匹配强词 |
| R2 | `sys.path` 引导副作用 | 极少数同名模块被遮蔽 | 只**追加**（`insert(0)` 与 `config.py` 一致，且 `SRC_DIR` 已在本仓库约定内）；不影响 Flask 既有顺序 |
| R3 | 真实样本缺 `manifest.json` | 牙科分析不可用 | fail-closed + 明确提示「未记录颌位，请说明上颌/下颌」；不猜 |
| R4 | 工具级审计写盘失败 | 审计缺条 | 沿用 `executor.py` 既有 `except OSError: pass`，不阻断；失败可在任务事件层追溯 |
| R5 | 汇总文本被误读为临床诊断 | 合规风险 | 摘要固定携带「辅助分析，不构成临床诊断」+ `advisory_only` 透传 |
