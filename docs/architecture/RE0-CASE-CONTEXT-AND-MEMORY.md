# RE0-CASE-CONTEXT-AND-MEMORY — 病例上下文与记忆体系

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001（Phase 6 交付）
基线：`feature/v5-central-intelligence-001` @ `8c35a81`

---

## 1. 事实：病例即 sample，数据散在四处

RE.0 没有 case 实体（Phase 0 审计 §6）：病例身份 = `output/<sample_id>/`，数据四源：

1. `output/<sample>/manifest.json` — 病例身份/jaw/mode/fdi_ids/模型溯源
2. `artifacts/artifact_registry.sqlite3` — 产物登记 + QC 报告（ArtifactStore）
3. `output/agent/agent_context.db` — files/tasks/task_events/chat_messages（TaskStore，迁移链 v1-v6）
4. `output/<sample>/missing/missing_analysis.json` — 缺牙分析报告（本任务新增落盘）

## 2. 组装机制（src/agent/v5/case_context.py）

`assemble_case_context_dict(root, sample_id)` — 结构化四源聚合（全只读）：
- 每个源独立 try/except，**读取失败如实标注**（"产物注册库不存在（collect 未执行）"），不静默跳过、不编造；
- 不加载网格几何（只取元数据与计数）——数据与记忆分离（任务书 §10.2）；
- 每个字段带 source 标注——可追溯（§10.3）。

`summarize_case_context(ctx)` — 压缩成给 4B 的紧凑中文摘要（~600 字）：
分割状态/牙数/fdi 清单/模型来源 → 产物登记与 QC 四态 → 近期任务 → 缺牙分析状态计数与非在位牙位。

**注入点**：V5Brain 每次决策的 user message 自动携带（engine.py decide_initial/decide_next）——4B 不再每次从零理解病例。

## 3. 记忆的分层与诚实边界

| 层 | 现状 | 本任务处置 |
|---|---|---|
| 病例事实 | 四源聚合（只读，每次决策实时组装） | ✓ 已接入决策链 |
| 会话上下文 | WorkspaceContext（files/sample_id/plan_history/current_task_id） | 复用；仍为内存对象（重启丢——已登记缺口，v7 迁移候选） |
| 对话历史 | chat_messages 表持久化 + memory.py 12 轮 | 落盘保留；**尚未注入 4B 上下文**（4B 每次单轮决策——多轮对话记忆是后续工作，不谎称已完成） |
| 决策可追溯 | brain_notes 随响应持久化（chat_messages.metadata）+ 任务事件链 | ✓ notes 含回退原因/brain 元信息/恢复建议 |
| 检索 | rag/（BM25 文档+代码 docstring） | 不索引病例业务数据（如实声明；病例描述文本检索是后续候选） |

## 4. 隐私与权限

- 组装器只输出元数据与状态词，不包含网格二进制/患者身份字段；
- 绝对路径截断为相对引用（manifest.input 只报"已登记"）；
- 病例数据的受控访问仍走 artifact_id 端点（SHA 校验 + 归属一致校验，M4-C 语义不变）；
- 上下文组装不绕过任何权限边界（只读公共事实源，与 /api/v5/samples/* 同源同权）。

## 5. 已验证

tests/test_case_context.py（11 项）：三态输出（无样本/不存在/正常）、各源缺失如实标注、不产生虚假任务行、UNDETERMINED 如实透传、**组装只读验证**（前后文件集合不变）。

真实数据冒烟：00OMSZGW → 分割完成（lower/no_cut/14 牙）+ 产物库缺失如实标注 + 缺牙分析未执行如实标注。
