# V4.3 架构设计

> 依据：audit_report.md 根因 R1~R6 ｜ 原则：最小改动、复用现有模块、不破坏 V4.1/V4.2

## 1. 身份配置（M1）

`src/agent/config/assistant_identity.py`（Python 模块，**不引入 pyyaml 依赖**——项目无 yaml 解析器，任务书 §3.1 允许按现有代码风格调整）：

- `get_identity()` → dict：id/name/project/role/description/limitations（静态权威）；
- `get_model_info()` → 动态读取 `src/agent/vlm/qwen2vl.py` 的 Qwen2VLClient.info 或模型目录 config.json（运行时真实值，模型切换自动跟随）；
- `identity_prompt()` → 渲染为系统提示词片段（供降级回答/直接回答使用）。

## 2. 能力注册表（M2）

`src/agent/capabilities/registry.py`：**只读聚合**，不改 ToolRegistry/MCP/Skills：

- `get_capabilities()` → 列表：name/status(四态)/description/evidence/source；
  - 工具类：来自 ToolRegistry.list（13 个，READ→AVAILABLE、SAFE_ACTION→AVAILABLE(DEGRADED 需确认)、DANGEROUS→UNAVAILABLE 不注册）；
  - Skills：8 个 AVAILABLE（122 项测试证据）；
  - MCP：stdio 按需拉起 → AVAILABLE（连接状态 not_applicable 如实）；
  - 视觉理解：NOT_IMPLEMENTED（视觉塔未训练——诚实）；
  - 自动微调：UNAVAILABLE（DANGEROUS 权限+需人工授权）；
- `get_capability_summary()` → 面向用户的中文说明；
- `check_capability(name)` → 单项查询。

## 3. 意图分类与路由（M3）

`router.route()` 在权限/视觉拦截之后、sample 旁路之前插入 `_detect_intent()`：

```text
优先级：权限 → 视觉 → 意图{IDENTITY, CAPABILITY, GENERAL} → sample 旁路 → planner → classify(旧) → 检索回退
```

- IDENTITY：正则（你是谁|你叫什么|什么助手|什么模型|你基于什么|你是通用|介绍.*自己）→ 身份配置回答（completed）；
- CAPABILITY：（你能做什么|有什么能力|你会.*吗|可以.*吗|支持.*吗 且含"你"）→ 能力注册表摘要/check 单项（completed）；
- GENERAL：你好|谢谢|再见|拜拜 → 友好短答（completed，不触发检索）；
- PROFESSIONAL_QA/PROJECT_KNOWLEDGE/TOOL_OPERATION：沿用现有链路（planner/skill/检索）。

## 4. 未命中降级（M4）

`_answer_with_rag` 重构：

1. 命中片段 → 现行为（RAG 合成+来源）；
2. **命中为空 → 降级**：切换 system（身份提示 + "项目资料中未找到该问题的专门记录；以下回答基于通用知识，涉及 RE.0 具体实现细节请以项目文档为准"）→ 4B 直接回答 → 状态标 `fallback_answered`；
3. "项目文档检索未命中"文案**删除**（R3 消除）。

回答状态沿用现有 status 字段（completed/retrieved/blocked/failed/ambiguous）+ 新增 `fallback_answered`（V4.3 §6.2 映射：ANSWERED/RETRIEVED/TOOL_EXECUTED→completed；KNOWLEDGE_NOT_FOUND→不再暴露，降级为 fallback_answered；PERMISSION_REQUIRED→blocked；CAPABILITY_UNAVAILABLE→completed+说明）。

## 5. 测试矩阵

`tests/test_assistant_identity.py`(I01-06) / `test_capability_registry.py`(C01-08 抽核) / `test_intent_routing.py`(R01-08) / `test_fallback.py`(F01-08)。
