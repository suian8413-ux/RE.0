# V4.3 最终报告：身份认知、能力管理与意图路由体系

> 完成时间：2026-11-05 08:00 ｜ 基准：`a027b99` ｜ 任务书：V4.3

## 1. 根因（审计确认，详见 audit_report.md）

"你是谁？"→"未命中"的完整链路：意图体系缺失（R1）→ 身份问题落入检索回退 → RAG 强约束下片段无关必拒答（R2）→ `_answer_with_rag` 空命中直接返回"项目文档检索未命中"（R3，实测复现）→ 身份无权威来源（R4）/ 能力无真实来源（R5）。

## 2. 本轮新增模块与修改

| 模块 | 文件 | 说明 |
|---|---|---|
| M1 身份配置 | `src/agent/config/assistant_identity.py`（新） | 唯一权威来源；模型信息**运行时读取**（模型目录 config.json，切换自动跟随）；identity_text/identity_system_prompt |
| M2 能力注册表 | `src/agent/capabilities/registry.py`（新） | 只读聚合 ToolRegistry(13)/Skills(8)/MCP(11)/权限/特殊能力 → 四态（AVAILABLE/DEGRADED/UNAVAILABLE/NOT_IMPLEMENTED）+ 用户说明 |
| M3 意图路由 | `src/agent/router/router.py` | 三组意图前置分支（IDENTITY/CAPABILITY/GENERAL），位于权限与视觉拦截之后、检索之前 |
| M4 未命中降级 | `scripts/agent_pipeline.py` | `_answer_with_rag` 空命中 → 身份 system + 4B 直接回答（诚实约束：项目细节未找到必须声明）——"检索未命中"文案**删除** |
| M5 前端 | `teeth_viewer_web.html` | 专业版欢迎消息异步拉取 `/api/identity`（身份/模型/能力概况）；`GET /api/identity` 新端点 |
| M6 测试 | 4 个新测试文件 | 见 test_report.md |

## 3. 验收指标（V4.3 §十一）

| 指标 | 要求 | 实际 |
|---|---:|---|
| 身份测试通过率 | 100% | **100%**（I01-06） |
| 能力认知测试通过率 | 100% | **100%**（C01-08+extra） |
| 意图路由测试通过率 | ≥95% | **100%**（R01-08） |
| 未命中机制测试通过率 | 100% | **100%**（F01-08b，含空知识库） |
| 安全与权限测试通过率 | 100% | **100%**（14/14 重跑） |
| V4.1/V4.2 原有功能回归 | 100% | **100%**（32/32 文件） |
| 虚假能力声明 | 0 | 0（不存在的工具 → NOT_IMPLEMENTED） |
| 身份问题返回未命中 | 0 | **0**（端到端复测正常） |

## 4. 状态声明（V4.3 §十三）

- 身份/能力/意图/未命中/降级回答：**VERIFIED**（测试+端到端证据）；
- 前端身份欢迎消息：**IMPLEMENTED**（JS 语法机检通过；浏览器截图 BLOCKED——环境无浏览器自动化，与 V4.2 同）；
- 二次 SFT：**未启动**（按 V4.3 §10.2，系统层修复后行为已达标，无训练必要）。

## 5. 运行方式

启动：`D:/RE.0/.venv/Scripts/python.exe -m src.server.app` → `http://127.0.0.1:8000/viewer` → 聊天切**专业版**。测试：`tests/test_assistant_identity.py`、`tests/test_intent_routing.py`（RE.0 venv）。

## 6. Git

本轮提交（`research/agent_upgrade_v43/` 审计/架构/测试报告 + 4 个新源码模块 + 4 个测试文件 + app/pipeline/router/html 改动）。
