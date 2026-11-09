# 04 GrantAuthority 授权安全审计（Phase 2，重点）

对象：src/agent/v5/authorization.py（全文精读）+ tools/executor.py 门禁 +
两个 HTTP 确认入口 + planner/skills/TaskService 签发路径。
方法：全文精读 + **全新对抗性运行时探针**（不信任任何历史套件结果）。

## 逐项核查表（任务书 §五）

| 项 | 核查方式 | 结论 |
|---|---|---|
| 票据签发 | 精读 issue()：五字段非空校验/256bit urlsafe/实例前缀/审计 | ✅ |
| 票据消费 | 精读 consume()：11 项校验（过期/撤销/已消费/principal/conversation/plan/version/step/tool/args/task）任一失败即拒并留审计 | ✅ |
| 一次性使用 | T2 探针：消费后重放 → authorization_denied | ✅ |
| TTL 过期 | T5 探针（ttl=-1）→ 拒；sweep 双触发（issue/pending_count）+ inspect 检查 expires | ✅ |
| 参数绑定 | T4 探针（改参复用）→ 拒（args_digest=SHA256 排序键 JSON） | ✅ |
| 任务绑定 | 票签发绑 task_id；chat 路径 grant_context 携带 task_id ✅；**加固点 R-05**：门禁 consume 在 ctx 无 task_id 时跳过 task 维度校验（service 路径 task_grant_ctx 未含 task_id）——plan/version/step/args 仍强绑，实际绕过不可达 | ⚠️ P3 |
| 幂等行为 | find_live 探针：两次详情 GET → 同票 ✅；find_live+并发 issue 竞态 → 重签压制使先签票失效，下一轮询自愈（登记 R-07 观察项） | ✅ |
| 多步骤确认 | segment→collect 独立签票/独立消费（真链 4 次 + 今日复验） | ✅ |
| 刷新恢复 | 详情端点 find_live 幂等签发 → 任务级确认 → grant_provider 逐步骤执行（今日复验：confirm→RUNNING→工具真实执行） | ✅ |
| 终态任务凭据作废 | agent_core 消费前 TERMINAL 检查 + 单测 11/11 | ✅ |
| 授权失败处理 | 坏票三分支回 waiting 不钉 failed（防 DoS）+ reject() 补审计 | ✅ |
| CLI 回调授权 | planner 回调批准→按最终参数签发（test_agent_router 29 项）；无回调裸 confirm=True → 门禁拒 | ✅ |
| HTTP 确认入口 | 双入口（chat 步骤级/任务级）均票据门禁；匿名详情降级不签发不 500 | ✅ |
| 工具执行门禁 | executor.py:139-175 唯一路径；registry.call/router/skills/MCP 共用（m3 T7） | ✅ |

## 对抗性探针实录（本审计新执行，2026-11-09）

| 探针 | 攻击 | 结果 |
|---|---|---|
| T1 | 裸 `confirm=True` 直调门禁 | `confirmation_required`（拒） |
| T2 | 合法票消费后重放 | `authorization_denied`（拒） |
| T3 | B 会话出示 A 会话票据 | `authorization_denied`（拒） |
| T4 | 同票换参数（input_path 改 EVIL） | `authorization_denied`（拒） |
| T5 | 负 TTL 过期票 | `authorization_denied`（拒） |
| T6 | 进程重启（新账本）后持旧票 | `authorization_denied`（拒） |
| T7 | 审计留痕 | 8 事件全记录，token 仅前 6 位 |

结论：**「裸 confirm=True 不能绕过授权」在 HEAD 成立**；票据消费后
确实执行对应步骤（G-P0-01 复验）；轮询不会导致票据重复签发（find_live
幂等）；刷新可恢复；重启后旧票全拒（内存态账本失效=安全默认）。

## 任务书 §五 特别核查逐条回答

1. **裸 confirm=True 绕过？** 不可能。唯一门禁只认票据；三条签发路径
   （chat/详情/CLI 回调）全部由服务端代码触发且审计留痕。
2. **票据消费后真正执行？** 是——今日复验：service.confirm 消费任务级票
   → grant_provider 逐步骤签发 → 门禁消费 → 工具真实执行（calls=['seg']）。
3. **轮询导致重复签发/旧票失效？** 不会——find_live 按完整绑定幂等返回
   同一张存活票（探针实证）；重签仅在无存活票时发生。
4. **刷新后恢复合法确认？** 是——浏览器两度闭环（昨日）+ 今日服务级复验。
5. **重启后账本失效？** 是（有意设计）；任务保持 WAITING，重新签发即可
   恢复；旧票跨重启被拒（T6）。
6. **多实例授权不一致？** 票据带实例前缀：别家实例的票给出
   `ticket_from_other_instance` 可诊断拒绝（不会静默失败也不会误放行）；
   多 worker 需 sticky session 或外置账本（M4-A4 ADR-004，登记未变）。

## 弱化检查

本审计未修改任何授权语义（任务书 §十二禁止项遵守）；全部探针为只读/临时
进程，未改生产代码与测试断言。
