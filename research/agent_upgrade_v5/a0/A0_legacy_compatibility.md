# A0 旧链路兼容设计

**版本**：v1.0（2026-11-06）· 对应计划书 §7.3"不得创造平行任务系统"

---

## 一、四条既有链路的处置

| 链路 | 现状 | A1 处置 |
|---|---|---|
| ChatAgent（`/agent/chat`、`/agent/v3/chat`） | 前端双入口，VERIFIED | **原样保留**，零改动；V5Agent 不替换它 |
| AgentRouter（`plan_*` → JSONL） | 前端 router 模式，VERIFIED | **原样保留**；TD-01 收敛归 P3，不在 A1 动 |
| `/segment`、`/segment-enhanced` 旁路 | VERIFIED（快速分割模式依赖） | **原样保留**（U1 设计将其定位为"快速分割"面板的合法路径） |
| V5Agent（内部模块） | 未接入 HTTP | **新增蓝图接入**，作为增量第三入口 |

**原则：V5Agent 是增量入口，不是替换。** U3 新前端把 V5Agent 作为主对话路径，但旧入口在任何用户确认的收敛决策前全部保留。

## 二、事实源治理约束（承接 Phase 1.1/1.2 结论）

1. V5Agent 任务只写 SQLite（task_*），**绝不写 tasks.jsonl** → 不产生第四事实源。
2. `/api/tasks` 列表将同时覆盖 V5 任务与 TaskService 既有任务（同源）。
3. JSONL 66 条历史与 plans/ 198 个文件保持只读，P3 独立迁移。
4. 统一工具执行内核（UnifiedToolService）为唯一执行路径——V5Agent 无旁路。

## 三、与 ChatAgent/VLMRouter 的关系

- `specs()` 冻结契约不变（R0 已复核），VLMRouter 继续消费。
- V5Agent 与 ChatAgent **共享** ToolRegistry 与模型客户端实例（app 装配层注入），不复制资源。
- 两入口可在会话层互通的设计**不做**（避免跨系统状态耦合）；U1 设计中用户通过病例/产物自然关联。

## 四、消费者影响清单（A1 实施时核查）

| 文件 | 预期改动 |
|---|---|
| `src/server/app.py` | +1 行蓝图注册（唯一改动点） |
| `src/server/v5_agent_api.py` | 新建 |
| `src/agent/v5/executor_v5.py` | +PAUSED 状态位（边界语义） |
| 前端 | **零改动**（新 UI 属 U3，经用户确认设计稿后实施） |
| 既有 24 路由 | 零改动 |

## 五、回归门禁（A1 验收必跑）

1. `/agent/chat`、`/agent/v3/chat` 全量回归（test_agent_chat 19 项 + test_agent_router 29 项）。
2. VLM 双链路（test_vlm_router 11 项 + test_vlm_backend 38 项）。
3. `/api/tasks` 行为不变（旧任务可见性不变）。
4. `/segment` 真实闭环冒烟。
5. 生产 tasks.jsonl 双哈希核对（R0 制度）。
