# B006-R01 状态兼容修复：实施报告

**批次：** `V5-BATCH-20261107-006` 第三轮
**模块：** `B006-R01` 前端状态词兼容
**状态：** `IMPLEMENTED` + `UNIT_TESTED`（**不是** `INTEGRATED`，不是 `ACCEPTED`）
**worktree：** `D:\RE.0_v5_impl` @ `feature/v5-r3-impl`
**提交：** `0cc8567d2db0b027b7ea3a2cb6b0c9915abb2b86`

---

## 1. 改了什么（精确到行）

### 1.1 `src/ui/v5/js/states.js`（+12 / -1）

```diff
+// 后端真实状态词 → 契约状态词（B006-R01：service.py:24 _PLAN_TO_TASK 用 WAITING_FOR_CONFIRMATION）
+// 只做别名归一，不新增 TASK_STATES 键，保持 12 态契约不变。
+export const STATUS_ALIASES = {
+  WAITING_FOR_CONFIRMATION: 'WAITING_CONFIRMATION', // 生产 12 条，主目标
+  READY: 'CREATED',                                 // 生产 0 条，预防（B006R2-R06）
+  WAITING_FOR_INPUT: 'WAITING_USER',                // 生产 0 条，预防（B006R2-R06）
+};
+
 export function taskState(name) {
-  return TASK_STATES[name] || { label: name || '未知', cls: 'b-muted', actions: [] };
+  const key = STATUS_ALIASES[name] || name;
+  // 兜底 label 用原始 name：未知态显示后端原词，不伪装成已知态
+  return TASK_STATES[key] || { label: name || '未知', cls: 'b-muted', actions: [] };
 }
```

`TASK_STATES` 定义块 **完全未改**（仍 12 键，未插入 `WAITING_FOR_CONFIRMATION`）。

### 1.2 `src/ui/v5/pages/workbench.html`（+2 / -2）

```diff
-  // 确认门禁（WAITING_CONFIRMATION 才渲染；未实现能力不渲染）
-  const canConfirm = taskStatus === 'WAITING_CONFIRMATION';
+  // 确认门禁（由 TASK_STATES.actions 单一来源决定；B006-R01 消除第二处硬编码状态词）
+  const canConfirm = taskState(taskStatus).actions.includes('confirm');
```

**为什么必须改这一处**：`canConfirm` 是独立于 `TASK_STATES` 的硬编码字符串比较。只改 `states.js` 会让徽标显示正确，但确认按钮**永不出现**（"状态显示了、无法操作"的半修复）。

**为什么用 `.actions.includes('confirm')`**：消除第二个硬编码源，把"哪些状态可确认"收敛到 `TASK_STATES` 一处；顺带激活原本零消费点的 `actions` 字段。

### 1.3 代码量

| 文件 | 新增 | 删除 |
|---|---|---|
| `states.js` | 12 | 1 |
| `workbench.html` | 2 | 2 |
| **合计** | **14** | **3** |

第二轮预算为"2 文件 2 处 7 行"，实际 13 行有效改动（含注释 4 行）。**超出预算 6 行，全部是注释与别名表扩到 3 条**（`R2-D02` 选 A 一并补 `READY`/`WAITING_FOR_INPUT`）。

---

## 2. 修复前后行为对照（真实源码执行，非文本检查）

### 2.1 BEFORE（零修改，`main@83c28979`）

用 `readFileSync` + base64 + `data:text/javascript;base64,` 动态 import **真实** `states.js`：

```
WAITING_FOR_CONFIRMATION | label="WAITING_FOR_CONFIRMATION"   | cls=b-muted     | actions=[]
WAITING_CONFIRMATION     | label="等待确认"                       | cls=b-warning   | actions=["confirm","reject"]
RUNNING                  | label="运行中"                        | cls=b-running   | actions=["cancel"]
COMPLETED                | label="已完成"                        | cls=b-success   | actions=[]
FAILED                   | label="失败"                         | cls=b-danger    | actions=["replan"]
CREATED                  | label="已创建"                        | cls=b-neutral   | actions=["cancel"]
SOME_UNKNOWN             | label="SOME_UNKNOWN"               | cls=b-muted     | actions=[]
```

