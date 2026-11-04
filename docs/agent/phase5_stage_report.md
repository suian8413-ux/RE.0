# 阶段五：Agent Router — 阶段报告

日期：2026-11-05
任务书：RE.0 4B 专业 AI 助手升级总任务书 V2.0（第四节架构、第五节阶段五、第六节汇报机制）

---

## 1. 本阶段目标

实现任务分类、Skill 调度、项目检索调度、MCP 调用、参数验证、工具结果
处理与失败恢复/用户确认七项能力（阶段二~四成果的统一调度层）。

## 2. 实际完成内容

1. 核实既有接口：`SkillRegistry.match_query`（阶段三）、8 个 Skill 的
   触发词与 required_inputs、`ToolRegistry.call` 的确认语义、阶段四
   MCP 工具函数签名。
2. 新增 `src/agent/router/` 包（4 个文件）：
   - **classifier.py**：三层分类（skill / ambiguous / unknown）；
     显式消解表 `DISAMBIGUATION`（「训练失败」→ debugging、
     「分割结果质检」→ quality-check 等 4 组规则）；
     动作措辞（"帮我/跑一个"）优先 P0 工作流。
   - **mcp_bridge.py**：阶段四 8 个只读工具的进程内门面（同一实现，
     协议级正确性已由阶段四测试第 [6] 组验证）。
   - **dispatcher.py**：参数验证（从 SkillSpec 提取必需键，**带「默认」
     声明的参数不算必需**——jaw/data_dir 在 Skill 内有缺省值）、
     执行、四态处理、确认回调闭环（拒绝 → cancelled、批准 → confirm=True
     重跑）、失败恢复建议（RECOVERY_BY_CODE 按错误码映射）。
   - **router.py**：`AgentRouter.route()` 统一入口 → `RouteResult`
     （status/分类依据/调度结果/回退结果/步骤/证据，全程可审计）；
     **文本型输入自动填充**（query/symptom ← 用户原话）；
     unknown → 只读检索回退，明确标注"非模型生成结论"。
3. 七项能力对照：分类✓ / Skill 调度✓ / 检索调度✓（回退路径）/
   MCP 调用✓（bridge）/ 参数验证✓ / 结果处理✓ / 失败恢复与确认✓。

## 3. 新增文件

| 文件 | 说明 |
|---|---|
| `src/agent/router/__init__.py` | 包导出 |
| `src/agent/router/classifier.py` | 分类与歧义消解 |
| `src/agent/router/mcp_bridge.py` | 只读工具进程内门面 |
| `src/agent/router/dispatcher.py` | 调度/验证/恢复/确认 |
| `src/agent/router/router.py` | RouteResult + AgentRouter 门面 |
| `tests/test_agent_router.py` | 29 项测试 |
| `docs/agent/phase5_stage_report.md` | 本报告 |

## 4. 修改文件

无。既有业务文件零修改；Router 未接入 `src/server/app.py`
（整合测试属阶段八，避免影响现役聊天链路）。

## 5. 核心实现说明

- **路由决策全部留痕**：`RouteResult.steps` 记录"分类 → 消解 → 自动填充
  → 调度 → 状态"每一步，`evidence` 汇总 Skill 步骤证据（path:line）。
- **不猜测原则**：ambiguous 返回候选请用户选择；blocked 列缺失输入；
  needs_confirmation 无回调绝不执行写操作；cancelled 明确告知无副作用。
- **确认闭环**：`confirm_callback(skill, params) -> bool`；拒绝 →
  cancelled；批准 → 以 confirm=True 重跑（走 ToolRegistry 的确认语义）。
- **恢复建议**：按 ToolResult 错误码（not_found/missing_input/…）映射
  到具体下一步动作，透出在 `DispatchOutcome.recovery`。

## 6. 测试与验证

`tests/test_agent_router.py` 四组 29 项：

- [1] required_keys：默认值声明不视为必需（jaw/data_dir）、缺失检出、
  空白视为缺失；
- [2] 分类：唯一命中、「训练失败」消解到 debugging、「分割结果质检」
  消解到 quality-check、无命中/空查询 → unknown；
- [3] 调度：blocked+恢复建议、needs_confirmation、拒绝 → cancelled、
  批准 → completed、回调参数正确、只读 Skill 直达；
- [4] 端到端：unknown → retrieved（证据来自真实检索桩且声明非模型结论）、
  自动填充 query、只读任务直达、写操作确认闭环、blocked 透传缺失输入。

## 7. 测试结果

- 阶段五：**29/29 通过**。
- 全量回归：**24/24 测试文件通过**（阶段一~四 23 + 本阶段 1）。
- 语法检查全过。

## 8. 遗留问题

1. **分类是关键词级**：无语义层（4B 模型参与分类属后续 LoRA/评测阶段）；
   歧义消解表只覆盖已见的歧义对，新措辞可能落入 ambiguous（设计上安全：
   宁可问用户也不猜）。
2. **未接入现役聊天链路**：`src/server/app.py` 仍是规则+VLM 路由；
   AgentRouter 与其并行存在，切换属阶段八整合。
3. **MCP bridge 为进程内直调**：与 stdio 协议同一实现但未经 JSON-RPC；
   若未来 Router 与 Server 分进程部署，需换 ClientSession。
4. 受限执行工具（阶段四遗留）仍未实现，需用户授权权限模型。

## 9. 风险与注意事项

- 自动填充只对 query/symptom 两个文本键生效，不猜路径/ID/牙位。
- `DISAMBIGUATION` 顺序敏感（debugging 优先），新增规则需跑分类回归。
- RouteResult 含用户查询原文，若日后接入日志/上报需注意隐私。

## 10. 与下一阶段的关系

阶段六（原始 4B 基线评测）直接消费本层：Router 的 route() 结果就是
"4B+Skills+检索+MCP"（配置 C/D）的执行入口，基线 A（裸 4B）与其对比。
阶段七（SFT/LoRA）可复用 RouteResult.steps 作为轨迹数据来源。

## 11. 下一阶段计划

阶段六：建立专业测试集（项目理解/工具调用/分割知识/错误诊断/多模态），
评测配置 A（裸 4B）为基线；开工前需确认：测试集规模与评分口径、
是否批准进入阶段六、阶段四+五新文件的推送时机。

## 12. 是否建议进入下一阶段

**建议进入。** Router 全部七项能力落地、29 项测试+全量 24/24 通过，
与现役链路零耦合；遗留项（语义层分类、app.py 接入）均属后续阶段范围。

---

**本阶段已经汇报完成。是否批准进入下一阶段？我将在得到你的明确确认后继续。**
