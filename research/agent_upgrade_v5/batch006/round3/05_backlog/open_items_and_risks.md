# 第三轮：未完成事项与风险清单

**批次：** `V5-BATCH-20261107-006` 第三轮
**截止时间：** 2026-11-07 19:25（GMT+8）
**性质：** 本轮结束时的真实状态，不含推测

---

## 1. 状态矩阵（四词严格分开，不混用）

| 模块 | `IMPLEMENTED` | `TESTED` | `INTEGRATED` | `ACCEPTED` | 说明 |
|---|---|---|---|---|---|
| **B006-R01** 状态词兼容 | ✅ 是 | ✅ `UNIT_TESTED`（81 项） | ❌ 否 | ❌ 否 | 视觉未验证（`VISUAL_NOT_VERIFIED`）；安全校验未实现 |
| **Character 第一批** | ✅ 是 | ✅ `UNIT_TESTED`（184 项） | ❌ 否 | ❌ 否 | 无 HTTP 入口、无前端消费、无 Agent 接入 |
| `CharacterEvent` / `event_protocol` | ✅ | ✅ | ❌ | ❌ | 无外部数据源接入 |
| `CharacterManager` | ✅ | ✅ | ❌ | ❌ | 进程内单例，无调度器 |
| `WorkbenchCharacterAdapter` | ✅ | ✅ | ❌ | ❌ | `snapshot()` 只有测试能调 |
| `DesktopCompanionAdapter` | ✅ | ✅ | ❌ | ❌ | 恒 `NONE`，无真实桌宠 |
| **G1 隔离验证** | ❌ 未执行 | ❌ | ❌ | ❌ | 仅完成核对（`01_g1/`） |
| **R3-S 视觉验证** | ❌ 未执行 | ❌ | ❌ | ❌ | 仅提交申请（`04_authorization/`） |

**一句话**：本轮产出 **2 个 `IMPLEMENTED + UNIT_TESTED` 模块**，**0 个 `INTEGRATED`**，**0 个 `ACCEPTED`**。

---

## 2. 本轮新增风险（7 项）

| ID | 风险 | 等级 | 是否会随时间恶化 |
|---|---|---|---|
| `B006R3-R01` | **确认按钮可点击但无安全校验**（`B005-R02` 的 UI 化暴露）。修复前按钮不出现，修复后出现——但校验仍是零 | **高** | 是（UI 越完善，暴露面越大） |
| `B006R3-R02` | **双模块名混用**会让 `CharacterState` 判定失败（实测 `is` 为 `False`）。当前靠"包内相对导入"约束，**无运行时强制** | 中 | 是（新增模块越多，混用概率越高） |
| `B006R3-R03` | `STATUS_ALIASES` 需与后端词手工同步。后端改名时前端别名会静默失效 | 低 | 是（已由守卫 `G5` 在改名时报警） |
| `B006R3-R04` | `step_succeeded` 不判定"全部完成"。若后端某路径只写 `step_succeeded` 不写 `task_finished`，角色停在 `EXECUTING` | 低 | 否（生产 58 条 `task_finished` 覆盖） |
| `B006R3-R05` | `_seen` 有界 FIFO（200），被淘汰事件再次到达会被当新事件处理 | 低 | 是（长会话） |
| `B006R3-R06` | `CharacterManager` 进程内状态，**服务重启后角色回到 `IDLE`** | 低 | 否（第一版允许） |
| `B006R3-R07` | **无调度器**：`poll()` 没人调，角色不会自动更新。本批交付的是"能力"不是"自动化" | 中 | 否 |

---

## 3. 本轮关闭的风险

**0 项。** `B006-R01` 修复的是"显示错误"，不是任何已登记风险的根因。

---

## 4. 从第二轮继承的开放项（未关闭）

### 4.1 需要用户裁定的（第二轮 14 项中，本轮已隐含裁定 2 项）

