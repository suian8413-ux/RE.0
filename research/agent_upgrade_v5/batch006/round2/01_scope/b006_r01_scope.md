# B006-R01 状态兼容修复：精确范围

**批次：** `V5-BATCH-20261107-006` 第二轮
**权限：** R0/R1（本文件只做定位，**未修改任何代码**）
**性质：** 精确到行号的修复清单 + 测试设计

---

## 1. 问题陈述（精确版）

| 侧 | 位置 | 实际值 |
|---|---|---|
| 后端 | `src/agent/runtime/service.py:24` `_PLAN_TO_TASK["needs_confirmation"]` | `"WAITING_FOR_CONFIRMATION"` |
| 后端 | `src/agent/runtime/service.py:81` `tasks.update(status="INTERRUPTED")` | 另一状态，与本问题无关 |
| 前端 | `src/ui/v5/js/states.js:9` `TASK_STATES` 键 | `"WAITING_CONFIRMATION"`（**少了 `_FOR_`**） |
| 前端 | `src/ui/v5/pages/workbench.html:410` | `taskStatus === 'WAITING_CONFIRMATION'`（**同样少 `_FOR_`**） |

**生产库中该状态的任务数：12 条**（`tasks.status` 分布实测，见 `sse_d2_evidence.md` §4 同源查询）。

**用户可见后果**：这 12 条任务在 v5 工作台中命中 `taskState()` 的兜底分支：

```js
// states.js:34-36
return TASK_STATES[name] || { label: name || '未知', cls: 'b-muted', actions: [] };
```

→ 显示为裸字符串 `WAITING_FOR_CONFIRMATION`、灰色 `b-muted` 徽标、无确认按钮。

---

## 2. 修复面：2 个文件，2 处必改

### 2.1 必改点 1 —— `src/ui/v5/js/states.js:5-18`

**推荐做法：加别名层，不动 12 态结构。**

理由：`TASK_STATES` 是 `A1U3_state_contract 层3 冻结`的产物（见 `states.js:1` 注释）。直接往里加第 13 个键会**破坏"12 态"的契约表述**，且无法表达"这是别名不是新态"。

建议新增：

```js
// 后端实际状态词 → 契约状态词（B006-R01：后端 service.py:24 用 WAITING_FOR_CONFIRMATION）
const STATUS_ALIASES = {
  WAITING_FOR_CONFIRMATION: 'WAITING_CONFIRMATION',
};

export function taskState(name) {
  const key = STATUS_ALIASES[name] || name;
  return TASK_STATES[key] || { label: name || '未知', cls: 'b-muted', actions: [] };
}
```

改 `taskState()`（`:34-36`），**不改 `TASK_STATES` 定义块**。

**副作用检查**：

| 调用点 | 影响 |
|---|---|
| `workbench.html:397` `const st = taskState(taskStatus)` | 正向修复 |
| `workbench.html:427` `pollTaskStatus` 内 `taskState(task.status)` | 正向修复 |
| 兜底返回值 `label` 仍用**原始** `name` | 未知态显示不变，符合"未知状态有明确兜底" |

### 2.2 必改点 2 —— `src/ui/v5/pages/workbench.html:410`

```js
// 现状
const canConfirm = taskStatus === 'WAITING_CONFIRMATION';

// 必须改为（不能只依赖 states.js，因为这是独立硬编码判断）
const canConfirm = taskState(taskStatus).actions.includes('confirm');
```

**为什么不能只改 states.js**：`canConfirm` 是**独立于 `TASK_STATES` 的硬编码字符串比较**。只改 `states.js` 会让徽标显示正常，但**确认按钮永远不出现**——形成"状态显示了、但无法操作"的半修复。

**为什么改用 `.actions.includes()` 而不是 `['WAITING_CONFIRMATION','WAITING_FOR_CONFIRMATION'].includes(...)`**：前者**消除第二个硬编码源**，把"哪些状态可确认"收敛到 `TASK_STATES` 一处。这是结构改进，且顺带激活了原本是死数据的 `actions` 字段。

