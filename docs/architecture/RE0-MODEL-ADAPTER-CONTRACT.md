# RE0-MODEL-ADAPTER-CONTRACT — 专业模型统一适配协议

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001（Phase 2/5 契约面）
基线：`feature/v5-central-intelligence-001` @ `8c35a81`

---

## 1. 适配协议核心：专业模型以「工具」为单位接入

未来任何专业模型（缺牙识别、牙齿修复、根管分析、牙周骨分析……）接入 RE.0 的唯一路径：

```
模型权重/服务
  → 包装为 ToolSpec（本契约）
  → 注册进 ToolRegistry（build_v5_registry）
  → 自动出现在：执行器门禁 / 能力报告 / V5Brain 模型目录 / HTTP 能力端点
  → 4B 即可决策调用，无需改 Agent 核心
```

**这正是任务书第十七章的验收愿景：新模型按契约注册接入，不推翻中央智能控制架构。**

## 2. ToolSpec 契约字段（注册时必须声明）

| 字段 | 必填 | 说明 |
|---|---|---|
| name (tool_id) | ✓ | 全局唯一，小写下划线/点分 |
| description | ✓ | 给 4B 看的能力描述（≤200 字，写清输入前提） |
| permission | ✓ | READ / SAFE_ACTION / DANGEROUS（DANGEROUS 默认拒绝注册） |
| arguments_model | ✓ | pydantic 模型（自动生成 input schema + 执行器校验） |
| handler | ✓ | 真实实现；异常抛 ToolExecutionError（code 分类） |
| requires_confirmation | ✓ | 有副作用即 True（写库/写盘/GPU 重活） |
| timeout_s | ✓ | 单次调用上限 |
| **version** | ✓ | 模型/实现版本 |
| **status** | ✓ | AVAILABLE / DEGRADED / UNAVAILABLE / NOT_IMPLEMENTED——显式声明，禁止由注册推导 |
| **status_reason** | 状态≠AVAILABLE 时必填 | 未接入原因/限制（透传到模型目录与 UI） |
| **idempotency** | ✓ | pure / idempotent / non_idempotent / unknown |
| side_effects / dependencies | ✓ | 副作用与依赖清单 |
| output_schema | medical_imaging 域必填 | 执行器强制核对的出参契约 |
| audit_metadata | ✓ | data_class 等审计标注 |

## 3. model_info 溯源规范

接入真实模型时必须随输出携带（参照 missing_tooth_analysis 实现）：

```json
"model_info": {
  "engine": "实现/引擎说明",
  "model": "模型名或 null（纯规则/几何引擎）",
  "source": "RE0_SELF_TRAINED | EXTERNAL_*（外部模型仅限对照实验沙箱）",
  "note": "能力边界诚实说明"
}
```

铁律（任务书 §3.4 / RE0-MODEL-PRIORITY-001）：自研分割模型是唯一生产分割来源；manifest.model.source="RE0_SELF_TRAINED" 已在 SegmentationBackend 落盘；外部模型无生产路径（test_model_priority 守卫）。

## 4. 三个已注册的适配样本

1. **missing_tooth_analysis**（AVAILABLE，真实几何证据引擎 v1）——真实接入范本：ToolSpec 包装 + 票据门禁 + output_schema + model_info 如实（model=None）+ status_reason 声明 v1 限制。
2. **dental_restoration**（NOT_IMPLEMENTED）——预留范本：业务边界六类写进 schema 描述、handler 兜底拒绝、状态门禁先行。
3. **cbct_reader**（NOT_IMPLEMENTED）——缺口如实范本：审计 G7（无 CBCT/DICOM 能力）写进 status_reason，模型目录与 UI 直接可见。

## 5. 接入 checklist（未来模型执行）

- [ ] pydantic 入参模型 + output_schema（medical_imaging 域强制）
- [ ] 真实 handler（禁止测试替身冒充；失败抛 ToolExecutionError）
- [ ] 确认语义 / 超时 / 幂等声明
- [ ] status + status_reason（未就绪绝不标 AVAILABLE）
- [ ] model_info 溯源 + manifest 关联（如产出产物）
- [ ] 注册进 build_v5_registry（或独立 register_xxx_tools）
- [ ] 单测：真实调用 + 门禁拒绝路径 + 契约自检（参照 tests/test_central_intel_tools.py）
- [ ] 4B 目录冒烟：build_tool_catalog 后状态正确显示
- [ ] （可选）工作区页面：按 missing.html 模式——真实数据渲染 + 未接入空态