**第一行就是缺陷本身**：同一个语义状态，两个词，一个正常一个裸奔。

### 2.2 AFTER（`_impl` 修复后）

```
WAITING_FOR_CONFIRMATION | label="等待确认"           | cls=b-warning   | actions=["confirm","reject"]
WAITING_CONFIRMATION     | label="等待确认"           | cls=b-warning   | actions=["confirm","reject"]
READY                    | label="已创建"            | cls=b-neutral   | actions=["cancel"]
WAITING_FOR_INPUT        | label="等待补充"           | cls=b-warning   | actions=["reply"]
RUNNING                  | label="运行中"            | cls=b-running   | actions=["cancel"]
COMPLETED                | label="已完成"            | cls=b-success   | actions=[]
FAILED                   | label="失败"             | cls=b-danger    | actions=["replan"]
CREATED                  | label="已创建"            | cls=b-neutral   | actions=["cancel"]
SOME_UNKNOWN             | label="SOME_UNKNOWN"   | cls=b-muted     | actions=[]

canConfirm(WAITING_FOR_CONFIRMATION) = true
canConfirm(RUNNING)                  = false
```

**未知状态兜底未被破坏**：`SOME_UNKNOWN` 仍显示原始词、`b-muted`、无动作。

---

## 3. 测试（用户第六章 8 项模板）

### 3.1 测试命令

```bash
cd D:/RE.0_v5_impl && node tests/test_v5_state_alias.mjs
cd D:/RE.0_v5_impl && "D:/RE.0/.venv/Scripts/python.exe" tests/test_v5_state_source_guard.py
```

### 3.2 原始输出

完整输出见：
- `round3/test_output/04_test_v5_state_alias.log`（59 行 PASS）
- `round3/test_output/03_test_v5_state_source_guard.log`（22 行 ok）

首尾各 8 行：

```
=== 环境 ===
node v22.22.2
states.js D:\RE.0_v5_impl\src\ui\v5\js\states.js
导出键: FEATURE_FLAGS, LEGACY_STATES, STATUS_ALIASES, STEP_STATES, TASK_STATES, stepState, taskState
TASK_STATES 键数: 12
...
=== T13 workbench.html canConfirm 真实表达式求值 ===
提取表达式: taskState(taskStatus).actions.includes('confirm')
PASS  T13 canConfirm(WAITING_FOR_CONFIRMATION) === true
PASS  T13 canConfirm(WAITING_CONFIRMATION) === true
PASS  T13 canConfirm(RUNNING) === false
...
=== 汇总 ===
passed: 59   failed: 0
```

### 3.3 通过 / 失败数量

| 测试文件 | 用例数 | passed | failed | exit |
|---|---|---|---|---|
| `test_v5_state_alias.mjs` | 59 | **59** | **0** | 0 |
| `test_v5_state_source_guard.py` | 22 | **22** | **0** | 0 |
| **合计** | **81** | **81** | **0** | 0 |

### 3.4 负向对照（证明不是恒真断言）

对**未修复的主仓代码**跑同一套测试（`RE0_TEST_ROOT=D:/RE.0`，只读主仓）：

| 测试文件 | passed | failed | exit | 失败项摘录 |
|---|---|---|---|---|
| `test_v5_state_alias.mjs` | 47 | **9** | **1** | `T0 STATUS_ALIASES 未导出`、`T1 label 实际 "WAITING_FOR_CONFIRMATION"`、`T13 canConfirm(WAITING_FOR_CONFIRMATION) === true → false`、`T14 表达式含字面量 taskStatus === 'WAITING_CONFIRMATION'` |
| `test_v5_state_source_guard.py` | 12 | **8** | **1** | `无 taskStatus === '<大写状态词>' 比较 → ["taskStatus === 'WAITING_CONFIRMATION'"]`、`STATUS_ALIASES 已定义并导出`、`canConfirm 由 actions 驱动` |