### 2.3 不需要改的地方（已核实）

| 位置 | 为什么不用改 |
|---|---|
| `states.js:47` `LEGACY_STATES.needs_review` | V4 旧路径（`/api/tasks` 旧记录）映射到 `needs_review`，与本问题无关 |
| `states.js:28-32` `STEP_STATES` | step 层状态词是 `needs_confirmation`，**与 task 层不同**，当前已正确 |
| `tasks.html`（12 行） | **纯占位页**，不渲染任何任务，不会命中该状态 |
| `viewer.html`（11 行） | 占位页 |
| `settings.html` | 不涉及任务状态 |
| 后端任何文件 | **本方案不改后端** |

### 2.4 `actions` 字段的现状（重要澄清）

全仓检索 `.actions` 的消费点：**零命中**（只有 `states.js` 内的定义与兜底返回值）。

**`actions` 是契约占位数据，当前无任何 UI 代码读取。**

这意味着：
- §2.2 改用 `.actions.includes('confirm')` 会**首次激活**该字段
- 激活后，`PAUSED` 的 `['resume','cancel']`、`FAILED` 的 `['replan']` 等**仍不会被消费**（只有 `canConfirm` 这一处用）
- **不会因为激活而让"未实现能力"凭空出现**（`FEATURE_FLAGS.pause_resume = false` 仍是独立开关，见 `states.js:22`）

**但必须注意**：`PAUSED`/`PLANNING`/`QUEUED`/`NEEDS_REVIEW` 是**后端从不产生的死键**（`service.py:24` 只映射 8 个值），激活 `actions` 不影响它们。

---

## 3. 后端状态词全集（只读确认，作为映射依据）

`service.py:24-33` `_PLAN_TO_TASK` 共 8 条映射：

| plan 侧 | task 侧（真实存储值） |
|---|---|
| `pending` | `READY` |
| `needs_input` | `WAITING_FOR_INPUT` |
| `running` | `RUNNING` |
| `needs_confirmation` | **`WAITING_FOR_CONFIRMATION`** ← 问题源 |
| `completed` | `COMPLETED` |
| `failed` | `FAILED` |
| `cancelled` | `CANCELLED` |
| `interrupted` | `INTERRUPTED` |

**外加上 `create_task()` 写入的初态 `CREATED`**（`service.py` create_task 内显式赋值）。

**后端实际可能出现的 task 状态 = 9 个**：`CREATED`、`READY`、`WAITING_FOR_INPUT`、`WAITING_FOR_CONFIRMATION`、`RUNNING`、`COMPLETED`、`FAILED`、`CANCELLED`、`INTERRUPTED`。

**前端 `TASK_STATES` 12 态与之对照**：

| 后端真实态 | 前端是否有键 | 结果 |
|---|---|---|
| `CREATED` | ✅ `:6` | 正常 |
| `READY` | ❌ | **裸字符串显示** |
| `WAITING_FOR_INPUT` | ❌（有 `WAITING_USER`，词不同） | **裸字符串显示** |
| `WAITING_FOR_CONFIRMATION` | ❌（有 `WAITING_CONFIRMATION`） | **裸字符串显示** ← 本单主目标 |
| `RUNNING` | ✅ `:11` | 正常 |
| `COMPLETED` | ✅ `:13` | 正常 |
| `FAILED` | ✅ `:14` | 正常 |
| `CANCELLED` | ✅ `:15` | 正常 |
| `INTERRUPTED` | ✅ `:16` | 正常 |

**所以修复面其实有 3 个缺失映射，不止 1 个。**

- `WAITING_FOR_CONFIRMATION` → 12 条生产任务（本次主目标）
- `READY` → 需查生产是否有该状态的任务
- `WAITING_FOR_INPUT` → 需查生产是否有该状态的任务

