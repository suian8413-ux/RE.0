# CHAR_SECURITY_REMEDIATION.md — B005-R02 安全整改设计（Phase 4）

> CHAR-AUTO-001 · 交付 2/8

## 1. 整改前缺陷（P0-A/P1 已证实）

| # | 缺陷 | 位置（整改前） |
|---|---|---|
| D1 | 一次确认解锁全计划（confirm=True 硬编码） | executor_v5.py:106-110 |
| D2 | confirm_step 客户端自报即授权 | v5_agent_api.py:149 + agent_core.handle 首参 |
| D3 | replan 将 needs_confirmation 降级 pending 绕过确认 | planner_v5.py:153-159 |

## 2. 整改方案：服务端确认授权账本

**ConfirmationLedger**（新模块 `src/agent/v5/confirmation.py`）：

- 授权唯一权威来源 = 服务端签发的一次性凭据 token（`secrets.token_urlsafe(16)`，128 bit 不可枚举）；
- 绑定四元组 (conversation_id, plan_id, plan_version, step_id) + TTL 600s + 单次消费（RLock 原子）；
- 流程：executor 暂停 → 账本签发 → 响应 `data.confirmation` 下发 → 客户端回传 `confirmation_token` → `consume` 校验（会话/计划/版本/过期/已用）→ 由账本记录反查 step_id → `confirmed_steps={step_id}` 执行 → executor 逐步骤判定、授权即从集合移除。

**配套修改**：executor 移除 confirm_step 通道（D1/D2）；planner replan 对需确认步骤重新落 needs_confirmation + 旧计划凭据显式作废（D3）；replan 暂停响应与首跑同构（waiting_confirmation + 新凭据）；reject 作废计划全部凭据；终态任务（取消/失败/中断）确认拒绝（取消传播闭环）；`_map_answer` 补 confirmation_invalid→error；V5 前端凭据流（api_client.js 透传 + workbench 凭据落定/按钮解锁）。

**正向修复之外**：无认证+0.0.0.0 部署背景未变（本轮范围外，token 在无认证环境下防线价值受限——但服务端权威已确立，见 FINAL_REPORT 残余风险）。

## 3. 对抗审查（第二轮，独立子代理）

- **核验通过 11 项**：D1/D2/D3 修复成立（攻击序列逐一验证）；全仓 confirm=True 残留盘点（MCP/skills/CLI 均 fail closed）；token 不可枚举不落库不落日志；并发 consume 原子；无同 plan_id 换 version 路径（跨版本组合攻击不可行）；handle 签名收敛。
- **新发现 2×P1 + 6×P2**：P1×2 为 UI/API 管道断裂（api_client.js 丢 token、响应 type 映射不一致）——服务端权威未破但合法确认路径 100% 不可用 → **已修复**；P2（plan_version 校验缺位/取消不作废/pending 裸 token/authorize_step 死代码/reject 无 API 测试/_map_answer 缺失）→ **已修复或随同修复**。
- **V4 链路残余（未整改、未恶化）**：`/agent/v3/chat` confirm 布尔直通、`/api/tasks/<id>/confirm` 计划级放行、V3 关键词确认——登记为 **B005-R03**（V4 双标准并存），详见 B005_R02_FINAL_REPORT §残余。

## 4. 验收

`test_b005_r02_confirmation.py` 45 项（Ledger 单元 + 端到端攻击矩阵：伪造/重放/过期/跨会话/跨计划/错步/无凭据/一次确认不解锁全计划/replan re-gate/终态拒绝/pending 脱敏）全绿；既有确认用例迁移凭据流无伪通过。
