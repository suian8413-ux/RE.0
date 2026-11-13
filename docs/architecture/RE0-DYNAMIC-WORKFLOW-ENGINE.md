# RE0-DYNAMIC-WORKFLOW-ENGINE — 动态工作流引擎设计与实现

任务：RE0-V5-CENTRAL-INTELLIGENCE-FOUNDATION-001（Phase 3 交付）
基线：`feature/v5-central-intelligence-001` @ `8c35a81`

---

## 1. 决策循环（任务书 §7.1 的落地形态）

```
USER REQUEST
     ↓
UNDERSTAND          规则直答（identity/chitchat/capability/knowledge，零成本高可靠）
     ↓
[brain] CONTEXT ASSEMBLY   case_context.py 四源只读聚合（manifest/artifacts/tasks/missing）
     ↓
[brain] DECIDE #1（plan）   4B 输出决策 JSON v1（整计划 / 单步 / 追问 / 交付）
     ↓
RUNTIME VALIDATION   validate_decision（目录+状态）→ pydantic 参数校验 →
                     同参重复防护 → PlanStep 装配（确认语义由 ToolSpec 决定）
     ↓
TOOL EXECUTION       既有 V5Executor + GrantAuthority（授权链零改动）
     ↓
OBSERVE RESULT       步骤状态 + 真实结果摘要 + 失败明细 → 观察消息
     ↓
[brain] DECIDE #2（next/observe_deliver）
     ↓
CONTINUE（follow-up 计划，rounds≤2）/ ASK USER / DELIVER / STOP（失败只出建议不自动重试）
     ↓
DELIVER（brain 摘要或既有 _summarize；notes 全程随响应暴露）
```

任一 brain 环节失败（服务不可达 / JSON 不合法 / 决策校验不过）→ **回退规则规划器**，回退原因写入 `brain_notes` 随响应暴露（fail-closed，不静默降级）。

## 2. 职责划分（§7.2/§7.3）

**4B 负责**（contract.py 决策 JSON）：goal_understanding / reasoning / action(plan|call_tool|ask_user|deliver|stop) / plan_steps[] / arguments / question_to_user / summary_for_user / confidence / risks / needs_human_review。

**Runtime 负责**（engine.py + agent_core.py + 既有链路）：
- 工具存在性 + 状态校验（非 AVAILABLE 拒选）
- 参数 pydantic 校验（非法步骤丢弃并记录，不静默）
- 确认/授权语义：needs_confirmation 由 ToolSpec.requires_confirmation 决定，**模型不可指定**；票据签发/消费全走 GrantAuthority
- 循环护栏：max_rounds=2（单次 handle 执行轮数上限）、同参重复调用每次计划至多一次、计划步数 ≤8（契约层）
- 失败处理：failed/cancelled 后**不自动重执行**——brain 恢复建议只作为文本（brain_recovery_suggestion note），是否重试由用户决定
- 事件落库 / 任务状态机 / 产物关联：全部复用既有 TaskService 链路

**§7.5 防虚假结果对照**：模型不能声称已执行（观察只能来自 report）✓、不能声称已授权（needs_human_review 只是建议，票据服务端签发）✓、不能声称产物已生成（评估器三源验证）✓、不能编造工具（known_tool_ids 校验）✓、不能选用未接入能力（available_tool_ids 校验 + 执行器门禁双兜底）✓。

## 3. 开关与回退矩阵

`RE0_AGENT_BRAIN`：
- **off（默认）**：零模型调用，行为与历史完全一致（回归验证：test_v5_agent_core 11/11、char_full_chain 24/24）
- **auto**：尽力决策，任何失败回退规则并记录 notes
- **on**：必须用模型；服务不可达时如实报错（不回退假装规则可用）

回退路径逐条测试（test_v5_brain_engine.py 18 项）：合法计划 / 非法工具 / 不可用工具 / 坏参数丢弃 / ask_user 透传 / 真实执行 / 不可用回退 notes / off 零调用。

## 4. 动态调整场景覆盖（§7.4 九条）

| # | 场景 | 落点 |
|---|---|---|
| 1 | 成功后继续 | observe_deliver → follow-up 计划（E2E B 扩展） |
| 2 | 失败后分析 | decide_next(failed) → 恢复建议文本 |
| 3 | 输入缺失请求补充 | action=ask_user → clarification 透传 |
| 4 | 权限不足请求授权 | needs_confirmation → 既有确认流（票据） |
| 5 | 结果不确定补充分析 | brain 可提议补充工具（护栏内）或 ask_user |
| 6 | 结果冲突触发复核 | 系统提示铁律 7 + needs_human_review（评估场景 E 实测） |
| 7 | 条件变化重新规划 | replan_and_execute 既有链路保留（version+1、旧票作废） |
| 8 | 达到停止条件结束 | max_rounds / action=stop |
| 9 | 用户取消安全终止 | should_cancel 既有检查保留 |

## 5. 与历史报告差异的诚实声明

- 观察→决策循环当前**两轮执行上限**：真循环（更多轮）受推理延迟约束（NF4 4B 单决策 30-110s），后续可配 RE0_BRAIN_MAX_ROUNDS；
- follow-up 计划生成**新任务记录**（plan=任务单元的既有语义），对话内连续但任务库分立——事件时间线可追溯；
- V5 chat 同步路径仍无取消（G12 继承）；会话上下文 dict 无锁（继承）；这些是既有缺口，不属于本任务核心但已在 Phase 0 登记。