> **§3 是本单相对第一轮判断的增量**：第一轮只报了 `WAITING_FOR_CONFIRMATION`，实际是 **3 个映射缺口**。后两个生产量需核（见 §4.2）。

---

## 4. 生产影响面（只读实测口径）

### 4.1 12 条 `WAITING_FOR_CONFIRMATION` 的任务

已由 `SELECT status, COUNT(*) FROM tasks GROUP BY status` 实测（`mode=ro`）。

### 4.2 生产状态分布（已实测，`mode=ro`）

```
tasks.status 完整分布（38 条）
  COMPLETED                    20
  WAITING_FOR_CONFIRMATION     12   ← 前端 MISSING
  INTERRUPTED                   3
  FAILED                        3
  合计                          38
```

**结论：生产库只有 4 个状态值，`WAITING_FOR_CONFIRMATION` 是唯一缺失映射的状态。**

- `READY` 生产量 **0** → 理论缺口，未出现
- `WAITING_FOR_INPUT` 生产量 **0** → 理论缺口，未出现
- `RUNNING` 生产量 **0** → 有意思：所有任务要么在等待确认，要么已完成/失败/中断。**没有一条任务记录了 `RUNNING` 落库**（`RUNNING` 只出现在 `task_events.status` 里，不进 `tasks.status`）

**因此修复面精确为 1 个状态。**

**但推荐仍一次性补全三个别名**（成本相同，避免"下次出现再修"）：主目标 `WAITING_FOR_CONFIRMATION`，附带 `READY`、`WAITING_FOR_INPUT`。附带项登记为 `B006R2-R06`（未出现，预防性）。

---

## 5. 修复后会不会误触发 12 条历史任务

**结论：不会。已逐条论证。**

| 路径 | 是否会渲染确认按钮 | 依据 |
|---|---|---|
| `workbench.html` 主界面 | **否** | `canConfirm` 只在 `renderPlan(plan)` 内计算，`plan` 来自当前会话 `context.current_plan`。历史任务不进 `renderPlan` |
| `tasks.html` 任务中心 | **否** | 12 行纯占位，无任何任务渲染代码 |
| `pollTaskStatus(taskId)` | **否** | 只渲染徽标（`:443-445`），不调用 `renderPlan`，不产生按钮 |
| 会话恢复（`_get_context`） | **仅当** 该任务属于当前会话 | `context.current_task_id` 由会话级状态决定，历史任务不属于任何新会话 |

**所以：修复只是"让 12 条历史任务在列表里显示出正确的中文标签和黄色徽标"。**

### 5.1 一个额外的好消息：这 12 条是测试数据

实测 `tasks.conversation_id` 分组：

| 会话 | 12 条挂起任务中的条数 |
|---|---|
| `test-conv` | 8 |
| `conv-order` | 2 |
| `audit-test` | 1 |
| `conv-hijack` | 1 |

**四个会话名全部是测试会话**（`conv-hijack` 明显来自越权测试）。

**这意味着**：
- 修复后显示的是**测试任务的正确标签**，不存在"暴露或误操作真实业务数据"的风险
- 这 12 条任务的存在本身说明**生产库被测试污染过**——这是既有事实，登记为 `B006R2-R13`（数据卫生问题，不在本单修复范围）

**但有一个必须承认的残留**：如果用户**手工构造** `POST /api/v5/chat` 带 `action=confirm` 与某历史 `step_id`，后端 `confirm_and_continue(context, step_id=...)` 会尝试执行——**但这与本次修复无关**，是既有的 `B005-R02`（无 token 校验）在生效前就存在的问题。**本次修复不放宽它，也不收紧它。**

> 补充：`confirm_and_continue` 依赖 `context.current_plan`（`v5_agent_api.py:152-153`），而历史任务不属于任何新会话的 context，**所以即使手工发请求，也会因 context 无当前计划而失败**。这构成一层非刻意的保护。