| ID | 事项 | 本轮处理 |
|---|---|---|
| `R2-D01` | 安全校验未实现前确认按钮是否显示 | **隐含采用 A（显示）**，已在 `b006_r01_report.md` §5 说明。**需用户复核** |
| `R2-D02` | 是否补 `READY` / `WAITING_FOR_INPUT` 别名 | **已采用 A（补全）** |
| `R2-D03` | 是否允许创建 `src/character/` | **已执行**（用户第三轮指令第四章已授权） |
| `R2-D04` | `PLANNING` 保留还是移除 | **保留但不产生**（`B006R2-R09` 仍开放） |
| `R2-D05` | `WorkbenchCharacterAdapter` 归属 | **已前移到第一批**（§2.6 说明） |
| `R2-D06` | 是否接受"无 HTTP 入口" | **接受**（本轮未建端点） |
| `R2-D07` | 是否新建 `_impl` worktree | **已执行**（用户第三轮指令第一章已授权） |
| `R2-D08` | 是否批 `R3-S`（8032 单次启动） | **未执行**，改为提交独立申请（`R3-D03~D08`） |
| `R2-D09` | — | 未见记录，待用户确认 |
| `R2-D10` | 是否接受"无覆盖率工具" | **接受**（未安装 pytest-cov） |
| `R2-D11` | 是否接受 `R3-S` 为唯一视觉验证 | **发现问题**：原方案不可达（见 `r3s_runtime_safety_request.md` §0） |
| `R2-D12` | — | 未见记录，待用户确认 |
| `R2-D13` | SSE 用 fetch 流还是 EventSource | **未触及**（SSE 未实施） |
| `R2-D14` | — | 未见记录，待用户确认 |

> `R2-D09` / `R2-D12` / `R2-D14` 在本轮对话上下文中无可查记录，**列为待用户补正**，不臆造内容。

### 4.2 技术债与已知缺口

| ID | 内容 | 状态 | 影响 |
|---|---|---|---|
| `B005-R02` | **`/api/v5/chat` 无 token 校验**（任何人知道 `step_id` 就能确认执行） | **仍开放**，本轮未收紧也未放宽 | **高** |
| `B006R2-R06` | `READY` / `WAITING_FOR_INPUT` 前端映射缺口 | **本轮已补别名**（预防性） | 已缓解 |
| `B006R2-R08` | Python 侧无测试运行器（pytest 缺失、`unittest discover` 0 用例） | 仍开放 | 中（自执行脚本可用） |
| `B006R2-R09` | `PLANNING` 状态无对应真实事件 | 仍开放（保留枚举不产生） | 低 |
| `B006R2-R10` | `task_events` 无 `conversation_id`，事件级归属需先有 `task_id` | 仍开放 | 低（`tasks` 表可反查） |
| `B006R2-R11` | emit 路径 `event_id` 需合成，可能与 DB 自增 ID 不一致 | **已处理**（`dedup_key` 用 `h:` 前缀隔离） | 已缓解 |
| `B006R2-R12` | Character 状态为进程内单例，多 worker 不一致 | 仍开放 | 低（当前单进程） |
| `B006R2-R17` | `poll()` 无调度器 | 仍开放（即 `B006R3-R07`） | 中 |
| `B006R2-R21` | 无 pytest-cov，无法给出覆盖率百分比 | 仍开放 | 低 |
| `B006R2-R23` | 前端渲染只能靠人工验证，无回归保护 | **本轮部分缓解**：`test_v5_state_alias.mjs` 覆盖了 `taskState` 逻辑与 `canConfirm` 表达式，但**视觉呈现仍无回归保护** | 中 |
| `SSE-D1` | `TaskStore.events` `LIMIT 300` 可能截断长任务事件 | 仍开放（P2） | 低 |
| `SSE-D2` | SSE deadline 600s vs `run_segmentation` 900s 超时 | 仍开放（证据已备） | **中** |
| `SSE-D16` | 前端 15s 超时 vs SSE 长连接 | 仍开放（方案已备） | **中** |

---

## 5. 本轮明确未做的事（避免误解）

| 项 | 为什么没做 |
|---|---|
| `AgentEventAdapter`（读 `task_events`） | 用户第四章第一批清单**未列入**；需读 DB，属 R3-b |
| `TaskStateAdapter`（任务摘要 / 会话反查） | 同上 |
| `/api/v5/character` HTTP 端点 | 未授权；且会导致 `INTEGRATED` 声明，需单独评审 |
| 前端消费 Character 状态 | 未授权；`workbench.html` 除 R01 的 1 行外零改动 |
| 任务列表页（`tasks.html` 内容） | 不在本轮范围，但它是"12 条历史任务可见"的前提（`R3-D07`） |
| 修复 `B005-R02`（token 校验） | 未授权；需 R3 才能在 Adapter 层加校验 |
| 任何后端 `.py` 修改 | 本轮零后端改动 |
| 任何 SQL / 生产数据操作 | 本轮零 SQL |
| 启动服务 / 浏览器 | 本轮零次 |
| `pip install` | 本轮零次 |

---

## 6. 下一步的最小可行动作（按依赖排序）

