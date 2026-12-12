# 研究用状态徽标 Harness：设计与证据

**批次：** `V5-BATCH-20261107-006` 第四轮
**裁定依据：** `R3-D03` = A（静态 Harness）、`R3-D04` = B（**不启 8032**）、`R3-D05` = A（Edge headless 截图）、`R3-D06` = A（新增 `state-badges.html`）
**状态：** `DELIVERED`（研究产物，非产品功能）

---

## 0. 页面上的强制声明

页面顶部横幅（截图第一屏可见）：

> **RESEARCH HARNESS — NOT PRODUCT UI**
> 本页仅用于验证 `src/ui/v5/js/states.js` 的状态映射与门禁表达式在真实浏览器中的呈现。
> 本页不是工作台，不进产品导航，**截图不得作为"真实工作台已集成或已验收"的证据**。

该声明同时被测试 T17 断言，防止有人删掉横幅后仍把截图当验收材料。

---

## 1. 为什么不用原方案（起 8032 + http.server）

原方案（`round3/04_authorization/r3s_runtime_safety_request.md` §7 方案 A）需要：

```bash
python -m http.server 8032 --directory D:/RE.0_v5_impl/src/ui
msedge --headless --screenshot=... http://127.0.0.1:8032/v5/pages/state-badges.html
```

`R3-D04` 裁定**暂缓、不批准 8032**。因此本 Harness 改为 **`file://` 直开**，代价与解法：

| 问题 | 现象 | 解法 |
|---|---|---|
| `file://` 下 ES module 被 CORS 拦（origin = `null`） | `import ... from '/v5/js/states.js'` 直接失败，控制台报 CORS | **不 import**：把真实源码逐字节内联进 `<script type="module">` |
| 内联后可能与源码漂移 | 手抄一份等于伪造证据 | 由 `build_state_badges.mjs` **读取真实文件后原样嵌入**，页头写 sha256，测试 T17 重算比对 |
| `<link rel=stylesheet href="../css/...">` 会不会也被拦 | 不会，样式表在 `file://` 下正常加载 | 保留真实 `tokens.css` + `components.css`，所以颜色是**真 CSS** 算出来的 |

---

## 2. 页面结构

```
round4/harness/build_state_badges.mjs   ← 生成器（读取真实源码，输出 HTML）
        ↓ 生成
_impl/src/ui/v5/pages/state-badges.html ← 产物（自包含，file:// 可直开）
        ↓ 渲染
16 行表格：12 契约态 + WAITING_FOR_CONFIRMATION + READY + WAITING_FOR_INPUT + 1 未知态
列：# / 输入状态词（含别名箭头）/ 徽标 / label / cls / actions / 会渲染确认行
```

**"会渲染确认行"列不是写死的**，它来自真实 `workbench.html` 的表达式：

```js
const CAN_CONFIRM_EXPR = "FEATURE_FLAGS.confirm_actions\n    && taskState(taskStatus).actions.includes('confirm')";
const canConfirmFn = new Function('taskState', 'taskStatus', 'FEATURE_FLAGS',
  'return (' + CAN_CONFIRM_EXPR + ');');
```

即：**页面展示的每一格"否"，都是真实表达式在真实 `states.js` 上求值的结果**，不是模板。

---

## 3. 生成与截图命令（可复现）

```bash
# 1) 生成（读真实源码）
cd /d/RE.0 && node research/agent_upgrade_v5/batch006/round4/harness/build_state_badges.mjs
#    WROTE D:\RE.0_v5_impl\src\ui\v5\pages\state-badges.html
#    bytes 8850
#    states.js sha256 42dadf21246bb2e8...
#    canConfirm expr sha256 fbf7947dfdbfd0e7...

# 2) 截图（Edge headless，file://，无端口）
"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
  --headless=new --disable-gpu --hide-scrollbars --no-first-run --no-default-browser-check \
  --user-data-dir="<tmp>" --virtual-time-budget=3000 --window-size=1280,1150 \
  --screenshot="D:\RE.0\research\agent_upgrade_v5\batch006\round4\evidence\state_badges_research_harness.png" \
  "file:///D:/RE.0_v5_impl/src/ui/v5/pages/state-badges.html"
#    207279 bytes written
```

**未监听任何端口；未连接任何 Flask 服务；未打开产品页面。**

---

## 4. 截图证明了什么

| # | 结论 | 在图上哪里看 |
|---|---|---|
| 1 | `b-warning` 在真实 Chromium 里是**黄色** | 第 3、4、15 行 |
| 2 | `WAITING_CONFIRMATION` 显示"等待确认"（中文标签生效） | 第 4 行 |
| 3 | `WAITING_FOR_CONFIRMATION → WAITING_CONFIRMATION` 别名生效（行首带箭头） | 第 13 行，同为黄色"等待确认" |
| 4 | 10 种徽标色系都真实生效：neutral 灰 / running 蓝 / warning 黄 / review 紫 / success 绿 / danger 红 / muted 灰 | 全表 |
| 5 | **未知识别不伪装**：`SOME_UNKNOWN_STATE` 显示原词 + 灰徽标 + 空 actions | 第 16 行 |
| 6 | **确认行全部不渲染**（R2-D01 生效） | 最右列 16 行全"否" |
| 7 | 门禁值为 `false` | 底部注记 |

---

## 5. 截图不能证明什么（同样重要）

| # | 不能证明 | 原因 |
|---|---|---|
| 1 | `workbench.html` 的真实渲染 | 本页不加载 `workbench.html`，只加载它的一个表达式 |
| 2 | 真实任务的数据流 | 没有 `/api/v5/chat`，没有后端，没有任务 |
| 3 | 任务列表页正确 | 该页不存在（`tasks.html` 是 12 行占位） |
| 4 | 工作台已集成角色/状态能力 | 工作台未改动，只改了 `canConfirm` 一行 |
| 5 | 任何安全属性 | 门禁是前端开关，后端 4 个入口照旧 |

---

## 6. 产物清单

| 文件 | 大小 | 说明 |
|---|---|---|
| `round4/harness/build_state_badges.mjs` | 6.6 KB | 生成器（可重复运行，输出确定性） |
| `_impl/src/ui/v5/pages/state-badges.html` | 8.9 KB | 产物，已提交 `6732625`，标注 RESEARCH HARNESS |
| `round4/evidence/state_badges_research_harness.png` | 207 KB | 截图，sha256 `a2f092edfb4e931f34e7c6f712b2046a6fa943142cf116e6604dba4ed26aa381` |

---

## 7. 遗留风险

| ID | 风险 | 等级 | 处置 |
|---|---|---|---|
| `B006R4-R10` | `state-badges.html` 位于 `src/ui/v5/pages/`，若服务启动可被 URL 直接访问 | 低 | 页面无数据；**发布前必须删除**，已写入 backlog |
| `B006R4-R11` | Harness 内联的是 `states.js` 快照，改源码后不重新生成会过期 | 低 | T17 会因 sha256 不符而失败，自动暴露 |

---

**文件状态：`DELIVERED`（研究产物）**
**不构成任何产品验收证据。**
