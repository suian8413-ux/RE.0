# 04 授权安全报告

## 唯一账本

GrantAuthority（256bit urlsafe token / 单次消费 / 600s TTL / 八维强制绑定
conversation+plan+version+step+tool+args_digest+principal+task / 重签压制 /
revoke_plan / 全量审计 token 仅记前 6 位 / 跨实例诊断）。
main `confirmation.py`（128bit Ledger）已删除，零存活消费者。

## confirm=True 不能绕过授权——证明链

1. **工具门禁唯一路径**：`tools/executor.py:139-175` 只认
   `confirmation_token`；裸 `confirm=True` → `confirmation_required`。
   （test_tool_executor_v5 27/27，含 C10 无 confirm=True 硬编码守卫）
2. **前端隐藏≠安全**：静态守卫 test_ui_credential_flow 12/12
   （C9b 门禁只认票据）。
3. **服务端旁路收口**（本任务关闭的 4 个口）：
   - CLI planner 回调批准：批准=人的在场时刻 → 按最终参数签发一次性票据
     走同一门禁（无回调的裸 confirm=True 依旧被拒）——test_agent_router 29 项。
   - Skills/dispatcher：回调批准后置 `human_approved`，技能层按真实参数签发；
     程序化 `SkillContext(confirm=True)` 无 human_approved → 门禁拒绝
     （test_agent_skills 117 项含新增负向断言）。
   - `TaskService.start(confirm=True)` 直驱：M3-A 已关（_run_inner 守卫 +
     一次性 _authorized_tasks），本任务复验。
   - **G-P0-01（本任务实证+修复）**：HTTP 任务确认路径消费服务层票据后
     `execute_plan(confirm=True)` 仍被工具门禁拒 → 分割从未执行、任务弹回
     WAITING 无限确认循环。修复=恢复执行时经 grant_provider（M4-A 预留接缝）
     就地签发逐步骤绑定票据；_authorized_tasks 一次性语义保持。
     实证：修复前 `tool calls: []`、任务回 WAITING；修复后工具真实执行。
4. **终态任务凭据作废**（自 main 移植）：任务 CANCELLED/FAILED/COMPLETED/
   INTERRUPTED 后票据在消费前拒绝（票据保持未消费=未授权可审计）。
   test_v5_agent_core 11/11。
5. **旁路审查**：m3_security T7「registry.call / router / skills 共用单一门禁」
   PASS（7/7）。

## 安全矩阵回归

- m5c M5-C 安全验收：**24/24**（伪造/重放/跨会话/跨计划/跨步骤/过期/
  参数篡改/双票双跑/坏票不钉 failed/取消后确认/token 脱敏审计/跨实例诊断）。
- m3_security run_all：7/7（含 P0-01/03/04/06/08 静态回归 + T7）。
- M5-A 上传守卫：PASS（白名单/大小/入口三段式）。

## 融合期新增安全修复

- G-P8-01：详情端点匿名（无 session_id）不再抛 GrantError 500——
  如实降级不签发票据；签发失败 except → confirmation=None（fail closed）。
- G-P8-02：`find_live` 幂等恢复票据——按完整绑定返回同一张存活票，
  消除「轮询每 2s 重签→旧票被压制撤销→点击必 403」；单次消费语义不变。

## 残余风险（登记，不隐藏）

- 无真实认证 + 部署监听由部署层决定（V4 起既有；票据把攻击面从
  「局域网任何人」收缩到「能访问本机的人」，未消除——M1 §6.4 原文保留）。
- 账本进程内存态：重启=票失效，任务仍 WAITING，重新签发恢复（语义正确，
  浏览器实测恢复链）。
- CLI 回调批准链的信任前提：生产中 confirm_callback 仅存在于
  agent_pipeline.py（stdin 交互）；任何未来 HTTP 接线必须走确认端点签发，
  不得复用 `_issue_cli_grant`（代码注释已声明）。

结论：**授权统一 PASS_WITH_WARNINGS**（警告=上列残余风险，均为既有登记项）。
