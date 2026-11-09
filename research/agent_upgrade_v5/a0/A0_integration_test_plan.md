# A0 集成测试计划

**版本**：v1.0（2026-11-06）· A1 实施的验收依据（门禁通过后执行）

---

## 一、测试环境纪律

1. 一律在 worktree `D:/RE.0_v5_phase1_2` 运行；独立测试 SQLite/JSONL/产物目录（方案 A 隔离）。
2. 测试端口 8021（不占用 8000/8010）。
3. **生产 tasks.jsonl 双哈希登记**（R0 制度）：A1 全程前后各一次，纳入报告。
4. ROOT 依赖型测试禁在主工作区运行。

## 二、用例矩阵

### A. V5Agent HTTP 新链路（新建）

| # | 场景 | 验收 |
|---|---|---|
| A1 | "你是谁"身份问答 | 正常回答，无工具报错 |
| A2 | capability 查询 | 四态如实，与 capability_report 一致 |
| A3 | 上传→会话上下文关联 | file_ids 绑定校验 |
| A4 | 规划单步任务（jaw.classify） | plan 返回 + 自动执行 READ 步骤 |
| A5 | 规划分割任务 → 确认门禁 | WAITING_CONFIRMATION → confirm → RUNNING（测试用 mock 分割工具） |
| A6 | 工具不可用不编造 | NOT_IMPLEMENTED 工具请求 → 如实答复 |
| A7 | QC FAIL 反馈 | 产物不标合格 |
| A8 | replan 版本递增 | v→v+1，succeeded 保留 |
| A9 | 暂停/恢复 | 步骤边界暂停，resume 续跑 |
| A10 | 刷新恢复 | 新会话重建三元组状态 |
| A11 | 历史任务查看 | /api/tasks 含 V5 任务 |
| A12 | 失败原因可见 | TASK_FAILED 事件含原因 |

### B. 旧链路保护性回归（既有）

| # | 套件 | 通过标准 |
|---|---|---|
| B1 | test_agent_chat | 19/19 |
| B2 | test_vlm_router + test_vlm_backend | 11/11 + 38/38 |
| B3 | test_agent_router | 29/29 |
| B4 | test_tool_executor_v5 | 27/27 |
| B5 | test_v5_agent_core | 10/10 |
| B6 | test_task_store / test_task_planner（worktree） | 与基线行为一致 |
| B7 | /api/tasks 快照对比 | 旧任务可见性零变化 |
| B8 | 生产 tasks.jsonl | 双哈希一致，66 行 |

### C. 异常与安全

| # | 场景 | 验收 |
|---|---|---|
| C1 | 非法状态迁移（对 COMPLETED confirm） | 409 + 权威状态 |
| C2 | 跨会话 file_id 引用 | 403 |
| C3 | 重复 confirm 幂等 | 200，不双跑 |
| C4 | 轮询中断恢复 | 指数退避 + 全量重拉 |
| C5 | 超长消息 / 超大附件 | 400 明确错误 |

## 三、真实能力标注纪律

- A5 用 mock 分割工具验证协议；**真实 GPU 分割端到端单列场景（UNVERIFIED 继承）**，在具备模型环境时执行并单独报告。
- 禁止将 mock 通过标记为"真实分割可用"。

## 四、交付物（A1 完成）

`A1_implementation_report.md`、`A1_test_report.md`、`A1_production_integrity_report.md`（双哈希）、`A1_exception_report.md`。
