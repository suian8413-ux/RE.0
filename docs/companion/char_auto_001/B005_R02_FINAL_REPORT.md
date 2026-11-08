# B005_R02_FINAL_REPORT.md — 确认机制安全整改最终报告

> CHAR-AUTO-001 · 交付 4/8 · **状态：V5 链路整改完成**

## 1. 已修复（V5 链路，全部有测试）

| 缺陷 | 修复 | 测试 |
|---|---|---|
| D1 一次确认解锁全计划 | executor 逐步骤判定 + 授权即移除 | A5a-f（双需确认计划二次暂停） |
| D2 confirm_step 自报授权 | 通道删除；客户端只能出示账本 token，step_id 由账本反查 | A2（无凭据拒绝） |
| D3 replan 绕过确认 | re-gate + 旧凭据作废 + 暂停响应同构 | R1a-e |
| 伪造/重放/过期/跨会话/跨计划/错步 | consume 绑定四元组 + 单次 + TTL | L/E/X/A4/A5d 组 |
| 拒绝/取消传播 | reject 作废凭据；终态任务确认拒绝（不消费凭据，TTL 过期） | J/T 组 |
| 响应语义 | confirmation_invalid → error 型（不再伪装 chat） | _map_answer |

**API/前端**：`POST /api/v5/chat` `action=confirm` 仅接受 `confirmation_token`；workbench.html 凭据流（下发→解锁→回传→置空）；api_client.js 透传。

## 2. 明确不在本轮范围（如实登记）

- **全系统认证/授权体系**（登录、token 鉴权、HTTPS）：RE.0 仍是无认证本地服务（0.0.0.0:8000）——token 在无认证环境下防"局域网他人确认"的能力有限（攻击者需持有会话上下文与 token，但不存在加密身份）。**建议 B005-R03 或部署线处理（绑定 127.0.0.1 / 反向代理鉴权）**。
- **`ToolCallRequest.confirmation_token` 死字段**：定义+透传但工具层不消费（审查 P2）——已登记，建议 P5 后删除或真接线。

## 3. 残余风险（未整改，建议 B005-R03）

| 风险 | 现状 | 建议 |
|---|---|---|
| V4 链路 D1/D2 等价缺陷 | `/agent/v3/chat` confirm 布尔直通全计划；`/api/tasks/<id>/confirm` 计划级放行 | 迁移 V4 确认至账本或下线旧端点 |
| V3 chat 关键词确认 | "是/确认"文本 = 授权（单动作粒度） | V3 已被 V5 替代，建议下线 |
| MCP `prepare_report/export_report` 无需确认写 output/ | SAFE_ACTION requires_confirmation=False 口径偏差 | 口径复核 |
| UI 凭据流 JS 回归 | 服务端权威已立（disabled 仅 UX）；JS 无自动化测试 | 补 mjs 层测试 / 人工冒烟（NEEDS_RUNTIME_VERIFICATION） |

## 4. 结论

**B005-R02（V5 确认机制）整改完成**：确认授权的唯一权威来源是服务端账本；客户端自报、一次确认解锁全计划、replan 绕过、伪造/重放/过期/跨界全部 fail closed 并有测试固化。V4 残余登记为 B005-R03，未因本整改恶化。
