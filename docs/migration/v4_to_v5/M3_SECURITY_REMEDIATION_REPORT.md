# M3-A 八项 P0 安全修复报告

**计划编号**：RE0-V5-IMAGING-FULL-MIGRATION-001 / Phase M3-A
**编制日期**：2026-11-08
**基线**：`76106c1` → 本阶段修复
**授权来源**：计划书 §3.2 明确授权在隔离 worktree 内修改 Executor / Tool Registry / 确认机制 / 下载接口（**与 M0–M2 的阻断状态不同**）
**判定**：**M3-A PASS**；**M3 阶段整体未验收**（M3-B 工具接入 / M3-C Agent 调用链未完成，见 §8）

---

## 1. 共同根因

8 项 P0 并非 8 个独立 bug，而是**同一个授权模型缺陷**的 8 个入口：

> `ToolExecutor.execute()`（`src/agent/tools/executor.py:98`）虽有 `requires_confirmation` 门禁，
> 但上层多处把一个**客户端可控的布尔 `confirm=True` 或可枚举的 `step_id`** 直接当成"用户已确认"，
> 服务端从未签发、校验或消费过任何授权凭据。

因此修复采取**集中式**：在唯一统一执行入口建立服务端票据门禁，所有历史旁路（`registry.call` facade、V4 router/dispatcher、skills、CLI、V4 `execute_plan`）因共用该内核而一并被覆盖；再逐个入口补上"服务端签发 → 客户端出示 → 服务端消费"的流程。

---

## 2. 服务端授权内核（新增）

`src/agent/v5/authorization.py` — `GrantAuthority`：

| 要求（§5.2） | 实现 |
|---|---|
| 不可预测票据 | `secrets.token_urlsafe(32)`（256 bit 熵） |
| 绑定用户/任务/工具/参数摘要/有效期 | `principal` / `conversation_id` / `plan_id` / `plan_version` / `step_id` / `tool_id` / `arguments_digest` / `task_id` / `expires_at` |
| 服务端验证真实性 | `consume()` 逐项比对，任一不符返回 `None` |
| 只能用于指定操作 | 工具名、步骤、计划版本、参数摘要全部绑定 |
| 一次性消费 | `entry.consumed = True`，重放即拒 |
| 过期/撤销/重复/参数变化均拒绝 | TTL 600s、`revoke_plan()` / `revoke_all()`、摘要比对 |
| 普通自然语言不得成为授权 | `chat/agent.py` 的 `_YES` 分支不再执行动作 |
| 审计 | 每次 issue / consume / reject / revoke 落审计账本；**日志只记 token 前 6 位** |

**身份边界声明（诚实）**：V5 当前**没有真实用户身份认证**。票据主体 `principal` 由 `session_principal(session_id)` 用进程级密钥派生，是**会话级边界，不是用户身份**；服务端不读取、不信任任何客户端 `user_id`。生产环境仍需接入真实认证后把 principal 换成可信用户标识 —— 登记为 §7 遗留风险。

---

## 3. 八项 P0 逐项修复

| # | P0 | 根因位置 | 修复实现 | 测试证据 |
|---|---|---|---|---|
| 1 | `download-all-to-desktop` 任意写 | `app.py:1280` `sample_name` 同时拼源与目标路径 | 路由改为只接受已登记 `artifact_id` 列表，内存 zip 返回；不枚举客户端目录、不创建客户端目标目录、不写桌面 | T3 / H1 |
| 2 | `TaskService.start(confirm=True)` HTTP 直驱 | `runtime/service.py:147`、`app.py:442/459`、`scripts/agent_pipeline.py:131` | `start()` 忽略客户端 `confirm` 并记 `untrusted_confirm_ignored`；`_run_inner()` 增加 `_authorized_tasks` 守卫，关闭内部函数旁路 | T4 |
| 3 | `_YES` 高频词授权 | `chat/agent.py:100-104` 「好/是/可以」→ `_execute_action(confirm=True)` | 改为清空挂起动作并返回 `authorization_required`，不再执行任何工具 | T5 |
| 4 | 可枚举 `step_id` | `executor_v5.py:79` `confirm_step != step.step_id` | 客户端 `step_id` 只保留兼容提示语义；票据绑定实际执行的 step，工具层校验 | T2 / T7 |
| 5 | `confirmation_token` 零生成/校验/消费 | `protocol.py:160` 仅声明、`unified.py:105` 原样透传 | 新增 `GrantAuthority` 完整生命周期；`ToolCallRequest` 增 `grant_context` | T1 / T2 |
| 6 | `executor_v5.py:109` 硬编码 `confirm=True` | 同上 | 改为 `confirm=False` + `confirmation_token=token`，由统一执行器消费 | T2 / T6 |
| 7 | `/api/tasks/<id>/confirm` 跨体系执行 | `app.py:519` 无凭据直接 `TaskService.confirm()` | 路由强制 `confirmation_token`；`TaskService.confirm()` 校验并消费绑定 task_id 的票据；`GET /api/tasks/<id>` 在 WAITING 态由服务端签发票据 | T4 / H2 |
| 8 | `download-to-desktop` 任意文件复制 | `app.py:1253` 客户端 `sample_name` + `tooth_name` 直接 `os.path.join` | 改为 `artifact_id` → `resolve_artifact()`：登记查询 + `safe_join` 根约束 + `resolve()` 复查 + 文件存在 + SHA-256 校验，再 `send_file` | T3 / H1 |

