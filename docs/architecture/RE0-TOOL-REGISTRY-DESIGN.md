# RE0-TOOL-REGISTRY-DESIGN — 工具注册中心设计与实现

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001（Phase 2/5 交付）
基线：`feature/v5-central-intelligence-001` @ `8c35a81`

---

## 1. 设计立场：收敛而非重建

RE.0 已有成熟的 ToolRegistry（`src/agent/tools/registry.py`：ToolSpec + 状态门禁 + 票据门禁 + pydantic 双向校验 + 审计）。本任务**不新建第二套注册中心**（任务书 §4.3 铁律），只做三件事：

1. **补注册**：缺牙分析工具化 + 修复/CBCT 预留契约；
2. **统一目录出口**：`brain/prompts.build_tool_catalog()` 以 `capability_report()` 为唯一状态来源——状态语义绝不允许由「是否注册」推导；
3. **暴露词表**：`/api/v5/capabilities` 下发 `states`（任务/计划状态单源，前端不得二次硬编码）。

## 2. 注册清单（24 工具，全部真实）

| 域 | 工具 | 状态 | 确认 | 说明 |
|---|---|---|---|---|
| V4 项目 | list_samples / get_sample_info / get_metrics / get_render_summary / detect_jaw / check_mesh / explain_fdi / search_docs / run_quality_control / query_task_history | AVAILABLE | 否 | 真实读路径 |
| V4 项目 | run_segmentation | AVAILABLE | ✓ 900s | 自研 UNet3D 生产链 |
| V4 项目 | render_sample / prepare_report / export_report | AVAILABLE | ✓ | 真实渲染/打包 |
| 影像 | validate_imaging_input / list_artifacts / get_artifact / get_qc_report / get_viewport_manifest | AVAILABLE | 否 | 12 项契约完备 |
| 影像 | collect_imaging_result | AVAILABLE | ✓ | 幂等登记 |
| 影像 | export_artifacts | AVAILABLE | ✓ | 显式 non_idempotent |
| **缺牙（本任务新增）** | **missing_tooth_analysis** | **AVAILABLE** | ✓ 120s | src/missing 七态引擎 v1；status_reason 如实声明「修复体/阻生检测器未接入，UNDETERMINED 占比预期偏高」；model_info.model=None（无 trained 模型） |
| **预留（本任务新增）** | **dental_restoration** | **NOT_IMPLEMENTED** | — | 六类业务边界已在契约调查预留；执行器拒绝执行 |
| **预留（本任务新增）** | **cbct_reader** | **NOT_IMPLEMENTED** | — | 审计 G7：无 CBCT/DICOM 能力，如实登记 |

## 3. 状态语义（与任务书 §6.3 的映射）

RE.0 既有四态枚举 `ToolStatus`（protocol.py:99-105）即注册状态词表：

| 任务书用语 | RE.0 实现 | 语义 |
|---|---|---|
| READY | AVAILABLE | 真实能力已接入且可用 |
| NOT_CONFIGURED | NOT_IMPLEMENTED | 接口预留、能力未接入 |
| DISABLED | （暂无使用场景，保留） | 主动关闭 |
| UNAVAILABLE | UNAVAILABLE | 已实现但环境不可用（如权重缺失） |
| RUNNING / FAILED | （执行态，归 tasks/steps 词表） | 运行时状态不入注册态 |

**禁止 NOT_CONFIGURED 显示成 READY 的机制**：`build_tool_catalog()` 直接读 `capability_report()` 的 status 字段，模型目录与执行器门禁（executor.py:129-139）同源。单测 `test_central_intel_tools.py` 验证 dental_restoration 在目录中显示 NOT_IMPLEMENTED 且决策校验拒选。

## 4. 缺牙工具契约（missing_tooth_analysis）

```json
输入:  {"sample_id": "00OMSZGW", "jaw": "lower|upper|auto", "save_report": true}
输出:  {"sample_id", "jaw",
        "findings": [{"fdi", "state", "confidence", "rationale",
                      "position_estimate", "evidence[]"}],
        "summary": {"state_counts", "unmatched_candidates"},
        "report_path", "warnings[]",
        "model_info": {"engine", "model": null, "source": "RE0_SELF_TRAINED_EVIDENCE"}}
```

- 七态：PRESENT / MISSING / SUSPECTED_MISSING / UNDETERMINED / OUT_OF_SCAN / IMPACTED_OR_UNERUPTED / UNSUPPORTED（任务书 §9.1 状态体系逐项落实）
- 证据链 v1：E1 分割产物质心（只读引用）+ E3 邻间隙比 + E2 嵴顶骨证据（读原始网格，与分割独立）+ 弓曲线插值（明确标注非真实缺牙中心）
- 独立性：骨证据直接读 `manifest.input.path` 原始网格——不强制依赖分割成功才有证据（任务书 §9.1）
- 报告落盘：`output/<sample>/missing/missing_analysis.json`；HTTP 只读端点 `GET /api/v5/samples/<sid>/missing`（未分析 → 404 not_analyzed，不编造）

## 5. 预留契约（任务书 §9.2）

`dental_restoration` 入参预留（pydantic 已冻结）：`sample_id / target_fdi[] / restoration_type(filling|crown|bridge|implant|prosthesis_design|unspecified) / available_segmentation / defect_notes`。**业务边界**：六类修复不统称「补牙模型」，类型枚举写进 schema 描述。

纵深防御：状态门禁先拒（executor:129-139）；handler 兜底抛 `not_configured`（即便未来误改状态也不会产生假结果）。测试验证两条路径都拒绝。

## 6. 决策循环的目录注入

V5Brain 的工具目录构建（`src/agent/v5/brain/prompts.py`）：

```
- cbct_reader [NOT_IMPLEMENTED] 读取 CBCT/DICOM 原始影像基础信息——预留契约…｜未接入原因：系统当前无 CBCT/DICOM 解析能力（审计 G7）…
- missing_tooth_analysis [AVAILABLE] 对已分割样本执行缺牙分析…（需用户确认）
- dental_restoration [NOT_IMPLEMENTED] 牙齿修复设计——预留契约…｜未接入原因：…
```

模型在目录中**直接看到**未接入状态与原因 → 决策层就不会选择不可用工具；即便选了，`validate_decision(available_tool_ids=...)` 与执行器门禁双兜底。

## 7. 与任务书 §6.2 契约字段的对照

任务书示意字段 → RE.0 实际（ToolSpec）：tool_id=name ✓、description ✓、version ✓、status ✓、input_schema=arguments_model（pydantic 自动生成）✓、output_schema（imaging+missing 已声明，V4 工具为已登记遗留差距 M3-B）△、required_permissions=permission（READ/SAFE_ACTION/DANGEROUS）✓、timeout_seconds=timeout_s ✓、supports_async（执行模型=同步+后台线程两种编排）✓、supports_cancel（步骤级 should_cancel；V5 chat 同步路径无取消=已登记缺口 G12）△、model_info（missing 工具已带；其余按需）△。
