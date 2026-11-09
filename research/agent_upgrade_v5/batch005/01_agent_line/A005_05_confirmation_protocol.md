# A005-05 人工确认协议（confirmation_token）

**批次**：`V5-BATCH-20260707-005`｜**任务**：A005-02 子项
**权限**：R0 只读 + R1 文档｜**状态**：`READY_FOR_REVIEW`
**指令约束**：「不能把一个普通字符串 token 当作已经完成安全确认」

---

## 1. 现状（三处缺口，全部实测）

| 环节 | 事实 | 位置 |
|---|---|---|
| 字段定义 | `confirmation_token: str \| None = None` | `protocol.py:160` |
| 传递 | `UnifiedToolService.call` 原样透传给 `ToolCallRequest` | `unified.py:102-106` |
| **校验** | **全仓 Grep `confirmation_token` 仅 3 处（定义/透传/构造），无任何 `if token != ...` 判定** | — |
| 门禁实现 | 仅 `spec.requires_confirmation and not confirm` | `executor.py:98-101` |
| V5 侧 | **硬编码 `confirm=True`**，注释「确认门禁已在计划层满足」 | `executor_v5.py:106-109` |

**结论：当前 `confirmation_token` 是**未使用的占位字段**，任何调用方传任意字符串（或干脆不传）都等价。用户指令明确不许把这种状态描述为「已完成安全确认」。

## 2. 令牌协议设计（`CT-1`）

### 2.1 生成

| 项 | 规定 |
|---|---|
| 生成方 | **编排层（RE.0 侧，非 LangGraph 节点、非 Adapter）** |
| 生成时机 | 生成 Plan 并进入 `WAITING_CONFIRMATION` 时 |
| 内容 | `token = base64url( nonce[16] \| HMAC-SHA256(key, binding)[:16] )`，`binding` 见 §2.2 |
| 密钥 | 服务端密钥（环境变量或密钥文件），**不得写入代码/日志/前端** |
| 有效期 | 默认 **600 秒**（与 SSE 超时一致，便于对账），可配 |
| 一次性 | **是**（消费后写 `used_at`，重复使用 → `PERMISSION_DENIED`） |

### 2.2 绑定内容（`binding`）—— 缺一不可

```
binding = {
  conversation_id,
  task_id,
  plan_id,
  plan_version,        ← 关键：重规划后旧令牌必须失效
  step_id,
  tool_id,
  args_digest,         ← sha256(canonical_json(arguments))[:16]
  issued_at,           ← unix 秒
}
```

**为什么必须绑 `args_digest`**：否则「用户确认了分割 A 参数，实际执行 B 参数」的替换攻击无法防御。
**为什么必须绑 `plan_version`**：否则重规划后旧确认可以放行新计划（`S05-R02` 场景）。

### 2.3 校验点（唯一）

```
Adapter.call() 第 7 步：
  if req.confirm:
      ok = verify_token(req.confirmation_token, binding_from(req), now)
      if not ok: return PERMISSION_DENIED（不执行工具）
```

**只能在 Adapter**，理由：
- 主仓 `ToolExecutor` 无 `task_id`/`plan_version` 上下文，无法重建 `binding`
- 若放主仓，需改 `protocol.py`/`executor.py`（R3）
- 放 Adapter 可**零改动主仓**即成立

### 2.4 校验项清单

| # | 校验 | 失败码 |
|---|---|---|
| V1 | 令牌存在且格式合法 | `PERMISSION_DENIED` |
| V2 | HMAC 验签通过（密钥正确） | `PERMISSION_DENIED` |
| V3 | `binding` 与本请求逐字段一致（含 `args_digest`、`plan_version`） | `PERMISSION_DENIED` |
| V4 | 未过期（`now - issued_at <= ttl`） | `PERMISSION_DENIED` + `detail.reason=EXPIRED` |
| V5 | 未使用过（`used_at is null`） | `PERMISSION_DENIED` + `detail.reason=REPLAY` |
| V6 | 对应 task 状态为 `WAITING_CONFIRMATION` | `PERMISSION_DENIED` + `detail.reason=STATE_MISMATCH` |

## 3. 用户交互协议（端到端）

```
① 用户：自然语言目标
② Agent：规划 → Plan(v1) → 创建 Task(status=WAITING_CONFIRMATION)
         → 生成 confirmation_token（绑定 §2.2）
         → 前端展示 Plan + 「确认执行 / 拒绝」按钮（不显示 token 原文，token 走服务端会话）
③ 用户点击「确认」
④ 前端：POST /api/v5/chat { action: "confirm", confirm_step, ... }
         （**不传 token**，token 由服务端按 session+task 取回）
⑤ 后端：校验用户确实看过该 plan_version → 取出 token → 交 Adapter
⑥ Adapter：执行 §2.4 六项校验 → 通过 → UnifiedToolService.call(confirm=True, token)
⑦ 消费令牌（写 used_at）
```

**关键设计选择**：**前端不持有 token**。理由：
- 避免 token 进入浏览器存储/日志
- 避免「前端伪造 confirm=true」——`executor_v5.py` 当前的硬编码正是这个漏洞的根源
- 服务端按 `session_id + task_id` 取回，攻击面 = 会话本身

## 4. 拒绝与超时

| 场景 | 行为 |
|---|---|
| 用户点「拒绝」 | Task → `CANCELLED`（或按策略 `REJECTED`→ 重规划）；令牌**立即作废**；不调用任何工具 |
| 超时未确认（> ttl） | 令牌过期；Task 保持 `WAITING_CONFIRMATION`；再确认需**重新签发**（新 `plan_version` 或同版本重签） |
| 重规划 | `plan_version+1` → 旧令牌 `binding` 失效 → 必须重新确认 |
| 同一 Plan 多步骤确认 | 每步独立 token（`step_id` 绑定）或「整单确认」一次性 token 覆盖多 step（**需裁定 D-11**） |

## 5. 与现状的差距（诚实声明）

| 项 | 现状 | 目标 | 差距 |
|---|---|---|---|
| 令牌生成 | **无** | §2.1 | 需实现（R3） |
| 令牌校验 | **无** | §2.3 六项 | 需实现（R3） |
| `confirm=True` 来源 | **硬编码** | 来自真实用户确认 | 需改 `executor_v5.py:108`（R3） |
| 前端确认按钮 | 存在（`workbench.html` 有 confirm 交互） | §3 流程 | 前端已具备入口，**后端未接** |
| `task.status == WAITING_CONFIRMATION` 校验 | **无** | V6 | 需实现 |

**本批次不实现任何一项**（R3 未授权）。当前状态：**「确认」在安全意义上不存在**。

## 6. 需用户裁定

| ID | 决策 |
|---|---|
| **D-06** | 是否采用「Adapter 侧唯一校验点 + 前端不持 token」方案 |
| **D-11** | 单步确认 vs 整单确认（影响 token 绑定粒度） |
| **D-12** | ttl 取值（建议 600s，与 SSE 一致） |
| **D-13** | 密钥管理方式（环境变量 / 密钥文件 / 后续 KMS） |

## 7. 新增风险

- `B005-R02`：确认令牌协议设计完成但**实现为零**；若在实现前上线任何「自动确认」路径，等于无确认执行写操作 → 必须作为 G3 门禁的**硬阻断项**
- `B005-R05`：前端已有确认 UI 但后端未接 → **存在「用户以为已确认、实际未校验」的信任假象**