---

## 6. 测试用例设计（8 条，需 R3 授权后执行）

测试文件建议：`tests/test_v5_state_alias.py`（沿用仓库现有的**自执行脚本**风格，见 §7）。

| # | 用例 | 输入 | 期望 |
|---|---|---|---|
| T1 | 主目标：后端真实词 | `taskState('WAITING_FOR_CONFIRMATION')` | `label === '等待确认'`，`cls === 'b-warning'` |
| T2 | 契约词仍兼容 | `taskState('WAITING_CONFIRMATION')` | `label === '等待确认'`（不变） |
| T3 | `actions` 可驱动确认门禁 | `taskState('WAITING_FOR_CONFIRMATION').actions.includes('confirm')` | `true` |
| T4 | `RUNNING` 不受影响 | `taskState('RUNNING')` | `label === '运行中'`，`cls === 'b-running'` |
| T5 | `COMPLETED` 不受影响 | `taskState('COMPLETED')` | `label === '已完成'` |
| T6 | `FAILED` 不受影响 | `taskState('FAILED')` | `label === '失败'` |
| T7 | 未知状态有兜底 | `taskState('SOME_NEW_STATE')` | `label === 'SOME_NEW_STATE'`，`cls === 'b-muted'`，**且 `actions.length === 0`** |
| T8 | 等待确认不显示为成功 | `taskState('WAITING_FOR_CONFIRMATION').cls !== 'b-success'` | `true` |

**T8 的来源**：用户验收表明确要求「等待确认任务 → 不错误显示成功」。这是**负向断言**，防止别名实现时打错字导致落到 `COMPLETED`。

**补充负向用例（建议）**：

| # | 用例 | 期望 |
|---|---|---|
| T9 | 别名表不含 `COMPLETED` 等既有键（防误覆盖） | `STATUS_ALIASES['COMPLETED'] === undefined` |
| T10 | 别名目标必须在 `TASK_STATES` 中存在 | 遍历 `STATUS_ALIASES` 值，全部 `in TASK_STATES` |

**T10 是防"改了别名却指向不存在的键"的元测试**，成本近零。

---

## 7. 测试怎么跑：node 真行为测试（已实证可行）

### 7.1 两个环境事实

**事实一：Python 侧没有测试运行器。**

```
D:\RE.0\.venv\Scripts\python.exe: No module named pytest
unittest discover → 发现用例数: 0
```

36 个 `test_*.py` 全是**自执行脚本**（内部 `_PASSED` 列表 + `if __name__ == "__main__"`），无统一 runner。

**事实二：node 可用，且能直接跑 `states.js`。**

```
node -v  →  v22.22.2
```

### 7.2 已验证的测试方案

`states.js` 是 ESM（`export const`），但它位于无 `package.json` 的目录，直接 `import` 会被当作 CommonJS 解析而报错。**绕过方式：读源码 → base64 → `data:` URL 动态 import。** 这仍然是**执行真实源码**，不是复制副本。

```bash
node --input-type=module -e "
import fs from 'node:fs';
const src = fs.readFileSync('src/ui/v5/js/states.js', 'utf8');
const mod = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));
console.log(mod.taskState('WAITING_FOR_CONFIRMATION'));
"
```

**实测输出（本轮已跑通）：**

```
=== 真实 import states.js 成功 ===
导出键: FEATURE_FLAGS, LEGACY_STATES, STEP_STATES, TASK_STATES, stepState, taskState
TASK_STATES 键数: 12
```

### 7.3 缺陷 BEFORE 快照（零代码修改，直接复现）

