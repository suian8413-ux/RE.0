# V4.2 初始状态审计（阶段一，只读）

> 时间：2026-11-05 06:55 ｜ 方法：真实代码/接口核对，不凭记忆或文件名判断

## 1. Git 状态（任务书 §三 开始前检查）

| 项 | 事实 |
|---|---|
| 分支 | main |
| HEAD | `c9e8b04`（V4.1 阶段九提交，**存在于历史**） |
| 工作区 | 干净（0 未提交修改） |
| V4.1 提交核验 | `c9e8b04` ✓ |

## 2. 功能现状映射（六态）

| 功能 | 状态 | 相关代码 | 现有接口 | 缺失内容 |
|---|---|---|---|---|
| 专业版文件上传 | **NOT_IMPLEMENTED** | 前端 `pendingChatFiles={rule,vlm}` 无 router 槽（html:2093）；后端 `/agent/v3/chat` 仅接受 JSON（app.py:272） | `/agent/v3/chat`（JSON only） | 专业版附件入口、multipart 支持、file_path→planner 贯通 |
| 上传安全基建 | **IMPLEMENTED**（可复用） | `secure_filename`+200MB 限制（app.py:48）+`agent_uploads` 会话隔离目录（app.py:223）+扩展名白名单 | `/agent/chat`（旧通道） | 需复用到 v3 通道；补文件内容核验 |
| MCP 运行状态 | **NOT_IMPLEMENTED** | mcp_server `build_server().run()` **stdio 传输**（server.py:322），由 MCP 客户端按需拉起 | 无 | `/api/mcp/status`（诚实设计：无持久连接不得虚构）；本地 13 工具最近调用可从 AuditLogger 查 |
| 任务过程展示 | **IMPLEMENTED→CONNECTED**（V4.1） | planner.py + html `renderPlanSteps` | `/agent/v3/chat` plan 字段 | 缺步骤进度比例（步骤完成数/总数，须标注非真实耗时进度） |
| 任务结果展示 | **CONNECTED** | pipeline answer | 同上 | 分割成功后缺颌位/牙数/输出列表汇总卡与"3D 查看"入口；QC 关联缺自动填充 |
| 浏览器交互 | **CONNECTED**（未做浏览器级验收） | teeth_viewer_web.html | Flask :8000 `/viewer` | V4.1 的 12 场景为 HTTP 级证据；需真实浏览器 20 场景 + 截图 |
| 原有功能兼容性 | **VERIFIED** | 3D 查看器/旧聊天双版//segment 表单 | `/segment` 等 | 每轮改动后需回归（V4.2 §9.2 清单） |

## 3. 关键设计决定（最小改动方案）

1. **文件上传**：复用旧通道的 multipart 安全模式——`/agent/v3/chat` 同时接受 JSON 与 multipart；上传保存沿用 `agent_uploads/<session>/<hash>/` 隔离目录；`file_path` 显式传入 `AssistantPipeline.answer(file_path=)` → `build_plan(file_path=)`（注入计划步骤，而非拼接进用户文本，杜绝路径注入）；planner 的 `_has_input_file` 保持对用户口述路径的兼容。
2. **MCP 状态（诚实架构）**：stdio 按需拉起 → Flask 内**不存在**常驻 MCP 进程 → `/api/mcp/status` 返回：`transport=stdio`、`in_process=false`、registered（本地 13 + MCP 11 清单及描述）、`local_recent_calls`（来自 AuditLogger 真实记录）、`connection_state="not_applicable (stdio on-demand)"`。**不虚构连接状态字段**。
3. **任务可视化**：前端渲染步骤完成比例（x/y 步，明示非耗时进度）；分割成功后结构化展示颌位/模式/牙数/输出目录 + 「在 3D 查看器加载」按钮（复用 `loadSampleTeeth`）+ QC 面板自动填入 sample_id。
4. **浏览器验收**：优先尝试 WorkBuddy 浏览器控制能力做真实浏览器操作与截图；不可用则标记 NOT_EVALUATED 并提供人工复核路径（不把 HTTP JSON 冒充浏览器验收）。

## 4. 执行顺序

阶段二（上传）→ 阶段三（MCP 状态）→ 阶段四（任务可视化）→ 回归 → 阶段六（浏览器 20 场景）→ 阶段七/八（回归与验收指标）→ 阶段九（文档交付）。