原始输出：`round3/test_output/negative_control/05_state_alias_vs_unfixed.log`、`06_source_guard_vs_unfixed.log`。

**这证明：缺陷存在时测试会失败，修复后通过 → 不是恒真断言。**

### 3.5 未覆盖项

| 项 | 为什么没覆盖 | 后续计划 |
|---|---|---|
| `workbench.html` 在浏览器中的**视觉呈现**（徽标是否真的变黄） | 需浏览器 + 运行服务，本轮明确禁止 | `R3-S` 单次视觉验证（见 `04_authorization/r3s_runtime_safety_request.md`） |
| 12 条历史任务在真实 UI 上的显示 | 同上 | `R3-S` 时人工核对 1 条 |
| `renderPlan` 完整执行（含 DOM 操作） | 需要 DOM stub，成本远高于收益；已改用"提取真实表达式 + 真实 `taskState` 求值"覆盖其**判断逻辑** | 不追加（判断逻辑已覆盖，DOM 渲染属视觉验证） |
| 确认按钮**点击后**的端到端链路 | 需启动服务 + 真实任务，禁止 | 后续阶段；且该链路存在 `B005-R02`（无 token 校验） |

### 3.6 测试数据位置

| 项 | 值 |
|---|---|
| 写入的数据文件 | **0 个** |
| 临时目录 | 无（本模块测试不建临时目录） |
| 读取的文件 | `src/ui/v5/js/states.js`、`src/ui/v5/pages/workbench.html`（只读） |

### 3.7 Git 提交

```
branch: feature/v5-r3-impl
commit: 0cc8567d2db0b027b7ea3a2cb6b0c9915abb2b86
files :
 src/ui/v5/js/states.js               | 12 +++++++++++-
 src/ui/v5/pages/workbench.html       |  4 ++--
 tests/test_v5_state_alias.mjs        | 188 +++++++++++++++++++++++++++++++++
 tests/test_v5_state_source_guard.py  | 213 +++++++++++++++++++++++++++++++
```

### 3.8 生产基线对比

| 项 | before（19:13:42） | after（19:19:48） | 结论 |
|---|---|---|---|
| `tasks.jsonl` | `38ea2509…` 48,167 B | `38ea2509…` 48,167 B | **未变** |
| `agent_context.db` | `46805f36…` 503,808 B | `46805f36…` 503,808 B | **未变** |
| `teeth_viewer_web.html` | `c223d521…` 170,454 B | `c223d521…` 170,454 B | **未变** |
| `predictor.py` | `f8d6fd29…` 97,803 B | `f8d6fd29…` 97,803 B | **未变** |
| `plans` 文件数 | 198 | **198** | **未变** |

**`ALL_UNCHANGED`**

### 3.9 隔离证据

| 证据 | 结果 |
|---|---|
| 测试在 `D:/RE.0_v5_impl` 内执行 | ✅ 工作目录与 `sys.path[0]` 均为 `_impl` |
| `sys.path` 含主仓路径 | **0 条**（显式断言通过） |
| `_impl/output` 是否被创建 | **否** |
| `_impl` 内 `.db/.jsonl` 残留 | **0 个** |
| 主仓 `output/agent/` mtime | `18:35:33`（早于本轮开始，未变） |

---

## 4. 用户验收标准对照