**下载模块**：新增 `src/imaging/security/artifact_access.py`（纯库），`ALLOWED_KINDS` 白名单、路径穿越/符号链接逃逸/哈希不一致一律拒绝，失败返回明确 403，不返回虚假成功。

---

## 4. 替代绕过路径审查（§5.5）

| 路径 | 审查结论 |
|---|---|
| `ToolRegistry.call()` 兼容 facade | `registry.py:126` 委托 `_executor.execute()`，裸 `confirm=True` 被拒（T7 实证） |
| `src/agent/router/dispatcher.py:101` `confirm=True` 重跑 | 经 skills → `registry.call` → 同一执行内核，被门禁覆盖 |
| `src/agent/skills/base.py:111` `ctx.confirm` | 同上 |
| `src/agent/planner.py:337` / `project_tools.py:605` `registry.call` | 同上 |
| `src/agent/mcp_server/server.py:245` | 同上（stdio 路径） |
| V4 `execute_plan(confirm=True)`（不经 ToolExecutor） | `TaskService._run_inner` 新增 `_authorized_tasks` 守卫，未授权即抛 `PermissionError` 并落 FAILED（T4 实证） |
| `unified.py:121` `registry.call("check_mesh")` | 只读工具，仍委托同一执行内核并保留审计；不产生高风险执行 |
| 客户端伪造 `grant_context` / `principal` | HTTP 层不读取这些字段；`principal` 由服务端进程密钥派生（T1 跨主体拒绝实证） |

**未发现可在无票据情况下执行 `requires_confirmation=True` 工具的路径。**

---

## 5. 测试结果与原始日志

| 测试 | 结果 | 日志 |
|---|---|---|
| M3-A 安全测试（7 组） | **`7/7 PASS`，EXIT=0** | `m3_security/logs/tests.{json,log}` |
| HTTP 路由集成 + V5 回归（4 组） | **`4/4 PASS`，EXIT=0** | `m3_security/logs/http_regression.{json,log}` |
| M2 隔离单测回归 | **8/8** | `m3_security/logs/m2_unit_regression.log` |
| M2 浏览器回归 | **16/16** | `m3_security/logs/m2_e2e_regression.log` |
| M1 全量浏览器回归 | **46/46** | `m3_security/logs/m1_e2e_regression.log` |

覆盖：正常/异常/边界/攻击输入（重放、过期、撤销、跨会话、跨计划、参数篡改、伪造 token、路径穿越、哈希不匹配、客户端目录注入）、统一执行链、HTTP 路由层、原有对话能力回归。

**失败记录**（自主修复，未删除用例、未降低断言）：
- 首轮 3/6 → 大小写错误码、`TaskPlan` 缺 `plan_id`、静态断言过严 → 修测试脚本后 6/6。
- HTTP 回归首轮 3/4 → `WorkspaceContext` 需 `conversation_id`/`root_dir` → 修后 4/4。
- 安全测试第二轮 5/6 → `ChatReply` 字段是 `intent` 非 `kind` → 修后 6/6，再补 T7 得 7/7。

---

## 6. 保护边界复核

| 项 | 结果 |
|---|---|
| 仅在隔离 worktree 修改 | ✅ |
| 未 push / 未 merge main / 未删除他线文件 | ✅ |
| 未连生产数据库、未用真实患者数据、未在正式 `output/` 写产物 | ✅ 所有测试数据在 `m3_security/fixtures/` |
| 未通过删除权限检查或扩大默认权限消除失败 | ✅ 门禁**加强**，只读工具保持可用（T2 回归） |
| 未把前端按钮状态当安全边界 | ✅ 校验全在服务端 |
| 未把可预测 ID / 客户端 token 当可信授权 | ✅ 256bit 票据 + 服务端派生主体 |
| 未把 `confirm=True` 作为默认绕过 | ✅ 已降级为兼容字段，不构成授权 |
| 下载接口不接受任意客户端路径/目标目录 | ✅ |

