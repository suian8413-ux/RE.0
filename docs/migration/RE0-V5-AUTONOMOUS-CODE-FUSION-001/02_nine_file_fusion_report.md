# 02 九文件融合报告

依据：RE0-V5-CORE-CONTRACT-FUSION-001（P0-P9，@ 08f30b5）。
原始现场：`conflict_evidence/`（9 blob，标记完整）。

## 逐文件裁定与落地

| 文件 | 设计裁定 | 落地核对 | 本任务修正 |
|---|---|---|---|
| store.py | imaging m4 基体 + main 监听器五件 | ✅（_event_listeners/_listener_lock/add_event_listener/remove/_notify_listeners 异常吞掉/recent_events(80)/add_event stamp 前置+lastrowid+post-commit 通知） | LF 规范化 |
| executor_v5.py | imaging 全量（票据门禁+坏票回 waiting 不钉 failed） | ✅（confirmation_required/authorization_denied/ticket_from_other_instance 三分支；step_authorization_denied 事件） | LF 规范化 |
| agent_core.py | imaging GrantAuthority 全链 + main 终态检查 + 清 3 处脏残留 | ✅ 无 confirmed_steps/ConfirmationLedger/invalidate_plan 残留；**终态检查原缺失 → 本任务自 main 移植**（confirm_and_continue 消费前拒绝，票据保持未消费） | +终态检查 |
| app.py | imaging LF 基体 + main character 三件 | ✅ build_v5_registry/确认签发/安全下载/医学路由 + _character_runtime/_attach/双路由 | **修 _CSt 未定义**（NameError 被吞 → Character 永不挂接）；**修 /api/v5/character 懒加载自举顺序**（W2）；匿名详情降级；幂等恢复票据 |
| v5_agent_api.py | imaging + authorization_denied→error | ✅ 512MB 守卫/startup/revoke_plan；**映射原缺失 → 本任务补**（main 的 confirmation_invalid 改写为 authorization_denied） | +映射 |
| index.html | imaging + Character 卡 | ✅ character.html 入口卡 | LF 规范化 |
| api_client.js | imaging + character() 双字段兼容 | ⚠️ **前会话把 character 方法追加到对象闭括号之后（孤儿成员）→ 全模块 SyntaxError、前端全灭**；本任务移回对象内部 | **P0 语法修复** |
| workbench.html | imaging 三维基体 + main 四件 | ✅ char-widget/导航/hasCredential(confirmation_token)；**Glass CSS 原缺失 → 按「仅非视口 chrome」裁定注入**；视口区保持 imaging 真三维样式 | +Glass；D3 事件轮询/双形状态/恢复确认（见 06） |
| test_v5_agent_core.py | imaging 全文 + main 终态拒绝测试 | ✅ imaging 全文 | +终态拒绝测试（11/11） |

## 附加融合面（设计 P6 未列但融合必需）

- 删除 `src/agent/v5/confirmation.py`（零存活消费者）及其专属测试
  `tests/test_b005_r02_confirmation.py`；其 T1-T3 终态语义在
  test_v5_agent_core 以 GrantAuthority 形态重写，攻击矩阵由
  test_tool_executor_v5(27)/m3/m5 套件承接。
- `tests/test_char_full_chain.py`（main 侧）：按统一 API 移植——
  confirmation_token 键、segment→collect 双确认、revoke_plan、
  authorization_denied；collect mock 按「0 产物=失败」诚实评估契约修正（24/24）。
- `planner_v5.py` 自动合并（main 的 B005-R02 D3：重规划需确认步骤不降级 pending）。

## 决策记录（ADR 摘要）

- **A-1 行尾**：九文件统一 LF（imaging 基体惯例；main 侧 CRLF 文件不重排，
  最小 diff 原则）。
- **A-2 终态检查范围**：仅 confirm_and_continue（重规划是失败恢复通道，
  重规划会把任务置回 WAITING 并重签新票，不构成绕过）。
- **A-3 Glass 裁定**：非视口 chrome 全量引入；视口（.wb-viewport/.vp-*）
  规则排除，避免覆盖真三维工作区样式。
- **A-4 api_client 孤儿方法**：修复方式为移回对象内（保持 main 方法签名
  与双字段兼容），不重写模块。

## 测试证据

- `tests/` 40 套全绿（数据基线除外，见 08）；UI 静态守卫 12/12；
  char_full_chain 24/24；agent_core 11/11。