| # | 动作 | 前置 | 预计成本 | 产出 |
|---|---|---|---|---|
| 1 | **裁定 `R2-D01`**：确认按钮显示 or 隐藏 | 无 | 1 次决策 | 若改 B，1 行代码 + 重跑 81 项测试 |
| 2 | **裁定 `R3-D03~D08`**（R3-S 方案） | 无 | 1 次决策 | 若选 A，需新增 1 个 HTML + 起 8032 + Edge 截图 |
| 3 | **批准 G1 五项（含 S1/S2/S3 增补）** | `R3-D01`/`R3-D02` | 5 分钟 | 服务进程隔离证据 |
| 4 | `AgentEventAdapter` + `TaskStateAdapter`（R3-b） | 需新授权 | 约 200 行 + 约 30 项测试 | Character 接上真实数据源 |
| 5 | `/api/v5/character` 端点 | 需新授权 | 约 40 行 | 首次 `INTEGRATED` |
| 6 | 任务列表页（让 12 条历史任务可见） | 需新授权 | 未知（依赖 `/api/tasks` 整合） | 使原定的视觉验收成为可能 |
| 7 | `B005-R02` token 校验 | 需 R3 授权 | 未知 | **关闭高风险项** |

**依赖关系**：3 独立；4 → 5 → 6 顺序依赖；7 独立但优先级最高（唯一"高"等级风险）。

---

## 7. 本轮交付物清单

### 7.1 代码（15 + 1 文件，+2145 / -4 行）

```
src/character/__init__.py
src/character/adapters/__init__.py
src/character/adapters/desktop.py
src/character/adapters/workbench.py
src/character/event_protocol.py
src/character/interfaces.py
src/character/manager.py
src/character/models.py
src/character/state_mapper.py
src/ui/v5/js/states.js                  (改)
src/ui/v5/pages/workbench.html          (改)
tests/test_character_adapters.py
tests/test_character_system.py
tests/test_v5_state_alias.mjs
tests/test_v5_state_source_guard.py
```

### 7.2 文档（6 份）

```
round3/00_preflight/round3_isolation_record.md
round3/01_g1/g1_pre_execution_verification.md
round3/02_implementation/b006_r01_report.md
round3/02_implementation/character_system_report.md
round3/03_verification/production_integrity_report.md
round3/04_authorization/r3s_runtime_safety_request.md
round3/05_backlog/open_items_and_risks.md   ← 本文件
```

### 7.3 测试原始输出（6 份）

```
round3/test_output/01_test_character_system.log          128 passed
round3/test_output/02_test_character_adapters.log         56 passed
round3/test_output/03_test_v5_state_source_guard.log      22 passed
round3/test_output/04_test_v5_state_alias.log             59 passed
round3/test_output/negative_control/05_state_alias_vs_unfixed.log    47/9  (exit 1)
round3/test_output/negative_control/06_source_guard_vs_unfixed.log   12/8  (exit 1)
```

---

## 8. 合规自查（对照用户第三轮 18 条指令）

| 指令 | 状态 |
|---|---|
| 一、创建 `_impl` worktree，与 `_g1` 分离 | ✅ `D:/RE.0_v5_impl`，`_g1` 未创建 |
| 二、记录 worktree 绝对路径、分支、HEAD | ✅ `00_preflight` §1 |
| 二、确认生产不在测试写入路径 | ✅ 机器验证 |
| 二、SQLite/JSONL/日志/输出落隔离 | ✅ `_impl` 内 0 残留 |
| 二、禁止 `D:\RE.0` 进 `sys.path` | ✅ 显式断言通过 |
| 二、记录双模块名风险 | ✅ 新增实测证据 + `C5` 守卫 |
| 二、不安装新依赖 | ✅ 0 次 |
| 三、只改 `states.js` + `workbench.html` | ✅ 仅此 2 文件 |
| 三、兼容两状态、不改后端、未知兜底、Node 真测试、无弱断言 | ✅ 全部 |
| 四、Character 7 类模块 + 10 态 + 10 条要求 | ✅ 全部（§3 逐条对照） |
| 五、8 类测试 + 真实断言 + 记录原始输出 | ✅ 265 项 |
| 六、R3-S 不自动执行，先提交 6 项核查 | ✅ `04_authorization` |
| 七、每模块跑测试 / 查 diff / 查禁止文件 / 查生产 / 记哈希 | ✅ |
| 七、提交 7 类交付 | ✅ 全部 |
| 七、不混用四词 | ✅ §1 矩阵 |
| 七、**本轮完成后停止** | ✅ **已停止** |

---

**文件状态：`COMPLETE`**
**本轮已停止。等待用户裁定 `R3-D01~D08` 与 `R2-D01`。**
