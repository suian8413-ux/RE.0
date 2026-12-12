# R2-D01 实施报告：确认/拒绝操作隐藏

**批次：** `V5-BATCH-20261107-006` 第四轮
**裁定依据：** 第四轮指令第一章 —— **A：隐藏确认与拒绝按钮**
**代码基线：** `D:\RE.0_v5_impl`，提交 `6732625`
**状态：** `IMPLEMENTED + UNIT_TESTED + VISUAL_VERIFIED(RESEARCH_HARNESS)` —— **不是 `INTEGRATED`，不是 `ACCEPTED`**

---

## 1. 裁定要求 vs 实际

| 裁定原文 | 实际做法 | 证据 |
|---|---|---|
| 保留 `WAITING_FOR_CONFIRMATION` 状态标签 | `taskState('WAITING_FOR_CONFIRMATION').label === '等待确认'` | 测试 T1 |
| 保留等待确认状态样式 | `cls === 'b-warning'`，未被任何开关影响 | 测试 T1 + 截图第 4 行黄徽标 |
| 暂时不展示 confirm/reject 操作 | `canConfirm` 加一级安全开关，恒 `false` | 测试 T13（7 个状态全 false） |
| 不修改后端任务状态 | 零后端改动（`git diff` 仅 2 个前端文件 + 1 个新 HTML + 1 个测试） | `git show --stat 6732625` |
| 不删除 actions 状态模型 | `TASK_STATES.WAITING_CONFIRMATION.actions` 仍为 `['confirm','reject']` | 测试 T3 |
| 安全门禁通过验收后单独恢复 | 恢复 = `FEATURE_FLAGS.confirm_actions = true` **一行**；T14 已模拟验证 | 测试 T14 |

---

## 2. 改动（2 文件 / +11 -3）

### 2.1 `src/ui/v5/js/states.js`

```diff
 export const FEATURE_FLAGS = {
   pause_resume: false,   // NOT_IMPLEMENTED
   gpu_monitor: false,    // not_monitored
   artifact_acceptance: false, // 验收字段规划中
+  // R2-D01 裁定（Batch006 第四轮）：B005-R02 安全门禁未通过前，确认/拒绝操作不渲染。
+  // 只关"渲染开关"，不动语义模型：TASK_STATES.WAITING_CONFIRMATION.actions
+  // 仍为 ['confirm','reject']（模型保留，便于门禁通过后原样恢复）。
+  confirm_actions: false, // SECURITY_GATE_PENDING（B005-R02）
 };
```

**为什么放在 `FEATURE_FLAGS`：** 该对象本来就承担"能力未实现前不得渲染对应交互"的职责（`pause_resume` / `gpu_monitor` / `artifact_acceptance` 都是这个用法）。把安全门禁放进来，语义一致，且不引入新机制。

### 2.2 `src/ui/v5/pages/workbench.html`

```diff
-  // 确认门禁（由 TASK_STATES.actions 单一来源决定；B006-R01 消除第二处硬编码状态词）
-  const canConfirm = taskState(taskStatus).actions.includes('confirm');
+  // 确认门禁（两级：安全开关 && 语义动作）
+  //   1) FEATURE_FLAGS.confirm_actions：R2-D01 裁定的安全开关，B005-R02 未验收前恒 false；
+  //   2) TASK_STATES.actions：状态语义单一来源（B006-R01 消除第二处硬编码状态词）。
+  // 状态标签与徽标样式不受本开关影响，"等待确认"照常显示。
+  const canConfirm = FEATURE_FLAGS.confirm_actions
+    && taskState(taskStatus).actions.includes('confirm');
```

并在 `confirmStep` 上方加注释：

```diff
+// 以下两个函数由 canConfirm 门禁控制。FEATURE_FLAGS.confirm_actions=false 期间不可达：
+// 本阶段只保留恢复路径（R2-D01：暂不展示操作，接口与函数不删）。
 async function confirmStep(stepId) {
```

**保留函数而非删除的理由：** 裁定要求"安全门禁通过验收后，再单独恢复确认操作"。保留函数 = 恢复时只需翻开关；删除函数 = 恢复时要重写 2 个函数 + 2 个事件绑定，容易在恢复时引入新缺陷。

---

## 3. BEFORE / AFTER 真实行为对照

用同一套 Node 脚本、同一段真实表达式求值：

