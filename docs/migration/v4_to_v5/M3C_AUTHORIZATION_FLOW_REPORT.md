# M3-C 授权流程报告

- **依据**：计划书 §5.4（授权执行）、《RE.0 V5 安全基线》P0-05/P0-06/P0-07
- **实现**：`src/agent/v5/authorization.py`、`src/agent/v5/agent_core.py`、
  `src/agent/v5/executor_v5.py`、`src/agent/tools/executor.py`
- **测试**：`m3c_isolated/tests/run_all.py`（授权相关 30 项断言）
- **日期**：2026-11-08

---

## 1. 一句话结论

高风险动作的授权**只能**由服务端签发、绑定到唯一步骤、一次性消费；
客户端提供的任何标记（`confirm=True`、`step_id`、布尔值、伪造 token）
都不构成授权；授权失败**不会**破坏计划，避免一次错误请求锁死合法用户。

---

## 2. 票据结构

`ConfirmationGrant`（服务端内存态，进程级密钥，重启即失效）：

| 字段 | 作用 | 是否可见于客户端 |
|---|---|---|
| `token` | `secrets.token_urlsafe(32)` → 43 字符（256-bit 熵） | ✅ 必须可见（客户端要原样出示） |
| `principal` | 由 `session_id` + 服务端密钥派生（SHA-256 前 24 位） | ❌ |
| `conversation_id` | 会话隔离 | ✅ |
| `plan_id` / `plan_version` | 绑定具体计划版本，防止跨版本重放 | ✅ |
| `step_id` | 绑定唯一步骤 | ✅ |
| `tool_id` | 绑定具体工具，跨工具复用必然失败 | ✅ |
| `arguments_digest` | 排序键 + 规范化 JSON 的摘要 | ❌ |
| `task_id` | 绑定落库任务 | ✅ |
| `issued_at` / `expires_at` | TTL 600 秒 | `expires_at` ✅ |

`public_view()` 只返回上表打 ✅ 的字段。principal 与参数摘要不出本进程。

**实测**：`token_len=43`，`expires_in=600.0`。

---

## 3. 生命周期

```
① 规划：步骤 needs_confirmation
        │
② 签发：_await_confirmation()  —— 只由服务端调用
        │   ├─ handle()                 （首次规划）
        │   ├─ replan_and_execute()     （改目标后必须换新票）
        │   └─ confirm_and_continue()   （多确认计划推进到下一个确认点）
        │
③ 出示：客户端把 token 原样带回
        │
④ 绑定：_prepare_grants()
        │   ├─ authority.inspect(token) 取回绑定 step_id（只读、不消费）
        │   ├─ 校验该 step 在计划的 needs_confirmation 列表内
        │   ├─ 失败 → authority.reject() 记审计 + 返回空授权
        │   └─ 成功 → {step_id: token}
        │
⑤ 校验：ToolExecutor.execute() → authority.consume()
        │   全字段比对 11 项（见 §4）
        │
⑥ 消费：比对通过 → entry.consumed = True（一次性）
        │
⑦ 执行：工具真实运行；失败/成功各自记录
```

---

## 4. `consume()` 的 11 项比对

任一不匹配即 `None`（拒绝），并写审计 `reject` + 具体原因：

| # | 校验项 | 拒绝原因码 |
|---|---|---|
| 1 | 未过期 | `expired` |
| 2 | 未撤销 | `revoked` |
| 3 | 未使用 | `consumed` |
| 4 | principal 一致 | `principal_mismatch` |
| 5 | conversation 一致 | `conversation_mismatch` |
| 6 | plan_id 一致 | `plan_id_mismatch` |
| 7 | plan_version 一致 | `plan_version_mismatch` |
| 8 | step_id 一致 | `step_id_mismatch` |
| 9 | tool_id 一致 | `tool_id_mismatch` |
| 10 | arguments_digest 一致 | `arguments_changed` |
| 11 | task_id 一致 | `task_id_mismatch` |

第 10 项是「参数被篡改」的防线：即使拿到合法 token，改了 `sample_id`
或 `dest_name` 也会被拒。第 7 项是「重规划后旧票失效」的防线。

---

## 5. 客户端无法伪造的部分