| 输入 | `label` | `cls` | `actions` |
|---|---|---|---|
| `WAITING_FOR_CONFIRMATION` | **`WAITING_FOR_CONFIRMATION`** ← 裸字符串 | **`b-muted`** ← 灰色 | **`[]`** ← 无操作 |
| `WAITING_CONFIRMATION` | `等待确认` | `b-warning` | `["confirm","reject"]` |
| `RUNNING` | `运行中` | `b-running` | `["cancel"]` |
| `COMPLETED` | `已完成` | `b-success` | `[]` |
| `SOME_UNKNOWN` | `SOME_UNKNOWN` | `b-muted` | `[]` |

**这两行就是缺陷本身**：同一个语义状态，两个词，一个正常一个裸奔。**不需要启动服务、不需要浏览器、不需要数据库。**

### 7.4 测试文件设计

```
tests/test_v5_state_alias.mjs        ← node 真行为测试（主）
tests/test_v5_state_source_guard.py  ← Python 静态守卫（辅，可选）
```

**主测试（`tests/test_v5_state_alias.mjs`）** 覆盖 §6 的 T1~T10 全部 10 条，直接调真实 `taskState()`：

```js
// 骨架
import fs from 'node:fs';
const SRC = 'src/ui/v5/js/states.js';
const mod = await import('data:text/javascript;base64,' +
  Buffer.from(fs.readFileSync(SRC, 'utf8')).toString('base64'));

let pass = 0, fail = 0;
function eq(name, actual, expected) {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}` + (ok ? '' : `  → 实际 ${JSON.stringify(actual)}`));
  ok ? pass++ : fail++;
}
// T1..T10 …
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail === 0 ? 0 : 1);
```

**运行**：`node tests/test_v5_state_alias.mjs`

**辅助测试（Python 静态守卫）**：断言 `workbench.html` 中**不再存在** `=== 'WAITING_CONFIRMATION'` 字面量（防第二处硬编码回流）。这是 `grep` 级别的守卫，成本 5 行，防回退。

### 7.5 这套方案的可信度边界（必须声明）

| 它能证明 | 它不能证明 |
|---|---|
| `taskState()` 的**真实运行时行为** | 浏览器里的**视觉呈现**（CSS 是否真渲染成黄色） |
| 别名映射逻辑正确 | `workbench.html` 的 `canConfirm` 分支是否真被走到 |
| 未知状态兜底不变 | 端到端用户可见效果 |

**所以仍需一次浏览器手测**（1 张截图：任务中心或工作台出现"等待确认"黄色徽标）。这是**验收证据**，不是自动化测试的替代。

**与 D005_01「禁止恒真断言」的关系**：本节方案**不是恒真断言**——BEFORE 快照已证明它在缺陷存在时会失败（`label` 是裸字符串，不等于 `等待确认`）。这是"能 FAIL 的测试"。

---

## 8. 文件清单（R3 授权范围）

| 文件 | 操作 | 行数估计 | 风险 |
|---|---|---|---|
| `src/ui/v5/js/states.js` | 修改（加 `STATUS_ALIASES` + 改 `taskState`） | +6 / -1 | 低（纯前端，无持久化） |
| `src/ui/v5/pages/workbench.html` | 修改 1 行（`canConfirm`） | +1 / -1 | 低 |
| `tests/test_v5_state_alias.mjs` | 新增（node 真行为测试，T1~T10） | ~90 | 无 |
| `tests/test_v5_state_source_guard.py` | 新增（静态守卫，防硬编码回流） | ~25 | 无 |

**不涉及**：任何 `.py` 业务代码、任何 SQL、任何生产数据、任何受保护文件。

**代码量：2 个源文件共 7 行改动 + 2 个测试文件。**

---

## 9. 验收标准（对照用户 §4.4）

| 用户要求 | 本方案是否满足 | 说明 |
|---|---|---|
| `WAITING_CONFIRMATION` 正常显示 | ✅ | T2 |
| `WAITING_FOR_CONFIRMATION` 正常显示 | ✅ | T1 |
| `RUNNING` 原有显示不变 | ✅ | T4 |
| `COMPLETED` 原有显示不变 | ✅ | T5 |
| `FAILED` 原有显示不变 | ✅ | T6 |
| 未知状态有明确兜底 | ✅ | T7 |
| 等待确认不错误显示成功 | ✅ | T8 |
| **无真实确认接口则不显示虚假按钮** | **⚠️ 部分** | **见 §10** |
| 不改变后端任务状态 | ✅ | 零后端改动 |
| 不触发生产数据库迁移 | ✅ | 零 SQL |
| 不伪造确认和拒绝操作 | ⚠️ | 见 §10 |

---

## 10. 必须如实说明的一件事：确认按钮"能用但不安全"

用户验收标准里有「如果确认和拒绝接口未具备真实安全校验，只完成展示修复，不把确认交互标记为完成」。**实测结果如下：**

| 项 | 实际状态 | 依据 |
|---|---|---|
| 确认门禁**存在** | ✅ 计划层 step 级 | `executor_v5.py:79-80`：`if step.status == "needs_confirmation" and confirm_step != step.step_id` → 暂停 |
| 确认 API **存在** | ✅ 复用 `/api/v5/chat` | `v5_agent_api.py:148-155`：`action == "confirm"` → `confirm_and_continue(context, step_id)` |
| 拒绝 API **存在** | ✅ 同上 | `v5_agent_api.py:158-170`：`action == "reject"` → 写 `task_rejected` 事件 + 清 context |
| `confirmation_token` **校验** | ❌ **零校验点** | 全仓无 `confirmation_token` 实现 |
| 工具层权限分级 | ❌ | `executor_v5.py:108-109` `confirm=True` 硬编码 |
| `confirm_step` **绑定性** | ❌ | 客户端传任意 `step_id`，无签名/无 nonce/无过期 |

**所以准确的表述是**：

> **确认交互是"真实可用但无安全校验"的。** 它不是假的（点下去真的会执行），但也不安全（任何人知道 `step_id` 就能确认）。

**因此本单的正确交付边界是**：

1. **修展示**（本次范围）→ 12 条任务显示正确的"等待确认"
2. **不宣称"确认交互已完成"** → 在验收报告中状态记为 `DISPLAY_FIXED` + `SECURITY_NOT_IMPLEMENTED`
3. 确认的安全性由 `B005-R02` 单独跟踪，需 R3 才能在 Adapter 层加校验

**如果用户希望"在安全校验实现前不显示确认按钮"**，那是另一个方案（`canConfirm` 恒 `false`），会导致 12 条任务"显示状态但无法操作"。**这是产品决策，需用户裁定（`R2-D01`）。**

---

## 11. 本单新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R2-R06` | `READY` / `WAITING_FOR_INPUT` 两个后端真实状态无前端映射（**生产量均为 0**，预防性） | 低 |
| `B006R2-R07` | 确认按钮"能用但不安全"，修复后 UI 会呈现可点击的确认入口 | **高**（既有 `B005-R02` 的 UI 化） |
| `B006R2-R08` | **Python 侧无测试运行器**（pytest 缺失、unittest 发现 0），Character System 等 `.py` 模块的测试只能沿用自执行脚本风格 | 中 |

> **R08 已降级说明**：原判"前端逻辑无法自动化验证"**不成立**——node v22 可用，§7.2 方案已实证跑通真实 `states.js`。R08 现仅适用于 Python 侧。

---

## 12. 待裁定

| ID | 事项 | 选项 |
|---|---|---|
| `R2-D01` | 安全校验未实现前，确认按钮是否显示 | A：显示（本方案，诚实标注不安全）／B：隐藏（`canConfirm=false`，12 条任务只读） |
| `R2-D02` | 是否一次性补全 `READY` / `WAITING_FOR_INPUT` 别名 | A：一并补（推荐）／B：只修主目标 |

---

**文件状态：`READY_FOR_REVIEW`**
**本文件未修改任何代码。所有行号基于 `main@83c28979`。**