| 状态 | 第三轮（BEFORE 本裁定） | 本轮（AFTER） |
|---|---|---|
| `WAITING_FOR_CONFIRMATION` | `canConfirm = true` → **按钮渲染** | `false` → **按钮不渲染** |
| `WAITING_CONFIRMATION` | `true` → 按钮渲染 | `false` → 不渲染 |
| `RUNNING` / `COMPLETED` / `FAILED` / `CREATED` / `SOME_UNKNOWN` | `false` | `false`（不回归） |
| `label` / `cls`（两种等待确认词） | `等待确认` / `b-warning` | `等待确认` / `b-warning`（**未变**） |
| `actions` 模型 | `['confirm','reject']` | `['confirm','reject']`（**未删**） |

BEFORE 证据文件：`round3/test_output/04_test_v5_state_alias.log`（其中 `T13 canConfirm(WAITING_FOR_CONFIRMATION) === true` 为 PASS）
AFTER 证据文件：`round4/test_output/04_test_v5_state_alias.log`（`T13 … === false（门禁关闭）` 全 PASS）

---

## 4. 测试

### 4.1 新增/改写用例

| 用例 | 断言 | 防的是什么 |
|---|---|---|
| T13（7 条） | 门禁关闭时 7 个状态 `canConfirm === false` | 防止只对两个等待态打补丁、漏掉别的状态 |
| **T14（7 条）** | 门禁打开（模拟验收通过）后，两个等待态转 `true`，其余仍 `false` | **防止"隐藏"被实现成"删功能"** —— 若 actions 被删，T14 必失败 |
| T16（4 条） | `.plan-confirm-row` 构造点恰好 1 处且在 `canConfirm` 分支之后；`confirmStep`/`rejectPlan` 未被删 | 防止另开一条绕过门禁的渲染路径；防止恢复路径丢失 |
| T17（6 条） | Harness 内联源码与 `states.js` sha256 一致、表达式与 `workbench.html` 一致 | 防止 Harness 变成"手抄的假证据" |

### 4.2 原始输出

```
$ node tests/test_v5_state_alias.mjs
passed: 78   failed: 0        EXIT=0
```

### 4.3 负向对照（对未修复的主仓跑同一脚本）

```
$ RE0_TEST_ROOT=D:/RE.0 node tests/test_v5_state_alias.mjs
passed: 57   failed: 13       EXIT=1
失败含：T1 label / T1 cls / T3 actions / T13 门禁 / T14 恢复 / T17 Harness
```

**结论：脚本不是恒真。** 13 条失败同时证明"修复确实改变了行为"。

---

## 5. 视觉证据（有限定条件）

- 截图：`round4/evidence/state_badges_research_harness.png`（sha256 `a2f092ed…`）
- 来源：`state-badges.html`（RESEARCH HARNESS），Edge headless，`file://` 直开，**未启动任何服务**
- 截图可见：16 行全部渲染；`WAITING_CONFIRMATION` 行是**黄色** `b-warning` 徽标 + `等待确认`；最右列「会渲染确认行」**全部为"否"**；底部注记 `confirm_actions = false`

**这张截图能证明：** 真实 `states.js` 在真实 Chromium 内核里的输出、`b-warning` 确实呈现为黄色、门禁表达式在该状态下返回 false。
**这张截图不能证明：** `workbench.html` 的真实调用链、真实任务的数据流、工作台已集成。

---

## 6. 等级判定

| 维度 | 等级 | 理由 |
|---|---|---|
| 代码实现 | `IMPLEMENTED` | 已提交 `6732625` |
| 单元测试 | `TESTED` | 78 项 + 13 项负向对照 |
| 浏览器呈现 | `VISUAL_VERIFIED_RESEARCH_HARNESS` | 静态 Harness，非产品页 |
| 真实工作台集成 | **`NOT_INTEGRATED`** | 未起服务、未走 `/api/v5/chat`、未看真实任务 |
| 验收 | **`NOT_ACCEPTED`** | 需用户验收 |

---

## 7. 已知局限（必须与实现一起记录）

1. **按钮隐藏不改变任何服务端行为。** 后端 4 个确认入口（见 `03_security/b005_r02_security_audit.md`）全部照旧可用。
2. **`confirm_actions=false` 是前端开关，可被任何能改 JS 的人翻回 `true`。** 它不是安全边界。
3. **`confirmStep` / `rejectPlan` 现在是死代码。** 保留是刻意的，但静态分析工具会报"未使用函数"。
4. **`state-badges.html` 位于 `src/ui/v5/pages/`，可通过 URL 直接访问**（若服务起在 80xx）。它不含任何数据，但发布前**必须删除**。

---

**文件状态：`IMPLEMENTED + UNIT_TESTED`**
**未达 `INTEGRATED`，未达 `ACCEPTED`。**
