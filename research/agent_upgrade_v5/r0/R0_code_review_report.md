# R0 代码复核报告

**复核对象**：提交 `2db0d51`（Phase 1.2 统一工具系统）与 `3352751`（Phase 2 Agent 核心），当前 HEAD `cfdd114`。
**复核方法**：git diff 逐项断言 + 关键源码逐行核对 + 签名/字段基线对比。

---

## 一、变更范围与保护边界 ✅

| 断言 | 方法 | 结果 |
|---|---|---|
| `teeth_viewer_web.html` 零改动 | `git diff 9eda6dc..cfdd114 -- src/ui/teeth_viewer_web.html` | **空输出 ✅** |
| 变更文件清单 | `git diff --name-only` | 仅 tools/{protocol,executor,registry,unified}.py、v5/ 六模块、2 个业务小修（TD-17/TD-19）、2 个新测试、5 份报告 ✅ 无超范围文件 |
| 既有消费者零改动 | diff chat/agent.py、router.py、vlm/、planner.py、runtime/、server/app.py | **全部空输出 ✅** 七类消费者未触碰 |

## 二、兼容契约逐项验证 ✅

### 2.1 `ToolRegistry.call()` 兼容 facade

- 基线（9eda6dc）签名：`def call(self, name: str, arguments: dict[str, Any] | None = None, confirm: bool = False) -> ToolResult`
- 当前签名：**逐字符一致**；实现为 `return self._executor.execute(name, arguments, confirm=confirm)` —— 委托统一执行器，语义等价（校验/确认/超时/审计路径经 executor 复验）。

### 2.2 `specs()` 冻结契约

- 基线与当前的返回字段**完全一致**（6 字段：name / description / permission / requires_confirmation / arguments_schema / tags），排序逻辑一致。`ChatAgent._call` / `VLMRouter` / `vlm/prompts.py` 消费面零影响。

### 2.3 ToolResult envelope

- 当前 `protocol.py:45-51`：`ok / tool / data / warnings / error / audit_id` 六字段与基线一致，`audit_id` 为必填（审计不可缺失）。

## 三、TD-17 / TD-19 修正复核 ✅

- **TD-17**：`segmentation.py` 白名单 `{obj, stl, ply, off}` → `{obj, stl, ply}`，附四行注释说明"7 处上游入口均只放行三格式且 QC 拒绝 .off，.off 为不可达死配置"。改动最小、有据。
- **TD-19**：`capabilities/registry.py` 过期注释"当前 13 个"→ 修正并注明 14 个实测与数量断言防漂移。

## 四、V5 Agent 六模块设计复核 ✅

| 模块 | 复核要点 | 结果 |
|---|---|---|
| intent.py | 规则分类 11 类 + 澄清优先；不编造未知能力 | 与"你是谁正常回答"验收一致 ✅ |
| context.py | 会话隔离、计划版本历史留存 | replan 依赖此留存旧版本 ✅ |
| capability_resolver.py | 基于 Phase 1.2 capability_report 四态解析 | 能力如实上报 ✅ |
| planner_v5.py | `replan()`：`plan_version+1`、按 (action,args) 等价保留 succeeded 步骤、未知状态保守保留 | 用户改目标不丢已完成步骤 ✅ |
| executor_v5.py | 全部调用经 UnifiedToolService（无旁路）；逐步评估：分割需真实成功且牙数>0、QC FAIL 不合格；失败即停留待重规划 | "不谎报成功"约束在代码层落实 ✅ |
| agent_core.py | 直答/澄清/规划执行/确认继续/重规划门面 | 12 场景 10 项自动化 ✅ |

## 五、验收场景与测试映射

- 12 项验收场景中 10 项由 `test_v5_agent_core.py`（10/10）覆盖；真实分割端到端与页面刷新恢复 2 项如实标记 UNVERIFIED（依赖 A1 HTTP 接入与 GPU 环境）。
- 双链路回归：test_agent_chat 19/19、test_vlm_router 11/11、test_agent_router 29/29（本次 R0 复跑通过）。

## 六、复核结论

两提交的代码实现与声称一致，兼容契约（call/specs/ToolResult/保护文件/消费者）全部通过逐项断言，无发现虚报实现。登记问题见 `R0_issue_register.md`（均为过程管理类，无代码正确性缺陷）。