---

## 7. 遗留风险与行为变更（必须知悉）

| # | 项 | 级别 | 说明 |
|---|---|---|---|
| R-1 | 无真实用户身份认证 | **P1** | principal 是会话级边界；生产需接认证体系 |
| R-2 | `prepare_report` / `export_report` 被注册为 `requires_confirmation=False` 却带 `write` 标签（M0 A-7） | P1 | 服务端历史定义；改变它需产品决策并接票据签发流程，M4 处理 |
| R-3 | 授权账本为进程内存态 | P2 | 服务重启后待确认票据失效（待确认任务本就不可恢复），M4 持久化时一并设计 |
| R-4 | 下载语义变更 | P2 | 旧接口「写服务器桌面」改为「HTTP 文件下载 / zip 导出」，V4 前端文案需 M4 同步 |
| R-5 | `GET /api/tasks/<id>` 每次 WAITING 态签发新票据 | P2 | 旧票据仍有效直至 TTL；建议 M4 改为按任务缓存单一票据 |
| R-6 | 并行 `feature/b005-r02-security` 也实现了确认账本 | **P1 集成冲突** | 见 §9，M6 必须二选一/合并，禁止两套并存 |
| R-7 | `artifacts/artifact_registry.sqlite3` 是独立业务库 | P2 | M4 需整合进 V5 正式存储层并给迁移/回滚方案 |

---

## 8. M3 阶段状态（诚实）

| 子阶段 | 状态 |
|---|---|
| **M3-A 八项 P0 根因修复** | ✅ **完成并通过测试**（本报告） |
| M3-B ToolSpec 契约完善 + 8 个医学影像工具接入 | ❌ **未完成**：`tool_id` / `output_schema` 未补，工具未注册 |
| M3-C Agent 调用链（意图→参数→引用→权限→确认→Executor→反馈） | ❌ **未完成**：仅具备安全执行入口，未建立完整调用链与 10 类场景测试 |
| M3-D 阶段整体验收 | ⏸ **未验收**（依赖 M3-B/C） |

**因此 M3 阶段整体不能宣告完成，M4—M6 尚未开始。** 计划书 §10.3 的 M3 自动推进条件（"工具安全接入测试通过"）未满足，本轮不自动进入 M4。

---

## 9. 集成冲突登记（M6 输入）

`feature/b005-r02-security`（`1e3ec1b`）并行实现了 `src/agent/v5/confirmation.py`（`ConfirmationLedger`），并改了 `executor_v5.py` / `v5_agent_api.py` / `workbench.html`。本分支实现 `src/agent/v5/authorization.py`（`GrantAuthority`），签名与文件均不同：

| 维度 | 本分支 | 并行线 |
|---|---|---|
| 模块 | `authorization.py` | `confirmation.py` |
| 票据熵 | 256 bit | 128 bit |
| 参数摘要绑定 | ✅ | ❌ |
| 撤销 / 审计 | ✅ | 部分 |
| `execute()` 签名 | `confirm_step` + `step_grants` | `confirmed_steps` |

**M6 集成结论**：两条线的确认机制**必须二选一或合并**，绝不能并存两套账本；合并时不得自动 ours/theirs，需逐行冲突分析（尤其 `app.py` 同时被桌宠挂接与下载修复修改）。本阶段未 cherry-pick、未覆盖、未合并任何并行线提交。

---

## 10. M3-A 验收判定

| §5.5 条件 | 结果 |
|---|---|
| 八项 P0 全部有修复实现和对应测试 | ✅ 8/8 |
| 不存在已知的原漏洞利用路径 | ✅ §4 替代旁路审查 + T1–T7 |
| 不存在绕过统一 Executor 的旁路 | ✅ V4 `execute_plan` 已加守卫；MCP/CLI/skills 共用内核 |
| 任务状态与执行结果一致 | ✅ 拒绝路径落 FAILED + 事件 |
| 下载只能访问经过授权的产物 | ✅ 登记 + 根约束 + 哈希 |
| 所有关键操作有审计信息 | ✅ `GrantAuthority.audit_log()` + `untrusted_confirm_ignored` 事件 |
| 原有 Agent 对话能力没有回归破坏 | ✅ H3 + M1/M2 全量回归 |

**M3-A：PASS。M3 整体：未完成（M3-B/C 待做）。**
