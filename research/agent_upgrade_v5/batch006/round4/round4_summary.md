# Batch006 第四轮执行总结

**批次：** `V5-BATCH-20261107-006` 第四轮
**时间：** `2026-11-07 19:30 – 19:45`（GMT+8）
**性质：** 裁定落地 + 只读安全审查 + 范围汇总
**状态：** **已停止，等待下一轮审批**

---

## 1. 六项任务完成情况

| # | 任务 | 结果 | 等级 |
|---|---|---|---|
| 1 | R2-D01 隐藏确认/拒绝按钮 | `states.js` + `workbench.html`，+11 −3 | `IMPLEMENTED + TESTED` |
| 2 | 创建 `state-badges.html` 研究 Harness | 8.9 KB，自包含，标注 RESEARCH HARNESS | `DELIVERED` |
| 3 | Edge Headless 截图 | 1 张，`file://` 直开，**零端口** | `VISUAL_VERIFIED(Research)` |
| 4 | B005-R02 只读安全审查 | 7 项全查，4 个入口，11 项新风险 | `INVESTIGATED` |
| 5 | 恢复 R2-D09/D12/D14 | **3/3 全部找到原文**，`UNRESOLVED` = 0 | `RESTORED` |
| 6 | G1 S1/S2/S3 方案补充 | 可执行清单（命令 + 判据 + 红线） | `READY_TO_EXECUTE` |
| 7 | Character Adapter 第二批范围 | 6 项候选 + 推荐组合 | `SCOPE_ONLY` |

---

## 2. 三件必须说清的事

### 2.1 `confirmation_token` 从来不存在

它只在两处出现：`protocol.py:160` 声明、`unified.py:105` 透传。**零生成、零校验、零消费。**

真正的门禁是 `executor_v5.py:79` 的一句字符串比较：`confirm_step != step.step_id`。`step_id` 形如 `step_1`，且随 `/api/v5/chat` 响应原样返回给客户端。

### 2.2 有 4 个执行入口，3 个不经过前端

| 入口 | 门禁 | 匿名可用 |
|---|---|---|
| `POST /api/v5/chat` `action=confirm` | `step_id` 相等 | 是 |
| **`POST /api/tasks/<id>/confirm`** | 任务状态 == `WAITING_FOR_CONFIRMATION` | **是（`task_id` 可从 `/api/tasks` 枚举）** |
| `POST /agent/v3/chat` `confirm:true` | 无 | 是 |
| 聊天回"是/确认/ok" | `_YES` 关键词表 | 是 |

**所以：R2-D01 隐藏按钮，对安全零贡献。** `B006R3-R01`"高"等级不变。

额外发现：V5 的计划同时存在于内存（`context.current_plan`）和 DB（`tasks.plan`）。通过第 2 个入口确认并执行后，DB 走完了，内存还停在"等待确认"——**双状态机漂移**。

### 2.3 第三轮说"找不到 R2-D09/D12/D14"是错的

原文一直在 `round2/` 里：

- `R2-D09` = 是否授权本地 git 提交到 `feature/v5-r3-character`（`r3_file_ownership.md:212`）
- `R2-D12` = D-16 是否 `DEFERRED`（`sse_d16_decision.md:248`）
- `R2-D14` = 是否 unset `RE0_ENTRY_URL` 且不开浏览器（`sse_d16_decision.md:250`）

第三轮只查了汇总表（`round2_review_report.md`，三项被简写成一行），没回一手决策表。本轮已补。附带发现：`R2-D09` 原文要求的分支名是 `feature/v5-r3-character`，实际建的是 `feature/v5-r3-impl` —— 记录缺失，非越权。

---

## 3. R2-D01 的实际效果

| 状态 | 改前 | 改后 |
|---|---|---|
| `WAITING_FOR_CONFIRMATION` | `等待确认` / 黄徽标 / **按钮渲染** | `等待确认` / 黄徽标 / **不渲染** |
| `actions` 模型 | `['confirm','reject']` | `['confirm','reject']`（**未删**） |
| 恢复方式 | — | `FEATURE_FLAGS.confirm_actions = true`（一行） |

**T14 专门验证恢复路径**：模拟开关打开后，两个等待态转 `true`，其余仍 `false`。这条测试防的是"把隐藏实现成删功能"。

截图（`evidence/state_badges_research_harness.png`）显示 16 行全部渲染，最右列"会渲染确认行"**全为"否"**，底部注记 `confirm_actions = false`。**该截图不是工作台证据。**

---

## 4. 测试

| 文件 | 项数 | 结果 |
|---|---|---|
| `test_character_system.py` | 128 | 0 失败 |
| `test_character_adapters.py` | 56 | 0 失败 |
| `test_v5_state_source_guard.py` | 22 | 0 失败 |
| `test_v5_state_alias.mjs` | 78 | 0 失败 |
| **合计** | **284** | **0 失败** |

负向对照（对未修复主仓）：node **13 项失败 exit=1**，source_guard **多项失败 exit=1**。证明不是恒真断言。

---

## 5. 合规实测

| 项 | 值 |
|---|---|
| 主仓 HEAD | `83c28979`（未变） |
| 主仓 `src/` | 干净 |
| 实施 HEAD | `6732625`（`feature/v5-r3-impl`） |
| 生产四文件哈希 | **全一致**（含 `tasks.jsonl` / `agent_context.db` / `predictor.py` / `teeth_viewer_web.html`） |
| plans 数量 | **198 = 198** |
| `output/` 与 `output/agent/` mtime | **未变** |
| 端口 8000/8021/8031/8032 | **全部未监听** |
| 运行中 python 进程 | **0** |
| `D:/RE.0_v5_g1` | **未创建** |
| 服务启动 / SQLite 连接 / pip / push | **0 / 0 / 0 / 0** |
| `IMPLEMENTED / TESTED / INTEGRATED / ACCEPTED` | **1 / 1 / 0 / 0** |

---

## 6. 等你裁定

| ID | 事项 | 建议 |
|---|---|---|
| **`B005-R02`** | 是否批 L1（票据）+ L2（四入口收口）实施 | **强烈建议批**，~200 行，唯一"高"风险根因 |
| `R4-D01` | Character 第二批组合 | A：`B2-1 + B2-5 + B2-3'`（不新增端点） |
| `R4-D02` | 角色面板默认开关 | A：默认 `false` |
| `R4-D03` | Desktop 传输层是否跳过 | A：跳过（无真实桌宠） |
| `R2-D09` | 分支名偏差 | A：接受现状、改文档 |
| `R2-D12` | D-16 是否 `DEFERRED` | A：`DEFERRED`，票据内绑定 session |
| `R2-D14` | 是否同意 unset `RE0_ENTRY_URL` 且不开浏览器 | A：同意（headless 静态截图不在此项约束内） |
| **G1** | 是否执行 | 一句话即可，方案已就绪，~10 分钟 |

---

## 7. 一句提醒

本轮把"确认按钮"藏起来了，但**确认这件事在后端仍然没有任何凭据**。现在的工作台比上一轮更"安全"的错觉更强，实际攻击面一模一样。

**下一轮如果只做一件事，应该做 `B005-R02` 的 L1 + L2，而不是继续扩 Character。**

---

**文件状态：`COMPLETED`**
**本轮已停止。**
