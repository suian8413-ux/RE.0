# V4.3 阶段一审计报告：身份问题的根因分析

> 时间：2026-11-05 ｜ 基准：`a027b99` ｜ 状态核验：Git main/工作区仅 1 个日志文件改动（v42_flask.log）
> 复现证据：`POST /agent/v3/chat {"message":"你是谁？"}` → `status=retrieved`，`reply="项目文档检索未命中。可换个说法，或使用明确的操作指令（如"列出病例"）。"`

## 1. 完整调用链（实测确认）

```text
用户："你是谁？"
→ scripts/agent_pipeline.py AssistantPipeline.answer
→ src/agent/router/router.py route()
   ① 权限意图 ✗ ② 视觉意图 ✗ ③ sample 旁路 ✗ ④ planner 模板 ✗
   ⑤ classify("你是谁？") → skill_registry.match_query 无触发词
      → kind="unknown"                        【根因 R1：无身份/能力/闲聊意图】
   ⑥ unknown → _retrieval_fallback（代码搜索）→ 命中差
      → status="retrieved"
→ pipeline._answer_with_rag("你是谁？")          【pipeline.py:123】
   ⑦ search_expanded 命中无关片段（manifest FAQ/项目是什么）
   ⑧ RAG_SYSTEM 强制"仅依据片段回答"             【根因 R2】
   → 4B 依据无关片段无法回答身份 → 生成"未命中"式回答
   另：命中为空时 _answer_with_rag 直接 return
      "项目文档检索未命中。可换个说法……"        【根因 F-A：未命中当最终回答】
```

**实测输出**：`reply="项目文档检索未命中。可换个说法，或使用明确的操作指令（如"列出病例"）。"`——与用户报告完全一致。

## 2. 根因清单（全部列出，非表面现象）

| # | 根因 | 位置 | 说明 |
|---|---|---|---|
| R1 | **意图体系缺失**：classify 仅做 Skill 触发词匹配，无 IDENTITY/CAPABILITY/GENERAL/PROFESSIONAL_QA 分类 | `src/agent/router/classifier.py` | 身份问题被当作项目知识检索 |
| R2 | **RAG 强约束**：system 提示"仅依据片段回答，片段之外不要使用"——片段与问题无关时模型被禁止回答 | `scripts/agent_pipeline.py RAG_SYSTEM` | 检索质量差 → 必然拒答 |
| R3 | **未命中即终止**：`_answer_with_rag` 命中为空直接 return "项目文档检索未命中…"，无降级到模型直接回答 | `scripts/agent_pipeline.py _answer_with_rag` | KNOWLEDGE_NOT_FOUND 被当成最终回答（V4.3 §6.1 第一种情况） |
| R4 | **身份无权威来源**：身份信息散落（SFT 样本 S70/S71——未上生产；RAG_SYSTEM 一句"RE.0 项目的助手"；ChatAgent greeting——仅旧通道） | 无 config 文件 | 模型切换/提示词改动即失效 |
| R5 | **能力无真实来源**：回答"你能做什么"全靠模型想象或 SFT 记忆，无能力注册表 | 无 capabilities 模块 | 违反 §4.2 数据来源要求 |
| R6 | **对比讽刺点**：旧"规则版"通道对"你是谁"有 greeting 分支正常回答（`chat/agent.py:192`），专业版反而坏 | chat/agent.py vs pipeline | 专业版是旗舰通道却缺基础认知 |

## 3. 证据清单

- 复现 HTTP 响应（见上，实测时间 2026-11-05）；
- `grep -rn "未命中" src/ src/ui/` → **0 结果**——"未命中"一词仅存在于模型生成文本与 docs/notes 报告，证实非硬编码文案；
- RAG 检索实测：`search_expanded("你是谁？")` top3 = manifest FAQ / "项目是什么"（讲系统不讲助手）/ 项目概览——均与助手身份无关；
- 旧通道对比：`chat/agent.py:192` `intent == "greeting"` 有身份回答分支。

## 4. 建议修改文件清单

| 文件 | 修改 |
|---|---|
| `src/agent/config/assistant_identity.py`（新增） | 身份配置权威来源（Python 模块，避免引入 pyyaml 依赖；模型信息运行时读取） |
| `src/agent/capabilities/registry.py`（新增） | 能力注册表：聚合 ToolRegistry/Skills/MCP/权限 → 四态（AVAILABLE/DEGRADED/UNAVAILABLE/NOT_IMPLEMENTED）+ 面向用户说明 |
| `src/agent/router/router.py` | 新增意图前置分支（IDENTITY/CAPABILITY/GENERAL），位于权限/视觉之后 |
| `scripts/agent_pipeline.py` | `_answer_with_rag` 空命中降级（4B 直接回答+诚实声明）；fallback system 注入身份 |
| `src/ui/teeth_viewer_web.html` | 专业版欢迎消息加身份简介（P1） |

## 5. 风险分析

- 意图前置分支可能误吞正常查询 → 用窄正则（你是谁/什么模型/能做什么/你好等精确词组），并保留回归测试（test_router_safety 14 项 + planner 11 项 + V4.1 e2e）；
- 4B 无片段直接回答可能编造项目事实 → 降级回答的 system 明确"项目细节未找到资料时必须说明"，项目事实类仍优先走检索（有命中时不降级）；
- 能力注册表聚合多来源 → 只读聚合，不改 ToolRegistry/MCP/Skills 本身。