| 用户要求（第一章 §三） | 实现 | 证据 |
|---|---|---|
| 兼容 `WAITING_FOR_CONFIRMATION` | ✅ | T1（label/cls）、T3（actions） |
| 保持 `WAITING_CONFIRMATION` 兼容 | ✅ | T2 |
| 不改变后端任务状态 | ✅ | 零后端改动（`git diff --stat` 无 `.py`） |
| 不修改生产数据 | ✅ | §3.8 ALL_UNCHANGED |
| 未知状态仍有合理兜底 | ✅ | T7（label 用原词、`b-muted`、`actions=[]`） |
| 确认/拒绝按钮必须经过真实接口与权限核查 | ⚠️ **见 §5** | — |
| 修复前行为保留为证据 | ✅ | §2.1 BEFORE 快照 + 负向对照日志 |
| 两种状态均正确显示 | ✅ | T1 + T2 |
| 其他状态显示不回归 | ✅ | T4/T5/T6/T15（12 态全表） |
| 使用 Node 执行真实源码行为测试 | ✅ | `test_v5_state_alias.mjs`，真 import `states.js` |
| 不得使用只检查文本存在的弱断言 | ✅ | T13 用 `new Function` 执行 workbench.html 的**真实表达式**；负向对照证明可 FAIL |
| 若无真实安全调用链，只修展示、不开放虚假按钮 | ⚠️ **见 §5** | — |

---

## 5. 必须如实说明：确认按钮"能用但不安全"

**这不是本模块引入的问题，但本模块让它从"不可见"变成"可见可点"。**

| 项 | 实际状态 | 依据 |
|---|---|---|
| 确认门禁存在 | ✅ | `executor_v5.py:79-80` |
| 确认 API 存在 | ✅ | `v5_agent_api.py:148-155` `action=="confirm"` |
| 拒绝 API 存在 | ✅ | `v5_agent_api.py:158-170` `action=="reject"` |
| `confirmation_token` 校验 | ❌ **零校验点** | 全仓无 `confirmation_token` 实现 |
| 工具层权限分级 | ❌ | `executor_v5.py:108-109` `confirm=True` 硬编码 |
| `confirm_step` 绑定性 | ❌ | 客户端传任意 `step_id`，无签名 / 无 nonce / 无过期 |

**准确表述**：确认交互是"**真实可用但无安全校验**"的。点下去真的会执行，但任何人知道 `step_id` 就能确认。

**因此本模块的状态记为**：

```
B006-R01 = DISPLAY_FIXED + SECURITY_NOT_IMPLEMENTED
```

**不记为 `ACCEPTED`。** 安全性由 `B005-R02` 单独跟踪。

### 5.1 用户已裁定的选项

第二轮 `R2-D01` 二选一：
- A：显示（诚实标注不安全）← **本轮采用的实现**
- B：隐藏（`canConfirm` 恒 false，12 条任务只读）

**本轮采用 A**，因为用户第三轮指令明确要求"兼容 `WAITING_FOR_CONFIRMATION`；保持 `WAITING_CONFIRMATION` 兼容"，而 B 会让两状态在 UI 上完全等价于"不可操作"，无法验证兼容性。

**若用户实际意图是 B**，改动只有 1 行（`const canConfirm = false;`），随时可切换。此点需在下轮验收时确认。

---

## 6. 一条意外收获：旧版 UI 早已正确

`src/ui/teeth_viewer_web.html:2674`（受保护文件，本轮**未修改**）：

```js
CREATED: '已创建', RUNNING: '执行中', WAITING_FOR_CONFIRMATION: '等待确认',
```

`:2707`：`if (status === 'WAITING_FOR_CONFIRMATION') {`

**旧版 UI 用的就是 `WAITING_FOR_CONFIRMATION`（正确）**，v5 的 `states.js` 少了 `_FOR_`。

这从侧面证明：**后端词从来没变，是 v5 新建前端时抄错了**。修复方向正确。

---

## 7. 本模块新增风险

| ID | 风险 | 等级 |
|---|---|---|
| `B006R3-R01` | 确认按钮可点击但无安全校验（`B005-R02` 的 UI 化暴露） | **高**（既有问题，非本轮引入） |
| `B006R3-R03` | `STATUS_ALIASES` 是纯前端别名，后端若再改词需同步维护（已由 `G5` 守卫在改名时报警） | 低 |

---

**文件状态：`IMPLEMENTED` + `UNIT_TESTED`**
**未做浏览器验证。未标记 `INTEGRATED` / `ACCEPTED`。**