| 攻击尝试 | 结果 | 证据 |
|---|---|---|
| 只传 `confirm=True` | 拒绝：`confirmation_required` | M3-A T 系列 |
| 只传 `confirm_step="segment"` | 拒绝：`confirmation_required` | S7-3 |
| 传伪造 token | 拒绝 + **审计留痕** | S7-4 / S7-4b |
| 用已消费的 token | 拒绝 | S9-5 |
| 用别的计划的 token | 拒绝 | S7-4 |
| 用旧版本的 token（重规划后） | 拒绝 | S8-7 |
| 用 `collect` 的票去跑 `segment` | 拒绝（tool_id 不匹配） | S3b |

**审计不泄露票据**：只记录前 6 位（S7-4c 断言 `len(token_prefix) <= 6`）。

---

## 6. 本阶段修复的两个授权缺陷

### 6.1 授权失败被当成任务失败，形成拒绝服务（F-M3C-02）

**修复前**

```
出示伪造票 → 步骤 failed → 计划 status=failed
          → 合法用户持真票再确认 → 「找不到等待确认的步骤」→ 被锁死
```

**修复后**（`executor_v5.py`）

```
出示伪造票 → authorization_denied → 步骤回到 needs_confirmation
          → 计划仍可确认 → 真票正常执行成功
```

判据：`result.error_code.lower() in ("confirmation_required", "authorization_denied")`。
注意协议层 `error_code` 是**大写**，比较前统一转小写。

### 6.2 多确认计划无法推进（F-M3C-03）

**修复前**：`_prepare_grants()` 要求「全局只有一个待确认步骤」，
分割链（`segment` → `collect`）有两个确认点，首次确认必然失败。

**修复**：以 `authority.inspect(token)` 返回的绑定 `step_id` 为准，
只校验该步骤确在待确认列表，不再要求全局唯一。

`confirm_and_continue()` 在「票有效但前序未确认」时按执行顺序推进到下一个
确认点并签发新票——这保证了多确认流程的正确推进方向（S3b-3），
同时**不会**让后置票替代前置确认（S3b-5）。

---

## 7. 审计覆盖

`GrantAuthority.audit_log()` 记录的动作：

| action | 时机 | detail 示例 |
|---|---|---|
| `issue` | 签发票据 | `plan=... v1 step=export_artifacts tool=export_artifacts` |
| `consume` | 校验通过并消费 | `plan=... step=export_artifacts tool=export_artifacts` |
| `reject` | 票据无法绑定 / consume 失败 | `unbindable:unknown_expired_or_consumed` |
| `revoke` | 重规划 / 拒绝 / 取消 | `plan=... count=2` |

**真实日志采样**（一次「伪造 → 真票 → 重放」序列）：

```
issue   | qmGqlO | plan=plan_20261108_123913_498b03 v1 step=export_artifacts tool=export_artifacts
reject  | bad-to | unbindable:unknown_expired_or_consumed
consume | qmGqlO | plan=plan_20261108_123913_498b03 step=export_artifacts tool=export_artifacts
reject  | qmGqlO | unbindable:unknown_expired_or_consumed
```

第三行是真票消费，第四行是同一张票重放被拒——两条都在案，可完整回溯。

**本阶段补的缺口**（F-M3C-14）：`inspect()` 故意不写审计（避免读操作污染日志），
导致「票据根本绑不上任何步骤」的攻击尝试不经过 `consume()`、不留痕。
新增 `reject(token, reason)` 由 Agent 层在检测到无法绑定时显式记录。

---

## 8. 与 main 分支既有账本的关系（跨阶段，M6 处理）

`origin/main` 已合并 B005 安全整改（`9dbbd8d`），引入 `confirmation.py`
（128-bit，无 `tool_id` / `arguments_digest` / 审计）。本分支的
`authorization.py`（256-bit，全绑定 + 审计 + `inspect` + `reject`）是其超集。

**本阶段决策**：不合并（属 §9.2 M6 范围），继续在隔离分支使用超集实现。
M6 的合并方案已预留：以 `authorization.py` 为主体，为 `confirmation.py`
的调用方提供适配层，避免两套账本并存。

---

## 9. 仍未闭合的授权相关风险

| 编号 | 内容 | 等级 | 阶段 |
|---|---|---|---|
| R-M3C-01 | 规划期生成 `output_dir`，同秒两次规划可能同名（不影响授权，影响产物隔离） | 中 | M4 |
| R-M3B-05 | `prepare_report` / `export_report` 带 write 标签但 `requires_confirmation=False` | 中 | M6 |
| C-01 | 双账本并存（main 的 `confirmation.py` vs 本分支 `authorization.py`） | 高 | M6 §9.2 |
